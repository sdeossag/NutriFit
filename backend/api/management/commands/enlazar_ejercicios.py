"""Enlaza las bibliotecas que ya existen con el catálogo común de ejercicios.

Sin opciones solo muestra el reporte: no cambia nada.

    python manage.py enlazar_ejercicios
    python manage.py enlazar_ejercicios --ia --plan /tmp/enlaces.json   # + IA para lo que falte, guarda el plan
    python manage.py enlazar_ejercicios --aplicar --plan /tmp/enlaces.json

Orden: nombre igual a uno del catálogo → nombre parecido (seguro) → IA (con
--ia). Lo que no se enlaza queda como ejercicio propio, con los músculos que
diga la IA. Al aplicar también se enlaza el historial (EjercicioLog.catalogo).
Se puede correr varias veces: solo toca lo que aún no está decidido.
"""
import json

from django.core.management.base import BaseCommand
from django.db import transaction

from api import catalogo
from api.ejercicios import _propagar, resolver_catalogo
from api.models import EjercicioLog, EjercicioPersonalizado

LOTE_IA = 25


def _pendientes():
    """Ejercicios de biblioteca sin enlace ni músculos propios."""
    return [e for e in EjercicioPersonalizado.objects.select_related('usuario').order_by('usuario_id', 'nombre')
            if not e.catalogo and not catalogo.limpiar_musculos(e.musculos)]


def _pedir_ia(nombres):
    """{nombre: {catalogo, primarios, secundarios}} para una lista de nombres."""
    from django.conf import settings
    from api.views import _extraer_json, _groq_chat
    lista = '\n'.join(f'{e["id"]}: {e["nombre"]}' for e in catalogo.EJERCICIOS.values())
    preguntas = '\n'.join(f'{i}. "{n}"' for i, n in enumerate(nombres, 1))
    prompt = (
        'Eres entrenador personal. Para cada ejercicio escrito por una persona, di a cuál del catálogo corresponde.\n'
        'Solo si es el mismo ejercicio (mismo movimiento y equipo; el agarre cuenta). Si ninguno lo es, '
        '"catalogo": null y di qué músculos trabaja.\n\n'
        f'CATÁLOGO (id: nombre):\n{lista}\n\n'
        f'CLAVES DE MÚSCULOS: {", ".join([*catalogo.MUSCULOS, catalogo.CARDIO])}\n\n'
        f'EJERCICIOS:\n{preguntas}\n\n'
        'Responde solo JSON: {"resultados": [{"n": 1, "catalogo": "id o null", "primarios": [], "secundarios": []}]}'
    )
    datos = _extraer_json(_groq_chat({
        'model': settings.GROQ_MODEL_TEXTO,
        'messages': [{'role': 'user', 'content': prompt}],
        'max_tokens': 4000, 'temperature': 0.1, 'reasoning_effort': 'low',
        'response_format': {'type': 'json_object'},
    }, timeout=90))
    salida = {}
    for r in datos.get('resultados') or []:
        try:
            nombre = nombres[int(r.get('n')) - 1]
        except (TypeError, ValueError, IndexError):
            continue
        enlace = str(r.get('catalogo') or '')
        salida[nombre] = {
            'catalogo': enlace if enlace in catalogo.EJERCICIOS else '',
            'musculos': catalogo.limpiar_musculos(r) or {},
        }
    return salida


class Command(BaseCommand):
    help = 'Enlaza las bibliotecas de ejercicios con el catálogo común (sin --aplicar solo muestra el reporte)'

    def add_arguments(self, parser):
        parser.add_argument('--ia', action='store_true', help='Pedir a la IA lo que no se enlace por nombre')
        parser.add_argument('--plan', help='Archivo JSON: se escribe en el reporte y se lee al aplicar')
        parser.add_argument('--aplicar', action='store_true', help='Guardar los cambios')

    def handle(self, *args, ia=False, plan=None, aplicar=False, **opciones):
        if aplicar and plan and not ia:
            with open(plan, encoding='utf-8') as f:
                decisiones = {int(k): v for k, v in json.load(f).items()}
            self.stdout.write(f'Plan leído de {plan}: {len(decisiones)} ejercicios')
        else:
            decisiones = self._decidir(ia)
            if plan:
                with open(plan, 'w', encoding='utf-8') as f:
                    json.dump(decisiones, f, ensure_ascii=False, indent=1)
                self.stdout.write(f'Plan guardado en {plan}')

        if aplicar:
            self._aplicar(decisiones)
        else:
            self.stdout.write('\nNo se cambió nada. Para guardar: --aplicar (con --plan para usar este mismo plan).')

    # ── Decidir ──
    def _decidir(self, ia):
        pendientes = _pendientes()
        decisiones, sin_decidir = {}, []
        for e in pendientes:
            enlace, confianza = catalogo.buscar(e.nombre)
            if confianza >= catalogo.SEGURO:
                decisiones[e.id] = {'catalogo': enlace, 'musculos': {}, 'origen': 'nombre' if confianza == 1 else 'parecido'}
            else:
                sin_decidir.append(e)

        if ia and sin_decidir:
            nombres = sorted({e.nombre for e in sin_decidir})
            respuestas = {}
            for i in range(0, len(nombres), LOTE_IA):
                respuestas.update(_pedir_ia(nombres[i:i + LOTE_IA]))
            for e in sin_decidir:
                r = respuestas.get(e.nombre)
                if r and (r['catalogo'] or r['musculos']):
                    decisiones[e.id] = {**r, 'origen': 'ia'}

        self._reporte(pendientes, decisiones)
        return decisiones

    def _reporte(self, pendientes, decisiones):
        total = EjercicioPersonalizado.objects.count()
        self.stdout.write(f'Bibliotecas: {total} ejercicios, {len(pendientes)} sin enlazar\n')
        usuario = None
        for e in pendientes:
            if e.usuario_id != usuario:
                usuario = e.usuario_id
                self.stdout.write(f'\nUsuario {usuario} ({e.usuario.first_name or "sin nombre"}):')
            d = decisiones.get(e.id)
            if not d:
                sugerencia, confianza = catalogo.buscar(e.nombre)
                pista = f'  (¿{catalogo.EJERCICIOS[sugerencia]["nombre"]}? {confianza})' if confianza >= catalogo.POSIBLE else ''
                self.stdout.write(f'  ✗ {e.nombre} → queda propio, sin músculos{pista}')
            elif d['catalogo']:
                self.stdout.write(f'  ✓ {e.nombre} → {catalogo.EJERCICIOS[d["catalogo"]]["nombre"]} [{d["origen"]}]')
            else:
                musculos = ', '.join(catalogo.nombres_musculos(d['musculos']['primarios']))
                extra = catalogo.nombres_musculos(d['musculos'].get('secundarios', []))
                self.stdout.write(f'  ◦ {e.nombre} → propio: {musculos}' + (f' (+ {", ".join(extra)})' if extra else '') + f' [{d["origen"]}]')

    # ── Aplicar ──
    def _aplicar(self, decisiones):
        enlazados = propios = 0
        with transaction.atomic():
            for e in EjercicioPersonalizado.objects.filter(id__in=decisiones.keys()).select_related('usuario'):
                d = decisiones[e.id]
                if e.catalogo or catalogo.limpiar_musculos(e.musculos):
                    continue   # alguien lo decidió mientras tanto: se respeta
                enlace = d.get('catalogo') if d.get('catalogo') in catalogo.EJERCICIOS else ''
                musculos = {} if enlace else (catalogo.limpiar_musculos(d.get('musculos')) or {})
                if not enlace and not musculos:
                    continue
                anterior = {k: getattr(e, k) for k in ('nombre', 'musculo', 'series', 'reps', 'peso', 'color', 'catalogo')}
                e.catalogo, e.musculos = enlace, musculos
                e.musculo = catalogo.grupo_de(enlace, musculos) or e.musculo
                e.save(update_fields=['catalogo', 'musculos', 'musculo'])
                _propagar(e.usuario, anterior, e)
                enlazados += bool(enlace)
                propios += not enlace

            # El historial: cada registro sin enlace toma el de su ejercicio
            historial = 0
            sin_enlace = EjercicioLog.objects.filter(catalogo='').select_related('sesion__usuario')
            por_usuario = {}
            for log in sin_enlace:
                if log.sesion.usuario_id:
                    por_usuario.setdefault(log.sesion.usuario, set()).add(log.nombre)
            for user, nombres in por_usuario.items():
                for nombre, enlace in resolver_catalogo(user, nombres).items():
                    if enlace:
                        historial += sin_enlace.filter(sesion__usuario=user, nombre__iexact=nombre).update(catalogo=enlace)
        self.stdout.write(self.style.SUCCESS(
            f'Listo: {enlazados} enlazados al catálogo, {propios} propios con músculos, {historial} registros del historial enlazados.'))
