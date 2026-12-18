"""Tabla de referencia de alimentos: valores por 100 g del alimento YA PREPARADO.

En las fotos de platos, Bruce solo dice qué alimento es (una clave de esta tabla)
y cuántos gramos hay; los macros los calcula el servidor con estos valores. Así
el único dato estimado es el peso, no los nutrientes.

Fuentes: USDA FoodData Central (SR Legacy), salvo que se diga otra cosa. El ICBF
(Tabla de Composición de Alimentos Colombianos) tiene valores muy parecidos para
estos alimentos básicos.

Solo hay alimentos simples. Los guisos, sopas y platos de restaurante cambian
mucho según la receta: para esos no hay clave y siguen como estimación.

Columnas: nombre, kcal, proteína, carbos, grasa, fibra, azúcar añadido, grasa
saturada, porciones de fruta o verdura (de 80 g) y procesamiento (1, 2 o 3).
El sodio no está: depende de la sal de la preparación y lo estima Bruce.
"""

# fmt: off
_FILAS = {
    # ── Pollo, carnes y pescado (cocinados, sin piel salvo que se diga) ──
    'pollo_pechuga_plancha':   ('Pechuga de pollo a la plancha o asada',   151, 30.5,  0.0,   3.2, 0.0,   0.0,  0.9, 0.0,  1),
    'pollo_muslo_con_piel':    ('Muslo o pernil de pollo asado con piel',  229, 23.3,  0.0,  14.7, 0.0,   0.0,  4.1, 0.0,  1),
    'pollo_frito_apanado':     ('Pollo apanado y frito (casero)',          260, 24.8,  9.0,  13.2, 0.3,   0.0,  3.5, 0.0,  2),
    'nuggets_pollo':           ('Nuggets o deditos de pollo',              296, 15.3, 15.7,  19.4, 0.9,   0.0,  3.5, 0.0,  3),
    'res_magra_asada':         ('Carne de res magra a la plancha (lomo, solomo, punta de anca sin grasa)', 187, 29.5, 0.0, 6.7, 0.0, 0.0, 2.6, 0.0, 1),
    'res_molida_cocida':       ('Carne de res molida cocida',              250, 25.9,  0.0,  15.4, 0.0,   0.0,  5.9, 0.0,  1),
    'cerdo_lomo_magro':        ('Lomo o solomito de cerdo magro',          143, 26.2,  0.0,   3.5, 0.0,   0.0,  1.2, 0.0,  1),
    'cerdo_chuleta':           ('Chuleta de cerdo con su grasa',           221, 26.2,  0.0,  12.2, 0.0,   0.0,  4.3, 0.0,  1),
    'salmon_cocido':           ('Salmón a la plancha, al horno o air fryer', 206, 22.1, 0.0, 12.4, 0.0,   0.0,  2.5, 0.0,  1),
    'tilapia_cocida':          ('Tilapia o pescado blanco a la plancha',   128, 26.2,  0.0,   2.7, 0.0,   0.0,  0.9, 0.0,  1),
    'atun_lata_agua':          ('Atún en lata en agua, escurrido',         116, 25.5,  0.0,   0.8, 0.0,   0.0,  0.2, 0.0,  2),
    'huevo_cocido':            ('Huevo cocido, pochado o a la plancha sin grasa', 155, 12.6, 1.1, 10.6, 0.0, 0.0, 3.3, 0.0, 1),
    'huevo_frito':             ('Huevo frito o revuelto con aceite',       196, 13.6,  0.8,  14.8, 0.0,   0.0,  4.3, 0.0,  1),
    'jamon':                   ('Jamón de cerdo en tajadas',               163, 16.6,  3.8,   8.6, 0.0,   0.0,  2.9, 0.0,  3),
    'salchicha':               ('Salchicha o salchicha ranchera',          290, 11.0,  4.0,  26.0, 0.0,   0.0,  9.5, 0.0,  3),
    'chorizo':                 ('Chorizo',                                 455, 24.1,  1.9,  38.3, 0.0,   0.0, 14.4, 0.0,  3),
    'tocineta':                ('Tocineta frita',                          541, 37.0,  1.4,  42.0, 0.0,   0.0, 13.9, 0.0,  3),

    # ── Lácteos ──
    'queso_fresco':            ('Queso campesino o fresco',                299, 18.1,  3.0,  24.0, 0.0,   0.0, 13.6, 0.0,  2),
    'queso_mozzarella':        ('Queso mozzarella o doble crema',          300, 22.2,  2.2,  22.4, 0.0,   0.0, 13.2, 0.0,  2),
    'queso_parmesano':         ('Queso parmesano',                         392, 35.8,  3.2,  25.8, 0.0,   0.0, 16.4, 0.0,  2),
    'yogur_griego_natural':    ('Yogur griego natural sin azúcar',          97,  9.0,  4.0,   5.0, 0.0,   0.0,  3.4, 0.0,  1),
    'leche_entera':            ('Leche entera',                             61,  3.2,  4.8,   3.3, 0.0,   0.0,  1.9, 0.0,  1),
    'leche_descremada':        ('Leche descremada',                         34,  3.4,  5.0,   0.1, 0.0,   0.0,  0.1, 0.0,  1),
    'crema_leche':             ('Crema de leche',                          340,  2.8,  2.7,  36.0, 0.0,   0.0, 23.0, 0.0,  2),
    'mantequilla':             ('Mantequilla',                             717,  0.9,  0.1,  81.1, 0.0,   0.0, 51.4, 0.0,  2),

    # ── Granos y legumbres cocidos (solo el grano, sin caldo) ──
    'frijol_cocido':           ('Fríjol rojo cocido, solo el grano',       127,  8.7, 22.8,   0.5, 7.4,   0.0,  0.1, 0.3,  1),
    'lenteja_cocida':          ('Lenteja cocida, solo el grano',           116,  9.0, 20.1,   0.4, 7.9,   0.0,  0.1, 0.3,  1),
    'garbanzo_cocido':         ('Garbanzo cocido',                         164,  8.9, 27.4,   2.6, 7.6,   0.0,  0.3, 0.3,  1),
    'arroz_blanco':            ('Arroz blanco cocido',                     130,  2.7, 28.2,   0.3, 0.4,   0.0,  0.1, 0.0,  1),
    'arroz_integral':          ('Arroz integral cocido',                   123,  2.7, 25.6,   1.0, 1.6,   0.0,  0.2, 0.0,  1),
    'pasta_cocida':            ('Pasta cocida (sin salsa)',                158,  5.8, 30.9,   0.9, 1.8,   0.0,  0.2, 0.0,  1),
    'avena_cocida_agua':       ('Avena cocida en agua',                     71,  2.5, 12.0,   1.5, 1.7,   0.0,  0.3, 0.0,  1),
    'avena_hojuelas':          ('Avena en hojuelas, seca',                 379, 13.2, 67.7,   6.5,10.1,   0.0,  1.1, 0.0,  1),
    'pan_blanco':              ('Pan blanco o tajado',                     266,  7.6, 49.2,   3.3, 2.7,   5.0,  0.7, 0.0,  2),
    'tortilla_maiz':           ('Tortilla de maíz',                        218,  5.7, 44.6,   2.9, 6.3,   0.0,  0.4, 0.0,  2),
    'mazorca_cocida':          ('Mazorca o maíz tierno cocido',             96,  3.4, 21.0,   1.5, 2.4,   0.0,  0.2, 0.0,  1),

    # ── Papa y plátano ──
    'papa_cocida':             ('Papa cocida o al vapor',                   87,  1.9, 20.1,   0.1, 1.8,   0.0,  0.0, 0.0,  1),
    # USDA papa cruda con cáscara (77 kcal) ajustada por el agua que pierde en el air fryer
    'papa_air_fryer':          ('Papa fresca en francesa o en cascos, en air fryer u horno SIN aceite', 120, 3.1, 27.0, 0.2, 3.4, 0.0, 0.0, 0.0, 1),
    'papas_congeladas_horno':  ('Papas a la francesa congeladas, al horno o air fryer', 160, 2.6, 25.0, 5.3, 2.5, 0.0, 1.0, 0.0, 2),
    'papas_fritas_aceite':     ('Papas a la francesa fritas en aceite',    312,  3.4, 41.4,  14.7, 3.8,   0.0,  2.3, 0.0,  2),
    'pure_papa':               ('Puré de papa con leche y mantequilla',    113,  1.9, 16.8,   4.2, 1.5,   0.0,  2.6, 0.0,  1),
    'platano_maduro_asado':    ('Plátano maduro asado, cocido o en air fryer sin aceite', 116, 0.8, 31.2, 0.2, 2.3, 0.0, 0.1, 0.0, 1),
    'patacon':                 ('Patacón o plátano verde frito',           309,  1.5, 49.2,  11.8, 3.5,   0.0,  3.4, 0.0,  1),

    # ── Frutas (1 porción = 80 g) ──
    'banano':                  ('Banano',                                   89,  1.1, 22.8,   0.3, 2.6,   0.0,  0.1, 1.25, 1),
    'manzana':                 ('Manzana con cáscara',                      52,  0.3, 13.8,   0.2, 2.4,   0.0,  0.0, 1.25, 1),
    'pina':                    ('Piña',                                     50,  0.5, 13.1,   0.1, 1.4,   0.0,  0.0, 1.25, 1),
    'arandanos':               ('Arándanos',                                57,  0.7, 14.5,   0.3, 2.4,   0.0,  0.0, 1.25, 1),
    'uvas':                    ('Uvas',                                     69,  0.7, 18.1,   0.2, 0.9,   0.0,  0.1, 1.25, 1),
    'fresas':                  ('Fresas',                                   32,  0.7,  7.7,   0.3, 2.0,   0.0,  0.0, 1.25, 1),
    'mango':                   ('Mango',                                    60,  0.8, 15.0,   0.4, 1.6,   0.0,  0.1, 1.25, 1),
    'papaya':                  ('Papaya',                                   43,  0.5, 10.8,   0.3, 1.7,   0.0,  0.1, 1.25, 1),
    'naranja':                 ('Naranja o mandarina',                      47,  0.9, 11.8,   0.1, 2.4,   0.0,  0.0, 1.25, 1),
    'pera':                    ('Pera',                                     57,  0.4, 15.2,   0.1, 3.1,   0.0,  0.0, 1.25, 1),
    'guayaba':                 ('Guayaba',                                  68,  2.6, 14.3,   1.0, 5.4,   0.0,  0.3, 1.25, 1),
    'sandia':                  ('Sandía o patilla',                         30,  0.6,  7.6,   0.2, 0.4,   0.0,  0.0, 1.25, 1),
    'aguacate':                ('Aguacate',                                160,  2.0,  8.5,  14.7, 6.7,   0.0,  2.1, 1.25, 1),

    # ── Verduras (1 porción = 80 g) ──
    'tomate':                  ('Tomate',                                   18,  0.9,  3.9,   0.2, 1.2,   0.0,  0.0, 1.25, 1),
    'lechuga':                 ('Lechuga',                                  15,  1.4,  2.9,   0.2, 1.3,   0.0,  0.0, 1.25, 1),
    'zanahoria':               ('Zanahoria cruda o cocida',                 41,  0.9,  9.6,   0.2, 2.8,   0.0,  0.0, 1.25, 1),
    'brocoli_cocido':          ('Brócoli cocido',                           35,  2.4,  7.2,   0.4, 3.3,   0.0,  0.1, 1.25, 1),
    'espinaca_cocida':         ('Espinaca cocida',                          23,  3.0,  3.8,   0.3, 2.4,   0.0,  0.0, 1.25, 1),
    'cebolla':                 ('Cebolla',                                  40,  1.1,  9.3,   0.1, 1.7,   0.0,  0.0, 1.25, 1),
    'pepino':                  ('Pepino',                                   15,  0.7,  3.6,   0.1, 0.5,   0.0,  0.0, 1.25, 1),
    'ahuyama_cocida':          ('Ahuyama cocida o asada',                   40,  0.9, 10.5,   0.1, 3.2,   0.0,  0.0, 1.25, 1),

    # ── Grasas, dulces y bebidas ──
    'aceite':                  ('Aceite (de cocinar o de fritura absorbido)', 884, 0.0, 0.0, 100.0, 0.0,  0.0, 15.0, 0.0,  1),
    'crema_mani':              ('Crema de maní o maní',                    588, 25.1, 20.0,  50.4, 6.0,   0.0, 10.3, 0.0,  2),
    'miel':                    ('Miel de abejas',                          304,  0.3, 82.4,   0.0, 0.2,  82.0,  0.0, 0.0,  1),
    'azucar':                  ('Azúcar o panela',                         387,  0.0,100.0,   0.0, 0.0, 100.0,  0.0, 0.0,  1),
    'gaseosa':                 ('Gaseosa con azúcar',                       41,  0.0, 10.6,   0.0, 0.0,  10.6,  0.0, 0.0,  3),
    'jugo_naranja':            ('Jugo de naranja natural sin azúcar',       45,  0.7, 10.4,   0.2, 0.2,   0.0,  0.0, 1.25, 1),
}
# fmt: on

TABLA = {
    clave: dict(zip(('nombre', 'calorias', 'proteina', 'carbos', 'grasas', 'fibra', 'azucar',
                     'grasa_sat', 'frutas_verduras', 'procesamiento'), fila))
    for clave, fila in _FILAS.items()
}

# Lo que Bruce ve en el prompt: la clave y qué es
LISTA_PROMPT = '\n'.join(f'{clave}: {d["nombre"]}' for clave, d in TABLA.items())


def calcular(ref, gramos):
    """Nutrientes de `gramos` de un alimento de la tabla, o None si la clave no
    existe o el peso no tiene sentido."""
    d = TABLA.get(ref) if isinstance(ref, str) else None
    try:
        g = float(gramos)
    except (TypeError, ValueError):
        return None
    if d is None or not 0 < g <= 3000:
        return None
    f = g / 100
    salida = {c: round(d[c] * f, 1) for c in ('proteina', 'carbos', 'grasas', 'fibra', 'azucar',
                                               'grasa_sat', 'frutas_verduras')}
    salida['calorias'] = round(d['calorias'] * f)
    salida['procesamiento'] = d['procesamiento']
    return salida
