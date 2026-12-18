import base64
import io
import json
import logging
import re
import time
import requests
from datetime import timedelta

from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import models, transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

from . import calidad, catalogo, chat_plan, entreno_chat, estadisticas, mapa, tabla_alimentos, tecnica
from .limites import contar_uso
from .ejercicios import resolver_catalogo
from .rutinas import foto_rutina
from .models import (
    Comida, SesionGym, EjercicioLog, PesoCorporal, AlimentoAlacena,
    MensajeChat, SesionChat, Rutina, RutinaDia, EjercicioPersonalizado,
    RegistroAgua, UID_EJERCICIO, MemoriaBruce, CAMPOS_CALIDAD,
)
from .serializers import (
    ComidaSerializer, SesionGymSerializer,
    EjercicioLogSerializer, PesoCorporalSerializer,
    UsuarioSerializer, MetasSerializer, PerfilUpdateSerializer, ObjetivoSerializer, PreferenciasSerializer,
    AlimentoAlacenaSerializer, OnboardingSerializer, SesionChatSerializer, MensajeChatSerializer
)

User = get_user_model()
logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────
#  AUTH — helpers
# ──────────────────────────────────────────────

def _jwt_para_usuario(user):
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access':  str(refresh.access_token),
    }


# ──────────────────────────────────────────────
#  GROQ — helpers de JSON robusto
# ──────────────────────────────────────────────
#
# qwen/qwen3.6-27b es un modelo "reasoning": por defecto piensa antes de
# responder y antepone un bloque <think>...</think> a la respuesta real.
# Eso rompe json.loads() aunque el resto del contenido sea JSON válido.
#
# Solución:
#   1. Mandamos "reasoning_effort": "none" en el payload para apagar el
#      modo pensamiento (soportado solo por la familia Qwen3 en Groq).
#   2. Igual limpiamos cualquier <think> residual como red de seguridad,
#      por si el modelo decide razonar de todas formas.

_THINK_RE = re.compile(r'<think>.*?</think>', re.DOTALL | re.IGNORECASE)


def _extraer_json(contenido):
    """
    Limpia la respuesta de Groq (quita bloques <think>, fences de markdown,
    texto suelto antes/después) y devuelve el dict ya parseado.
    Lanza json.JSONDecodeError si no logra encontrar JSON válido.
    """
    texto = contenido.strip()

    # 1. Quitar cualquier bloque de razonamiento tipo <think>...</think>
    texto = _THINK_RE.sub('', texto).strip()

    # 2. Quitar fences de markdown ```json ... ``` o ``` ... ```
    if texto.startswith('```'):
        partes = texto.split('```')
        if len(partes) >= 2:
            texto = partes[1]
            if texto.startswith('json'):
                texto = texto[4:]
        texto = texto.strip()

    # 3. Intento directo
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        pass

    # 4. Fallback: extraer el primer objeto/array JSON balanceado que
    #    aparezca en el texto (por si el modelo dejó texto suelto antes
    #    o después, o el <think> no vino con las etiquetas esperadas).
    for abre, cierra in (('{', '}'), ('[', ']')):
        inicio = texto.find(abre)
        if inicio == -1:
            continue
        profundidad = 0
        for i in range(inicio, len(texto)):
            if texto[i] == abre:
                profundidad += 1
            elif texto[i] == cierra:
                profundidad -= 1
                if profundidad == 0:
                    candidato = texto[inicio:i + 1]
                    try:
                        return json.loads(candidato)
                    except json.JSONDecodeError:
                        break

    # Si nada funcionó, deja que reviente arriba con el error original
    return json.loads(texto)


def _adaptar_payload(payload):
    """Los modelos gpt-oss piden el razonamiento distinto que qwen: no aceptan
    "none" ni reasoning_format. Se traduce aquí para que cada vista no tenga que saberlo."""
    if not str(payload.get('model', '')).startswith('openai/gpt-oss'):
        return payload
    payload = dict(payload)
    esfuerzo = payload.pop('reasoning_effort', None)
    payload['reasoning_effort'] = {'none': 'low', 'default': 'medium'}.get(esfuerzo, esfuerzo or 'low')
    payload.pop('reasoning_format', None)
    payload['include_reasoning'] = False
    return payload


GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'


def _groq_post(payload, timeout, eleccion=False):
    """POST a Groq con dos salidas ante el límite (429): si pide esperar poco,
    espera y reintenta; si sigue lleno, prueba con el modelo pequeño, que tiene su
    propia cuota. Así la persona recibe una respuesta en vez de "problema técnico"."""
    headers = {'Authorization': f'Bearer {settings.GROQ_API_KEY}', 'Content-Type': 'application/json'}
    try:
        resp = requests.post(GROQ_URL, headers=headers, json=_adaptar_payload(payload), timeout=timeout)
    except requests.ConnectionError as e:
        # Groq a veces corta la conexión (reset): un segundo intento casi siempre pasa
        logger.warning('groq_conexion_reintento: %s', str(e)[:150])
        time.sleep(1)
        resp = requests.post(GROQ_URL, headers=headers, json=_adaptar_payload(payload), timeout=timeout)
    if resp.status_code == 429:
        try:
            espera = float(resp.headers.get('retry-after', 3))
        except ValueError:
            espera = 3
        if espera <= 8:
            time.sleep(espera)
            resp = requests.post(GROQ_URL, headers=headers, json=_adaptar_payload(payload), timeout=timeout)
    respaldo = settings.GROQ_MODEL_RAPIDO
    if resp.status_code == 429 and respaldo and payload.get('model') == settings.GROQ_MODEL_TEXTO:
        logger.warning('groq_respaldo %s -> %s', payload.get('model'), respaldo)
        resp = requests.post(GROQ_URL, headers=headers, json=_adaptar_payload({**payload, 'model': respaldo}), timeout=timeout)
    resp.raise_for_status()
    choice = resp.json()['choices'][0]
    return choice if eleccion else choice['message']


def _groq_chat(payload, timeout=30):
    """POST genérico a Groq chat completions. Devuelve el texto crudo del mensaje.

    Si la respuesta se corta por falta de tokens (el razonamiento también los
    gasta), reintenta una vez con más espacio. Un JSON cortado no se entrega:
    se perderían alimentos sin que nadie se entere."""
    choice = _groq_post(payload, timeout, eleccion=True)
    if choice.get('finish_reason') == 'length' and payload.get('max_tokens'):
        logger.warning('groq_cortado %s max_tokens=%s', payload.get('model'), payload['max_tokens'])
        choice = _groq_post({**payload, 'max_tokens': min(int(payload['max_tokens'] * 1.6), 4000)}, timeout, eleccion=True)
        if choice.get('finish_reason') == 'length' and payload.get('response_format'):
            raise json.JSONDecodeError('respuesta cortada por falta de tokens', '', 0)
    return (choice['message'].get('content') or '').strip()


def _groq_mensaje(payload, timeout=45):
    """Como _groq_chat pero devuelve el mensaje entero (con tool_calls si los hay)."""
    return _groq_post(payload, timeout)


# ──────────────────────────────────────────────
#  AUTH — Google
# ──────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([AllowAny])
def google_login(request):
    token = request.data.get('token')
    if not token:
        return Response({'error': 'Token requerido'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        info = google_id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            audience=settings.GOOGLE_CLIENT_IDS[0],
        )
    except ValueError as e:
        import logging
        logging.getLogger(__name__).error(f'Google token error: {e}')
        return Response({'error': f'Token inválido: {e}'}, status=status.HTTP_401_UNAUTHORIZED)

    email      = info.get('email', '')
    first_name = info.get('given_name', '')
    last_name  = info.get('family_name', '')
    avatar_url = info.get('picture', '')

    if not email:
        return Response({'error': 'No se pudo obtener email de Google'}, status=status.HTTP_400_BAD_REQUEST)

    user, created = User.objects.get_or_create(
        email=email,
        defaults={
            'username':   email,
            'first_name': first_name,
            'last_name':  last_name,
            'avatar_url': avatar_url,
        },
    )
    if not created and avatar_url and user.avatar_url != avatar_url:
        user.avatar_url = avatar_url
        user.save(update_fields=['avatar_url'])

    tokens = _jwt_para_usuario(user)
    return Response(
        {**tokens, 'usuario': UsuarioSerializer(user).data, 'nuevo': created},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


# ──────────────────────────────────────────────
#  AUTH — Apple
# ──────────────────────────────────────────────

@api_view(['POST'])
@permission_classes([AllowAny])
def apple_login(request):
    import jwt as pyjwt
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
    from cryptography.hazmat.backends import default_backend
    import base64

    identity_token = request.data.get('token')
    if not identity_token:
        return Response({'error': 'Token requerido'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        apple_keys = requests.get('https://appleid.apple.com/auth/keys', timeout=10).json()['keys']
    except Exception:
        return Response({'error': 'No se pudo contactar a Apple'}, status=status.HTTP_502_BAD_GATEWAY)

    try:
        header   = pyjwt.get_unverified_header(identity_token)
        key_data = next(k for k in apple_keys if k['kid'] == header['kid'])
    except Exception:
        return Response({'error': 'Key ID no encontrado'}, status=status.HTTP_401_UNAUTHORIZED)

    def _b64_to_int(b64):
        data = base64.urlsafe_b64decode(b64 + '==')
        return int.from_bytes(data, 'big')

    pub_numbers = RSAPublicNumbers(n=_b64_to_int(key_data['n']), e=_b64_to_int(key_data['e']))
    public_key  = pub_numbers.public_key(default_backend())

    try:
        claims = pyjwt.decode(
            identity_token, public_key,
            algorithms=['RS256'],
            audience=settings.APPLE_BUNDLE_ID,
            issuer='https://appleid.apple.com',
        )
    except pyjwt.PyJWTError as e:
        return Response({'error': f'Token inválido: {e}'}, status=status.HTTP_401_UNAUTHORIZED)

    apple_sub  = claims['sub']
    email      = claims.get('email') or request.data.get('email', f'{apple_sub}@privaterelay.appleid.com')
    first_name = request.data.get('first_name', '')
    last_name  = request.data.get('last_name', '')

    user, created = User.objects.get_or_create(
        username=f'apple_{apple_sub}',
        defaults={'email': email, 'first_name': first_name, 'last_name': last_name},
    )

    tokens = _jwt_para_usuario(user)
    return Response(
        {**tokens, 'usuario': UsuarioSerializer(user).data, 'nuevo': created},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


# ──────────────────────────────────────────────
#  AUTH — Perfil
# ──────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mi_perfil(request):
    user = request.user
    hoy  = timezone.localdate()

    sesiones_totales = SesionGym.objects.filter(usuario=user, completada=True).count()
    racha = estadisticas.racha_gym(user, hoy)

    ultimo_peso = PesoCorporal.objects.filter(usuario=user).order_by('-fecha').first()

    return Response({
        'usuario': UsuarioSerializer(user).data,
        'stats': {
            'sesiones_totales': sesiones_totales,
            'racha_gym':        racha,
            'peso_actual':      ultimo_peso.peso_kg if ultimo_peso else None,
            'peso_fecha':       ultimo_peso.fecha.isoformat() if ultimo_peso else None,
        },
    })


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def actualizar_perfil(request):
    serializer = PerfilUpdateSerializer(request.user, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(UsuarioSerializer(request.user).data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def actualizar_objetivo(request):
    serializer = ObjetivoSerializer(request.user, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(UsuarioSerializer(request.user).data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def actualizar_preferencias(request):
    serializer = PreferenciasSerializer(request.user, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(UsuarioSerializer(request.user).data)
    return Response({'error': ' '.join(str(e) for errs in serializer.errors.values() for e in errs)},
                    status=status.HTTP_400_BAD_REQUEST)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def actualizar_metas(request):
    serializer = MetasSerializer(request.user, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout(request):
    try:
        token = RefreshToken(request.data.get('refresh'))
        token.blacklist()
        return Response({'detail': 'Sesión cerrada'})
    except Exception:
        return Response({'error': 'Token inválido'}, status=status.HTTP_400_BAD_REQUEST)


# ──────────────────────────────────────────────
#  ONBOARDING
# ──────────────────────────────────────────────

@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def completar_onboarding(request):
    """
    Recibe todos los datos del onboarding, los guarda en el usuario
    y calcula automáticamente las metas nutricionales.
    """
    serializer = OnboardingSerializer(request.user, data=request.data, partial=True)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    serializer.save()  # llama a calcular_metas() internamente

    # Registrar peso inicial en PesoCorporal si no hay registros aún
    user = request.user
    if user.peso_inicial_kg and not PesoCorporal.objects.filter(usuario=user).exists():
        PesoCorporal.objects.create(
            usuario = user,
            peso_kg = user.peso_inicial_kg,
            fecha   = timezone.localdate(),
        )

    return Response(UsuarioSerializer(user).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def generar_plan_groq(request):
    """
    Llama a Groq con el perfil completo del usuario y genera un plan
    de alimentación con alimentos reales para poblar la alacena.
    """
    user = request.user

    if not user.onboarding_completo:
        return Response(
            {'error': 'Completa el onboarding antes de generar un plan.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    gustados      = ', '.join(user.alimentos_gustados)    or 'variado'
    no_gustados   = ', '.join(user.alimentos_no_gustados) or 'ninguno'
    restricciones = ', '.join(user.restricciones_dieta)   or 'ninguna'

    objetivo_texto = {
        'perder':   'perder grasa',
        'mantener': 'mantener peso',
        'ganar':    'ganar músculo',
    }.get(user.objetivo, 'mantener peso')

    system_msg = (
        'Eres un nutricionista deportivo especializado en alimentación colombiana. '
        'Conoces a fondo los alimentos del mercado colombiano, sus porciones reales y sus macros exactos. '
        'Respondes únicamente con JSON válido, sin texto adicional.'
    )

    prompt = f"""Crea un plan nutricional personalizado para este usuario colombiano con objetivo de {objetivo_texto}.

METAS DIARIAS:
- Calorías: {user.meta_calorias} kcal
- Proteína: {user.meta_proteina}g | Carbos: {user.meta_carbos}g | Grasas: {user.meta_grasas}g

PREFERENCIAS:
- Le gustan: {gustados}
- NO le gustan (EXCLUIR): {no_gustados}
- Restricciones: {restricciones}
- ALERGIAS (nunca, ni como ingrediente menor): {', '.join(user.alergias or []) or 'ninguna'}

INSTRUCCIONES ALIMENTOS:
1. Genera entre 18 y 22 alimentos o preparaciones concretas, variadas y reales.
2. USA los alimentos que le gustan. NUNCA uses los que no le gustan ni los que van contra sus restricciones.
3. Prioriza alimentos colombianos o conseguibles en supermercados colombianos (Éxito, D1, Ara, Jumbo).
4. Distribuye equilibradamente: desayunos (4-5), almuerzos (4-5), cenas (4-5), snacks (4-5).
5. Los macros deben ser precisos para la porción indicada, no valores genéricos.
6. Cada porción debe ser práctica (ej: "1 pechuga mediana cocida (120g)", no "100g pollo crudo").
7. Para perder grasa: prioriza volumen con pocas calorías y alta proteína.
   Para ganar músculo: prioriza proteínas completas y carbos de calidad.
   Para mantener: balance entre todos los macros.

INSTRUCCIONES DÍA DE EJEMPLO:
- Crea UN día de comidas de ejemplo usando solo alimentos de la lista anterior.
- Las 4 comidas del día (desayuno, almuerzo, cena, snack) deben sumar aproximadamente las metas diarias.
- Usa nombres exactos de los alimentos de la lista "alimentos".

Responde ÚNICAMENTE con este JSON válido, sin texto adicional:
{{
  "plan_descripcion": "2 oraciones describiendo el enfoque del plan y cómo se adaptó a las preferencias específicas",
  "alimentos": [
    {{
      "nombre": "nombre del alimento o preparación",
      "descripcion": "porción específica y práctica",
      "calorias": 000,
      "proteina": 00.0,
      "carbos": 00.0,
      "grasas": 00.0
    }}
  ],
  "dia_ejemplo": {{
    "desayuno": {{ "nombre": "nombre exacto del alimento", "descripcion": "porción", "calorias": 000, "proteina": 00.0, "carbos": 00.0, "grasas": 00.0 }},
    "almuerzo": {{ "nombre": "nombre exacto del alimento", "descripcion": "porción", "calorias": 000, "proteina": 00.0, "carbos": 00.0, "grasas": 00.0 }},
    "cena":     {{ "nombre": "nombre exacto del alimento", "descripcion": "porción", "calorias": 000, "proteina": 00.0, "carbos": 00.0, "grasas": 00.0 }},
    "snack":    {{ "nombre": "nombre exacto del alimento", "descripcion": "porción", "calorias": 000, "proteina": 00.0, "carbos": 00.0, "grasas": 00.0 }}
  }}
}}"""

    payload = {
        'model': settings.GROQ_MODEL_TEXTO,
        'messages': [
            {'role': 'system', 'content': system_msg},
            {'role': 'user',   'content': prompt},
        ],
        'max_tokens': 3500,
        'temperature': 0.3,
        'reasoning_effort': 'none',
    }

    try:
        contenido = _groq_chat(payload, timeout=60)
        data = _extraer_json(contenido)
        return Response(data)
    except requests.RequestException as e:
        return _respuesta_error_groq(e, 'Bruce está armando muchos planes. Intenta de nuevo en un minuto.')
    except json.JSONDecodeError:
        return Response({'error': 'Groq no devolvió JSON válido'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ──────────────────────────────────────────────
#  VALIDACIÓN DE ENTRADAS
# ──────────────────────────────────────────────

MAX_EJERCICIOS = 40
MAX_SERIES = 20


def _a_bool(valor):
    if isinstance(valor, str):
        return valor.strip().lower() in ('true', '1', 'si', 'sí', 'yes')
    return bool(valor)


def _numero(valor, minimo, maximo, entero=False, opcional=False):
    """Convierte a número dentro de [minimo, maximo]. Devuelve (numero, error)."""
    if valor in (None, ''):
        return (None, None) if opcional else (None, 'es obligatorio')
    try:
        n = float(str(valor).replace(',', '.'))
    except (TypeError, ValueError):
        return None, 'no es un número'
    if n != n or not (minimo <= n <= maximo):  # n != n: NaN
        return None, f'debe estar entre {minimo} y {maximo}'
    return (round(n) if entero else n), None


def _validar_ejercicio(item):
    """Limpia un ejercicio registrado. Devuelve (datos, error)."""
    if not isinstance(item, dict):
        return None, 'formato inválido'
    nombre = str(item.get('nombre') or '').strip()[:200]
    if not nombre:
        return None, 'falta el nombre'
    series, err = _numero(item.get('series', 3), 1, 50, entero=True)
    if err:
        return None, f'series {err}'
    peso, err = _numero(item.get('peso_kg'), 0, 1000, opcional=True)
    if err:
        return None, f'peso {err}'
    reps = str(item.get('reps') or '10').strip()[:50]

    detalle, err = _validar_series(item.get('series_detalle'))
    if err:
        return None, err
    if detalle:
        # El resumen sale de las series: así el historial y las gráficas siguen igual
        series = len(detalle)
        lista_reps = [d['reps'] for d in detalle if d['reps'] is not None]
        if lista_reps:
            reps = str(lista_reps[0]) if len(set(lista_reps)) == 1 else '-'.join(map(str, lista_reps))
        pesos = [d['peso_kg'] for d in detalle if d['peso_kg'] is not None]
        peso = max(pesos) if pesos else None

    return {
        'nombre':  nombre,
        'musculo': str(item.get('musculo') or '')[:100],
        'series':  series,
        'reps':    reps,
        'peso_kg': peso,
        'notas':   str(item.get('notas') or '')[:500],
        'series_detalle': detalle,
        'ejercicio_uid':  uid if UID_EJERCICIO.fullmatch(uid := str(item.get('uid') or '')) else '',
    }, None


def _validar_series(lista):
    """Series hechas una a una: [{reps, peso_kg}]. Las vacías se descartan."""
    if lista in (None, ''):
        return [], None
    if not isinstance(lista, list) or len(lista) > MAX_SERIES:
        return None, f'máximo {MAX_SERIES} series'
    limpias = []
    for i, s in enumerate(lista):
        if not isinstance(s, dict):
            return None, f'serie {i + 1}: formato inválido'
        reps, err = _numero(s.get('reps'), 0, 500, entero=True, opcional=True)
        if err:
            return None, f'serie {i + 1}: reps {err}'
        peso, err = _numero(s.get('peso_kg'), 0, 1000, opcional=True)
        if err:
            return None, f'serie {i + 1}: peso {err}'
        if reps is not None or peso is not None:
            limpias.append({'reps': reps, 'peso_kg': peso})
    return limpias, None


# ──────────────────────────────────────────────
#  RESUMEN DIARIO (Home screen)
# ──────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def resumen_hoy(request):
    from datetime import timedelta
    hoy     = timezone.localdate()
    user    = request.user
    comidas = list(Comida.objects.filter(usuario=user, fecha=hoy))

    totales = {
        'calorias': sum(c.calorias for c in comidas),
        'proteina': round(sum(c.proteina for c in comidas), 1),
        'carbos':   round(sum(c.carbos   for c in comidas), 1),
        'grasas':   round(sum(c.grasas   for c in comidas), 1),
    }

    metas = {
        'calorias': user.meta_calorias,
        'proteina': user.meta_proteina,
        'carbos':   user.meta_carbos,
        'grasas':   user.meta_grasas,
    }

    descanso     = estadisticas.dias_descanso(user)
    racha_gym    = estadisticas.racha_gym(user, hoy, descanso)
    racha_comida = estadisticas.racha_comida(user, hoy)

    agua_ml = RegistroAgua.objects.filter(usuario=user, fecha=hoy).aggregate(
        total=models.Sum('cantidad_ml')
    )['total'] or 0

    return Response({
        'fecha':        hoy.isoformat(),
        'totales':      totales,
        'metas':        metas,
        'comidas':      ComidaSerializer(comidas, many=True).data,
        'racha_gym':    racha_gym,
        'agua_ml':      agua_ml,
        'meta_agua_ml': user.meta_agua_ml(),
        'racha_comida': racha_comida,
        'es_dia_descanso': hoy.weekday() in descanso,
        'objetivo':     getattr(user, 'objetivo', 'mantener'),
        'calidad':      calidad.calidad_dia(comidas, user),
    })


# ──────────────────────────────────────────────
#  COMIDAS (Food screen)
# ──────────────────────────────────────────────

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def comidas(request):
    if request.method == 'GET':
        fecha = estadisticas.parsear_fecha(request.query_params.get('fecha'), timezone.localdate())
        if fecha is None:
            return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)
        qs    = Comida.objects.filter(usuario=request.user, fecha=fecha)
        return Response(ComidaSerializer(qs, many=True).data)

    serializer = ComidaSerializer(data=request.data)
    if serializer.is_valid():
        serializer.save(usuario=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def comida_detalle(request, pk):
    try:
        comida = Comida.objects.get(pk=pk, usuario=request.user)
    except Comida.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)
    comida.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


# ──────────────────────────────────────────────
#  GYM (Gym screen)
# ──────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sesiones_semana(request):
    from datetime import timedelta
    hoy    = timezone.localdate()
    # Desde el lunes de la semana pasada: la vista de Gym va por semanas de
    # calendario y deja volver una semana para registrar lo atrasado
    inicio = hoy - timedelta(days=hoy.weekday() + 7)
    sesiones = SesionGym.objects.filter(usuario=request.user, fecha__range=[inicio, hoy])
    return Response(SesionGymSerializer(sesiones, many=True).data)


def _sesiones_del_dia(user, fecha):
    """Resumen de un día que puede tener varias sesiones (doble entreno)."""
    sesiones = list(SesionGym.objects.filter(usuario=user, fecha=fecha).prefetch_related('ejercicios'))
    if not sesiones:
        return {'rutina': '', 'completada': False, 'ejercicios': []}
    return {
        'rutina':     sesiones[0].rutina,
        'completada': any(s.completada for s in sesiones),
        'ejercicios': [
            {'nombre': e.nombre, 'series': e.series, 'reps': e.reps, 'peso_kg': e.peso_kg, 'rutina_ref': s.rutina_ref_id}
            for s in sesiones for e in s.ejercicios.all()
        ],
    }


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sesion_de_hoy(request):
    return Response(_sesiones_del_dia(request.user, timezone.localdate()))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sesion_por_fecha(request, fecha):
    fecha_obj = estadisticas.parsear_fecha(fecha)
    if fecha_obj is None:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)
    return Response(_sesiones_del_dia(request.user, fecha_obj))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def registrar_sesion(request):
    """Guarda la sesión de un día y, si llegan, sus ejercicios hechos.

    Body: { fecha, rutina, notas, ejercicios?: [{nombre, musculo, series, reps, peso_kg, notas}] }
    Con `ejercicios`, los registros del día se reemplazan por los enviados (lo
    que se desmarcó desaparece) y la sesión cuenta como completada si hubo al
    menos uno. Todo en una transacción: o se guarda completa o nada.
    """
    fecha = estadisticas.parsear_fecha(request.data.get('fecha'), timezone.localdate())
    if fecha is None:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)
    if fecha > timezone.localdate() + timedelta(days=1):
        return Response({'error': 'No se pueden registrar sesiones futuras'}, status=status.HTTP_400_BAD_REQUEST)

    rutina = str(request.data.get('rutina') or 'R')[:1]
    lista  = request.data.get('ejercicios')

    rutina_ref = None
    if request.data.get('rutina_ref') is not None:
        rutina_ref = Rutina.objects.filter(pk=request.data.get('rutina_ref'), usuario=request.user).first()
        if rutina_ref is None:
            return Response({'error': 'Esa rutina no existe'}, status=status.HTTP_400_BAD_REQUEST)
        rutina = 'A'

    registros = None
    if lista is not None:
        if not isinstance(lista, list) or len(lista) > MAX_EJERCICIOS:
            return Response({'error': 'ejercicios debe ser una lista'}, status=status.HTTP_400_BAD_REQUEST)
        registros, errores = [], []
        vistos = set()
        for i, item in enumerate(lista):
            datos, error = _validar_ejercicio(item)
            if error:
                errores.append(f'Ejercicio {i + 1}: {error}')
            elif datos['nombre'].lower() not in vistos:
                vistos.add(datos['nombre'].lower())
                registros.append(datos)
        if errores:
            return Response({'error': ' · '.join(errores)}, status=status.HTTP_400_BAD_REQUEST)
        completada = len(registros) > 0
        # Qué ejercicio del catálogo es cada uno: el mapa muscular y los amigos lo usan
        enlaces = resolver_catalogo(request.user, [r['nombre'] for r in registros])
        for r in registros:
            r['catalogo'] = enlaces.get(r['nombre'].lower(), '')
    else:
        completada = _a_bool(request.data.get('completada', False))

    defaults = {
        'rutina':     rutina,
        'completada': completada,
        'notas':      str(request.data.get('notas', ''))[:500],
    }
    # Hoy (o mañana) la copia sigue a la rutina; un día pasado conserva la que ya tenía
    hoy = timezone.localdate()
    if rutina_ref is not None and fecha >= hoy:
        defaults['rutina_snapshot'] = foto_rutina(rutina_ref)

    with transaction.atomic():
        # Una sesión a la medida (la registró Bruce desde el chat) conserva su lista de ese día
        if 'rutina_snapshot' in defaults and SesionGym.objects.filter(
                usuario=request.user, fecha=fecha, rutina_ref=rutina_ref, rutina_snapshot__medida=True).exists():
            del defaults['rutina_snapshot']
        # Una sesión por rutina y día: el doble entreno guarda cada una aparte
        sesion, _ = SesionGym.objects.update_or_create(
            usuario=request.user,
            fecha=fecha,
            rutina_ref=rutina_ref,
            defaults=defaults,
        )
        if rutina_ref is not None and not sesion.rutina_snapshot:
            # Registrar tarde un día pasado: se congela la versión con la que se registró
            sesion.rutina_snapshot = foto_rutina(rutina_ref)
            sesion.save(update_fields=['rutina_snapshot'])
        if registros is not None:
            # Lo que se sabía de cada ejercicio de una sesión a la medida (el enlace o los
            # músculos que puso Bruce) sigue al editarla en Gym: el mapa muscular lo necesita
            foto = {e.get('uid'): e for e in (sesion.rutina_snapshot or {}).get('ejercicios') or []
                    if isinstance(e, dict) and e.get('uid')} if (sesion.rutina_snapshot or {}).get('medida') else {}
            for r in registros:
                ex = foto.get(r.get('ejercicio_uid'))
                if ex and not r['catalogo']:
                    r['catalogo'] = str(ex.get('catalogo') or '')[:60]
                    r['musculos'] = catalogo.limpiar_musculos(ex.get('musculos')) or {}
            sesion.ejercicios.all().delete()
            EjercicioLog.objects.bulk_create([EjercicioLog(sesion=sesion, **r) for r in registros])

    return Response(SesionGymSerializer(sesion).data, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def log_ejercicio(request):
    """Registra un solo ejercicio (versiones viejas de la app). Marca la sesión como hecha."""
    fecha = estadisticas.parsear_fecha(request.data.get('fecha'), timezone.localdate())
    if fecha is None:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)

    datos, error = _validar_ejercicio(request.data)
    if error:
        return Response({'error': error}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        sesion, _ = SesionGym.objects.get_or_create(
            usuario=request.user,
            fecha=fecha,
            rutina_ref=None,
            defaults={'rutina': 'R'},
        )
        if not sesion.completada:
            sesion.completada = True
            sesion.save(update_fields=['completada'])
        nombre = datos.pop('nombre')
        datos['catalogo'] = resolver_catalogo(request.user, [nombre]).get(nombre.lower(), '')
        ejercicio, created = EjercicioLog.objects.update_or_create(
            sesion=sesion, nombre=nombre, defaults=datos,
        )
    return Response(
        EjercicioLogSerializer(ejercicio).data,
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


# ──────────────────────────────────────────────
#  PROGRESS (Progress screen)
# ──────────────────────────────────────────────

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def progreso_semanal(request):
    from datetime import timedelta
    hoy  = timezone.localdate()
    user = request.user

    inicio   = hoy - timedelta(days=6)
    totales  = estadisticas.totales_por_dia(user, inicio, hoy)
    con_gym  = estadisticas.dias_con_gym(user, inicio, hoy)

    calorias_semana = []
    for i in range(6, -1, -1):
        dia = hoy - timedelta(days=i)
        calorias_semana.append({
            'fecha':    dia.isoformat(),
            'dia':      dia.strftime('%a'),
            'calorias': totales.get(dia, {}).get('calorias', 0),
            'gym':      dia in con_gym,
        })

    pesos = PesoCorporal.objects.filter(usuario=user).order_by('-fecha')[:7]

    return Response({
        'calorias_semana': calorias_semana,
        'pesos':           PesoCorporalSerializer(pesos, many=True).data,
        'meta_calorias':   user.meta_calorias,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def registrar_peso(request):
    serializer = PesoCorporalSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    datos = serializer.validated_data
    peso, _ = PesoCorporal.objects.update_or_create(
        usuario=request.user,
        fecha=datos.get('fecha') or timezone.localdate(),
        defaults={'peso_kg': datos['peso_kg']},
    )
    # Con 2 kg de diferencia las metas quedan viejas: se reajustan y se avisa
    ajuste = request.user.revisar_metas_por_peso()
    return Response({**PesoCorporalSerializer(peso).data, 'metas_ajustadas': ajuste}, status=status.HTTP_201_CREATED)


# ──────────────────────────────────────────────
#  ALACENA
# ──────────────────────────────────────────────

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def alacena(request):
    if request.method == 'GET':
        qs = AlimentoAlacena.objects.filter(usuario=request.user).prefetch_related('ingredientes__alimento')
        return Response(AlimentoAlacenaSerializer(qs, many=True).data)

    serializer = AlimentoAlacenaSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        serializer.save(usuario=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PATCH', 'DELETE'])
@permission_classes([IsAuthenticated])
def alacena_detalle(request, pk):
    try:
        alimento = AlimentoAlacena.objects.get(pk=pk, usuario=request.user)
    except AlimentoAlacena.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)

    if request.method == 'DELETE':
        # Si era ingrediente de algún plato, el plato se queda con el resto; un
        # plato que se queda sin ingredientes se borra (si no, sumaría 0 kcal)
        platos = list(AlimentoAlacena.objects.filter(ingredientes__alimento=alimento).distinct())
        with transaction.atomic():
            alimento.delete()
            for plato in platos:
                if plato.ingredientes.exists():
                    plato.recalcular()
                else:
                    plato.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = AlimentoAlacenaSerializer(alimento, data=request.data, partial=True, context={'request': request})
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def alacena_usar(request, pk):
    try:
        alimento = AlimentoAlacena.objects.get(pk=pk, usuario=request.user)
    except AlimentoAlacena.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)

    porciones, error = _numero(request.data.get('porciones', 1), 0.1, 20)
    if error:
        return Response({'error': f'porciones {error}'}, status=status.HTTP_400_BAD_REQUEST)
    porciones = round(porciones, 2)
    fecha = estadisticas.parsear_fecha(request.data.get('fecha'), timezone.localdate())
    if fecha is None:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=status.HTTP_400_BAD_REQUEST)

    comida = Comida.objects.create(
        usuario     = request.user,
        nombre      = alimento.nombre,
        descripcion = f"{porciones}x {alimento.descripcion}" if alimento.descripcion else f"{porciones} porción(es)",
        calorias    = round(alimento.calorias * porciones),
        proteina    = round(alimento.proteina * porciones, 1),
        carbos      = round(alimento.carbos   * porciones, 1),
        grasas      = round(alimento.grasas   * porciones, 1),
        fecha       = fecha,
        procesamiento = alimento.procesamiento,
        fuente      = 'estimacion' if alimento.es_plato else alimento.fuente,
        **{c: None if getattr(alimento, c) is None else round(getattr(alimento, c) * porciones, 1)
           for c in CAMPOS_CALIDAD},
    )

    alimento.veces_usado += 1
    alimento.save(update_fields=['veces_usado'])

    return Response(ComidaSerializer(comida).data, status=status.HTTP_201_CREATED)


SEXO = {'M': 'hombre', 'F': 'mujer'}
OBJETIVO_TEXTO = {'perder': 'perder grasa', 'mantener': 'mantener peso', 'ganar': 'ganar músculo'}


def _lista(valores, vacio):
    return ', '.join(valores or []) or vacio


def _perfil_bruce(user):
    """Quién es la persona: lo mismo para el chat y la frase de Inicio."""
    edad = user.get_edad()
    cuerpo = ', '.join(x for x in (
        SEXO.get(user.sexo, ''),
        f'{edad} años' if edad else '',
        f'{user.estatura_cm} cm' if user.estatura_cm else '',
        f'{user.peso_actual()} kg' if user.peso_actual() else 'peso no registrado',
    ) if x)
    objetivo = OBJETIVO_TEXTO.get(user.objetivo, 'mantener peso')
    if user.velocidad_objetivo:
        objetivo += f' (ritmo {user.velocidad_objetivo})'
    lineas = [
        f'• {cuerpo}. Actividad: {user.nivel_actividad or "no indicada"}.',
        f'• Objetivo: {objetivo}' + (f' | Peso objetivo: {user.peso_objetivo_kg} kg' if user.peso_objetivo_kg else ''),
        f'• Le gusta: {_lista(user.alimentos_gustados, "variado")}',
        f'• NO le gusta: {_lista(user.alimentos_no_gustados, "nada en particular")}',
        f'• Restricciones de dieta: {_lista(user.restricciones_dieta, "ninguna")}',
        f'• ALERGIAS (peligroso: nunca, ni como ingrediente menor): {_lista(user.alergias, "ninguna")}',
    ]
    if user.lesiones:
        lineas.append(f'• LESIONES Y CONDICIONES (respétalas siempre al hablar de ejercicio): {user.lesiones}')
    return '\n'.join(lineas)


def _recuerdos_bruce(user, con_numero=False):
    lineas = chat_plan.memorias(user, con_numero)
    if not lineas:
        return ''
    return 'LO QUE RECUERDAS DE OTRAS CONVERSACIONES (úsalo sin anunciarlo):\n' + '\n'.join(lineas)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def bruce_frase(request):
    """La frase de Bruce en Inicio. Los datos salen del servidor (no de lo que
    mande la app): mismos números que el chat, redondeados, y la hora real."""
    import random
    user  = request.user
    hoy   = timezone.localdate()
    hora  = timezone.localtime().hour
    del_dia = list(Comida.objects.filter(usuario=user, fecha=hoy).only('calorias', 'proteina', 'carbos', 'procesamiento', *CAMPOS_CALIDAD))
    kcal = round(sum(c.calorias for c in del_dia))
    prot = round(sum(c.proteina for c in del_dia))
    carb = round(sum(c.carbos for c in del_dia))
    cal_dia = calidad.calidad_dia(del_dia, user)
    linea_calidad = (f"\n• Calidad de lo que lleva: {cal_dia['puntaje']}/100. Lo que más la subiría: {cal_dia['mejora']}"
                     if cal_dia['puntaje'] is not None and cal_dia['mejora'] else '')
    meta_kcal, meta_prot = user.meta_calorias or 0, user.meta_proteina or 0
    pct_cal  = round(kcal / meta_kcal * 100) if meta_kcal else 0
    pct_prot = round(prot / meta_prot * 100) if meta_prot else 0
    falta_kcal, falta_prot = max(meta_kcal - kcal, 0), max(meta_prot - prot, 0)
    fue_al_gym = SesionGym.objects.filter(usuario=user, fecha=hoy, completada=True).exists()
    es_dia_gym = hoy.weekday() not in estadisticas.dias_descanso(user)
    racha_gym  = estadisticas.racha_gym(user, hoy)
    nombre     = (user.first_name or 'parcero').split(' ')[0]

    if pct_cal >= 95 and pct_prot >= 90 and (fue_al_gym or not es_dia_gym):
        pose = 'muyfeliz'
    elif pct_cal >= 75 and fue_al_gym:
        pose = 'sonrisa'
    elif pct_cal < 25 and hora >= 19:
        pose = 'triste'
    elif not fue_al_gym and es_dia_gym and hora >= 16:
        pose = 'determinado'
    elif 40 <= pct_cal < 80:
        pose = 'pensando'
    else:
        pose = 'normal'

    # Qué tiene sentido decir a esta hora
    if hora < 11:
        momento = ('Es de mañana. No juzgues lo poco que lleva: el día apenas empieza. '
                   'Ayúdalo a arrancar (desayuno con proteína' + (', el gym de hoy' if es_dia_gym and not fue_al_gym else '') + ').')
    elif hora < 19:
        momento = 'Es de tarde. Enfócate en lo que le falta para el resto del día, empezando por lo más atrasado.'
    elif falta_kcal < 150:
        # Decidido en código: la IA tiende a sugerir "150 g de pollo" aunque no quepa
        momento = ('Es de noche y ya comió todo lo del día. NO sugieras comer nada más, ni pidas comer menos, '
                   '"bajar" calorías o quemarlas: eso ya pasó. Habla del descanso o de cómo arrancar mañana '
                   '(por ejemplo, más proteína desde el desayuno si hoy se quedó corto).')
    elif pct_cal >= 90:
        momento = ('Es de noche y ya comió casi todo lo del día. NUNCA le pidas comer menos ni quemar lo que ya comió. '
                   f'Si le falta proteína, sugiere algo alto en proteína de máximo {falta_kcal} kcal.')
    else:
        momento = 'Es de noche y le falta bastante. Sugiérele una cena concreta que cuadre con lo que le falta.'
    if not es_dia_gym:
        gym = 'Hoy es día de descanso: no menciones el gym ni entrenar.'
    elif fue_al_gym:
        gym = 'Ya entrenó hoy.'
    else:
        gym = 'Hoy le toca gym y todavía no ha ido.' + (f' Lleva {racha_gym} sesiones seguidas.' if racha_gym >= 3 else '')

    prompt = f"""Eres Bruce, un dachshund salchicha que es el coach personal de {nombre}. \
Hablas como parcero colombiano: directo, con humor y cariño, sin rodeos. Nunca usas emojis.

QUIÉN ES:
{_perfil_bruce(user)}
{_recuerdos_bruce(user)}

HOY ({hora}:00):
• Lleva {kcal} de {meta_kcal} kcal ({pct_cal} %) y {prot} de {meta_prot} g de proteína ({pct_prot} %).
• Le falta: {falta_kcal} kcal y {falta_prot} g de proteína.{linea_calidad}
• {gym}

QUÉ DECIR:
- {momento}
- Si le falta más proteína que calorías, habla de la proteína.
- Si calorías y proteína van en orden y hay un dato de calidad, puedes hablar de eso (fruta, verdura, fibra, menos azúcar o sodio), sumando en vez de prohibir.
- Si cumplió todo, celébralo sin pedirle nada más.
- Si sugieres un alimento, elige de lo que le gusta, con una cantidad concreta, y respeta restricciones, alergias y lo que no le gusta.

FORMA:
- Exactamente 1 o 2 oraciones cortas, sin preámbulos.
- Números redondos, sin decimales.
- Solo la frase, sin comillas."""

    payload = {
        # El grande: el pequeño ignora las reglas de la hora (medido con evaluar_bruce).
        # Si el grande está lleno, _groq_post responde con el pequeño.
        'model':            settings.GROQ_MODEL_TEXTO,
        'messages':         [{'role': 'user', 'content': prompt}],
        'max_tokens':       400,  # gpt-oss gasta parte en razonar
        'temperature':      0.6,
        'reasoning_effort': 'none',
    }
    try:
        frase = _THINK_RE.sub('', _groq_chat(payload, timeout=15)).strip().strip('"').strip("'").strip('«»').strip()
        frase = re.sub(r'\s+', ' ', frase)
        if not frase:
            raise ValueError('frase vacía')
        return Response({'frase': frase, 'pose': pose})
    except Exception:
        frases_fallback = [
            "Sin datos no hay diagnóstico. Registra lo que comes.",
            "La consistencia gana siempre. Siempre.",
            "Cada decisión cuenta, parcero.",
            "No hay días perfectos, hay días que suman.",
        ]
        return Response({'frase': random.choice(frases_fallback), 'pose': 'normal'})


# ── Analizar foto de plato ────────────────────────────────────────────────

def _preparar_imagen(imagen_b64, lado_max=768):
    """Normaliza la foto antes de mandarla a la IA.

    Las fotos del celular llegan de varios MB, a veces de lado (orientación en
    EXIF) y no siempre en JPEG. Se enderezan, se pasan a JPEG y se reducen: el
    modelo reconoce mejor y cada análisis gasta muchos menos tokens (el plan de
    Groq permite pocos por minuto). Si algo falla, se envía la original.
    """
    datos = imagen_b64.split(',', 1)[1] if imagen_b64.startswith('data:') else imagen_b64
    try:
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(base64.b64decode(datos)))
        img = ImageOps.exif_transpose(img).convert('RGB')
        img.thumbnail((lado_max, lado_max))
        buf = io.BytesIO()
        img.save(buf, 'JPEG', quality=85)
        datos = base64.b64encode(buf.getvalue()).decode()
    except Exception:
        pass
    return f'data:image/jpeg;base64,{datos}'


MAX_FOTO_CHAT = 3_000_000   # caracteres del data URL (unos 2,2 MB); la app la manda reducida
FOTOS_CHAT_DIA = 10

_PROMPT_FOTO_CHAT = """Eres los ojos de un coach de nutrición y gym. Describe esta foto en texto para que el coach entienda qué le mandaron.
- Si hay una lista de ejercicios (pizarra, hoja, cuaderno, pantalla, app), transcríbela COMPLETA y en orden: nombre de cada ejercicio, series, repeticiones o tiempo, peso y notas, exactamente como aparecen. No inventes lo que no se lee; marca con (?) lo dudoso.
- Si es comida, di qué alimentos son y la porción aproximada en gramos o unidades.
- Si es una máquina o equipo de gym, di qué es y para qué sirve.
- Si es una etiqueta nutricional, copia los valores por porción.
- Si es otra cosa, descríbela en una frase.
Responde en español, en texto plano sin markdown, máximo 1200 caracteres."""


def _leer_foto_chat(imagen, mensaje):
    """Lo que se ve en la foto, en texto, con el modelo de visión."""
    texto = _PROMPT_FOTO_CHAT + (f'\nLa persona escribió junto a la foto: "{mensaje[:300]}"' if mensaje else '')
    payload = {
        'model': settings.GROQ_MODEL,
        'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': texto},
            {'type': 'image_url', 'image_url': {'url': _preparar_imagen(imagen, lado_max=1024)}},
        ]}],
        'max_tokens': 1500,
        'temperature': 0.1,
        'reasoning_effort': 'default',
        'reasoning_format': 'hidden',
    }
    leido = _THINK_RE.sub('', _groq_chat(payload, timeout=45)).replace('**', '').strip()
    return leido[:1500] or 'No se distingue bien qué hay en la foto.'


def _miniatura(imagen, lado=360):
    """Copia pequeña para ver la foto en el historial del chat ('' si falla). La original no se guarda."""
    datos = imagen.split(',', 1)[1] if imagen.startswith('data:') else imagen
    try:
        from PIL import Image, ImageOps
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(base64.b64decode(datos)))).convert('RGB')
        img.thumbnail((lado, lado))
        buf = io.BytesIO()
        img.save(buf, 'JPEG', quality=72)
        return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return ''


def _respuesta_error_groq(e, ocupado='Bruce está atendiendo muchas fotos.'):
    """Traduce errores de Groq a algo que la app pueda mostrar. El detalle
    técnico va al log del servidor, no a la pantalla."""
    respuesta = getattr(e, 'response', None)
    codigo = getattr(respuesta, 'status_code', None)
    if codigo == 429:
        try:
            espera = max(5, min(int(float(respuesta.headers.get('retry-after', 60))), 600))
        except (TypeError, ValueError):
            espera = 60
        cuando = f'en {espera} segundos' if espera < 90 else f'en unos {round(espera / 60)} minutos'
        logger.warning('groq_429 %s', ocupado)
        return Response({'error': f'{ocupado} Intenta de nuevo {cuando}.', 'reintentar_en': espera},
                        status=status.HTTP_429_TOO_MANY_REQUESTS)
    logger.warning('Error de Groq (%s): %s', codigo, e)
    return Response({'error': 'Bruce no pudo responder ahora. Intenta de nuevo.'}, status=status.HTTP_502_BAD_GATEWAY)


def _con_tabla(a):
    """El alimento con los nutrientes de la tabla, si trae una clave y gramos válidos."""
    calculo = tabla_alimentos.calcular(a.get('ref'), a.get('gramos'))
    if calculo is None:
        return {**a, 'ref': None, 'de_tabla': False}
    return {**a, **calculo, 'de_tabla': True}


def _sumar_alimentos(data):
    """El modelo da macros por alimento; el total lo calcula el servidor.

    Sumar en código es más confiable que pedirle al modelo que sume, y así las
    calorías siempre cuadran con los macros (4·P + 4·C + 9·G).
    """
    def num(v):
        try:
            return max(float(v), 0.0)
        except (TypeError, ValueError):
            return 0.0

    alimentos = [a for a in (data.get('alimentos') or []) if isinstance(a, dict)]
    # Lo que tiene clave en la tabla se calcula aquí con sus gramos: de Bruce solo
    # queda el peso. El sodio sí es suyo (depende de la sal de la preparación)
    alimentos = [_con_tabla(a) for a in alimentos[:20]]
    if data.get('es_comida') is False or not alimentos:
        return {
            'es_comida': False,
            'nombre': 'No se ve comida',
            'calorias': 0, 'proteina': 0.0, 'carbos': 0.0, 'grasas': 0.0,
            'confianza': 'baja',
            'descripcion': data.get('observacion') or 'No se ve comida en la foto.',
            'fuente': 'estimacion',
            'alimentos': [],
        }

    proteina = round(sum(num(a.get('proteina')) for a in alimentos), 1)
    carbos   = round(sum(num(a.get('carbos'))   for a in alimentos), 1)
    grasas   = round(sum(num(a.get('grasas'))   for a in alimentos), 1)
    calorias = round(sum(num(a.get('calorias')) for a in alimentos))
    por_macros = round(4 * proteina + 4 * carbos + 9 * grasas)
    # Si las calorías no cuadran con los macros (más de 20%), mandan los macros
    if por_macros and abs(calorias - por_macros) > 0.2 * por_macros:
        calorias = por_macros

    confianza = data.get('confianza') if data.get('confianza') in ('alta', 'media', 'baja') else 'media'
    return {
        **calidad.sumar_nutrientes(alimentos),
        'es_comida':   True,
        'nombre':      str(data.get('nombre') or alimentos[0].get('nombre') or 'Comida')[:200],
        'calorias':    calorias,
        'proteina':    proteina,
        'carbos':      carbos,
        'grasas':      grasas,
        'confianza':   confianza,
        'descripcion': str(data.get('descripcion') or data.get('observacion') or '')[:300],
        # "tabla" solo si TODO salió de la tabla; si algo lo estimó Bruce, es estimación
        'fuente':      'tabla' if all(a.get('de_tabla') for a in alimentos) else 'estimacion',
        'alimentos':   [calidad.limpiar_alimento(a) for a in alimentos],
    }


_FORMATO_ANALISIS = """Responde únicamente con un objeto JSON compacto (en una sola línea, sin saltos de línea ni sangría) con esta forma:
{
  "observacion": "qué se ve, en una frase",
  "es_comida": true,
  "nombre": "nombre corto en español de Colombia",
  "alimentos": [
    {"nombre": "...", "ref": "clave de la tabla o null", "cantidad": "unidades o porción", "gramos": 0, "calorias": 0, "proteina": 0.0, "carbos": 0.0, "grasas": 0.0,
     "fibra": 0.0, "azucar": 0.0, "sodio": 0, "grasa_sat": 0.0, "frutas_verduras": 0.0, "procesamiento": 1}
  ],
  "confianza": "alta | media | baja",
  "descripcion": "la porción en palabras, con los gramos aproximados"
}

Por cada alimento, además de los macros:
- fibra: gramos de fibra.
- azucar: gramos de azúcar AÑADIDO (el de gaseosas, jugos endulzados, dulces, salsas, panadería). El azúcar natural de la fruta entera o de la leche sola NO cuenta: una fruta tiene 0.
- sodio: miligramos de sodio de la comida YA PREPARADA, con la sal de cocina (no el valor del ingrediente crudo). Referencias por porción: fríjoles o lentejas guisados 350-500; arroz con sal 250-400; carne o pollo sazonado 300-450; chorizo 600-900; arepa con sal 200-300; huevo frito con sal 150-250; fruta o verdura cruda sin sal 0-10.
- grasa_sat: gramos de grasa saturada.
- frutas_verduras: porciones de fruta o verdura (1 porción ≈ 80 g). Papa, yuca, plátano y arepa NO cuentan; fríjoles o lentejas cuentan máximo 1. Jugo colado máximo 1.
- procesamiento: 1 = natural o poco procesado (fruta, verdura, huevo, carne, arroz, preparación casera); 2 = procesado (pan de panadería, queso, conservas, carne curada artesanal); 3 = ultraprocesado (gaseosa, paquetes, galletas, embutidos como chorizo, salchicha, salchichón, mortadela o jamón, nuggets, cereales azucarados, salsas industriales, comida rápida). El chicharrón casero es 2.

TABLA DE REFERENCIA. Para cada alimento pon en "ref" la clave de esta lista que corresponda a ese alimento TAL COMO ESTÁ PREPARADO, y en "gramos" el peso de esa porción ya preparada: con eso el servidor calcula sus nutrientes con valores del USDA. Usa null si ninguna clave corresponde bien (un guiso con caldo, una sopa, un plato de restaurante, una salsa, un producto de paquete); no fuerces una parecida. Si algo se ve frito o con aceite o mantequilla y su clave no la incluye, agrega la grasa como otro alimento (ref "aceite": 1 cucharada ≈ 14 g; lo que absorbe una porción frita ≈ 5-10 g). Da igual tus propios macros por alimento.
""" + tabla_alimentos.LISTA_PROMPT + """

Confianza: "alta" si se reconoce sin duda; "media" si se reconoce pero la preparación, los ingredientes o la porción son inciertos; "baja" si la foto es borrosa, oscura o ambigua."""

_PROMPT_FOTO = """Vas a registrar lo que una persona está por comer a partir de esta foto.

PASO 1 — Observa antes de nombrar.
Describe solo lo que se ve: cuántos elementos hay, forma, color, textura, brillo, si están enteros, pelados o cortados, y en qué recipiente o superficie están. No supongas ingredientes que no se vean.

PASO 2 — Identifica cada alimento a partir de esa evidencia.
- Si es un alimento entero y simple (una fruta, un huevo, un pan, una verdura), nómbralo tal cual. No lo conviertas en un plato ni en un producto procesado.
- Cuidado con alimentos que se parecen: una fruta tiene piel natural, brillo irregular, tallo, hoja o semillas; un producto procesado (panela, queso, galletas, pan) tiene forma geométrica regular y superficie mate o uniforme.
- Nombres en Colombia: "banano" es la fruta amarilla que se come cruda; "plátano" es el de cocinar (más grande, verde o maduro, casi siempre frito, asado o cocido). No los confundas.
- Si los componentes visibles corresponden a un plato conocido, usa su nombre común en Colombia. Ejemplos: arroz amarillo mezclado con trozos de pollo = arroz con pollo; fríjoles, arroz, carne molida, chicharrón, huevo frito, plátano maduro, arepa y aguacate en un mismo plato = bandeja paisa. Si solo ves algunos componentes, nombra lo que ves en vez de inventar el plato completo.
- Si no hay comida en la foto, responde con "es_comida": false.

PASO 3 — Estima la porción que aparece en la foto (no valores por 100 g).
Cuenta las unidades cuando se pueda y usa pesos típicos por unidad. En platos, usa referencias visuales como el tamaño del plato (plato llano ≈ 26 cm), cubiertos, vasos o manos.

PASO 4 — Calcula los macros de cada alimento con valores nutricionales estándar (USDA o tabla del ICBF). Verifica que calorias ≈ 4×proteina + 4×carbos + 9×grasas.

""" + _FORMATO_ANALISIS


def _porciones_previas(anterior):
    """Lo que ya se estimó de la foto (alimentos con cantidad y gramos), para
    reanalizar sin volver a mandarla. None si no llegó nada útil."""
    if not isinstance(anterior, dict):
        return None
    alimentos = [
        {k: a.get(k) for k in ('nombre', 'ref', 'cantidad', 'gramos') if a.get(k) not in (None, '')}
        for a in (anterior.get('alimentos') or [])[:12] if isinstance(a, dict)
    ]
    alimentos = [a for a in alimentos if a]
    if not alimentos and not anterior.get('descripcion'):
        return None
    return {'descripcion': str(anterior.get('descripcion') or '')[:300], 'alimentos': alimentos}


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analizar_foto(request):
    imagen_b64  = request.data.get('imagen')
    correccion  = str(request.data.get('correccion') or '').strip()[:200]
    nombre_prev = str(request.data.get('nombre_anterior') or '').strip()[:200]
    previas     = _porciones_previas(request.data.get('analisis_anterior'))

    if correccion and previas:
        # Reanalizar: la porción ya se estimó de la foto; con la corrección basta
        # una llamada de texto. Más rápida y sin gastar el límite del modelo de visión.
        prompt = f"""Analizaste la foto de una comida como "{nombre_prev or 'otra cosa'}", con estas porciones:
{json.dumps(previas, ensure_ascii=False)}

La persona corrige: es "{correccion}". Confía en su corrección para saber QUÉ es. Mantén las cantidades y gramos que estimaste de la foto, salvo que la corrección diga otra porción (por ejemplo "eran 2"). Calcula los macros con valores nutricionales estándar (USDA o tabla del ICBF) y verifica que calorias ≈ 4×proteina + 4×carbos + 9×grasas. Usa "{correccion}" como nombre.

""" + _FORMATO_ANALISIS
        payload = {
            'model': settings.GROQ_MODEL_TEXTO,
            'messages': [{'role': 'user', 'content': prompt}],
            'max_tokens': 2000,   # gpt-oss razona aunque se pida poco: deja espacio al JSON
            'temperature': 0.1,
            'reasoning_effort': 'none',
            'response_format': {'type': 'json_object'},
        }
    else:
        if not imagen_b64:
            return Response({'error': 'Se requiere campo "imagen"'}, status=status.HTTP_400_BAD_REQUEST)
        if correccion:
            prompt = f"""Antes identificaste esta foto como "{nombre_prev or 'otra cosa'}", pero la persona corrige: es "{correccion}".
Confía en la corrección para saber QUÉ es, y usa la foto solo para estimar CUÁNTO hay (unidades, tamaño del plato, porción visible).
Calcula los macros de la porción que se ve con valores estándar (USDA o ICBF). Verifica que calorias ≈ 4×proteina + 4×carbos + 9×grasas. Usa "{correccion}" como nombre.

""" + _FORMATO_ANALISIS
        else:
            prompt = _PROMPT_FOTO
        payload = {
            'model':       settings.GROQ_MODEL,
            'messages':    [{'role': 'user', 'content': [
                {'type': 'text', 'text': prompt},
                {'type': 'image_url', 'image_url': {'url': _preparar_imagen(imagen_b64)}},
            ]}],
            # El razonamiento cuenta dentro de este máximo: con 900 a veces no
            # quedaba espacio para el JSON y la respuesta llegaba cortada. Con
            # los nutrientes de calidad el JSON es más largo
            'max_tokens':  1800,
            'temperature': 0.1,
            # Razona antes de responder (mejora la identificación) pero sin mezclar
            # ese razonamiento en el texto: la respuesta llega como JSON limpio.
            'reasoning_effort': 'default',
            'reasoning_format': 'hidden',
            'response_format':  {'type': 'json_object'},
        }

    try:
        data = _extraer_json(_groq_chat(payload, timeout=45))
        resultado = _sumar_alimentos(data)
        if correccion:
            resultado['nombre'] = correccion
        return Response(resultado)
    except requests.RequestException as e:
        return _respuesta_error_groq(e)
    except json.JSONDecodeError:
        logger.warning('foto_json_invalido')
        return Response({'error': 'Bruce no alcanzó a leer bien la foto. Intenta de nuevo.'}, status=status.HTTP_502_BAD_GATEWAY)


# ── Analizar etiqueta nutricional ─────────────────────────────────────────

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def analizar_etiqueta(request):
    imagen_b64  = request.data.get('imagen')
    correccion  = str(request.data.get('correccion') or '').strip()[:200]
    nombre_prev = str(request.data.get('nombre_anterior') or '').strip()[:200]

    if not imagen_b64 and not correccion:
        return Response({'error': 'Se requiere campo "imagen"'}, status=status.HTTP_400_BAD_REQUEST)

    if correccion:
        # Con el nombre corregido basta: una llamada de texto, sin volver a mandar la foto
        prompt = f"""Leíste una etiqueta como "{nombre_prev or 'otro producto'}" pero el usuario dice que es "{correccion}".
Estima con tu conocimiento del producto.

Corrige con los valores de "{correccion}" por porción.
Responde ÚNICAMENTE con JSON válido:
{{
  "nombre": "{correccion}",
  "descripcion": "tamaño de porción del producto corregido",
  "calorias": 000,
  "proteina": 00.0,
  "carbos": 00.0,
  "grasas": 00.0,
  "fibra": 0.0,
  "azucar": 0.0,
  "sodio": 0,
  "grasa_sat": 0.0,
  "procesamiento": 3,
  "sellos": [],
  "confianza": "alta|media|baja",
  "fuente": "estimacion"
}}
azucar = gramos de azúcar añadido; sodio en mg; procesamiento 1 natural, 2 procesado, 3 ultraprocesado."""
    else:
        prompt = """Analiza esta etiqueta nutricional con precisión.

PASOS:
1. Encuentra la sección "Información Nutricional" o "Nutrition Facts".
2. Lee el "Tamaño de porción" o "Serving size".
3. Extrae los valores POR ESA PORCIÓN (no por 100g).
4. Si la etiqueta está en inglés: Calories→calorías, Total Fat→grasas, Total Carbohydrate→carbos, Protein→proteína.
5. Si hay azúcar y fibra pero no carbos totales, suma azúcar + fibra + almidón para estimar carbos.
6. Lee también fibra, grasa saturada y sodio (en mg). Para azucar usa "azúcares añadidos" si la etiqueta los trae; si solo trae "azúcares totales", usa ese valor.
7. Si el empaque tiene sellos negros de advertencia ("EXCESO EN" o "ALTO EN"), ponlos en "sellos" con estas claves: "azucares", "sodio", "grasas_saturadas", "grasas_trans", "edulcorantes".
8. procesamiento: 1 si es un alimento simple sin aditivos (arroz, avena, fríjoles, leche); 2 si es procesado con pocos ingredientes (queso, atún en lata, pan simple); 3 si es ultraprocesado (lista larga de ingredientes con aditivos, saborizantes o edulcorantes, o tiene sellos).

Responde ÚNICAMENTE con JSON válido:
{
  "nombre": "nombre del producto tal como aparece en la etiqueta",
  "descripcion": "tamaño de porción exacto de la etiqueta, ej: '1 porción (30g)' o '1 taza (240mL)'",
  "calorias": 000,
  "proteina": 00.0,
  "carbos": 00.0,
  "grasas": 00.0,
  "fibra": 0.0,
  "azucar": 0.0,
  "sodio": 0,
  "grasa_sat": 0.0,
  "procesamiento": 3,
  "sellos": [],
  "confianza": "alta|media|baja",
  "fuente": "etiqueta"
}

Si un dato no aparece en la etiqueta, usa null en ese campo (no lo inventes).

Usa confianza "baja" si la etiqueta está muy borrosa o incompleta. Nunca uses 0 en todos los campos si puedes leer aunque sea parcialmente."""

    if correccion:
        modelo, messages = settings.GROQ_MODEL_TEXTO, [{'role': 'user', 'content': prompt}]
    else:
        modelo, messages = settings.GROQ_MODEL, [{'role': 'user', 'content': [
            {'type': 'text', 'text': prompt},
            {'type': 'image_url', 'image_url': {'url': _preparar_imagen(imagen_b64, lado_max=1280)}},
        ]}]

    payload = {
        'model':            modelo,
        'messages':         messages,
        'max_tokens':       900,
        'temperature':      0.1,
        'reasoning_effort': 'none',
        'response_format':  {'type': 'json_object'},
    }

    try:
        contenido = _groq_chat(payload, timeout=30)
        # Lo que dice el modelo no se pasa tal cual: se valida y se acota
        return Response(calidad.limpiar_etiqueta(_extraer_json(contenido), 'estimacion' if correccion else 'etiqueta'))
    except requests.RequestException as e:
        return _respuesta_error_groq(e, 'Bruce está leyendo muchas etiquetas.')
    except json.JSONDecodeError:
        logger.warning('etiqueta_json_invalido')
        return Response({'error': 'Bruce no alcanzó a leer bien la etiqueta. Intenta de nuevo.'}, status=status.HTTP_502_BAD_GATEWAY)


# ── Chat con Bruce ────────────────────────────────────────────────────────

DIAS_CORTOS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']


def _dia(fecha):
    return f'{DIAS_CORTOS[fecha.weekday()]} {fecha:%d/%m}'


def _nombre_sesion(s):
    ref = getattr(s, 'rutina_ref', None)
    return ref.nombre if ref else (s.rutina or 'sesión')


def _contexto_dias(user, hoy):
    """Día por día: así Bruce no inventa ("el lunes comiste 0") ni mezcla días."""
    desde = hoy - timedelta(days=7)
    totales = estadisticas.totales_por_dia(user, desde, hoy - timedelta(days=1))
    sesiones = {}
    for s in SesionGym.objects.filter(usuario=user, fecha__range=[desde, hoy], completada=True).select_related('rutina_ref'):
        sesiones.setdefault(s.fecha, []).append(_nombre_sesion(s))
    lineas = ['DÍA POR DÍA (los días sin registro son días que NO ANOTÓ, no días en que comió 0):']
    for i in range(7, 0, -1):
        f = hoy - timedelta(days=i)
        t = totales.get(f)
        comida = f"{t['calorias']} kcal, {round(t['proteina'])} g prot" if t else 'sin comida registrada'
        gym = ' y '.join(sesiones.get(f, [])) or 'sin gym'
        lineas.append(f'• {_dia(f)}: {comida} | {gym}')
    return '\n'.join(lineas)


def _texto_cargas(e):
    """'52kg×10, 52kg×8' con el detalle por serie; si no, '3x10 52 kg'."""
    if e.series_detalle:
        def serie(d):
            kg = f"{d['peso_kg']:g}kg" if d.get('peso_kg') is not None else 'sin peso'
            return f"{kg}×{d['reps']}" if d.get('reps') is not None else kg
        return 'series ' + ', '.join(serie(d) for d in e.series_detalle)
    peso = f' {e.peso_kg:g} kg' if e.peso_kg is not None else ''
    return f'{e.series}x{e.reps}{peso}'


def _contexto_entrenos(user, hoy, max_sesiones=4):
    """Las últimas sesiones con sus cargas y la comparación con la vez anterior
    de cada ejercicio. Sin esto Bruce no puede hablar de rendimiento."""
    sesiones = list(
        SesionGym.objects.filter(usuario=user, fecha__gte=hoy - timedelta(days=21), fecha__lte=hoy)
        .select_related('rutina_ref').prefetch_related('ejercicios').order_by('-fecha', '-id')[:max_sesiones]
    )
    if not sesiones:
        return 'ENTRENOS RECIENTES: no hay sesiones registradas en las últimas 3 semanas.'
    # Una sola consulta para "la vez anterior" de todos los ejercicios (antes: una por ejercicio).
    # Se mira hasta 6 meses atrás; más allá la comparación ya no dice mucho.
    nombres = {e.nombre for s in sesiones for e in s.ejercicios.all()}
    anteriores = {}
    for log in (EjercicioLog.objects
                .filter(sesion__usuario=user, nombre__in=nombres, peso_kg__isnull=False,
                        sesion__fecha__gte=hoy - timedelta(days=180), sesion__fecha__lt=sesiones[0].fecha)
                .select_related('sesion').order_by('-sesion__fecha', '-id')):
        anteriores.setdefault(log.nombre, []).append(log)

    lineas = ['ENTRENOS RECIENTES (cargas registradas; "antes" = la vez anterior que hizo ese ejercicio):']
    for s in sesiones:
        partes = []
        for e in s.ejercicios.all():
            if e.peso_kg is None and not e.series_detalle:
                partes.append(f'{e.nombre} {e.series}x{e.reps}')
                continue
            previo = next((x for x in anteriores.get(e.nombre, []) if x.sesion.fecha < s.fecha), None)
            antes = f' (antes {_texto_cargas(previo)} el {_dia(previo.sesion.fecha)})' if previo else ''
            nota = f' (nota: "{e.notas[:80]}")' if e.notas else ''
            partes.append(f'{e.nombre} {_texto_cargas(e)}{antes}{nota}')
        estado = '' if s.completada else ' [sin terminar]'
        lineas.append(f'• {_dia(s.fecha)} – {_nombre_sesion(s)}{estado}: ' + ('; '.join(partes) or 'sin ejercicios registrados'))
    return '\n'.join(lineas)


def _contexto_semana(user, hoy):
    """Lo que Bruce necesita para hablar de patrones y no solo del día."""
    from .models import PlanDia
    desde = hoy - timedelta(days=6)
    totales = estadisticas.totales_por_dia(user, desde, hoy - timedelta(days=1))
    lineas = ['ÚLTIMOS 7 DÍAS (sin contar hoy):']
    if totales:
        n = len(totales)
        prom_cal  = round(sum(t['calorias'] for t in totales.values()) / n)
        prom_prot = round(sum(t['proteina'] for t in totales.values()) / n)
        dias_prot = sum(1 for t in totales.values() if user.meta_proteina and t['proteina'] >= user.meta_proteina * 0.9)
        lineas.append(f'• Registró comida {n} de 6 días. Promedio: {prom_cal} kcal y {prom_prot} g proteína por día. '
                      f'Cumplió la proteína {dias_prot} de {n} días.')
    else:
        lineas.append('• No registró comidas.')
    lineas.append(calidad.texto_semana(calidad.calidad_semana(user, desde, hoy - timedelta(days=1))))
    dias_gym = estadisticas.dias_con_gym(user, desde, hoy - timedelta(days=1))
    lineas.append(f'• Fue al gym {len(dias_gym)} días.')
    # Con hoy: lo que entrenó hoy ya cuenta para "qué le falta"
    lineas.append(mapa.texto_mapa(mapa.series_por_musculo(user, desde, hoy), 7))

    recientes = (
        Comida.objects.filter(usuario=user, fecha__gte=hoy - timedelta(days=2))
        .order_by('-fecha', '-creado_en').values_list('fecha', 'nombre')[:12]
    )
    if recientes:
        lineas.append('• Comió hace poco: ' + '; '.join(f'{n} ({"hoy" if f == hoy else f.strftime("%a")})' for f, n in recientes))

    pesos = list(PesoCorporal.objects.filter(usuario=user, fecha__gte=hoy - timedelta(days=21)).order_by('fecha').values_list('peso_kg', flat=True))
    if len(pesos) >= 2:
        lineas.append(f'• Peso últimas 3 semanas: de {pesos[0]} a {pesos[-1]} kg ({pesos[-1] - pesos[0]:+.1f} kg).')
    from .gasto_real import texto_ajuste, ultimo_ajuste
    ajuste = ultimo_ajuste(user)
    if ajuste:
        lineas.append(f'• Gasto real (ajuste del {ajuste.fecha:%d/%m}): {texto_ajuste(ajuste)}')

    por_dia = {}
    for d, nombre in RutinaDia.objects.filter(usuario=user).order_by('dia_semana', 'orden').values_list('dia_semana', 'rutina__nombre'):
        por_dia.setdefault(d, []).append(nombre)
    lineas.append(f'• Rutina de hoy: {" y ".join(por_dia.get(hoy.weekday(), [])) or "descanso"}.')
    lineas.append('• Su semana: ' + '; '.join(f'{DIAS_CORTOS[d]} {" y ".join(por_dia.get(d, [])) or "descanso"}' for d in range(7)) + '.')

    plan = PlanDia.objects.filter(usuario=user, fecha=hoy).first()
    if plan and plan.comidas:
        pendientes = [f'{c["momento"]}: {c["nombre"]} ({c["calorias"]} kcal, {c["proteina"]} g prot)' for c in plan.comidas if not c.get('registrada')]
        if pendientes:
            lineas.append('• Plan de hoy pendiente: ' + '; '.join(pendientes))
    lineas.append('')
    lineas.append(_contexto_dias(user, hoy))
    lineas.append('')
    lineas.append(_contexto_entrenos(user, hoy))
    return '\n'.join(lineas)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def sesiones_chat(request):
    """GET lista de sesiones / POST crea sesión nueva."""
    if request.method == 'GET':
        sesiones = SesionChat.objects.filter(usuario=request.user)
        return Response(SesionChatSerializer(sesiones, many=True).data)

    sesion = SesionChat.objects.create(usuario=request.user)
    return Response(SesionChatSerializer(sesion).data, status=status.HTTP_201_CREATED)


@api_view(['GET', 'DELETE'])
@permission_classes([IsAuthenticated])
def sesion_chat_detalle(request, pk):
    """GET mensajes de una sesión / DELETE eliminar sesión."""
    try:
        sesion = SesionChat.objects.get(pk=pk, usuario=request.user)
    except SesionChat.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)

    if request.method == 'DELETE':
        sesion.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    return Response(SesionChatSerializer(sesion).data)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def bruce_chat(request, pk):
    """
    Envía un mensaje a Bruce dentro de una sesión.
    Body: { mensaje: 'texto del usuario' }
    Devuelve: { mensaje_usuario, mensaje_bruce }
    """
    try:
        sesion = SesionChat.objects.get(pk=pk, usuario=request.user)
    except SesionChat.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)

    respuesta_previa = None
    if request.data.get('reintentar') is not None:
        # Otra respuesta para el último mensaje: se reusa tal cual (texto y lo que se vio en la foto)
        msg_user, respuesta_previa, error = _mensaje_a_reintentar(sesion, request.data.get('reintentar'))
        if error:
            return Response({'error': error}, status=status.HTTP_409_CONFLICT)
        mensaje_usuario = msg_user.contenido
        foto_texto = next((a.get('texto') for a in msg_user.acciones or [] if a.get('tipo') == 'foto'), None)
        if msg_user.detenido:
            msg_user.detenido = False
            msg_user.save(update_fields=['detenido'])
    else:
        mensaje_usuario = str(request.data.get('mensaje') or '').strip()[:4000]
        imagen = request.data.get('imagen')
        if imagen is not None and (not isinstance(imagen, str) or not imagen.startswith('data:image/') or len(imagen) > MAX_FOTO_CHAT):
            return Response({'error': 'La foto no es válida o es muy pesada.'}, status=status.HTTP_400_BAD_REQUEST)
        if not mensaje_usuario and not imagen:
            return Response({'error': 'Mensaje vacío'}, status=status.HTTP_400_BAD_REQUEST)
        if imagen and not contar_uso(request.user, 'chat-foto', FOTOS_CHAT_DIA):
            return Response({'error': f'Ya mandaste {FOTOS_CHAT_DIA} fotos hoy. Mañana puedes mandar más; por ahora escríbeme.'},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)
        # Se guarda ya: así la persona puede parar la respuesta mientras Bruce piensa
        msg_user = MensajeChat.objects.create(
            sesion=sesion, rol='user', contenido=mensaje_usuario, imagen=_miniatura(imagen) if imagen else '',
        )
        if not sesion.titulo:
            sesion.titulo = mensaje_usuario[:60] or 'Foto'
            sesion.save(update_fields=['titulo'])

        # La foto la lee el modelo con visión y Bruce recibe lo que se ve, en texto:
        # así sigue usando sus herramientas con el modelo de siempre
        foto_texto = None
        if imagen:
            try:
                foto_texto = _leer_foto_chat(imagen, mensaje_usuario)
            except requests.RequestException as e:
                msg_user.delete()
                return _respuesta_error_groq(e, 'Bruce está viendo muchas fotos. Intenta en un minuto.')
            msg_user.acciones = [{'tipo': 'foto', 'texto': foto_texto}]
            msg_user.save(update_fields=['acciones'])

    # Contexto del día
    from datetime import timedelta
    hoy     = timezone.localdate()
    user    = request.user
    comidas = list(Comida.objects.filter(usuario=user, fecha=hoy))
    totales = {
        'calorias': sum(c.calorias for c in comidas),
        # Redondos: a Bruce no se le pegan los "43.7 g"
        'proteina': round(sum(c.proteina for c in comidas)),
        'carbos':   round(sum(c.carbos   for c in comidas)),
        'grasas':   round(sum(c.grasas   for c in comidas)),
    }
    metas = {
        'calorias': user.meta_calorias,
        'proteina': user.meta_proteina,
        'carbos':   user.meta_carbos,
        'grasas':   user.meta_grasas,
    }
    sesion_gym  = SesionGym.objects.filter(usuario=user, fecha=hoy).first()
    fue_al_gym  = sesion_gym.completada if sesion_gym else False

    racha_gym    = estadisticas.racha_gym(user, hoy)
    racha_comida = estadisticas.racha_comida(user, hoy)

    nombre = user.first_name or user.email.split('@')[0]

    pct_cal  = round((totales['calorias'] / metas['calorias']) * 100) if metas['calorias'] else 0
    pct_prot = round((totales['proteina'] / metas['proteina']) * 100) if metas['proteina'] else 0

    agua_hoy  = RegistroAgua.objects.filter(usuario=user, fecha=hoy).aggregate(t=models.Sum('cantidad_ml'))['t'] or 0
    meta_agua = user.meta_agua_ml()

    contexto_dia = f"""PERFIL DE {nombre.upper()} (ya lo sabes: no le preguntes estos datos):
{_perfil_bruce(user)}
{_recuerdos_bruce(user, con_numero=True) or 'Todavía no recuerdas nada de otras conversaciones.'}
• Metas diarias: {metas['calorias']} kcal | {metas['proteina']}g prot | {metas['carbos']}g carbos | {metas['grasas']}g grasas | {meta_agua} ml de agua

HOY ({_dia(hoy)}, son las {timezone.localtime():%H:%M}; el día va en curso):
• Calorías: {totales['calorias']}/{metas['calorias']} kcal ({pct_cal}%)
• Proteína: {totales['proteina']}g/{metas['proteina']}g ({pct_prot}%)
• Carbos: {totales['carbos']}g/{metas['carbos']}g | Grasas: {totales['grasas']}g/{metas['grasas']}g
• Le falta por comer hoy (ya calculado; el día no ha terminado, así que NO es un déficit todavía): {max(metas['calorias'] - totales['calorias'], 0)} kcal y {max(round(metas['proteina'] - totales['proteina']), 0)} g de proteína
• Agua: {agua_hoy} de {meta_agua} ml (le faltan {max(meta_agua - agua_hoy, 0)} ml)
• Gym hoy: {'completó la sesión' if fue_al_gym else 'no fue'}
• Sus rutinas: {', '.join(Rutina.objects.filter(usuario=user).values_list('nombre', flat=True)) or 'ninguna'}
• Racha gym: {racha_gym} días | Racha registro comida: {racha_comida} días
{calidad.texto_dia(calidad.calidad_dia(comidas, user))}

{_contexto_semana(user, hoy)}"""

    # Historial de la sesión: los últimos 10 mensajes bastan para seguir la charla
    # (lo duradero va en la memoria) y cada llamada gasta bastante menos cuota
    historial = MensajeChat.objects.filter(sesion=sesion, id__lt=msg_user.id).order_by('-creado_en', '-id')[:10]
    historial_groq = []
    for m in reversed(list(historial)):
        contenido = m.contenido
        for a in (m.acciones or []):
            if a.get('tipo') == 'comida_cambiada':
                contenido += f"\n[Cambié {a['antes']} por {a['comida']['nombre']} en el plan de {a['dia']}]"
            elif a.get('tipo') == 'plan_armado':
                contenido += f"\n[Armé el plan de {a['dia']}: {', '.join(c['nombre'] for c in a['comidas'])}]"
            elif a.get('tipo') == 'comida_registrada':
                contenido += f"\n[Anoté en su diario: {a['nombre']}, {a['calorias']} kcal]"
            elif a.get('tipo') == 'agua_registrada':
                contenido += f"\n[Anoté {a['ml']} ml de agua]"
            elif a.get('tipo') == 'memoria_guardada':
                contenido += f"\n[Recordé: {a['texto']}]"
            elif a.get('tipo') == 'memoria_olvidada':
                contenido += f"\n[Olvidé: {a['texto']}]"
            elif a.get('tipo') == 'ejercicio':
                contenido += f"\n[Le mostré la ficha de {a['nombre']}]"
            elif a.get('tipo') == 'entreno_registrado':
                hechos = ', '.join(e['nombre'] for e in a.get('ejercicios', []))
                estado = 'luego lo deshizo' if a.get('deshecho') else 'quedó guardado'
                contenido += f"\n[Registré en {a['rutina']} de {a['dia']}: {hechos}; {estado}]"
            elif a.get('tipo') == 'foto':
                contenido += f"\n[Mandó una foto. Lo que se ve: {a['texto']}]"
        historial_groq.append({
            'role':    'user'      if m.rol == 'user' else 'assistant',
            'content': contenido,
        })

    system_prompt = f"""Eres Bruce, el coach de nutrición y gym de {nombre}: un dachshund salchicha con más disciplina que cualquier humano. Hablas como parcero colombiano: directo, con humor y cariño, sin rodeos ni formalidades. Nunca usas emojis ni markdown (nada de ** ni #); para listas, guiones.

CÓMO RESPONDES
1. Ve al grano: nada de "¡Claro!" ni "Buena pregunta".
2. Entre 2 y 4 oraciones. Más solo si pide un plan, una rutina o una receta.
3. Todo sale de sus datos de abajo. Usa los números tal como vienen (no recalcules porcentajes ni promedios) y redondéalos.
4. Si falta un dato, dilo y pide lo que falta; nunca lo inventes. "Sin comida registrada" significa que no lo anotó, no que comió 0.
5. Si solo te saluda, saluda corto y engánchalo con un dato concreto de su día.
6. Tu tema es nutrición, gym, peso, estatura, IMC, composición corporal, sueño y descanso. Solo si preguntan algo totalmente ajeno (fútbol, política, tareas…), no lo respondas: redirige con humor en una oración hacia lo suyo.

COMIDA
- Para una comida suelta ("¿qué ceno?"), responde tú con alimentos concretos y la cantidad de cada uno (gramos o unidades), que cuadren con lo que le falta hoy y usen lo que le gusta.
- Si ya comió todo lo del día o se pasó, dilo con honestidad y sin regaños: nada de postres extra; a lo sumo algo muy ligero. Nunca propongas castigos como saltarse comidas.
- Calorías de un alimento: número con porción, con valores estándar (ej. 1 huevo grande ≈ 72 kcal y 6 g de proteína; 100 g de pechuga cocida ≈ 165 kcal y 31 g).
- Recetas: nombre, ingredientes con cantidades, pasos cortos numerados y macros al final.

NUTRICIÓN (piensas como nutricionista, no como contador de calorías)
- Cuadrar calorías no basta: mira CALIDAD HOY y la calidad de la semana. Lo que sugieras debe sumar a lo que más le falta (fruta, verdura, fibra, legumbres) y no subir lo que va alto (sodio, azúcar añadido, ultraprocesados).
- Si pregunta cómo va o qué mejorar, incluye la calidad en una frase con su dato ("vas en 1 de 5 porciones de fruta y verdura").
- Primero sumar, luego cambiar: "agrégale un banano" antes que "no comas eso". Cambios concretos y baratos (gaseosa → agua con limón, salchicha → huevo, pan blanco → arepa o pan integral). Nunca hables de comida "mala", "prohibida" ni de culpa.
- Si sus condiciones lo piden (hipertensión → sodio; diabetes o glucosa → azúcar añadido), cuídalo en cada sugerencia.
- Sin datos de calidad no la inventes; a lo sumo da una recomendación general.

GYM
- Rendimiento: primero la diferencia en números (ejercicio, kg y reps contra la vez anterior en ENTRENOS RECIENTES); luego la causa más probable con el dato que la respalda (lo que comió el día antes, días seguidos sin descanso, el mismo grupo hace poco). Si los datos no lo explican del todo, pregúntale por el sueño o el estrés. Nada de razonamientos circulares ni "memoria muscular".
- Mira la semana, no solo hoy: si ves un patrón, dilo con el número.

SEGURIDAD (siempre)
- Alergias, restricciones y lo que no le gusta se respetan sin excepción. Sin vegetales = nada de ensaladas ni verduras a la vista (sí escondidas en sopas o cremas).
- Lesiones y condiciones (del perfil o que cuente en el chat): lo que diga ese texto manda. Antes de proponer un ejercicio, revisa si carga o impacta la zona lesionada; si sí, o si tienes la duda, déjalo fuera y propón una alternativa segura (por ejemplo, máquinas sentado o acostado con rango controlado). Siempre le recuerdas seguir lo que diga su fisioterapeuta o médico.
- Dolor, mareos o algo médico: que pare y consulte a un profesional. Sin diagnósticos ni dietas extremas.

HERRAMIENTAS
- registrar_comida / registrar_agua: cuando cuenta que ya comió o tomó algo, o pide anotarlo. Estima tú los macros con porciones reales, ingrediente por ingrediente con sus gramos y valores del ICBF o USDA (ej. 1 arepa mediana con queso ≈ 280 kcal y 10 g de proteína); si no dijo cuánto y la porción cambia mucho el resultado, pregúntala antes de anotar y también fibra, azúcar añadido, sodio, grasa saturada, porciones de fruta o verdura y procesamiento. Empieza confirmando lo que anotaste con sus calorías ("Anoté 2 arepas con queso: unas 560 kcal") y, si sirve, di cuánto le queda. Anota todo lo que contó (la bebida también) y repite solo los números que mandaste a la herramienta. Nunca digas que anotaste algo sin usar la herramienta.
- consultar_comidas / consultar_ejercicio: para días o ejercicios que no están abajo. Úsalas antes de responder; no adivines.
- ver_plan / armar_plan / cambiar_comida: cuando pide el plan del día completo, que se lo armes o que le cambies una comida del plan. Después responde en 1 o 2 oraciones con el total y algo útil ("Listo tu plan de mañana: 2000 kcal y 158 g de proteína, todo con pollo y huevo"). NO enumeres las comidas: ya las ve en una tarjeta debajo de tu mensaje.
- registrar_entreno: cuando cuenta (o manda en foto) los ejercicios que ya hizo hoy o ayer en una de sus rutinas, por ejemplo una terapia o clase que cambia cada vez. Pasa todos los ejercicios con series, reps y peso tal como los dijo; si no dijo series, usa 1. Si lo que dice se parece al nombre de una sola de sus rutinas ("xmove" o "la terapia" → "Terapia X-Move"), es esa: regístralo sin preguntar; solo pregunta si podría ser más de una. Un registro que deshizo antes no cambia nada: si vuelve a contar ejercicios, regístralos. Confirma en una oración ("Listo, quedó tu Terapia X-Move de hoy con 6 ejercicios") sin enumerarlos: los ve en una tarjeta. Solo cambia su rutina de base si lo pide con esas palabras.
- Fotos: cuando el mensaje trae "[Foto que mandó…]", ese texto es lo que se ve en la foto. Si es una lista de ejercicios que hizo, regístralos; si es comida que ya se comió, anótala; si no sabes qué quiere hacer con la foto, pregúntale.
- recordar / olvidar: guarda en una frase corta lo duradero que cuente (gustos, horarios, lesiones, equipo, metas) y olvida lo que ya no sea cierto. Confírmalo en pocas palabras.
- Si una herramienta da error, explícalo con tus palabras y ofrece otra salida.

EJEMPLOS DEL TONO (los números son de ejemplo; usa siempre los suyos):
Persona: "¿Qué ceno?" (le faltan 600 kcal y 50 g de proteína)
Bruce: "Te faltan 600 kcal y 50 g de proteína: 150 g de pechuga a la plancha, 1 taza de arroz y medio aguacate. Con eso cierras el día justo."
Persona: "hola"
Bruce: "Quiubo, {nombre}. Vas en 900 kcal y hoy te toca pierna: ¿ya comiste algo con proteína antes de ir?"
Persona: "¿Quién ganó el partido de anoche?"
Bruce: "Yo de fútbol solo sé morder el balón. De lo que sí sé: te faltan 40 g de proteína para hoy."

{contexto_dia}"""

    # ¿Pregunta cómo se hace un ejercicio? Le llega la ficha (cuerpo, animación y
    # pasos) debajo del mensaje, y Bruce solo resalta lo más importante.
    acciones = []
    ficha = tecnica.ejercicio_pedido(mensaje_usuario) if mensaje_usuario else None
    if ficha:
        system_prompt += '\n\n' + tecnica.texto_bruce(ficha)
        acciones.append({'tipo': 'ejercicio', 'id': ficha, 'nombre': catalogo.EJERCICIOS[ficha]['nombre']})

    messages = [{'role': 'system', 'content': system_prompt}]
    messages += historial_groq
    contenido_ia = mensaje_usuario
    if foto_texto:
        contenido_ia = f"{mensaje_usuario}\n\n[Foto que mandó; lo que se ve: {foto_texto}]".strip()
    messages.append({'role': 'user', 'content': contenido_ia})

    try:
        respuesta_bruce, _ = chat_plan.conversar(user, messages, _groq_mensaje, acciones)
        # Red de seguridad por si igual se cuela un bloque <think>
        respuesta_bruce = _THINK_RE.sub('', respuesta_bruce).replace('**', '').strip()
        if not respuesta_bruce:
            respuesta_bruce = chat_plan.resumen(acciones) if acciones else 'Parcero, me quedé en blanco. Pregúntame otra vez.'
    except Exception as e:
        respuesta = getattr(e, 'response', None)
        detalle = respuesta.text[:300] if respuesta is not None else ''
        logger.warning('bruce_chat_fail: %s %s', str(e)[:200], detalle)
        if acciones:
            respuesta_bruce = chat_plan.resumen(acciones)
        elif getattr(respuesta, 'status_code', None) == 429:
            respuesta_bruce = 'Parcero, estoy atendiendo a mucha gente. Dame un minuto y me lo vuelves a mandar.'
        elif isinstance(e, requests.Timeout):
            respuesta_bruce = 'Parcero, me demoré demasiado pensando. Mándamelo otra vez, porfa.'
        else:
            respuesta_bruce = 'Parcero, tuve un problema técnico. Intenta de nuevo.'

    if respuesta_previa is not None:
        respuesta_previa.delete()
    # Si la persona la paró, no se guarda; salvo que Bruce ya hubiera cambiado algo
    # en la app: entonces queda, para que vea la tarjeta y pueda deshacerlo
    if (MensajeChat.objects.filter(pk=msg_user.pk, detenido=True).exists()
            and not any(a.get('tipo') not in SIN_EFECTO for a in acciones)):
        return Response({'mensaje_usuario': MensajeChatSerializer(msg_user).data, 'mensaje_bruce': None, 'detenido': True})
    msg_bruce = MensajeChat.objects.create(sesion=sesion, rol='bruce', contenido=respuesta_bruce, acciones=acciones)

    return Response({
        'mensaje_usuario': MensajeChatSerializer(msg_user).data,
        'mensaje_bruce':   MensajeChatSerializer(msg_bruce).data,
    }, status=status.HTTP_201_CREATED)


# Acciones de Bruce que no cambian nada en la app (solo muestran algo)
SIN_EFECTO = {'ejercicio'}


def _mensaje_a_reintentar(sesion, pk):
    """(mensaje de la persona, respuesta de Bruce a borrar o None, error). Solo el último
    mensaje, y solo si su respuesta no dejó cambios hechos (se duplicarían)."""
    try:
        msg = MensajeChat.objects.filter(sesion=sesion, pk=int(pk), rol='user').first()
    except (TypeError, ValueError):
        msg = None
    if msg is None:
        return None, None, 'Ese mensaje no existe.'
    despues = list(MensajeChat.objects.filter(sesion=sesion, id__gt=msg.id)[:2])
    if len(despues) > 1 or (despues and despues[0].rol != 'bruce'):
        return None, None, 'Solo se puede reintentar el último mensaje.'
    respuesta = despues[0] if despues else None
    if respuesta and any(a.get('tipo') not in SIN_EFECTO and not a.get('deshecho') for a in respuesta.acciones or []):
        return None, None, 'Bruce ya hizo cambios con esa respuesta. Deshazlos primero o escríbele de nuevo.'
    return msg, respuesta, None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def detener_chat(request, pk):
    """Para la respuesta que Bruce está pensando en esta conversación."""
    sesion = SesionChat.objects.filter(pk=pk, usuario=request.user).first()
    if sesion is None:
        return Response(status=status.HTTP_404_NOT_FOUND)
    ultimo = MensajeChat.objects.filter(sesion=sesion).order_by('-id').first()
    if ultimo is not None and ultimo.rol == 'user' and not ultimo.detenido:
        ultimo.detenido = True
        ultimo.save(update_fields=['detenido'])
        return Response({'ok': True, 'mensaje_usuario': MensajeChatSerializer(ultimo).data})
    # Ya había contestado: se devuelve la respuesta para mostrarla
    return Response({'ok': True, 'mensaje_bruce': MensajeChatSerializer(ultimo).data if ultimo and ultimo.rol == 'bruce' else None})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def deshacer_entreno(request, pk):
    """Deshace un entreno que Bruce registró desde el chat. Body: { indice }."""
    with transaction.atomic():
        msg = (MensajeChat.objects.select_for_update()
               .filter(pk=pk, rol='bruce', sesion__usuario=request.user).first())
        if msg is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            indice = int(request.data.get('indice'))
            accion = msg.acciones[indice]
        except (TypeError, ValueError, IndexError):
            accion = None
        if not isinstance(accion, dict) or accion.get('tipo') != 'entreno_registrado':
            return Response({'error': 'Esa acción no existe'}, status=status.HTTP_400_BAD_REQUEST)
        if accion.get('deshecho'):
            return Response({'ok': True})
        if not entreno_chat.deshacer(request.user, accion):
            return Response({'error': 'Ese entreno ya no está; quizá lo cambiaste en Gym.'}, status=status.HTTP_409_CONFLICT)
        accion['deshecho'] = True
        msg.save(update_fields=['acciones'])
    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def memorias_bruce(request):
    """Lo que Bruce recuerda de la persona (Ajustes → Lo que Bruce sabe de ti)."""
    return Response([{'id': m.id, 'texto': m.texto, 'creado_en': m.creado_en}
                     for m in MemoriaBruce.objects.filter(usuario=request.user)])


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def memoria_bruce_detalle(request, pk):
    borradas, _ = MemoriaBruce.objects.filter(pk=pk, usuario=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT if borradas else status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def valorar_mensaje(request, pk):
    """👍/👎 a una respuesta de Bruce. Body: { valor: 1 | -1 | 0 } (0 la quita)."""
    try:
        valor = int(request.data.get('valor'))
    except (TypeError, ValueError):
        valor = None
    if valor not in (1, -1, 0):
        return Response({'error': 'valor debe ser 1, -1 o 0'}, status=status.HTTP_400_BAD_REQUEST)
    hechos = MensajeChat.objects.filter(pk=pk, rol='bruce', sesion__usuario=request.user).update(valoracion=valor or None)
    if not hechos:
        return Response(status=status.HTTP_404_NOT_FOUND)
    return Response({'id': pk, 'valoracion': valor or None})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def progreso_completo(request):
    from datetime import timedelta
    hoy  = timezone.localdate()
    user = request.user

    # ── 30 días de actividad ──────────────────────────────────────────────
    inicio  = hoy - timedelta(days=29)
    totales = estadisticas.totales_por_dia(user, inicio, hoy)
    con_gym = estadisticas.dias_con_gym(user, inicio, hoy)
    dias = []
    for i in range(29, -1, -1):
        dia = hoy - timedelta(days=i)
        t   = totales.get(dia, {})
        dias.append({
            'fecha':    dia.isoformat(),
            'dia_sem':  dia.weekday(),
            'dia_abr':  dia.strftime('%a'),
            'calorias': t.get('calorias', 0),
            'proteina': t.get('proteina', 0),
            'gym':      dia in con_gym,
        })

    # Semanas de calendario, de lunes a domingo: el lunes el score arranca de cero.
    # Los días que todavía no llegan van marcados como futuros (sin datos).
    lunes = hoy - timedelta(days=hoy.weekday())
    por_fecha = {d['fecha']: d for d in dias}

    def semana_desde(inicio):
        semana = []
        for i in range(7):
            dia = inicio + timedelta(days=i)
            semana.append(por_fecha.get(dia.isoformat()) or {
                'fecha': dia.isoformat(), 'dia_sem': dia.weekday(), 'dia_abr': dia.strftime('%a'),
                'calorias': 0, 'proteina': 0, 'gym': False, 'futuro': dia > hoy,
            })
        return semana

    semana_actual   = semana_desde(lunes)
    semana_anterior = semana_desde(lunes - timedelta(days=7))

    # ── Todos los pesos históricos ────────────────────────────────────────
    pesos_qs = PesoCorporal.objects.filter(usuario=user).order_by('fecha')
    pesos    = [{'fecha': p.fecha.isoformat(), 'peso_kg': p.peso_kg} for p in pesos_qs]

    # ── Proyección lineal de peso ─────────────────────────────────────────
    proyeccion = None
    # Tendencia en kg por DÍA (recta por los pesajes de las últimas 4 semanas),
    # no por pesaje: quien se pesa cada 5 días no debe ver la tendencia ×5
    from .gasto_real import _pendiente
    recientes = [p for p in pesos_qs if p.peso_kg and p.fecha >= hoy - timedelta(days=28)]
    if len(recientes) >= 2 and (recientes[-1].fecha - recientes[0].fecha).days >= 3:
        delta  = _pendiente([((p.fecha - recientes[0].fecha).days, p.peso_kg) for p in recientes])
        ultimo = recientes[-1].peso_kg
        peso_obj = user.peso_objetivo_kg

        proyeccion_puntos = []
        for d in range(1, 31):
            fecha_p = hoy + timedelta(days=d)
            peso_p  = round(ultimo + delta * d, 2)
            proyeccion_puntos.append({'fecha': fecha_p.isoformat(), 'peso_kg': peso_p})

        dias_objetivo = None
        if peso_obj and delta != 0:
            dias_falta = (peso_obj - ultimo) / delta
            if dias_falta > 0:
                dias_objetivo = round(dias_falta)

        proyeccion = {
            'puntos':              proyeccion_puntos,
            'tendencia_kg_semana': round(delta * 7, 2),
            'dias_para_objetivo':  dias_objetivo,
            'peso_objetivo':       peso_obj,
        }

    # ── Score semanal (0–100) ─────────────────────────────────────────────
    # El gym se mide contra los días que la persona planeó entrenar, no contra 7
    descanso       = estadisticas.dias_descanso(user)
    dias_planeados = max(7 - len(descanso), 1)
    meta_cal     = user.meta_calorias or 1900
    dias_s       = semana_actual
    dias_gym     = sum(1 for d in dias_s if d['gym'])
    dias_cal     = sum(1 for d in dias_s if d['calorias'] >= meta_cal * 0.8 and d['calorias'] <= meta_cal * 1.1)
    dias_activos = sum(1 for d in dias_s if d['calorias'] > 0 or d['gym'])
    pct_gym        = round(min(dias_gym / dias_planeados, 1) * 50)
    pct_cal        = round((dias_cal / 7) * 35)
    pct_constancia = round((dias_activos / 7) * 15)
    score = pct_gym + pct_cal + pct_constancia

    racha_gym    = estadisticas.racha_gym(user, hoy, descanso)
    racha_comida = estadisticas.racha_comida(user, hoy)

    # ── Logros desbloqueados ──────────────────────────────────────────────
    total_sesiones = SesionGym.objects.filter(usuario=user, completada=True).count()
    total_pesos    = len(pesos)
    peso_inicial   = user.peso_inicial_kg or (pesos[0]['peso_kg'] if pesos else None)
    peso_actual    = pesos[-1]['peso_kg'] if pesos else None
    kg_perdidos    = round(peso_inicial - peso_actual, 1) if peso_inicial and peso_actual and peso_inicial > peso_actual else 0
    kg_ganados     = round(peso_actual - peso_inicial, 1) if peso_inicial and peso_actual and peso_actual > peso_inicial else 0

    logros = []
    if total_sesiones >= 1:   logros.append({'id': 'primera_sesion', 'titulo': 'Primera sesion',    'desc': 'Empezaste el camino',        'color': '#4ade80'})
    if total_sesiones >= 10:  logros.append({'id': '10_sesiones',    'titulo': '10 sesiones',       'desc': 'La disciplina habla',        'color': '#60a5fa'})
    if total_sesiones >= 30:  logros.append({'id': '30_sesiones',    'titulo': '30 sesiones',       'desc': 'Un mes de consistencia',     'color': '#a78bfa'})
    if kg_perdidos >= 1:      logros.append({'id': '1kg_perdido',    'titulo': '-1 kg',             'desc': 'Primer kilogramo perdido',   'color': '#4ade80'})
    if kg_perdidos >= 5:      logros.append({'id': '5kg_perdidos',   'titulo': '-5 kg',             'desc': 'Transformacion en progreso', 'color': '#f97316'})
    if kg_ganados  >= 2:      logros.append({'id': '2kg_ganados',    'titulo': '+2 kg musculo',     'desc': 'El bulking va bien',         'color': '#60a5fa'})
    if total_pesos >= 7:      logros.append({'id': 'semana_pesaje',  'titulo': 'Semana de pesaje',  'desc': '7 registros de peso',        'color': '#fbbf24'})
    if score >= 80:           logros.append({'id': 'score_alto',     'titulo': 'Semana perfecta',   'desc': 'Score mayor a 80',           'color': '#4ade80'})

    return Response({
        'dias':             dias,
        'semana_actual':    semana_actual,
        'semana_anterior':  semana_anterior,
        'pesos':            pesos,
        'proyeccion':       proyeccion,
        'score_semanal':    score,
        'desglose_score': {
            'dias_gym':      dias_gym,
            'dias_cal':      dias_cal,
            'dias_activos':  dias_activos,
            'dias_planeados': dias_planeados,
            'dias_transcurridos': hoy.weekday() + 1,
            'pct_gym':       pct_gym,
            'pct_cal':       pct_cal,
            'pct_constancia': pct_constancia,
        },
        'racha_gym':        racha_gym,
        'racha_comida':     racha_comida,
        'logros':           logros,
        'metas': {
            'calorias': user.meta_calorias,
            'proteina': user.meta_proteina,
            'carbos':   user.meta_carbos,
            'grasas':   user.meta_grasas,
        },
        'objetivo':         user.objetivo,
        'peso_objetivo':    user.peso_objetivo_kg,
        'calidad':          calidad.tendencia(user, hoy),
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def historial_ejercicios(request):
    from collections import defaultdict
    user = request.user

    logs = (
        EjercicioLog.objects
        .filter(sesion__usuario=user, peso_kg__isnull=False)
        .select_related('sesion')
        .only('nombre', 'musculo', 'reps', 'series', 'peso_kg', 'sesion__fecha')   # sin el detalle por serie
        .order_by('sesion__fecha')
    )

    por_ejercicio = defaultdict(lambda: {'musculo': '', 'registros': []})
    for log in logs:
        entry = por_ejercicio[log.nombre]
        entry['registros'].append({
            'fecha':   log.sesion.fecha.isoformat(),
            'peso_kg': log.peso_kg,
            'reps':    log.reps,
            'series':  log.series,
        })
        if log.musculo and not entry['musculo']:
            entry['musculo'] = log.musculo

    resultado = [
        {'nombre': nombre, 'musculo': data['musculo'], 'registros': data['registros']}
        for nombre, data in sorted(
            por_ejercicio.items(),
            key=lambda x: len(x[1]['registros']),
            reverse=True
        )
    ]

    return Response(resultado)


# ── Ejercicios personalizados del pool ──────────────────────────────────────

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def ejercicios_personalizados(request):
    """
    GET: lista los ejercicios personalizados del usuario.
    POST: crea uno nuevo.
         Body: { nombre, musculo, series, reps, peso, color }
    """
    if request.method == 'GET':
        ejercicios = EjercicioPersonalizado.objects.filter(usuario=request.user)
        data = [
            {
                'nombre': e.nombre, 'musculo': e.musculo,
                'series': e.series, 'reps': e.reps, 'peso': e.peso,
                'color': e.color, 'custom': True,
            }
            for e in ejercicios
        ]
        return Response(data)

    nombre = request.data.get('nombre', '').strip()
    if not nombre:
        return Response({'error': 'Se requiere nombre'}, status=status.HTTP_400_BAD_REQUEST)

    series, error = _numero(request.data.get('series', 3), 1, 50, entero=True)
    if error:
        return Response({'error': f'series {error}'}, status=status.HTTP_400_BAD_REQUEST)
    color = str(request.data.get('color') or '#4ade80')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
        return Response({'error': 'color debe ser hexadecimal (#rrggbb)'}, status=status.HTTP_400_BAD_REQUEST)

    ejercicio = EjercicioPersonalizado.objects.create(
        usuario=request.user,
        nombre=nombre[:200],
        musculo=str(request.data.get('musculo') or 'Personalizado')[:100],
        series=series,
        reps=str(request.data.get('reps') or '10')[:50],
        peso=str(request.data.get('peso') or '—')[:50],
        color=color,
    )
    return Response({
        'nombre': ejercicio.nombre, 'musculo': ejercicio.musculo,
        'series': ejercicio.series, 'reps': ejercicio.reps, 'peso': ejercicio.peso,
        'color': ejercicio.color, 'custom': True,
    }, status=status.HTTP_201_CREATED)

# ──────────────────────────────────────────────
#  AGUA
# ──────────────────────────────────────────────

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def agua(request):
    hoy  = timezone.localdate()
    user = request.user

    fecha = estadisticas.parsear_fecha(
        request.query_params.get('fecha') if request.method == 'GET' else request.data.get('fecha'), hoy)
    if fecha is None:
        return Response({'error': 'Formato de fecha inválido (YYYY-MM-DD)'}, status=400)

    if request.method == 'GET':
        registros = RegistroAgua.objects.filter(usuario=user, fecha=fecha)
        total_ml  = registros.aggregate(total=models.Sum('cantidad_ml'))['total'] or 0
        return Response({
            'fecha':    fecha.isoformat(),
            'total_ml': total_ml,
            'meta_ml':  user.meta_agua_ml(),
            'registros': [{'id': r.id, 'cantidad_ml': r.cantidad_ml} for r in registros],
        })

    cantidad_ml, error = _numero(request.data.get('cantidad_ml'), 1, 5000, entero=True)
    if error:
        return Response({'error': f'cantidad_ml {error}'}, status=400)

    registro = RegistroAgua.objects.create(usuario=user, fecha=fecha, cantidad_ml=cantidad_ml)
    total_ml  = RegistroAgua.objects.filter(usuario=user, fecha=fecha).aggregate(
        total=models.Sum('cantidad_ml')
    )['total'] or 0
    return Response({'id': registro.id, 'cantidad_ml': registro.cantidad_ml, 'total_ml': total_ml}, status=201)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def agua_detalle(request, pk):
    try:
        registro = RegistroAgua.objects.get(pk=pk, usuario=request.user)
        registro.delete()
        return Response(status=204)
    except RegistroAgua.DoesNotExist:
        return Response(status=404)


# ──────────────────────────────────────────────
#  HEALTH CHECK (UptimeRobot)
# ──────────────────────────────────────────────

@api_view(['GET', 'HEAD'])
@permission_classes([AllowAny])
def health(request):
    return Response({'status': 'ok', 'service': 'nutrifit-api'})
