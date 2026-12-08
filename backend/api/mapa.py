"""Series por músculo: lo que pinta el mapa muscular.

Cada serie hecha suma 1 a los músculos principales del ejercicio y ½ a los
secundarios, la forma habitual de contar volumen. La meta orientativa es unas
10 series por músculo a la semana (Schoenfeld y col., 2017). El frontend hace
la misma cuenta en lib/catalogo.js (seriesPorMusculo) para pintar al instante
lo que se va marcando; si cambia la regla, cambia en los dos lados.

Los músculos de cada registro salen del catálogo (EjercicioLog.catalogo) o, si
es un ejercicio propio, de los que tiene el registro (Bruce) o la biblioteca de la persona.
"""
from collections import defaultdict

from . import catalogo
from .models import EjercicioLog, EjercicioPersonalizado

META_SEMANAL = 10


def _series(log):
    return len(log.series_detalle) if log.series_detalle else max(log.series or 0, 0)


def series_por_musculo(user, desde, hasta):
    """{'musculos': {clave: series}, 'cardio': sesiones de cardio} entre dos fechas (incluidas)."""
    logs = (EjercicioLog.objects
            .filter(sesion__usuario=user, sesion__fecha__range=[desde, hasta])
            .only('nombre', 'catalogo', 'musculos', 'series', 'series_detalle'))
    propios = None   # la biblioteca solo se lee si hay registros sin enlace
    totales, cardio = defaultdict(float), 0
    for log in logs:
        enlace, musculos = log.catalogo, log.musculos or None
        if not enlace and not musculos:
            if propios is None:
                propios = {e.nombre.lower(): e for e in
                           EjercicioPersonalizado.objects.filter(usuario=user).only('nombre', 'catalogo', 'musculos')}
            p = propios.get(log.nombre.lower())
            if p:
                enlace, musculos = p.catalogo, p.musculos
        if catalogo.grupo_de(enlace, musculos) == 'Cardio':
            cardio += 1
            continue
        m = catalogo.musculos_de(enlace, musculos)
        n = _series(log)
        for clave in m['primarios']:
            totales[clave] += n
        for clave in m['secundarios']:
            totales[clave] += n / 2
    return {'musculos': {k: round(v, 1) for k, v in totales.items() if v}, 'cardio': cardio}


def texto_mapa(datos, dias):
    """Una línea para Bruce: lo trabajado y lo que falta, sin inventar."""
    musculos = datos['musculos']
    if not musculos and not datos['cardio']:
        return f'• Mapa muscular (últimos {dias} días): no registró ejercicios.'
    orden = sorted(musculos.items(), key=lambda kv: -kv[1])
    hechos = ', '.join(f'{catalogo.MUSCULOS[k][0].lower()} {v:g}' for k, v in orden)
    faltan = [catalogo.MUSCULOS[k][0].lower() for k in catalogo.MUSCULOS if musculos.get(k, 0) < 1]
    partes = [f'• Mapa muscular (últimos {dias} días, series por músculo; meta orientativa ~{META_SEMANAL} por semana): '
              + (hechos or 'ninguna serie de fuerza')]
    if datos['cardio']:
        partes.append(f'{datos["cardio"]} ejercicios de cardio')
    if faltan:
        partes.append('sin trabajar: ' + ', '.join(faltan))
    return '. '.join(partes) + '.'
