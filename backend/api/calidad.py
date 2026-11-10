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
