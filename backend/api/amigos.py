"""Amigos: se agregan con un código personal y cada uno decide qué ve el otro.

Nada de peso, calorías ni comidas: solo constancia, logros, el mapa muscular
de la semana, las mejores series en ejercicios del catálogo y, si se activa,
la calidad de la semana (con ella, también los logros de comida y agua).
El servidor solo entrega lo que el amigo permitió.

GET    /amigos/                    → código, qué compartes, amigos y solicitudes
GET    /amigos/pendientes/         → solicitudes y choques sin ver (para el punto de aviso)
POST   /amigos/agregar/            { codigo } → envía la solicitud (o acepta la que ya tenías de esa persona)
POST   /amigos/codigo/             → código nuevo (el anterior deja de servir)
PATCH  /amigos/compartir/          { racha: bool, … }
GET    /amigos/<id>/               → perfil del amigo (solo lo que comparte)
POST   /amigos/<id>/aceptar/       → acepta una solicitud recibida
DELETE /amigos/<id>/               → rechaza, cancela o elimina
POST   /amigos/<id>/bloquear/      → elimina y no deja que vuelva a escribirte
POST   /amigos/<id>/choque/        → choque de puños (uno por día)
DELETE /amigos/bloqueos/<id>/      → desbloquea

<id> es el de la amistad, no el de la persona: nadie puede pedir datos de un
usuario cualquiera cambiando un número.

Los logros del amigo son los que tiene guardados (LogroUsuario): se ponen al
día cuando él abre su Progreso, no al ver su perfil (recalcularlos cuesta
varias consultas por cada visita).
"""
import logging
import re
import secrets
import threading
from datetime import timedelta

from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import calidad, catalogo, estadisticas, logros, mapa, notificaciones
from .limites import contar_uso
from .models import Amistad, BloqueoAmigo, ChoqueAmigo, EjercicioLog, LogroUsuario, NotificacionEnviada, SesionGym

logger = logging.getLogger(__name__)

# Lo que se comparte y si viene activado (lo acordado: la calidad, apagada)
COMPARTIR_POR_DEFECTO = {'racha': True, 'logros': True, 'mapa': True, 'marcas': True, 'calidad': False}
ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # sin 0/O ni 1/I: se dictan sin confusión
LARGO_CODIGO = 8
INTENTOS_DIA = 15        # códigos probados por día: adivinar uno de 32^8 no sale a cuenta
MAX_AMIGOS = 100
MAX_MARCAS = 40
DIAS_MARCAS = 365        # las marcas salen del último año
MAX_AVISOS_DIA = 8       # push de amigos por día y persona (aparte del cupo de Bruce)
LOGROS_PRIVADOS = {'peso'}                                   # dice cuántos kilos bajó o subió
LOGROS_COMIDA = {'calorias', 'proteina', 'registro', 'agua'}  # solo con la calidad activada
CODIGO_INVALIDO = 'Ese código no existe. Revisa que esté bien escrito.'
# Lo único que se lee de cada persona en las listas (sin la foto grande ni el resto del perfil)
CAMPOS_LISTA = ('id', 'first_name', 'last_name', 'avatar_mini', 'avatar_url', 'is_active', 'compartir_amigos')


def compartir_de(user):
    guardado = user.compartir_amigos if isinstance(user.compartir_amigos, dict) else {}
    return {k: bool(guardado.get(k, v)) for k, v in COMPARTIR_POR_DEFECTO.items()}


def nombre_de(user):
    """Nombre (máx. 20 letras) e inicial del apellido; nunca el correo."""
    nombre = (user.first_name or '').strip().split(' ')[0][:20]
    apellido = (user.last_name or '').strip()[:1]
    return f'{nombre} {apellido}.' if nombre and apellido else (nombre or 'Atleta NutriFit')


def _persona(user):
    return {'nombre': nombre_de(user), 'avatar': user.get_avatar_mini()}


def _normalizar(codigo):
    return re.sub(r'[^A-Z0-9]', '', str(codigo or '').upper())[:LARGO_CODIGO * 2]


def _asegurar_codigo(user, nuevo=False):
    """El código de la persona; lo crea si no tiene (o uno nuevo, si se pide).
    Dos peticiones a la vez la primera vez no dejan dos códigos distintos."""
    if user.codigo_amigo and not nuevo:
        return user.codigo_amigo
    Usuario = type(user)
    for _ in range(8):
        codigo = ''.join(secrets.choice(ALFABETO) for _ in range(LARGO_CODIGO))
        filas = Usuario.objects.filter(pk=user.pk)
        if not nuevo:
            filas = filas.filter(codigo_amigo__isnull=True)
        try:
            with transaction.atomic():
                cambiadas = filas.update(codigo_amigo=codigo)
        except IntegrityError:
            continue   # ya lo tenía alguien: otro intento
        if not cambiadas:   # otra petición lo creó primero: se usa ese
            user.refresh_from_db(fields=['codigo_amigo'])
            return user.codigo_amigo
        user.codigo_amigo = codigo
        return codigo
    raise RuntimeError('No se pudo crear un código único')


def _de(user):
    """Amistades donde participa (aceptadas o no), con el otro activo."""
    return (Amistad.objects.filter(Q(solicitante=user) | Q(receptor=user))
            .filter(solicitante__is_active=True, receptor__is_active=True))


def _amistad(user, pk, aceptada=True):
    filtro = _de(user).select_related('solicitante', 'receptor')
    if aceptada is not None:
        filtro = filtro.filter(aceptada=aceptada)
    return get_object_or_404(filtro, pk=pk)


def _cuantos_amigos(user):
    return _de(user).filter(aceptada=True).count()


# ── Avisos push ────────────────────────────────────────────────────────────

def enviar_aviso(destino_id, tipo, titulo, cuerpo, clave):
    """Push al otro si lo tiene activado, fuera de su horario silencioso y sin
    pasar del máximo diario de avisos de amigos. Nunca repite la misma clave."""
    from .models import Usuario
    user = Usuario.objects.filter(pk=destino_id, is_active=True).first()
    if not user:
        return
    ahora = timezone.localtime()
    ajustes = notificaciones.ajustes_de(user)
    if not ajustes['amigos']['activo'] or notificaciones.en_silencio(ajustes, ahora):
        return
    hoy = NotificacionEnviada.objects.filter(usuario=user, tipo__startswith='amigos', enviada__date=ahora.date())
    if hoy.count() >= MAX_AVISOS_DIA:
        return
    notificaciones.enviar_a_usuario(user, tipo, titulo, cuerpo, destino='amigos', clave=f'{clave}:{ahora.date()}')


def _avisar(destino_user, tipo, titulo, cuerpo, clave):
    """El push sale en segundo plano, cuando la acción ya quedó guardada: la
    respuesta no espera a los servidores de Apple o Google."""
    def enviar():
        try:
            enviar_aviso(destino_user.id, tipo, titulo, cuerpo, clave)
        except Exception:   # noqa: BLE001 — un aviso que no llega no debe tumbar nada
            logger.exception('aviso_amigos_fallo')
        finally:
            connection.close()   # el hilo abrió su propia conexión
    transaction.on_commit(lambda: threading.Thread(target=enviar, daemon=True).start())


# ── Resumen ────────────────────────────────────────────────────────────────

def _filas(user):
    return list(_de(user).select_related('solicitante', 'receptor')
                .only('id', 'aceptada', 'creada', 'aceptada_en', 'solicitante_id', 'receptor_id',
                      *(f'solicitante__{c}' for c in CAMPOS_LISTA), *(f'receptor__{c}' for c in CAMPOS_LISTA))
                .order_by('-aceptada_en', '-creada'))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def resumen(request):
    user = request.user
    hoy = timezone.localdate()
    lunes = hoy - timedelta(days=hoy.weekday())
    filas = _filas(user)
    aceptadas = [a for a in filas if a.aceptada]

    # Entrenos de la semana de todos los amigos en una consulta (solo de quien comparte su racha)
    otros = {a.id: a.otro(user) for a in aceptadas}
    con_racha = {o.id for o in otros.values() if compartir_de(o)['racha']}
    entrenos = {}
    if con_racha:
        for uid, fecha in (SesionGym.objects.filter(usuario_id__in=con_racha, completada=True, fecha__range=[lunes, hoy])
                           .values_list('usuario_id', 'fecha').distinct()):
            entrenos.setdefault(uid, set()).add(fecha)
    choques = ChoqueAmigo.objects.filter(Q(de=user) | Q(para=user), fecha=hoy).values_list('de_id', 'para_id')
    enviados = {p for d, p in choques if d == user.id}
    recibidos = {d for d, p in choques if p == user.id}

    amigos = [{
        'id': a.id, **_persona(otros[a.id]),
        'entrenos_semana': len(entrenos.get(otros[a.id].id, ())) if otros[a.id].id in con_racha else None,
        'choque_enviado': otros[a.id].id in enviados,
        'choque_recibido': otros[a.id].id in recibidos,
    } for a in aceptadas]
    return Response({
        'codigo': _asegurar_codigo(user),
        'compartir': compartir_de(user),
        'amigos': amigos,
        'recibidas': [{'id': a.id, **_persona(a.solicitante)} for a in filas if not a.aceptada and a.receptor_id == user.id],
        'enviadas': [{'id': a.id, **_persona(a.receptor)} for a in filas if not a.aceptada and a.solicitante_id == user.id],
        'bloqueados': [{'id': b.id, 'nombre': nombre_de(b.bloqueado)}
                       for b in BloqueoAmigo.objects.filter(usuario=user).select_related('bloqueado')
                       .only('id', 'bloqueado__first_name', 'bloqueado__last_name')],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def pendientes(request):
    """Lo que espera respuesta: solicitudes recibidas y choques de hoy. Dos consultas."""
    user = request.user
    solicitudes = Amistad.objects.filter(receptor=user, aceptada=False, solicitante__is_active=True).count()
    choques = ChoqueAmigo.objects.filter(para=user, fecha=timezone.localdate()).count()
    return Response({'solicitudes': solicitudes, 'choques': choques})


# ── Agregar, aceptar, eliminar, bloquear ───────────────────────────────────

def _error(texto, codigo):
    return Response({'error': texto}, status=codigo)


def _entre(user, otro):
    return Amistad.objects.filter(Q(solicitante=user, receptor=otro) | Q(solicitante=otro, receptor=user)).first()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def agregar(request):
    user = request.user
    codigo = _normalizar(request.data.get('codigo'))
    if len(codigo) != LARGO_CODIGO:
        return _error('El código tiene 8 letras y números.', status.HTTP_400_BAD_REQUEST)
    if codigo == user.codigo_amigo:
        return _error('Ese es tu propio código. Compártelo para que te agreguen.', status.HTTP_400_BAD_REQUEST)
    if not contar_uso(user, 'codigo_amigo', INTENTOS_DIA):
        return _error('Probaste muchos códigos hoy. Intenta de nuevo mañana.', status.HTTP_429_TOO_MANY_REQUESTS)

    otro = type(user).objects.filter(codigo_amigo=codigo, is_active=True).first()
    if not otro:
        return _error(CODIGO_INVALIDO, status.HTTP_404_NOT_FOUND)
    # Si la bloqueaste tú, se dice (el bloqueo es tuyo). Si te bloqueó ella, se ve
    # igual que un código que no existe.
    if BloqueoAmigo.objects.filter(usuario=user, bloqueado=otro).exists():
        return _error(f'Tienes bloqueado a {nombre_de(otro)}. Desbloquéalo en Privacidad y bloqueados.', status.HTTP_409_CONFLICT)
    if BloqueoAmigo.objects.filter(usuario=otro, bloqueado=user).exists():
        return _error(CODIGO_INVALIDO, status.HTTP_404_NOT_FOUND)

    existente = _entre(user, otro)
    if not existente:
        if _cuantos_amigos(user) >= MAX_AMIGOS:
            return _error(f'Llegaste al máximo de {MAX_AMIGOS} amigos.', status.HTTP_400_BAD_REQUEST)
        try:
            with transaction.atomic():
                amistad = Amistad.objects.create(solicitante=user, receptor=otro)
        except IntegrityError:
            # La otra persona te agregó en el mismo instante: se usa su solicitud
            existente = _entre(user, otro)
            if not existente:
                return _error('No se pudo enviar. Intenta de nuevo.', status.HTTP_409_CONFLICT)
        else:
            _avisar(otro, 'amigos-solicitud', 'Solicitud de amistad', f'{nombre_de(user)} quiere ser tu amigo en NutriFit.',
                    f'amigos-solicitud:{user.id}')
            return Response({'estado': 'enviada', 'id': amistad.id, **_persona(otro)}, status=status.HTTP_201_CREATED)

    if existente.aceptada:
        return _error(f'{nombre_de(otro)} ya es tu amigo.', status.HTTP_409_CONFLICT)
    if existente.solicitante_id == user.id:
        return _error(f'Ya le enviaste la solicitud a {nombre_de(otro)}.', status.HTTP_409_CONFLICT)
    # Esa persona ya te había enviado una: agregarla es aceptarla
    return _aceptar(existente, user) or Response({'estado': 'amigos', 'id': existente.id, **_persona(otro)})


def _aceptar(amistad, user):
    """Acepta si sigue pendiente; None si salió bien, o la respuesta de error."""
    otro = amistad.otro(user)
    if _cuantos_amigos(user) >= MAX_AMIGOS or _cuantos_amigos(otro) >= MAX_AMIGOS:
        return _error(f'Uno de los dos llegó al máximo de {MAX_AMIGOS} amigos.', status.HTTP_400_BAD_REQUEST)
    # Un UPDATE condicionado: si el otro la canceló en ese instante, no hay nada que aceptar
    hechas = (Amistad.objects.filter(pk=amistad.pk, receptor=user, aceptada=False)
              .update(aceptada=True, aceptada_en=timezone.now()))
    if not hechas:
        return _error('Esa solicitud ya no existe.', status.HTTP_404_NOT_FOUND)
    _avisar(otro, 'amigos-aceptada', 'Nuevo amigo', f'{nombre_de(user)} aceptó tu solicitud en NutriFit.',
            f'amigos-aceptada:{user.id}')
    return None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def aceptar(request, pk):
    amistad = _amistad(request.user, pk, aceptada=False)
    if amistad.receptor_id != request.user.id:
        return _error('Solo quien recibe la solicitud puede aceptarla.', status.HTTP_403_FORBIDDEN)
    return _aceptar(amistad, request.user) or Response({'ok': True})


@api_view(['GET', 'DELETE'])
@permission_classes([IsAuthenticated])
def detalle(request, pk):
    if request.method == 'DELETE':
        _amistad(request.user, pk, aceptada=None).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    return Response(perfil(request.user, _amistad(request.user, pk)))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def bloquear(request, pk):
    amistad = _amistad(request.user, pk, aceptada=None)
    otro = amistad.otro(request.user)
    with transaction.atomic():
        amistad.delete()
        bloqueo, _ = BloqueoAmigo.objects.get_or_create(usuario=request.user, bloqueado=otro)
    return Response({'ok': True, 'bloqueo': bloqueo.id})


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def desbloquear(request, pk):
    get_object_or_404(BloqueoAmigo, pk=pk, usuario=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def nuevo_codigo(request):
    return Response({'codigo': _asegurar_codigo(request.user, nuevo=True)})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def compartir(request):
    datos = request.data if isinstance(request.data, dict) else {}
    if not datos or any(k not in COMPARTIR_POR_DEFECTO or not isinstance(v, bool) for k, v in datos.items()):
        return _error('Opciones inválidas', status.HTTP_400_BAD_REQUEST)
    # Se bloquea la fila: dos cambios seguidos no se pisan (apagar el mapa y las
    # marcas rápido no puede dejar uno de los dos encendido)
    with transaction.atomic():
        user = type(request.user).objects.select_for_update().only('id', 'compartir_amigos').get(pk=request.user.pk)
        user.compartir_amigos = {**compartir_de(user), **datos}
        user.save(update_fields=['compartir_amigos'])
    return Response({'compartir': compartir_de(user)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def choque(request, pk):
    user = request.user
    otro = _amistad(user, pk).otro(user)
    try:
        with transaction.atomic():
            ChoqueAmigo.objects.create(de=user, para=otro, fecha=timezone.localdate())
    except IntegrityError:
        return _error('Ya le mandaste uno hoy.', status.HTTP_409_CONFLICT)
    _avisar(otro, 'amigos-choque', 'Choque de puños 👊', f'{nombre_de(user)} te mandó un choque de puños.',
            f'amigos-choque:{user.id}')
    return Response({'ok': True}, status=status.HTTP_201_CREATED)


# ── Perfil del amigo ──────────────────────────────────────────────────────

def _primer_numero(texto):
    m = re.search(r'\d+', str(texto or ''))
    return int(m.group()) if m else 0


def mejores_series(user, desde):
    """{catalogo: {'peso', 'reps', 'fecha'}}: la serie más pesada de cada ejercicio
    del catálogo desde una fecha (a igual peso, la de más repeticiones) y el último
    día que lo hizo. Una consulta."""
    mejores, ultimo = {}, {}
    filas = (EjercicioLog.objects.filter(sesion__usuario=user, sesion__fecha__gte=desde, peso_kg__gt=0).exclude(catalogo='')
             .values_list('catalogo', 'peso_kg', 'reps', 'series_detalle', 'sesion__fecha'))
    for clave, peso, reps, detalle, fecha in filas:
        if clave not in catalogo.EJERCICIOS:
            continue
        series = [(float(s.get('peso_kg') or 0), _primer_numero(s.get('reps')))
                  for s in (detalle or []) if isinstance(s, dict)]
        series = [s for s in series if s[0] > 0] or [(float(peso), _primer_numero(reps))]
        mejor = max(series)
        if mejor > mejores.get(clave, (0, 0)):
            mejores[clave] = mejor
        ultimo[clave] = max(ultimo.get(clave, fecha), fecha)
    return {k: {'peso': round(p, 1), 'reps': r, 'fecha': ultimo[k]} for k, (p, r) in mejores.items()}


def marcas_en_comun(yo, otro, hoy):
    """Primero el mismo ejercicio. Si no coincide ninguno de un mismo movimiento
    con el mismo equipo (jalón al pecho y jalón neutro, en polea), la mejor
    variante de cada uno: se muestran juntas, pero no se dice quién gana.
    Lo más reciente primero."""
    desde = hoy - timedelta(days=DIAS_MARCAS)
    mias, suyas = mejores_series(yo, desde), mejores_series(otro, desde)
    E = catalogo.EJERCICIOS

    def limpia(s, variante=None):
        return {'peso': s['peso'], 'reps': s['reps'], **({'variante': variante} if variante else {})}

    salida = []
    for k in mias.keys() & suyas.keys():
        salida.append({'catalogo': k, 'nombre': E[k]['nombre'], 'misma': True, 'yo': limpia(mias[k]),
                       'amigo': limpia(suyas[k]), '_fecha': max(mias[k]['fecha'], suyas[k]['fecha'])})
    hechos = {(E[k]['familia'], E[k]['equipo']) for k in mias.keys() & suyas.keys()}

    def por_grupo(series):
        mejor = {}
        for k, s in series.items():
            g = (E[k]['familia'], E[k]['equipo'])
            if g in hechos:
                continue
            if g not in mejor or (s['peso'], s['reps']) > (mejor[g][1]['peso'], mejor[g][1]['reps']):
                mejor[g] = (k, s)
        return mejor

    mis_grupos, sus_grupos = por_grupo(mias), por_grupo(suyas)
    for g in mis_grupos.keys() & sus_grupos.keys():
        (k_yo, s_yo), (k_otro, s_otro) = mis_grupos[g], sus_grupos[g]
        salida.append({
            'catalogo': k_otro, 'nombre': catalogo.FAMILIAS.get(g[0], E[k_otro]['nombre']), 'misma': False,
            'yo': limpia(s_yo, E[k_yo]['nombre']), 'amigo': limpia(s_otro, E[k_otro]['nombre']),
            '_fecha': max(s_yo['fecha'], s_otro['fecha']),
        })
    salida.sort(key=lambda m: (m['_fecha'], m['nombre']), reverse=True)
    for m in salida:
        del m['_fecha']
    return salida[:MAX_MARCAS]


def _logros_ganados(user, con_comida):
    defs = {d[0]: d for d in logros.definiciones(user.objetivo)}
    salida = []
    for l in LogroUsuario.objects.filter(usuario=user, nivel__gt=0).order_by('-nivel', '-desbloqueado_en'):
        d = defs.get(l.clave)
        if not d or l.clave in LOGROS_PRIVADOS or (l.clave in LOGROS_COMIDA and not con_comida):
            continue
        _, titulo, desc, _, icono, color, niveles = d
        nivel = min(l.nivel, len(niveles))
        salida.append({
            'clave': l.clave, 'titulo': titulo, 'icono': icono, 'color': color, 'nivel': nivel,
            'nivel_nombre': logros.NOMBRES_NIVEL[nivel - 1], 'descripcion': logros.numero(niveles[nivel - 1], desc),
        })
    return salida


def perfil(yo, amistad):
    otro = amistad.otro(yo)
    permisos = compartir_de(otro)
    hoy = timezone.localdate()
    lunes = hoy - timedelta(days=hoy.weekday())
    choques = set(ChoqueAmigo.objects.filter(Q(de=yo, para=otro) | Q(de=otro, para=yo), fecha=hoy).values_list('de_id', flat=True))
    datos = {
        'id': amistad.id, 'nombre': nombre_de(otro), 'avatar': otro.get_avatar(),
        'amigos_desde': timezone.localdate(amistad.aceptada_en or amistad.creada).isoformat(),
        'comparte': permisos,
        'choque_enviado': yo.id in choques,
        'choque_recibido': otro.id in choques,
    }
    if permisos['racha']:
        hechos = estadisticas.dias_con_gym(otro, lunes, hoy)
        datos['racha'] = {
            'racha_gym': estadisticas.racha_gym(otro, hoy),
            'semana': [lunes + timedelta(days=i) in hechos for i in range(7)],
        }
    if permisos['logros']:
        datos['logros'] = _logros_ganados(otro, con_comida=permisos['calidad'])
    if permisos['mapa']:
        series = mapa.series_por_musculo(otro, lunes, hoy)
        datos['mapa'] = {**series, 'sexo': otro.sexo or 'M'}
    if permisos['marcas']:
        datos['marcas'] = marcas_en_comun(yo, otro, hoy)
    if permisos['calidad']:
        sem = calidad.calidad_semana(otro, lunes, hoy)
        nivel = next((n for n in calidad.NIVELES if sem['promedio'] is not None and sem['promedio'] >= n[0]), None)
        datos['calidad'] = {'promedio': sem['promedio'], 'dias_con_dato': sem['dias_con_dato'],
                            'nivel': nivel[1] if nivel else None, 'nivel_texto': nivel[2] if nivel else None}
    return datos
