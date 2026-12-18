"""Calidad nutricional: más allá de cuántas calorías, qué tan nutritivo es lo que se come.

El puntaje (0-100) mide la *densidad*: cuánta fibra, fruta y verdura, azúcar,
sodio, grasa saturada y ultraprocesados hay por cada caloría comida. Así a las
9 a. m., con solo el desayuno, ya dice algo útil, en vez de castigar por lo que
todavía no se ha comido. Las barras de la app muestran aparte los totales del
día contra las metas diarias.

Metas: OMS y Guías Alimentarias para Colombia (ICBF).
"""
import re

from .models import CAMPOS_CALIDAD

# Topes de lo que aceptamos de la IA: lo que pase de aquí es un error del modelo
TOPES = {'fibra': 200, 'azucar': 500, 'sodio': 20000, 'grasa_sat': 300, 'frutas_verduras': 20}
SELLOS = ('azucares', 'sodio', 'grasas_saturadas', 'grasas_trans', 'edulcorantes')

NIVELES = ((85, 'excelente', 'Excelente'), (70, 'buena', 'Buena'), (50, 'regular', 'Regular'), (0, 'por_mejorar', 'Por mejorar'))


def kcal_por_macros(proteina, carbos, grasas):
    """Calorías que dan los macros (Atwater: 4, 4 y 9 kcal por gramo)."""
    return round(4 * (proteina or 0) + 4 * (carbos or 0) + 9 * (grasas or 0))


def kcal_cuadran(calorias, proteina, carbos, grasas):
    """Si las calorías se parecen a las de los macros. Margen del 20 % y al menos
    30 kcal, para que el redondeo de algo pequeño (una galleta) no cuente."""
    esperado = kcal_por_macros(proteina, carbos, grasas)
    if not esperado:
        return True
    return abs((calorias or 0) - esperado) <= max(0.2 * esperado, 30)


def _num(valor, tope, decimales=1):
    """Número dentro de [0, tope] o None si no se puede leer."""
    if valor is None or isinstance(valor, bool):
        return None
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    if n != n or n < 0:   # NaN o negativo
        return None
    return round(min(n, tope), decimales)


def _procesamiento(valor):
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return None
    return n if n in (1, 2, 3) else None


def limpiar_alimento(a):
    """Un alimento de la foto con solo los campos esperados y números sanos."""
    return {
        'nombre':   str(a.get('nombre') or '')[:120],
        'ref':      a.get('ref') if a.get('de_tabla') else None,
        'de_tabla': bool(a.get('de_tabla')),
        'cantidad': str(a.get('cantidad') or '')[:80],
        'gramos':   _num(a.get('gramos'), 5000, 0),
        'calorias': _num(a.get('calorias'), 5000, 0) or 0,
        'proteina': _num(a.get('proteina'), 500) or 0,
        'carbos':   _num(a.get('carbos'), 500) or 0,
        'grasas':   _num(a.get('grasas'), 500) or 0,
        **{c: _num(a.get(c), TOPES[c]) for c in CAMPOS_CALIDAD},
        'procesamiento': _procesamiento(a.get('procesamiento')),
    }


def sumar_nutrientes(alimentos):
    """Totales de calidad de una foto. Un nutriente que la IA no dio en ningún
    alimento queda en None (sin dato), no en 0."""
    limpios = [limpiar_alimento(a) for a in alimentos]
    total = {}
    for c in CAMPOS_CALIDAD:
        valores = [a[c] for a in limpios if a[c] is not None]
        total[c] = round(min(sum(valores), TOPES[c]), 1) if valores else None
    con_proc = [a for a in limpios if a['procesamiento']]
    peso = sum(a['calorias'] for a in con_proc)
    if peso > 0:
        total['procesamiento'] = round(sum(a['procesamiento'] * a['calorias'] for a in con_proc) / peso)
    else:
        total['procesamiento'] = max((a['procesamiento'] for a in con_proc), default=None)
    return total


def limpiar_etiqueta(data, fuente):
    """La respuesta de la IA para una etiqueta, validada campo por campo."""
    if not isinstance(data, dict):
        data = {}
    sellos = data.get('sellos') if isinstance(data.get('sellos'), list) else []
    confianza = data.get('confianza') if data.get('confianza') in ('alta', 'media', 'baja') else 'media'
    return {
        'nombre':      str(data.get('nombre') or 'Producto')[:200],
        'descripcion': str(data.get('descripcion') or '')[:300],
        'calorias':    round(_num(data.get('calorias'), 5000, 0) or 0),
        'proteina':    _num(data.get('proteina'), 500) or 0,
        'carbos':      _num(data.get('carbos'), 500) or 0,
        'grasas':      _num(data.get('grasas'), 500) or 0,
        **{c: _num(data.get(c), TOPES[c]) for c in CAMPOS_CALIDAD if c != 'frutas_verduras'},
        'frutas_verduras': None,
        'procesamiento': _procesamiento(data.get('procesamiento')),
        'sellos':      [s for s in SELLOS if s in sellos],
        'confianza':   confianza,
        'fuente':      fuente,
    }


# ── Puntaje del día ───────────────────────────────────────────────────────

def _lineal(x, lleno, cero):
    """1 si x ≤ lleno, 0 si x ≥ cero, recta en medio (para límites)."""
    if x <= lleno:
        return 1.0
    if x >= cero:
        return 0.0
    return (cero - x) / (cero - lleno)


def metas_calidad(user):
    """Metas diarias según calorías y condiciones de salud del perfil."""
    kcal = user.meta_calorias or 2000
    texto = (getattr(user, 'lesiones', '') or '').lower()
    hipertension = bool(re.search(r'hipertensi|presi[oó]n alta|tensi[oó]n alta', texto))
    glucosa = bool(re.search(r'diabet|prediabet|resistencia a la insulina|glucosa alta|az[uú]car alta', texto))
    return {
        'kcal':            kcal,
        'fibra':           max(25, round(14 * kcal / 1000)),
        'frutas_verduras': 5,
        # OMS: azúcar añadido < 10 % de las calorías (ideal < 5 %)
        'azucar':          round(kcal * (0.05 if glucosa else 0.10) / 4),
        'sodio':           1500 if hipertension else 2000,
        'grasa_sat':       round(kcal * 0.10 / 9),
        'hipertension':    hipertension,
        'glucosa':         glucosa,
    }


COMPONENTES = (
    # clave, nombre, puntos máximos, unidad, tipo
    ('frutas_verduras', 'Frutas y verduras', 25, 'porc.', 'meta'),
    ('fibra',           'Fibra',             20, 'g',     'meta'),
    ('azucar',          'Azúcar añadido',    15, 'g',     'limite'),
    ('sodio',           'Sodio',             15, 'mg',    'limite'),
    ('grasa_sat',       'Grasa saturada',    10, 'g',     'limite'),
    ('ultraprocesados', 'Ultraprocesados',   15, '%',     'limite'),
)

MEJORA = {
    'frutas_verduras': 'Suma fruta o verdura en tu próxima comida: llevas {valor:g} de {meta} porciones.',
    'fibra':           'Para más fibra: fríjoles, lentejas, avena, fruta con cáscara o pan integral.',
    'azucar':          'El azúcar añadido va alto ({valor:g} g). Cambia la bebida dulce por agua o café sin azúcar.',
    'sodio':           'Hoy va alto en sodio ({valor_mil} mg). En la próxima comida, menos embutidos, salsas y paquetes.',
    'grasa_sat':       'Mucha grasa saturada: prefiere pollo, pescado, huevo o fríjoles a embutidos y fritos.',
    'ultraprocesados': 'Buena parte de lo que comiste es ultraprocesado. Que la próxima comida sea casera.',
}
FUERTE = {
    'frutas_verduras': 'Vas muy bien en frutas y verduras.',
    'fibra':           'Buena fibra en lo que has comido.',
    'azucar':          'Poco azúcar añadido. Bien ahí.',
    'sodio':           'El sodio va controlado.',
    'grasa_sat':       'Grasa saturada en buen nivel.',
    'ultraprocesados': 'Casi todo lo que comiste es comida real.',
}


def calidad_dia(comidas, user):
    """Puntaje y detalle de calidad de una lista de comidas de un día."""
    metas = metas_calidad(user)
    kcal_meta = metas['kcal']
    kcal_total = sum(c.calorias for c in comidas)
    vacio = {
        'puntaje': None, 'nivel': None, 'nivel_texto': None, 'cobertura': 0,
        'mejora': None, 'fuerte': None, 'componentes': [], 'metas': {k: metas[k] for k in ('fibra', 'frutas_verduras', 'azucar', 'sodio', 'grasa_sat')},
        'hay_comidas': bool(comidas),
    }
    if kcal_total <= 0:
        return vacio

    def datos(campo):
        con = [c for c in comidas if getattr(c, campo) is not None]
        return sum(getattr(c, campo) for c in con), sum(c.calorias for c in con)

    componentes = []
    kcal_con_datos = 0
    for clave, nombre, maximo, unidad, tipo in COMPONENTES:
        if clave == 'ultraprocesados':
            con = [c for c in comidas if c.procesamiento]
            kcal_k = sum(c.calorias for c in con)
            ultra = sum(c.calorias for c in con if c.procesamiento == 3)
            valor = round(100 * ultra / kcal_k) if kcal_k else None
            meta = 10
            fraccion = _lineal(valor / 100, 0.10, 0.60) if kcal_k else None
            proyeccion = pct_kcal = None
        else:
            total, kcal_k = datos(clave)
            valor = round(total, 1) if kcal_k else None
            meta = metas[clave]
            fraccion = proyeccion = pct_kcal = None
            if kcal_k:
                densidad = total / kcal_k * kcal_meta   # lo que comerías en el día a este ritmo
                proyeccion = round(densidad, 1)
                if clave in ('azucar', 'grasa_sat'):
                    pct_kcal = round(100 * total * (4 if clave == 'azucar' else 9) / kcal_k)
                if clave in ('frutas_verduras', 'fibra'):
                    fraccion = min(densidad / meta, 1.0)
                elif clave == 'azucar':
                    pct = total * 4 / kcal_k
                    fraccion = _lineal(pct, 0.05, 0.10 if metas['glucosa'] else 0.15)
                elif clave == 'sodio':
                    fraccion = _lineal(densidad, meta, meta * 1.75)
                else:   # grasa saturada
                    pct = total * 9 / kcal_k
                    fraccion = _lineal(pct, 0.10, 0.20)
        kcal_con_datos = max(kcal_con_datos, kcal_k)
        componentes.append({
            'clave': clave, 'nombre': nombre, 'tipo': tipo, 'unidad': unidad,
            'valor': valor, 'meta': meta, 'max': maximo,
            # Para explicar el puntaje: a qué llegaría el día a este ritmo y,
            # en azúcar y grasa saturada, qué % de las calorías son
            'proyeccion': proyeccion, 'pct_kcal': pct_kcal,
            'puntos': None if fraccion is None else round(maximo * fraccion, 1),
            'sin_dato': fraccion is None,
        })

    validos = [c for c in componentes if not c['sin_dato']]
    if not validos:
        return {**vacio, 'componentes': componentes}

    puntaje = round(100 * sum(c['puntos'] for c in validos) / sum(c['max'] for c in validos))
    nivel = next(n for n in NIVELES if puntaje >= n[0])

    # Lo que más puntos le quita, y lo mejor del día (en tono positivo)
    peor = max(validos, key=lambda c: c['max'] - c['puntos'])
    mejora = None
    if peor['max'] - peor['puntos'] >= peor['max'] * 0.3:
        valor = peor['valor'] or 0
        mejora = MEJORA[peor['clave']].format(valor=valor, meta=peor['meta'], valor_mil=f'{round(valor):,}'.replace(',', '.'))
    buenos = [c for c in validos if c['puntos'] >= c['max'] * 0.95]
    fuerte = FUERTE[max(buenos, key=lambda c: c['max'])['clave']] if buenos else None

    return {
        'puntaje': puntaje, 'nivel': nivel[1], 'nivel_texto': nivel[2],
        'cobertura': round(min(kcal_con_datos / kcal_total, 1), 2),
        'mejora': mejora, 'fuerte': fuerte,
        'componentes': componentes,
        'metas': vacio['metas'],
        'hay_comidas': True,
    }


# ── Para Bruce: plan, chat y resumen semanal ──────────────────────────────

def limpiar_calidad(d):
    """Solo los campos de calidad de lo que mande la IA (plan o chat), validados."""
    d = d if isinstance(d, dict) else {}
    return {**{c: _num(d.get(c), TOPES[c]) for c in CAMPOS_CALIDAD},
            'procesamiento': _procesamiento(d.get('procesamiento'))}


def escalar(datos, factor):
    """Calidad de una porción distinta (foto, porciones). El procesamiento no cambia."""
    factor = max(float(factor or 0), 0)
    salida = {c: (None if datos.get(c) is None else round(min(datos[c] * factor, TOPES[c]), 1)) for c in CAMPOS_CALIDAD}
    salida['procesamiento'] = _procesamiento(datos.get('procesamiento'))
    return salida


def _mil(n):
    return f'{round(n):,}'.replace(',', '.')


def texto_dia(cal):
    """La calidad de hoy en pocas líneas para el prompt de Bruce (números ya calculados)."""
    if cal['puntaje'] is None:
        if cal['hay_comidas']:
            return 'CALIDAD HOY: sin datos (lo registrado no trae fibra, azúcar ni sodio). No inventes la calidad.'
        return 'CALIDAD HOY: todavía no ha comido nada registrado.'
    partes = []
    for c in cal['componentes']:
        if c['sin_dato']:
            continue
        if c['clave'] == 'ultraprocesados':
            partes.append(f"ultraprocesados {c['valor']} % de las calorías (ideal menos de 10 %)")
        elif c['tipo'] == 'meta':
            partes.append(f"{c['nombre'].lower()} {c['valor']:g} de {c['meta']} {c['unidad']}")
        else:
            valor = _mil(c['valor']) if c['clave'] == 'sodio' else f"{c['valor']:g}"
            partes.append(f"{c['nombre'].lower()} {valor} {c['unidad']} (máx. {_mil(c['meta']) if c['clave'] == 'sodio' else c['meta']})")
    lineas = [f"CALIDAD HOY: {cal['puntaje']}/100 ({cal['nivel_texto']}). " + '; '.join(partes) + '.']
    if cal['mejora']:
        lineas.append(f"• Lo que más subiría la calidad: {cal['mejora']}")
    if cal['fuerte']:
        lineas.append(f"• Lo mejor de hoy: {cal['fuerte']}")
    return '\n'.join(lineas)


def pendiente_plan(cal, metas):
    """Qué le falta al día en calidad, para que el plan lo compense."""
    total = {c['clave']: c['valor'] for c in cal['componentes'] if not c['sin_dato']}
    lineas = [
        f"- Frutas y verduras: le faltan {max(metas['frutas_verduras'] - (total.get('frutas_verduras') or 0), 0):g} porciones en el día.",
        f"- Fibra: le faltan unos {max(round(metas['fibra'] - (total.get('fibra') or 0)), 0)} g.",
        f"- Sodio: le quedan unos {_mil(max(metas['sodio'] - (total.get('sodio') or 0), 0))} mg para todo lo que falta.",
        f"- Azúcar añadido: le quedan {max(round(metas['azucar'] - (total.get('azucar') or 0)), 0)} g como máximo.",
    ]
    if metas['hipertension']:
        lineas.append('- Tiene hipertensión: poca sal, nada de embutidos, caldos en cubo ni salsas de paquete.')
    if metas['glucosa']:
        lineas.append('- Cuida la glucosa: sin azúcar añadido ni bebidas dulces; carbohidratos integrales con fibra y proteína.')
    return '\n'.join(lineas)


def _dias_con_calidad(user, desde, hasta):
    """{fecha: calidad_dia} de un rango en una sola consulta."""
    from .models import Comida
    campos = ('fecha', 'calorias', 'procesamiento', *CAMPOS_CALIDAD)
    por_dia = {}
    for c in Comida.objects.filter(usuario=user, fecha__range=[desde, hasta]).only(*campos):
        por_dia.setdefault(c.fecha, []).append(c)
    return {f: calidad_dia(cs, user) for f, cs in por_dia.items()}


def _patron(dias):
    """Promedio, lo más flojo y lo mejor de un grupo de días (lista de calidad_dia)."""
    validos = [d for d in dias if d['puntaje'] is not None]
    if not validos:
        return {'promedio': None, 'dias_con_dato': 0, 'flojo': None, 'fuerte': None}

    # Lo que más puntos quitó en promedio (y lo que mejor fue), con su valor diario típico
    perdida, valores = {}, {}
    for d in validos:
        for c in d['componentes']:
            if not c['sin_dato']:
                perdida.setdefault(c['clave'], []).append(1 - c['puntos'] / c['max'])
                valores.setdefault(c['clave'], []).append(c['valor'])
    nombres = {clave: (nombre, unidad) for clave, nombre, _, unidad, _ in COMPONENTES}

    def fraccion(clave):   # parte de los puntos que se perdió en promedio
        return sum(perdida[clave]) / len(perdida[clave])

    def resumen(clave):
        vals = valores[clave]
        nombre, unidad = nombres[clave]
        prom = sum(vals) / len(vals)
        valor = f'{round(prom)} % de las calorías' if clave == 'ultraprocesados' else (
            f'{_mil(prom)} {unidad} por día' if clave == 'sodio' else f'{round(prom, 1):g} {unidad} por día')
        return {'clave': clave, 'nombre': nombre, 'promedio_dia': valor,
                'cumplido': round(1 - fraccion(clave), 2)}

    maximos = {clave: maximo for clave, _, maximo, _, _ in COMPONENTES}
    # Lo más flojo: lo que más puntos quitó (frutas y verduras pesa más que la grasa saturada)
    flojo_k = max(perdida, key=lambda k: fraccion(k) * maximos[k])
    fuerte_k = min(perdida, key=lambda k: (fraccion(k), -maximos[k]))
    return {
        'promedio': round(sum(d['puntaje'] for d in validos) / len(validos)),
        'dias_con_dato': len(validos),
        'flojo': resumen(flojo_k) if fraccion(flojo_k) >= 0.25 else None,
        'fuerte': resumen(fuerte_k) if fraccion(fuerte_k) <= 0.1 else None,
    }


def calidad_semana(user, desde, hasta):
    """Calidad día por día y lo que se repite en el rango, en una sola consulta.
    Devuelve {'dias': {fecha: calidad_dia}, 'promedio', 'dias_con_dato', 'flojo', 'fuerte'}."""
    dias = _dias_con_calidad(user, desde, hasta)
    return {'dias': dias, **_patron(list(dias.values()))}


# ── Progreso: hábitos de la semana y tendencia ───────────────────────────

HABITOS = ('frutas_verduras', 'fibra', 'azucar', 'sodio')

CONSEJO_SEMANA = {
    'frutas_verduras': 'Fruta en la merienda y verdura en el almuerzo y la cena: así se llega a las 5 porciones sin pensarlo.',
    'fibra':           'Fríjoles o lentejas 3 veces por semana y avena en el desayuno suben la fibra sin esfuerzo.',
    'azucar':          'El cambio que más rinde: bebidas sin azúcar. Agua, café o aromática en vez de gaseosa o jugo de caja.',
    'sodio':           'Menos embutidos, caldos en cubo y paquetes, y probar la comida antes de echarle sal.',
    'grasa_sat':       'Pollo, pescado, huevo o fríjoles en vez de embutidos y fritos bajan la grasa saturada.',
    'ultraprocesados': 'Cambia un paquete al día por fruta, maní o yogur natural. Comida de verdad, casi sin esfuerzo.',
}


def _habitos(dias, metas):
    """Promedio diario de cada hábito (solo días con ese dato) contra su meta."""
    salida = []
    for clave in HABITOS:
        vals = [c['valor'] for d in dias for c in d['componentes'] if c['clave'] == clave and not c['sin_dato']]
        nombre, unidad, tipo = next((n, u, t) for k, n, _, u, t in COMPONENTES if k == clave)
        salida.append({
            'clave': clave, 'nombre': nombre, 'unidad': unidad, 'tipo': tipo, 'meta': metas[clave],
            'valor': round(sum(vals) / len(vals), 1) if vals else None,
        })
    return salida


def tendencia(user, hoy, semanas=4):
    """La calidad en Progreso: esta semana día por día (lunes a domingo), sus
    hábitos contra la semana pasada y el promedio de las últimas semanas."""
    from datetime import timedelta
    lunes = hoy - timedelta(days=hoy.weekday())
    inicio = lunes - timedelta(weeks=semanas - 1)
    dias = _dias_con_calidad(user, inicio, hoy)
    metas = metas_calidad(user)

    def de_semana(desde):
        return [(desde + timedelta(days=i), dias.get(desde + timedelta(days=i))) for i in range(7)]

    actual = de_semana(lunes)
    anterior = de_semana(lunes - timedelta(days=7))
    # Los hábitos se promedian con días cerrados: el de hoy va a medias.
    # El lunes, sin días cerrados todavía, se usa lo que va de hoy.
    cerrados = [d for f, d in actual if d and f < hoy] or [d for f, d in actual if d]
    patron = _patron([d for _, d in actual if d])
    # Consejo y "lo mejor" con los mismos días que los hábitos, para que los números cuadren
    patron_cerrados = _patron(cerrados)
    previo = _patron([d for _, d in anterior if d])
    habitos = _habitos(cerrados, metas)
    for h, h_ant in zip(habitos, _habitos([d for _, d in anterior if d], metas)):
        h['anterior'] = h_ant['valor']

    nivel = next((n for n in NIVELES if patron['promedio'] is not None and patron['promedio'] >= n[0]), None)
    flojo = patron_cerrados['flojo']
    return {
        'dias': [{
            'fecha': f.isoformat(), 'dia_sem': f.weekday(), 'futuro': f > hoy,
            'puntaje': d['puntaje'] if d else None,
            'nivel': d['nivel'] if d else None,
        } for f, d in actual],
        'promedio': patron['promedio'],
        'nivel': nivel[1] if nivel else None,
        'nivel_texto': nivel[2] if nivel else None,
        'dias_con_dato': patron['dias_con_dato'],
        'anterior': previo['promedio'],
        'habitos': habitos,
        'flojo': flojo,
        'fuerte': patron_cerrados['fuerte'],
        'consejo': CONSEJO_SEMANA[flojo['clave']] if flojo else None,
        'semanas': [{
            'inicio': (inicio + timedelta(weeks=i)).isoformat(),
            **{k: v for k, v in _patron([d for _, d in de_semana(inicio + timedelta(weeks=i)) if d]).items()
               if k in ('promedio', 'dias_con_dato')},
        } for i in range(semanas)],
        'hay_comidas': any(d for _, d in actual),
    }


def texto_semana(sem):
    """Una línea para Bruce con el patrón de la semana."""
    if not sem['dias_con_dato']:
        return '• Calidad de la semana: sin datos de fibra, azúcar ni sodio.'
    texto = f"• Calidad de la semana: {sem['promedio']}/100 de promedio en {sem['dias_con_dato']} días con datos."
    if sem['flojo']:
        texto += f" Lo más flojo: {sem['flojo']['nombre'].lower()} ({sem['flojo']['promedio_dia']})."
    if sem['fuerte']:
        texto += f" Lo mejor: {sem['fuerte']['nombre'].lower()} ({sem['fuerte']['promedio_dia']})."
    return texto
