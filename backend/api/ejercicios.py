"""Biblioteca de ejercicios de cada persona.

GET    /ejercicios/            → [{id, nombre, musculo, series, reps, peso, color, custom, usado_en,
                                   catalogo, catalogo_nombre, musculos}]
POST   /ejercicios/            → crea uno
PATCH  /ejercicios/<id>/       → lo edita y actualiza las rutinas e historial que lo usan
DELETE /ejercicios/<id>/       → lo quita de la biblioteca (las rutinas lo conservan)
GET    /ejercicios/catalogo/   → el catálogo común (api/catalogo.py), para sugerir mientras se escribe
POST   /ejercicios/musculos/   → { nombre } → la IA propone qué músculos trabaja un ejercicio propio

La primera vez, la biblioteca recibe una lista base genérica (sin pesos de
nadie). Desde ahí todo es de la persona: puede editar o borrar lo que quiera.

Cada ejercicio puede apuntar a uno del catálogo común (`catalogo`): de ahí salen
sus músculos y su grupo. Los propios llevan sus músculos en `musculos`. El
nombre siempre es el que puso la persona.
"""
import json
import logging
import re

import requests
from django.db import IntegrityError, transaction
from django.http import HttpResponseNotModified
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import catalogo, tecnica
from .models import EjercicioLog, EjercicioPersonalizado, Rutina, UsoIA
from .rutinas import peso_con_punto

logger = logging.getLogger(__name__)

COLOR_HEX = re.compile(r'#[0-9a-fA-F]{6}')
MAX_EJERCICIOS = 200
LIMITE_IA_DIA = 30   # detecciones de músculos por persona y día

# Lista base: ejercicios comunes, con series y repeticiones típicas y sin pesos.
# (nombre que ve la persona, ejercicio del catálogo, series, reps)
BASE = [
    ('Sentadilla', 'sentadilla', 4, '8'), ('Prensa de pierna', 'prensa', 4, '12'), ('Zancadas', 'zancadas', 3, '10'),
    ('Curl femoral', 'curl-femoral', 3, '12'), ('Extensión de cuádriceps', 'extension-cuadriceps', 3, '12'),
    ('Peso muerto rumano', 'peso-muerto-rumano', 3, '10'), ('Hip thrust', 'hip-thrust', 3, '10'),
    ('Pantorrilla de pie', 'pantorrilla-pie', 3, '15'), ('Aductor / abductor', 'aductor-abductor', 3, '12'),
    ('Press banca plano', 'press-banca-plano', 4, '8'), ('Press banca inclinado', 'press-banca-inclinado', 3, '10'),
    ('Chest press máquina', 'chest-press', 3, '10'), ('Aperturas (pec fly)', 'aperturas-maquina', 3, '12'),
    ('Flexiones de pecho', 'flexiones', 3, '12'), ('Fondos en paralelas', 'fondos', 3, '10'),
    ('Press militar', 'press-militar', 3, '10'), ('Elevaciones laterales', 'elevaciones-laterales', 3, '15'),
    ('Elevaciones frontales', 'elevaciones-frontales', 3, '12'), ('Face pull', 'face-pull', 3, '15'),
    ('Jalón al pecho', 'jalon-pecho', 4, '10'), ('Remo con mancuerna', 'remo-mancuerna', 3, '10'),
    ('Remo en máquina', 'remo-maquina', 3, '12'), ('Remo con barra', 'remo-barra', 4, '8'), ('Dominadas', 'dominadas', 4, '6'),
    ('Curl de bíceps', 'curl-biceps', 3, '12'), ('Curl martillo', 'curl-martillo', 3, '12'),
    ('Tríceps en polea', 'triceps-polea', 3, '12'), ('Tríceps francés', 'triceps-frances', 3, '12'),
    ('Plancha', 'plancha', 3, '45s'), ('Plancha lateral', 'plancha-lateral', 3, '30s'), ('Crunch en polea', 'crunch-polea', 3, '15'),
    ('Crunch bicicleta', 'crunch-bicicleta', 3, '20'), ('Elevación de piernas', 'elevacion-piernas', 3, '12'),
    ('Caminadora', 'caminadora', 1, '20 min'), ('Bicicleta estática', 'bicicleta-estatica', 1, '20 min'),
    ('Elíptica', 'eliptica', 1, '20 min'), ('Natación', 'natacion', 1, '30 min'), ('Saltar lazo', 'saltar-lazo', 3, '1 min'),
]


def _a_dict(e, usos=None):
    enlazado = catalogo.EJERCICIOS.get(e.catalogo)
    return {
        'id': e.id, 'nombre': e.nombre, 'musculo': e.musculo, 'series': e.series, 'reps': e.reps,
        'peso': e.peso, 'color': e.color, 'custom': e.custom, 'usado_en': (usos or {}).get(e.nombre.lower(), []),
        'catalogo': e.catalogo if enlazado else '',
        'catalogo_nombre': enlazado['nombre'] if enlazado else '',
        'musculos': catalogo.musculos_de(e.catalogo, e.musculos),
    }


@transaction.atomic
def asegurar_biblioteca(user):
    """La primera vez copia la lista base; los ya creados por la persona se conservan."""
    if type(user).objects.filter(pk=user.pk, biblioteca_creada=True).exists():
        return
    tiene = {n.lower() for n in EjercicioPersonalizado.objects.filter(usuario=user).values_list('nombre', flat=True)}
    EjercicioPersonalizado.objects.bulk_create([
        EjercicioPersonalizado(usuario=user, nombre=n, musculo=catalogo.EJERCICIOS[c]['grupo'], series=s, reps=r,
                               peso='—', color='', custom=False, catalogo=c)
        for n, c, s, r in BASE if n.lower() not in tiene
    ])
    type(user).objects.filter(pk=user.pk).update(biblioteca_creada=True)


def _usos(user):
    """{nombre en minúscula: [rutinas que lo usan]}"""
    usos = {}
    for r in Rutina.objects.filter(usuario=user).only('nombre', 'ejercicios'):
        for e in r.ejercicios:
            usos.setdefault(str(e.get('nombre', '')).lower(), []).append(r.nombre)
    return usos


def _datos(data, parcial):
    """Campos válidos. Devuelve (campos, error)."""
    campos = {}
    if 'nombre' in data or not parcial:
        nombre = str(data.get('nombre') or '').strip()[:200]
        if not nombre:
            return None, 'El ejercicio necesita un nombre'
        campos['nombre'] = nombre
    if 'musculo' in data:
        campos['musculo'] = str(data.get('musculo') or 'Personalizado').strip()[:100] or 'Personalizado'
    if 'series' in data:
        try:
            campos['series'] = min(max(int(float(data['series'])), 1), 50)
        except (TypeError, ValueError):
            return None, 'series debe ser un número'
    for k, largo, defecto in (('reps', 50, '10'), ('peso', 50, '—')):
        if k in data:
            campos[k] = str(data.get(k) or defecto).strip()[:largo] or defecto
    if 'peso' in campos:
        campos['peso'] = peso_con_punto(campos['peso'])
    if 'color' in data:
        color = str(data.get('color') or '')
        if color and not COLOR_HEX.fullmatch(color):
            return None, 'color debe ser hexadecimal (#rrggbb)'
        campos['color'] = color.lower()
    if 'catalogo' in data:
        enlace = str(data.get('catalogo') or '')
        if enlace and enlace not in catalogo.EJERCICIOS:
            return None, 'Ese ejercicio no está en el catálogo'
        campos['catalogo'] = enlace
    if 'musculos' in data:
        campos['musculos'] = catalogo.limpiar_musculos(data.get('musculos')) or {}
    return campos, None


def _ordenar_enlace(campos, actual_catalogo='', actual_musculos=None):
    """Enlazado al catálogo, los músculos salen de ahí; si no, los propios. El
    grupo grueso (Piernas, Pecho…) se deriva de lo que haya."""
    enlace = campos.get('catalogo', actual_catalogo)
    if enlace:
        campos['musculos'] = {}
    grupo = catalogo.grupo_de(enlace, campos.get('musculos', actual_musculos))
    if grupo:
        campos['musculo'] = grupo
    return campos


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def ejercicios(request):
    asegurar_biblioteca(request.user)
    if request.method == 'GET':
        usos = _usos(request.user)
        return Response([_a_dict(e, usos) for e in EjercicioPersonalizado.objects.filter(usuario=request.user)])

    if EjercicioPersonalizado.objects.filter(usuario=request.user).count() >= MAX_EJERCICIOS:
        return Response({'error': f'Máximo {MAX_EJERCICIOS} ejercicios'}, status=status.HTTP_400_BAD_REQUEST)
    campos, error = _datos(request.data, parcial=False)
    if error:
        return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)
    if EjercicioPersonalizado.objects.filter(usuario=request.user, nombre__iexact=campos['nombre']).exists():
        return Response({'error': 'Ya tienes un ejercicio con ese nombre'}, status=status.HTTP_400_BAD_REQUEST)
    if 'catalogo' not in request.data and not campos.get('musculos'):
        # Sin decir nada: si el nombre es claramente uno del catálogo, se enlaza solo
        campos['catalogo'] = catalogo.enlace_seguro(campos['nombre'])
    e = EjercicioPersonalizado.objects.create(usuario=request.user, custom=True, **_ordenar_enlace(campos))
    return Response(_a_dict(e), status=status.HTTP_201_CREATED)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def ejercicio_detalle(request, pk):
    e = EjercicioPersonalizado.objects.filter(pk=pk, usuario=request.user).first()
    if e is None:
        return Response(status=status.HTTP_404_NOT_FOUND)

    if request.method == 'DELETE':
        usado_en = _usos(request.user).get(e.nombre.lower(), [])
        e.delete()
        return Response({'ok': True, 'usado_en': usado_en})

    campos, error = _datos(request.data, parcial=True)
    if error:
        return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)
    nuevo = campos.get('nombre', e.nombre)
    if nuevo.lower() != e.nombre.lower() and EjercicioPersonalizado.objects.filter(
            usuario=request.user, nombre__iexact=nuevo).exclude(pk=e.pk).exists():
        return Response({'error': 'Ya tienes un ejercicio con ese nombre'}, status=status.HTTP_400_BAD_REQUEST)
    if 'catalogo' in campos or 'musculos' in campos:
        _ordenar_enlace(campos, e.catalogo, e.musculos)

    anterior = {k: getattr(e, k) for k in ('nombre', 'musculo', 'series', 'reps', 'peso', 'color', 'catalogo')}
    with transaction.atomic():
        for k, v in campos.items():
            setattr(e, k, v)
        e.save()
        actualizadas = _propagar(request.user, anterior, e)
    usos = _usos(request.user)
    return Response({**_a_dict(e, usos), 'rutinas_actualizadas': actualizadas})


def _propagar(user, anterior, e):
    """Lleva el cambio a las rutinas y al historial.

    Nombre, músculo y color cambian siempre. Series, repeticiones y peso solo
    donde la rutina aún tenía el valor anterior de la biblioteca: si la persona
    los había ajustado en esa rutina, se respeta su ajuste.
    """
    viejo = anterior['nombre'].lower()
    actualizadas = []
    for r in Rutina.objects.filter(usuario=user):
        cambio = False
        for item in r.ejercicios:
            if str(item.get('nombre', '')).lower() != viejo:
                continue
            item['nombre'], item['musculo'] = e.nombre, e.musculo
            if e.color:
                item['color'], item['custom'] = e.color, True
            for k in ('series', 'reps', 'peso'):
                if str(item.get(k)) == str(anterior[k]):
                    item[k] = getattr(e, k)
            cambio = True
        if cambio:
            r.save(update_fields=['ejercicios', 'actualizado'])
            actualizadas.append(r.nombre)
    del_usuario = EjercicioLog.objects.filter(sesion__usuario=user)
    if e.nombre != anterior['nombre']:
        # El historial sigue siendo el mismo ejercicio: así el gráfico de progreso no se parte en dos
        del_usuario.filter(nombre__iexact=anterior['nombre']).update(nombre=e.nombre)
    if e.catalogo != anterior['catalogo']:
        del_usuario.filter(nombre__iexact=e.nombre).update(catalogo=e.catalogo)
    return actualizadas


def resolver_catalogo(user, nombres):
    """{nombre en minúscula: id del catálogo} para lo que se registra en el gym.

    Primero el enlace de la biblioteca (lo que decidió la persona); si el
    ejercicio no está en ella (rutinas viejas, Bruce), solo un parecido seguro."""
    enlaces = {
        n.lower(): c for n, c in EjercicioPersonalizado.objects
        .filter(usuario=user).values_list('nombre', 'catalogo')
    }
    return {
        n.lower(): (enlaces[n.lower()] if n.lower() in enlaces else catalogo.enlace_seguro(n))
        for n in nombres
    }


# ── Catálogo y detección de músculos ───────────────────────────────────────

def _fijo(request, version, datos):
    # Cambia solo con un deploy. El navegador lo guarda, pero pregunta cada vez
    # por la versión: si no cambió, la respuesta es un 304 vacío.
    etag = f'"{version}"'
    pedidas = [v.strip().removeprefix('W/') for v in request.headers.get('If-None-Match', '').split(',')]
    respuesta = HttpResponseNotModified() if etag in pedidas else Response(datos())
    respuesta['Cache-Control'] = 'private, no-cache'
    respuesta['ETag'] = etag
    return respuesta


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def catalogo_view(request):
    return _fijo(request, catalogo.VERSION, catalogo.datos_app)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tecnica_view(request):
    """Cómo se hace cada ejercicio del catálogo (la ficha de la biblioteca y de Bruce)."""
    return _fijo(request, tecnica.VERSION, tecnica.datos_app)


def _pedir_musculos_ia(nombre):
    from django.conf import settings
    from .views import _extraer_json, _groq_chat  # evita importación circular
    claves = ', '.join([*catalogo.MUSCULOS, catalogo.CARDIO])
    prompt = (
        'Eres entrenador personal. Di qué músculos trabaja este ejercicio de gimnasio.\n'
        f'Ejercicio: "{nombre}"\n'
        f'Usa solo estas claves: {claves}.\n'
        'Responde solo JSON: {"primarios": [...], "secundarios": [...]}. '
        'Primarios: los que más trabajan (1 a 3). Secundarios: los que ayudan (0 a 4). '
        'Si es cardio sin un músculo principal: {"primarios": ["cardio"], "secundarios": []}. '
        'Si no es un ejercicio que reconozcas: listas vacías.'
    )
    return _extraer_json(_groq_chat({
        'model': settings.GROQ_MODEL_TEXTO,
        'messages': [{'role': 'user', 'content': prompt}],
        'max_tokens': 700, 'temperature': 0.2, 'reasoning_effort': 'low',
        'response_format': {'type': 'json_object'},
    }, timeout=20))


def _contar_uso_ia(user, tipo, limite):
    """Suma un uso de hoy; False si ya se llegó al límite (no suma)."""
    hoy = timezone.localdate()
    try:
        UsoIA.objects.get_or_create(usuario=user, tipo=tipo, fecha=hoy)
    except IntegrityError:
        pass   # otra petición lo creó a la vez
    # Un solo UPDATE condicionado: dos peticiones simultáneas no se saltan el límite
    return UsoIA.objects.filter(usuario=user, tipo=tipo, fecha=hoy, cantidad__lt=limite).update(cantidad=F('cantidad') + 1) == 1


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def detectar_musculos(request):
    """La IA propone los músculos de un ejercicio propio. La persona los ve y los
    corrige antes de guardar; solo se aceptan claves conocidas."""
    from .views import _respuesta_error_groq
    # Sin saltos de línea ni comillas: el nombre va dentro del prompt
    nombre = re.sub(r'[\s"]+', ' ', str(request.data.get('nombre') or '')).strip()[:100]
    if len(nombre) < 3:
        return Response({'error': 'Escribe el nombre del ejercicio'}, status=status.HTTP_400_BAD_REQUEST)

    if not _contar_uso_ia(request.user, 'musculos', LIMITE_IA_DIA):
        return Response({'error': 'Por hoy ya no puedo detectar más. Márcalos a mano.'},
                        status=status.HTTP_429_TOO_MANY_REQUESTS)
    try:
        datos = _pedir_musculos_ia(nombre)
    except requests.RequestException as e:
        return _respuesta_error_groq(e, 'Bruce está ocupado.')
    except (json.JSONDecodeError, ValueError):
        logger.warning('musculos_ia_json %s', nombre)
        return Response({'error': 'No pude reconocer el ejercicio. Márcalos a mano.'}, status=status.HTTP_502_BAD_GATEWAY)
    musculos = catalogo.limpiar_musculos(datos) or {'primarios': [], 'secundarios': []}
    return Response(musculos)
