"""Bruce registra en el gym lo que la persona hizo, contado (o fotografiado) en el chat.

Pensado para sesiones que cambian cada vez (terapia, clases): lo que se cuenta
queda como una "sesión a la medida" de ese día. La rutina de base no se toca,
salvo que la persona lo pida, y todo se puede deshacer desde la tarjeta del chat.
"""
import re
import unicodedata
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from . import catalogo
from .ejercicios import resolver_catalogo
from .models import EjercicioLog, EjercicioPersonalizado, Rutina, SesionGym, nuevo_uid
from .rutinas import foto_rutina

MAX_EJERCICIOS = 30
# Para que el mapa muscular cuente lo que se hizo aunque el nombre no esté en el catálogo
MUSCULOS_IA = ('Claves de texto de los 1-3 músculos que más trabaja, de esta lista: '
               + ', '.join(list(catalogo.MUSCULOS) + [catalogo.CARDIO])
               + '. Ej. ["cuadriceps", "gluteos"]. "cardio" solo para correr, bici, saltos continuos. Estiramientos y movilidad: null.')


def _claves(valor):
    """["cuadriceps", "gluteos"] o "cuadriceps, gluteos" → lista de textos."""
    if isinstance(valor, str):
        valor = re.split(r'[,;/|]+|\s+y\s+', valor)
    if not isinstance(valor, list):
        return []
    return [str(v).strip().lower().replace(' ', '_') for v in valor if isinstance(v, (str, int))][:8]

HERRAMIENTA = {'type': 'function', 'function': {
    'name': 'registrar_entreno',
    'description': ('Registra en su gym los ejercicios que YA hizo hoy (o ayer) en una de sus rutinas, cuando los cuenta, '
                    'los pega o vienen en una foto. Ese día queda con exactamente esa lista; su rutina de base no cambia. '
                    'Pasa todos los ejercicios que contó, con series, reps y peso tal como los dijo. No inventes los que no dijo.'),
    'parameters': {'type': 'object', 'properties': {
        'rutina': {'type': 'string', 'description': 'Nombre de la rutina como lo dice la persona, ej. "Terapia X-Move".'},
        'dia': {'type': 'string', 'enum': ['hoy', 'ayer']},
        'ejercicios': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'nombre': {'type': 'string'},
            # Tipos amplios a propósito: Groq rechaza la llamada entera si un valor no cuadra
            # (un peso null, series "3"); aquí se limpian igual
            'series': {'type': ['integer', 'string', 'null'], 'description': 'Número de series; 1 si no lo dijo.'},
            'reps': {'type': ['string', 'integer', 'null'], 'description': 'Repeticiones o tiempo, ej. "12", "10-12", "30 s". Vacío si no lo dijo.'},
            'peso_kg': {'type': ['number', 'string', 'null'], 'description': ('Kilos de ESE ejercicio. Si lo dijo en kg, déjalo igual (35 kg = 35). Solo si lo dijo en libras (lb), '
                                                                             'conviértelo: 1 lb = 0,4536 kg (35 lb = 15,9). null si fue sin peso.')},
            'notas': {'type': ['string', 'null'], 'description': 'Detalle útil que dijo (banda roja, velocidad, cada pierna…).'},
            # Dos campos planos y sin "items": con un objeto anidado el modelo se enreda
            'musculos': {'type': ['array', 'string', 'null'], 'description': MUSCULOS_IA},
            'musculos_secundarios': {'type': ['array', 'string', 'null'], 'description': 'Claves de los que ayudan (0-4), de la misma lista.'},
        }, 'required': ['nombre']}},
        'actualizar_base': {'type': ['boolean', 'null'], 'description': 'true SOLO si pidió explícitamente dejar esta lista como su rutina de base.'},
    }, 'required': ['rutina', 'dia', 'ejercicios']},
}}


def _clave(texto):
    """Para comparar nombres: sin tildes, mayúsculas ni signos ("Terapia X-Move" = "terapia xmove")."""
    t = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', t)


def buscar_rutina(user, nombre):
    """(rutina, error). Primero el nombre exacto; luego una que contenga lo dicho (o al revés)."""
    rutinas = list(Rutina.objects.filter(usuario=user).only('id', 'nombre', 'emoji', 'color', 'ejercicios'))
    buscada = _clave(nombre)
    if not rutinas:
        return None, 'No tiene rutinas creadas. Dile que la cree en Gym primero.'
    if buscada:
        exactas = [r for r in rutinas if _clave(r.nombre) == buscada]
        if len(exactas) == 1:
            return exactas[0], None
        parecidas = [r for r in rutinas if buscada in _clave(r.nombre) or (_clave(r.nombre) and _clave(r.nombre) in buscada)]
        if len(parecidas) == 1:
            return parecidas[0], None
        if len(parecidas) > 1:
            return None, f'Hay varias rutinas parecidas: {", ".join(r.nombre for r in parecidas)}. Pregúntale cuál.'
    return None, f'No encontré esa rutina. Sus rutinas son: {", ".join(r.nombre for r in rutinas)}. Pregúntale cuál fue.'


def _entero(valor, minimo, maximo, por_defecto):
    try:
        n = int(float(valor))
    except (TypeError, ValueError):
        return por_defecto
    return n if minimo <= n <= maximo else por_defecto


def _kilos(valor):
    try:
        n = round(float(valor), 2)
    except (TypeError, ValueError):
        return None
    return n if 0 < n <= 1000 else None


def _limpiar(lista):
    """Ejercicios válidos y sin repetir, tal como los dijo la persona."""
    limpios, vistos = [], set()
    for item in (lista if isinstance(lista, list) else [])[:MAX_EJERCICIOS]:
        if not isinstance(item, dict):
            continue
        nombre = ' '.join(str(item.get('nombre') or '').split())[:120]
        if not nombre or nombre.lower() in vistos:
            continue
        nombre = nombre[0].upper() + nombre[1:]   # "sentadilla búlgara" → "Sentadilla búlgara"
        vistos.add(nombre.lower())
        limpios.append({
            'nombre':  nombre,
            'series':  _entero(item.get('series'), 1, 20, 1),
            'reps':    ' '.join(str(item.get('reps') or '').split())[:30] or '—',
            'peso_kg': _kilos(item.get('peso_kg')),
            'notas':   ' '.join(str(item.get('notas') or '').split())[:200],
            'musculos': catalogo.limpiar_musculos({'primarios': _claves(item.get('musculos')),
                                                   'secundarios': _claves(item.get('musculos_secundarios'))}) or {},
        })
    return limpios


def _estado(sesion):
    """Foto de la sesión para poder deshacer (None si no existía)."""
    if sesion is None:
        return None
    return {
        'rutina_snapshot': sesion.rutina_snapshot, 'completada': sesion.completada, 'notas': sesion.notas,
        'logs': [{
            'nombre': e.nombre, 'musculo': e.musculo, 'series': e.series, 'reps': e.reps, 'peso_kg': e.peso_kg,
            'notas': e.notas, 'completado': e.completado, 'series_detalle': e.series_detalle,
            'ejercicio_uid': e.ejercicio_uid, 'catalogo': e.catalogo, 'musculos': e.musculos,
        } for e in sesion.ejercicios.all()],
    }


def registrar(user, args):
    """La herramienta. Devuelve (resultado para la IA, acción para la app o None)."""
    rutina, error = buscar_rutina(user, args.get('rutina'))
    if error:
        return {'error': error}, None
    ejercicios = _limpiar(args.get('ejercicios'))
    if not ejercicios:
        return {'error': 'No llegó ningún ejercicio. Pídele que te diga qué hizo.'}, None

    hoy = timezone.localdate()
    dia = 'ayer' if args.get('dia') == 'ayer' else 'hoy'
    fecha = hoy - timedelta(days=1) if dia == 'ayer' else hoy

    # Músculo, color y enlace al catálogo: primero su biblioteca, luego un parecido seguro
    # y, si no hay ninguno, los músculos que dijo la IA
    nombres = [e['nombre'] for e in ejercicios]
    enlaces = resolver_catalogo(user, nombres)
    biblioteca = {
        b.nombre.lower(): b for b in EjercicioPersonalizado.objects.filter(usuario=user, nombre__in=nombres)
    }
    lista, logs = [], []
    for e in ejercicios:
        propio = biblioteca.get(e['nombre'].lower())
        enlace = enlaces.get(e['nombre'].lower(), '')
        musculos = {} if (enlace or (propio and propio.musculos)) else e['musculos']
        musculo = ((propio.musculo if propio else '') or catalogo.grupo_de(enlace, musculos) or 'Personalizado')
        uid = nuevo_uid()
        peso = e['peso_kg']
        lista.append({
            'uid': uid, 'nombre': e['nombre'], 'musculo': musculo, 'series': e['series'], 'reps': e['reps'],
            'peso': (str(peso).rstrip('0').rstrip('.') if peso else '—'), 'custom': propio is None,
            **({'catalogo': enlace} if enlace else {}), **({'musculos': musculos} if musculos else {}),
            **({'color': propio.color} if propio and propio.color else {}),
        })
        # Solo repeticiones de verdad ("12", "10-12"); un tiempo ("30 s") no se cuenta como reps
        numero = re.fullmatch(r'(\d+)(?:\s*-\s*\d+)?', e['reps'])
        reps_num = _entero(numero.group(1), 1, 500, None) if numero else None
        detalle = [{'reps': reps_num, 'peso_kg': peso} for _ in range(e['series'])] if (reps_num or peso) else []
        logs.append(EjercicioLog(
            nombre=e['nombre'], musculo=musculo, series=e['series'], reps=e['reps'], peso_kg=peso,
            notas=e['notas'], completado=True, series_detalle=detalle, ejercicio_uid=uid, catalogo=enlace,
            musculos=musculos,
        ))

    base = bool(args.get('actualizar_base'))
    with transaction.atomic():
        anterior = (SesionGym.objects.select_for_update()
                    .filter(usuario=user, fecha=fecha, rutina_ref=rutina).prefetch_related('ejercicios').first())
        antes = _estado(anterior)
        antes_base = None
        if base:
            antes_base = rutina.ejercicios
            rutina.ejercicios = [dict(x) for x in lista]
            rutina.save(update_fields=['ejercicios', 'actualizado'])
        sesion, _ = SesionGym.objects.update_or_create(
            usuario=user, fecha=fecha, rutina_ref=rutina,
            defaults={'rutina': 'A', 'completada': True,
                      'rutina_snapshot': {**foto_rutina(rutina), 'ejercicios': lista, 'medida': True}},
        )
        sesion.ejercicios.all().delete()
        for log in logs:
            log.sesion = sesion
        EjercicioLog.objects.bulk_create(logs)

    resumen = [{k: e[k] for k in ('nombre', 'series', 'reps', 'peso_kg')} for e in ejercicios]
    return {'ok': True, 'rutina': rutina.nombre, 'dia': dia, 'ejercicios': len(ejercicios),
            'nota': 'Ya aparece en su Gym. No enumeres los ejercicios: los ve en una tarjeta debajo de tu mensaje.'}, {
        'tipo': 'entreno_registrado', 'sesion': sesion.id, 'rutina_id': rutina.id, 'rutina': rutina.nombre,
        'emoji': rutina.emoji, 'color': rutina.color, 'dia': dia, 'fecha': fecha.isoformat(),
        'ejercicios': resumen, 'base': base, 'antes': antes, 'antes_base': antes_base,
    }


def deshacer(user, accion):
    """Devuelve la sesión (y la rutina de base, si se cambió) a como estaba. False si ya no se puede."""
    rutina = Rutina.objects.filter(pk=accion.get('rutina_id'), usuario=user).first()
    try:
        fecha = date.fromisoformat(accion['fecha'])
    except (KeyError, TypeError, ValueError):
        return False
    with transaction.atomic():
        sesion = SesionGym.objects.select_for_update().filter(usuario=user, fecha=fecha, rutina_ref=rutina).first()
        if rutina is None or sesion is None:
            return False
        antes = accion.get('antes')
        if antes is None:
            sesion.delete()
        else:
            sesion.rutina_snapshot = antes.get('rutina_snapshot') or {}
            sesion.completada = bool(antes.get('completada'))
            sesion.notas = antes.get('notas') or ''
            sesion.save(update_fields=['rutina_snapshot', 'completada', 'notas'])
            sesion.ejercicios.all().delete()
            EjercicioLog.objects.bulk_create([EjercicioLog(sesion=sesion, **log) for log in antes.get('logs') or []])
        if accion.get('base') and isinstance(accion.get('antes_base'), list):
            rutina.ejercicios = accion['antes_base']
            rutina.save(update_fields=['ejercicios', 'actualizado'])
    return True
