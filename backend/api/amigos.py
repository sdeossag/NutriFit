"""Amigos: se agregan con un código personal y cada uno decide qué ve el otro.

Nada de peso, calorías ni comidas: solo constancia, logros, el mapa muscular
de la semana, las mejores series en ejercicios del catálogo y, si se activa,
la calidad de la semana. El servidor solo entrega lo que el amigo permitió.

GET    /amigos/                    → código, qué compartes, amigos y solicitudes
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
"""
import re
import secrets
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import calidad, catalogo, estadisticas, logros, mapa, notificaciones
from .ejercicios import _contar_uso_ia
from .models import Amistad, BloqueoAmigo, ChoqueAmigo, EjercicioLog, LogroUsuario, SesionGym

# Lo que se comparte y si viene activado (lo acordado: la calidad, apagada)
COMPARTIR_POR_DEFECTO = {'racha': True, 'logros': True, 'mapa': True, 'marcas': True, 'calidad': False}
ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # sin 0/O ni 1/I: se dictan sin confusión
LARGO_CODIGO = 8
INTENTOS_DIA = 15        # códigos probados por día: adivinar uno de 32^8 no sale a cuenta
MAX_AMIGOS = 100
MAX_MARCAS = 40
LOGROS_PRIVADOS = {'peso'}   # dice cuántos kilos bajó o subió: eso no se comparte
CODIGO_INVALIDO = 'Ese código no existe. Revisa que esté bien escrito.'


def compartir_de(user):
    guardado = user.compartir_amigos if isinstance(user.compartir_amigos, dict) else {}
    return {k: bool(guardado.get(k, v)) for k, v in COMPARTIR_POR_DEFECTO.items()}


def nombre_de(user):
    """Nombre e inicial del apellido; nunca el correo."""
    nombre = (user.first_name or '').strip().split(' ')[0]
    apellido = (user.last_name or '').strip()[:1]
    return f'{nombre} {apellido}.' if nombre and apellido else (nombre or 'Atleta NutriFit')


def _persona(user):
    return {'nombre': nombre_de(user), 'avatar': user.get_avatar()}


def _normalizar(codigo):
    return re.sub(r'[^A-Z0-9]', '', str(codigo or '').upper())[:LARGO_CODIGO * 2]


def _asegurar_codigo(user, nuevo=False):
    if user.codigo_amigo and not nuevo:
        return user.codigo_amigo
    for _ in range(8):
        codigo = ''.join(secrets.choice(ALFABETO) for _ in range(LARGO_CODIGO))
        try:
            with transaction.atomic():
                type(user).objects.filter(pk=user.pk).update(codigo_amigo=codigo)
            user.codigo_amigo = codigo
            return codigo
        except IntegrityError:
            continue   # ya lo tenía alguien: otro intento
    raise RuntimeError('No se pudo crear un código único')


def _de(user):
    """Amistades donde participa (aceptadas o no)."""
    return Amistad.objects.filter(Q(solicitante=user) | Q(receptor=user))


def _amistad(user, pk, aceptada=True):
    filtro = _de(user).select_related('solicitante', 'receptor')
    if aceptada is not None:
        filtro = filtro.filter(aceptada=aceptada)
    return get_object_or_404(filtro, pk=pk)


def _avisar(destino_user, titulo, cuerpo):
    """Push al otro, salvo en su horario silencioso. Si falla, no pasa nada."""
    try:
        if notificaciones._en_silencio(notificaciones.ajustes_de(destino_user), timezone.localtime()):
            return
        notificaciones.enviar_a_usuario(destino_user, 'amigos', titulo, cuerpo, destino='amigos')
    except Exception:   # noqa: BLE001 — un aviso que no llega no debe tumbar la acción
        pass


# ── Resumen ────────────────────────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def resumen(request):
    user = request.user
    hoy = timezone.localdate()
    lunes = hoy - timedelta(days=hoy.weekday())
    filas = list(_de(user).select_related('solicitante', 'receptor').order_by('-aceptada_en', '-creada'))
    aceptadas = [a for a in filas if a.aceptada]

    # Entrenos de la semana de todos los amigos en una consulta (solo de quien comparte su racha)
    otros = {a.id: a.otro(user) for a in aceptadas}
    con_racha = [o.id for o in otros.values() if compartir_de(o)['racha']]
    entrenos = {}
    if con_racha:
        for uid, fecha in (SesionGym.objects.filter(usuario_id__in=con_racha, completada=True, fecha__range=[lunes, hoy])
                           .values_list('usuario_id', 'fecha').distinct()):
            entrenos.setdefault(uid, set()).add(fecha)
    choques = ChoqueAmigo.objects.filter(Q(de=user) | Q(para=user), fecha=hoy).values_list('de_id', 'para_id')
    enviados = {p for d, p in choques if d == user.id}
    recibidos = {d for d, p in choques if p == user.id}

    amigos = []
    for a in aceptadas:
        o = otros[a.id]
        amigos.append({
            'id': a.id, **_persona(o),
            'entrenos_semana': len(entrenos.get(o.id, ())) if o.id in con_racha else None,
            'choque_enviado': o.id in enviados,
            'choque_recibido': o.id in recibidos,
        })
    return Response({
        'codigo': _asegurar_codigo(user),
        'compartir': compartir_de(user),
        'amigos': amigos,
        'recibidas': [{'id': a.id, **_persona(a.solicitante)} for a in filas if not a.aceptada and a.receptor_id == user.id],
        'enviadas': [{'id': a.id, **_persona(a.receptor)} for a in filas if not a.aceptada and a.solicitante_id == user.id],
        'bloqueados': [{'id': b.id, 'nombre': nombre_de(b.bloqueado)}
                       for b in BloqueoAmigo.objects.filter(usuario=user).select_related('bloqueado')],
    })


# ── Agregar, aceptar, eliminar, bloquear ───────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def agregar(request):
    user = request.user
    codigo = _normalizar(request.data.get('codigo'))
    if len(codigo) != LARGO_CODIGO:
        return Response({'error': 'El código tiene 8 letras y números.'}, status=status.HTTP_400_BAD_REQUEST)
    if codigo == user.codigo_amigo:
        return Response({'error': 'Ese es tu propio código. Compártelo para que te agreguen.'}, status=status.HTTP_400_BAD_REQUEST)
    if not _contar_uso_ia(user, 'codigo_amigo', INTENTOS_DIA):
        return Response({'error': 'Probaste muchos códigos hoy. Intenta de nuevo mañana.'}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    Usuario = type(user)
    otro = Usuario.objects.filter(codigo_amigo=codigo, is_active=True).first()
    # Un bloqueo, en cualquier sentido, se ve igual que un código que no existe
    if not otro or BloqueoAmigo.objects.filter(Q(usuario=otro, bloqueado=user) | Q(usuario=user, bloqueado=otro)).exists():
        return Response({'error': CODIGO_INVALIDO}, status=status.HTTP_404_NOT_FOUND)

    existente = _de(user).filter(Q(solicitante=otro) | Q(receptor=otro)).first()
    if existente and existente.aceptada:
        return Response({'error': f'{nombre_de(otro)} ya es tu amigo.'}, status=status.HTTP_409_CONFLICT)
    if existente and existente.solicitante_id == user.id:
        return Response({'error': f'Ya le enviaste la solicitud a {nombre_de(otro)}.'}, status=status.HTTP_409_CONFLICT)
    if _de(user).filter(aceptada=True).count() >= MAX_AMIGOS:
        return Response({'error': f'Llegaste al máximo de {MAX_AMIGOS} amigos.'}, status=status.HTTP_400_BAD_REQUEST)

    if existente:   # esa persona ya te había enviado una: agregarla es aceptarla
        _aceptar(existente)
        _avisar(otro, 'Nuevo amigo', f'{nombre_de(user)} aceptó tu solicitud en NutriFit.')
        return Response({'estado': 'amigos', 'id': existente.id, **_persona(otro)})
    try:
        with transaction.atomic():
            amistad = Amistad.objects.create(solicitante=user, receptor=otro)
    except IntegrityError:
        return Response({'error': f'Ya le enviaste la solicitud a {nombre_de(otro)}.'}, status=status.HTTP_409_CONFLICT)
    _avisar(otro, 'Solicitud de amistad', f'{nombre_de(user)} quiere ser tu amigo en NutriFit.')
    return Response({'estado': 'enviada', 'id': amistad.id, **_persona(otro)}, status=status.HTTP_201_CREATED)


def _aceptar(amistad):
    amistad.aceptada = True
    amistad.aceptada_en = timezone.now()
    amistad.save(update_fields=['aceptada', 'aceptada_en'])


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def aceptar(request, pk):
    amistad = _amistad(request.user, pk, aceptada=False)
    if amistad.receptor_id != request.user.id:
        return Response({'error': 'Solo quien recibe la solicitud puede aceptarla.'}, status=status.HTTP_403_FORBIDDEN)
    _aceptar(amistad)
    _avisar(amistad.solicitante, 'Nuevo amigo', f'{nombre_de(request.user)} aceptó tu solicitud en NutriFit.')
    return Response({'ok': True})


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
        BloqueoAmigo.objects.get_or_create(usuario=request.user, bloqueado=otro)
    return Response({'ok': True})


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
        return Response({'error': 'Opciones inválidas'}, status=status.HTTP_400_BAD_REQUEST)
    user = request.user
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
        return Response({'error': 'Ya le mandaste uno hoy.'}, status=status.HTTP_409_CONFLICT)
    _avisar(otro, 'Choque de puños 👊', f'{nombre_de(user)} te mandó un choque de puños.')
    return Response({'ok': True}, status=status.HTTP_201_CREATED)


# ── Perfil del amigo ──────────────────────────────────────────────────────

def _primer_numero(texto):
    m = re.search(r'\d+', str(texto or ''))
    return int(m.group()) if m else 0


def mejores_series(user):
    """{catalogo: {'peso': kg, 'reps': n}}: la serie más pesada de cada ejercicio
    del catálogo (a igual peso, la de más repeticiones). Una consulta."""
    mejores = {}
    filas = (EjercicioLog.objects.filter(sesion__usuario=user, peso_kg__gt=0).exclude(catalogo='')
             .values_list('catalogo', 'peso_kg', 'reps', 'series_detalle'))
    for clave, peso, reps, detalle in filas:
        if clave not in catalogo.EJERCICIOS:
            continue
        series = [(float(s.get('peso_kg') or 0), _primer_numero(s.get('reps')))
                  for s in (detalle or []) if isinstance(s, dict)]
        series = [s for s in series if s[0] > 0] or [(float(peso), _primer_numero(reps))]
        mejor = max(series)
        if mejor > mejores.get(clave, (0, 0)):
            mejores[clave] = mejor
    return {k: {'peso': round(p, 1), 'reps': r} for k, (p, r) in mejores.items()}


def marcas_en_comun(yo, otro):
    """Primero el mismo ejercicio; si en una familia no coincide ninguno, la mejor
    variante de cada uno ("misma familia, otra variante")."""
    mias, suyas = mejores_series(yo), mejores_series(otro)
    E = catalogo.EJERCICIOS
    salida = [{'catalogo': k, 'nombre': E[k]['nombre'], 'grupo': E[k]['grupo'], 'yo': mias[k], 'amigo': suyas[k]}
              for k in mias.keys() & suyas.keys()]
    familias_hechas = {E[k]['familia'] for k in mias.keys() & suyas.keys()}

    def por_familia(series):
        mejor = {}
        for k, s in series.items():
            f = E[k]['familia']
            if f in familias_hechas:
                continue
            if f not in mejor or (s['peso'], s['reps']) > (mejor[f][1]['peso'], mejor[f][1]['reps']):
                mejor[f] = (k, s)
        return mejor

    mis_familias, sus_familias = por_familia(mias), por_familia(suyas)
    for f in mis_familias.keys() & sus_familias.keys():
        (k_yo, s_yo), (k_otro, s_otro) = mis_familias[f], sus_familias[f]
        salida.append({
            'catalogo': k_otro, 'nombre': catalogo.FAMILIAS.get(f, E[k_otro]['nombre']), 'grupo': E[k_otro]['grupo'],
            'yo': {**s_yo, 'variante': E[k_yo]['nombre']}, 'amigo': {**s_otro, 'variante': E[k_otro]['nombre']},
        })
    salida.sort(key=lambda m: (m['grupo'] or '', m['nombre']))
    return salida[:MAX_MARCAS]


def _logros_ganados(user):
    definiciones = {d[0]: d for d in logros._definiciones(user.objetivo)}
    salida = []
    for l in LogroUsuario.objects.filter(usuario=user, nivel__gt=0).order_by('-nivel', '-desbloqueado_en'):
        d = definiciones.get(l.clave)
        if not d or l.clave in LOGROS_PRIVADOS:
            continue
        _, titulo, desc, _, icono, color, niveles = d
        nivel = min(l.nivel, len(niveles))
        salida.append({
            'clave': l.clave, 'titulo': titulo, 'icono': icono, 'color': color, 'nivel': nivel,
            'nivel_nombre': logros.NOMBRES_NIVEL[nivel - 1], 'descripcion': logros._numero(niveles[nivel - 1], desc),
        })
    return salida


def perfil(yo, amistad):
    otro = amistad.otro(yo)
    permisos = compartir_de(otro)
    hoy = timezone.localdate()
    lunes = hoy - timedelta(days=hoy.weekday())
    datos = {
        'id': amistad.id, **_persona(otro),
        'amigos_desde': (amistad.aceptada_en or amistad.creada).date().isoformat(),
        'comparte': permisos,
        'choque_enviado': ChoqueAmigo.objects.filter(de=yo, para=otro, fecha=hoy).exists(),
    }
    if permisos['racha']:
        hechos = estadisticas.dias_con_gym(otro, lunes, hoy)
        datos['racha'] = {
            'racha_gym': estadisticas.racha_gym(otro, hoy),
            'semana': [lunes + timedelta(days=i) in hechos for i in range(7)],
        }
    if permisos['logros']:
        datos['logros'] = _logros_ganados(otro)
    if permisos['mapa']:
        series = mapa.series_por_musculo(otro, lunes, hoy)
        datos['mapa'] = {**series, 'sexo': otro.sexo or 'M'}
    if permisos['marcas']:
        datos['marcas'] = marcas_en_comun(yo, otro)
    if permisos['calidad']:
        sem = calidad.calidad_semana(otro, lunes, hoy)
        nivel = next((n for n in calidad.NIVELES if sem['promedio'] is not None and sem['promedio'] >= n[0]), None)
        datos['calidad'] = {'promedio': sem['promedio'], 'dias_con_dato': sem['dias_con_dato'],
                            'nivel': nivel[1] if nivel else None, 'nivel_texto': nivel[2] if nivel else None}
    return datos
