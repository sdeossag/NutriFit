"""Catálogo común de ejercicios: el mismo para todas las personas.

Vive en el código y no en la base de datos: no cuesta consultas y cambia con un
deploy. Cada ejercicio de la biblioteca de alguien puede apuntar a uno de estos
(campo `catalogo`), sin cambiar el nombre que la persona le puso. Así el mapa
muscular sabe qué se trabajó y dos amigos pueden comparar el mismo ejercicio
aunque uno lo llame "Jalón MAG" y el otro "lat pulldown mag".

Cada ejercicio: id fijo (no cambiarlo nunca: hay datos que apuntan a él),
nombre, familia (las variantes de un mismo movimiento comparten familia),
equipo, músculos principales y secundarios, y nombres alternativos para buscarlo.
"""
import hashlib
import json
import math
import re
import unicodedata
from difflib import SequenceMatcher, get_close_matches
from functools import lru_cache

# ── Músculos: los mismos que dibujará el mapa ───────────────────────────────
# clave: (nombre, grupo). El grupo es la categoría gruesa que ya usaba la app
# para colores y filtros. Algunos van divididos porque se entrenan distinto:
# el pecho alto (press inclinado) y el medio (press plano), la espalda alta
# (remos) y el trapecio de arriba (encogimientos), el glúteo mayor y el medio
# (abductores), los gemelos (pierna estirada) y el sóleo (rodilla doblada).
# Las claves viejas no cambian ('pecho', 'gluteos', 'pantorrillas'): hay
# ejercicios propios guardados con ellas.
MUSCULOS = {
    'pecho_superior':     ('Pecho superior', 'Pecho'),
    'pecho':              ('Pecho medio', 'Pecho'),
    'dorsales':           ('Dorsales', 'Espalda'),
    'espalda_alta':       ('Espalda alta', 'Espalda'),
    'trapecio':           ('Trapecio', 'Espalda'),
    'lumbar':             ('Lumbar', 'Espalda'),
    'deltoide_anterior':  ('Deltoide anterior', 'Hombros'),
    'deltoide_lateral':   ('Deltoide lateral', 'Hombros'),
    'deltoide_posterior': ('Deltoide posterior', 'Hombros'),
    'biceps':             ('Bíceps', 'Brazos'),
    'triceps':            ('Tríceps', 'Brazos'),
    'antebrazo':          ('Antebrazo', 'Brazos'),
    'abdomen':            ('Abdomen', 'Core'),
    'oblicuos':           ('Oblicuos', 'Core'),
    'gluteos':            ('Glúteo mayor', 'Piernas'),
    'gluteo_medio':       ('Glúteo medio', 'Piernas'),
    'cuadriceps':         ('Cuádriceps', 'Piernas'),
    'isquios':            ('Isquiotibiales', 'Piernas'),
    'aductores':          ('Aductores', 'Piernas'),
    'pantorrillas':       ('Gemelos', 'Piernas'),
    'soleo':              ('Sóleo', 'Piernas'),
}
# Para la IA que clasifica ejercicios: qué es cada clave dividida
_PISTAS_IA = {
    'pecho_superior': 'parte alta del pecho, press inclinado', 'pecho': 'pecho medio y bajo, press plano',
    'espalda_alta': 'romboides y trapecio medio, remos', 'trapecio': 'trapecio de arriba, encogimientos',
    'gluteos': 'glúteo mayor', 'gluteo_medio': 'abductores de cadera',
    'pantorrillas': 'gemelos, pierna estirada', 'soleo': 'pantorrilla con la rodilla doblada',
}


def claves_para_ia():
    """Las claves de músculos para un prompt, con pistas en las divididas."""
    return ', '.join([*(f'{k} ({_PISTAS_IA[k]})' if k in _PISTAS_IA else k for k in MUSCULOS), CARDIO])
# Un ejercicio de cardio no carga un músculo concreto: el mapa no lo pinta
CARDIO = 'cardio'
GRUPOS = ['Piernas', 'Pecho', 'Hombros', 'Espalda', 'Brazos', 'Core', 'Cardio']
MAX_PRIMARIOS, MAX_SECUNDARIOS = 3, 4

FAMILIAS = {
    'press-banca': 'Press banca', 'chest-press': 'Chest press', 'aperturas': 'Aperturas',
    'flexiones': 'Flexiones', 'fondos': 'Fondos', 'pullover': 'Pullover',
    'jalon': 'Jalón al pecho', 'dominadas': 'Dominadas', 'remo': 'Remo', 'peso-muerto': 'Peso muerto',
    'lumbares': 'Lumbares', 'encogimientos': 'Encogimientos',
    'press-hombros': 'Press de hombros', 'elevaciones-laterales': 'Elevaciones laterales',
    'elevaciones-frontales': 'Elevaciones frontales', 'deltoide-posterior': 'Deltoide posterior',
    'remo-menton': 'Remo al mentón',
    'curl-biceps': 'Curl de bíceps', 'triceps': 'Tríceps', 'antebrazo': 'Antebrazo',
    'sentadilla': 'Sentadilla', 'prensa': 'Prensa', 'zancadas': 'Zancadas',
    'extension-cuadriceps': 'Extensión de cuádriceps', 'curl-femoral': 'Curl femoral',
    'hip-thrust': 'Hip thrust', 'gluteo': 'Glúteo', 'aductores': 'Aductores y abductores',
    'pantorrilla': 'Pantorrilla', 'bisagra': 'Bisagra de cadera',
    'plancha': 'Plancha', 'crunch': 'Crunch', 'elevacion-piernas': 'Elevación de piernas',
    'rotacion': 'Rotación y antirrotación', 'core': 'Core',
    'cardio': 'Cardio',
}

# (id, nombre, familia, equipo, primarios, secundarios, alias separados por |)
_DATOS = [
    # ── Pecho ──
    ('press-banca-plano', 'Press banca plano', 'press-banca', 'barra', 'pecho', 'pecho_superior triceps deltoide_anterior',
     'press de banca|press banca|bench press|press plano|banca plana|press plano con barra|press de banca plano'),
    ('press-banca-inclinado', 'Press banca inclinado', 'press-banca', 'barra', 'pecho_superior', 'pecho deltoide_anterior triceps',
     'incline bench press|press inclinado|press inclinado con barra|banca inclinada'),
    ('press-banca-declinado', 'Press banca declinado', 'press-banca', 'barra', 'pecho', 'triceps',
     'decline bench press|press declinado|banca declinada'),
    ('press-mancuernas-plano', 'Press plano con mancuernas', 'press-banca', 'mancuerna', 'pecho', 'pecho_superior triceps deltoide_anterior',
     'dumbbell bench press|press con mancuernas|press plano mancuernas|press de banca con mancuernas|press mancuerna'),
    ('press-mancuernas-inclinado', 'Press inclinado con mancuernas', 'press-banca', 'mancuerna', 'pecho_superior', 'pecho deltoide_anterior triceps',
     'incline dumbbell press|press inclinado mancuernas|press inclinado con mancuerna'),
    ('press-smith-inclinado', 'Press inclinado en Smith', 'press-banca', 'smith', 'pecho_superior', 'pecho deltoide_anterior triceps',
     'smith incline press|press inclinado multipower|press inclinado smith'),
    ('chest-press', 'Chest press máquina', 'chest-press', 'maquina', 'pecho', 'pecho_superior triceps deltoide_anterior',
     'chest press|press de pecho en maquina|press pecho maquina|press en maquina|maquina de pecho'),
    ('chest-press-inclinado', 'Chest press inclinado', 'chest-press', 'maquina', 'pecho_superior', 'pecho deltoide_anterior triceps',
     'incline chest press|press inclinado en maquina|press inclinado maquina'),
    ('aperturas-maquina', 'Aperturas (pec fly)', 'aperturas', 'maquina', 'pecho', 'pecho_superior deltoide_anterior',
     'pec fly|pec deck|peck deck|mariposa|contractora|aperturas en maquina|fly en maquina|aperturas'),
    ('aperturas-mancuernas', 'Aperturas con mancuernas', 'aperturas', 'mancuerna', 'pecho', 'pecho_superior deltoide_anterior',
     'dumbbell fly|aperturas mancuernas|aperturas planas|fly con mancuernas'),
    ('aperturas-inclinadas', 'Aperturas inclinadas', 'aperturas', 'mancuerna', 'pecho_superior', 'pecho deltoide_anterior',
     'incline dumbbell fly|incline fly|aperturas inclinadas con mancuernas|aperturas en banco inclinado|aperturas inclinado'),
    ('cruce-poleas', 'Cruce de poleas', 'aperturas', 'polea', 'pecho', 'pecho_superior deltoide_anterior',
     'cable crossover|crossover|cruces en polea|aperturas en polea|cable fly|cruce de polea'),
    ('cruce-poleas-bajo', 'Cruce de poleas de abajo hacia arriba', 'aperturas', 'polea', 'pecho_superior', 'pecho deltoide_anterior',
     'low to high cable fly|low to high crossover|cruce de poleas bajo|cruce de poleas bajas|cruce de abajo hacia arriba|aperturas en polea baja|cruce polea baja'),
    ('flexiones', 'Flexiones de pecho', 'flexiones', 'peso_corporal', 'pecho', 'triceps deltoide_anterior abdomen',
     'push ups|push up|lagartijas|flexiones|pushups|flexiones de brazos'),
    ('flexiones-diamante', 'Flexiones diamante', 'flexiones', 'peso_corporal', 'triceps', 'pecho deltoide_anterior',
     'diamond push ups|flexiones cerradas|flexiones de triceps'),
    ('fondos', 'Fondos en paralelas', 'fondos', 'peso_corporal', 'pecho triceps', 'deltoide_anterior',
     'dips|fondos|fondos de pecho|paralelas'),
    ('fondos-banco', 'Fondos en banco', 'fondos', 'peso_corporal', 'triceps', 'pecho deltoide_anterior',
     'bench dips|fondos de triceps|fondos en silla'),
    ('pullover', 'Pullover con mancuerna', 'pullover', 'mancuerna', 'dorsales pecho', 'triceps',
     'pullover|pull over|pullover mancuerna'),
    ('pullover-polea', 'Pullover en polea', 'pullover', 'polea', 'dorsales', 'triceps',
     'straight arm pulldown|pullover polea|jalon con brazos rectos|jalon brazos estirados'),

    # ── Espalda ──
    ('jalon-pecho', 'Jalón al pecho', 'jalon', 'polea', 'dorsales', 'biceps espalda_alta deltoide_posterior',
     'lat pulldown|jalon|jalon abierto|jalon agarre abierto|polea al pecho|pulldown|jalon frontal|polea alta|jalon dorsal|jalon prono'),
    ('jalon-neutro', 'Jalón agarre neutro', 'jalon', 'polea', 'dorsales', 'biceps espalda_alta',
     'jalon agarre neutro|jalon neutro|lat pulldown neutro|lat pulldown cerrado|jalon cerrado|jalon estrecho|jalon triangulo|jalon con triangulo|v bar pulldown|close grip lat pulldown|jalon agarre cerrado'),
    ('jalon-supino', 'Jalón agarre supino', 'jalon', 'polea', 'dorsales', 'biceps espalda_alta',
     'jalon supino|lat pulldown supino|jalon agarre supino|jalon agarre invertido|reverse grip lat pulldown|jalon inverso'),
    ('jalon-mag', 'Jalón agarre MAG', 'jalon', 'polea', 'dorsales', 'biceps espalda_alta deltoide_posterior',
     'jalon mag|jalon agarre mag|jalon al pecho mag|jalon al pecho agarre mag|lat pulldown mag|mag grip pulldown|agarre mag'),
    ('jalon-unilateral', 'Jalón unilateral', 'jalon', 'polea', 'dorsales', 'biceps',
     'single arm lat pulldown|lat pulldown unilateral|jalon a una mano|jalon un brazo|jalon unilateral'),
    ('dominadas', 'Dominadas', 'dominadas', 'peso_corporal', 'dorsales', 'biceps espalda_alta antebrazo',
     'pull ups|pull up|dominada|dominadas pronas|dominadas abiertas|dominadas lastradas|weighted pull ups'),
    ('dominadas-supinas', 'Dominadas supinas', 'dominadas', 'peso_corporal', 'dorsales biceps', 'espalda_alta antebrazo',
     'chin ups|chin up|dominadas agarre supino|dominadas supino'),
    ('dominadas-neutras', 'Dominadas agarre neutro', 'dominadas', 'peso_corporal', 'dorsales', 'biceps espalda_alta antebrazo',
     'neutral grip pull up|dominadas neutras|dominadas neutro'),
    ('dominadas-asistidas', 'Dominadas asistidas', 'dominadas', 'maquina', 'dorsales', 'biceps espalda_alta',
     'assisted pull up|dominadas en maquina|gravitron|dominadas con asistencia'),
    ('remo-mancuerna', 'Remo con mancuerna', 'remo', 'mancuerna', 'dorsales', 'espalda_alta deltoide_posterior biceps',
     'remo mancuerna|dumbbell row|remo unilateral|remo a una mano|one arm row|serrucho|remo con mancuernas'),
    ('remo-barra', 'Remo con barra', 'remo', 'barra', 'dorsales espalda_alta', 'deltoide_posterior biceps lumbar',
     'barbell row|remo barra|bent over row|remo inclinado con barra|remo pendlay'),
    ('remo-maquina', 'Remo en máquina', 'remo', 'maquina', 'dorsales espalda_alta', 'deltoide_posterior biceps',
     'remo maquina|machine row|remo sentado en maquina|remo hammer|remo articulado'),
    ('remo-polea-baja', 'Remo en polea baja', 'remo', 'polea', 'dorsales espalda_alta', 'deltoide_posterior biceps',
     'seated cable row|remo sentado|remo en polea|remo gironda|remo bajo|remo polea'),
    ('remo-t', 'Remo en T', 'remo', 'barra', 'dorsales espalda_alta', 'deltoide_posterior biceps',
     't bar row|remo t|remo en punta|remo landmine'),
    ('remo-pecho-apoyado', 'Remo con pecho apoyado', 'remo', 'mancuerna', 'espalda_alta dorsales', 'deltoide_posterior biceps',
     'chest supported row|remo en banco inclinado|seal row|remo apoyado'),
    ('remo-mag', 'Remo con agarre MAG', 'remo', 'polea', 'dorsales espalda_alta', 'deltoide_posterior biceps',
     'remo mag|remo agarre mag|mag row'),
    ('remo-invertido', 'Remo invertido', 'remo', 'peso_corporal', 'espalda_alta dorsales', 'biceps deltoide_posterior',
     'inverted row|remo australiano|australian pull up'),
    ('peso-muerto', 'Peso muerto', 'peso-muerto', 'barra', 'isquios gluteos lumbar', 'trapecio espalda_alta cuadriceps antebrazo',
     'deadlift|peso muerto convencional|muerto'),
    ('peso-muerto-rumano', 'Peso muerto rumano', 'peso-muerto', 'barra', 'isquios gluteos', 'lumbar antebrazo',
     'romanian deadlift|rdl|peso muerto piernas rigidas|stiff leg deadlift|peso muerto rumano con mancuernas|peso muerto unipodal|peso muerto a una pierna|single leg rdl'),
    ('peso-muerto-sumo', 'Peso muerto sumo', 'peso-muerto', 'barra', 'gluteos isquios aductores', 'lumbar cuadriceps',
     'sumo deadlift|muerto sumo'),
    ('hiperextensiones', 'Hiperextensiones', 'lumbares', 'peso_corporal', 'lumbar', 'gluteos isquios',
     'back extension|extensiones lumbares|hiperextension|banco romano|extension de espalda|lumbares'),
    ('superman', 'Superman', 'lumbares', 'peso_corporal', 'lumbar', 'gluteos',
     'supermans|superman lumbar'),
    ('encogimientos', 'Encogimientos de hombros', 'encogimientos', 'mancuerna', 'trapecio', 'antebrazo',
     'shrugs|shrug|encogimientos|encogimientos con mancuernas|encogimientos con barra|trapecio con mancuernas'),

    # ── Hombros ──
    ('press-militar', 'Press militar', 'press-hombros', 'barra', 'deltoide_anterior', 'triceps deltoide_lateral',
     'overhead press|ohp|military press|press militar con barra|press de pie'),
    ('press-hombros-mancuernas', 'Press de hombros con mancuernas', 'press-hombros', 'mancuerna', 'deltoide_anterior', 'triceps deltoide_lateral',
     'dumbbell shoulder press|press de hombro con mancuernas|press militar con mancuernas|press de hombros sentado'),
    ('press-hombros-maquina', 'Press de hombros en máquina', 'press-hombros', 'maquina', 'deltoide_anterior', 'triceps deltoide_lateral',
     'shoulder press|shoulder press machine|press hombro maquina|press de hombros maquina'),
    ('press-arnold', 'Press Arnold', 'press-hombros', 'mancuerna', 'deltoide_anterior deltoide_lateral', 'triceps',
     'arnold press'),
    ('elevaciones-laterales', 'Elevaciones laterales', 'elevaciones-laterales', 'mancuerna', 'deltoide_lateral', 'trapecio',
     'lateral raises|lateral raise|vuelos laterales|laterales|elevacion lateral|elevaciones laterales con mancuernas'),
    ('elevaciones-laterales-polea', 'Elevaciones laterales en polea', 'elevaciones-laterales', 'polea', 'deltoide_lateral', 'trapecio',
     'cable lateral raise|laterales en polea|elevacion lateral en polea|elevaciones laterales con cable|laterales con cable'),
    ('elevaciones-laterales-maquina', 'Elevaciones laterales en máquina', 'elevaciones-laterales', 'maquina', 'deltoide_lateral', 'trapecio',
     'lateral raise machine|laterales en maquina'),
    ('elevaciones-frontales', 'Elevaciones frontales', 'elevaciones-frontales', 'mancuerna', 'deltoide_anterior', 'pecho_superior',
     'front raises|front raise|vuelos frontales|frontales|elevacion frontal'),
    ('pajaros', 'Pájaros', 'deltoide-posterior', 'mancuerna', 'deltoide_posterior', 'espalda_alta',
     'rear delt|rear delts|rear delt fly|vuelos posteriores|aperturas posteriores|elevaciones posteriores|reverse fly|pajaro|posteriores|pajaros con mancuernas'),
    ('pec-fly-inverso', 'Pec fly inverso', 'deltoide-posterior', 'maquina', 'deltoide_posterior', 'espalda_alta',
     'reverse pec deck|pec deck inverso|aperturas inversas|aperturas inversas en maquina|posterior en maquina|deltoide posterior en maquina'),
    ('face-pull', 'Face pull', 'deltoide-posterior', 'polea', 'deltoide_posterior', 'espalda_alta',
     'facepull|face pulls|jalon a la cara|tiron a la cara'),
    ('remo-al-menton', 'Remo al mentón', 'remo-menton', 'barra', 'deltoide_lateral trapecio', 'biceps',
     'upright row|remo al cuello|remo vertical|remo al menton'),

    # ── Brazos ──
    ('curl-biceps', 'Curl de bíceps', 'curl-biceps', 'mancuerna', 'biceps', 'antebrazo',
     'curl biceps|bicep curl|biceps curl|curl con mancuernas|curl alterno|curl de biceps con mancuernas|dumbbell curl|curl'),
    ('curl-barra', 'Curl con barra', 'curl-biceps', 'barra', 'biceps', 'antebrazo',
     'barbell curl|curl barra|curl barra z|ez bar curl|curl con barra z|curl de biceps con barra'),
    ('curl-martillo', 'Curl martillo', 'curl-biceps', 'mancuerna', 'biceps antebrazo', '',
     'hammer curl|curl de martillo|martillo'),
    ('curl-predicador', 'Curl predicador', 'curl-biceps', 'barra', 'biceps', 'antebrazo',
     'preacher curl|curl scott|curl en banco scott|curl predicador maquina|curl en predicador'),
    ('curl-polea', 'Curl en polea', 'curl-biceps', 'polea', 'biceps', 'antebrazo',
     'cable curl|curl en polea baja|curl polea|curl de biceps en polea'),
    ('curl-inclinado', 'Curl inclinado', 'curl-biceps', 'mancuerna', 'biceps', 'antebrazo',
     'incline curl|curl en banco inclinado|incline dumbbell curl'),
    ('curl-concentrado', 'Curl concentrado', 'curl-biceps', 'mancuerna', 'biceps', '',
     'concentration curl|curl de concentracion'),
    ('curl-maquina', 'Curl en máquina', 'curl-biceps', 'maquina', 'biceps', 'antebrazo',
     'machine curl|curl biceps maquina|curl de biceps en maquina'),
    ('triceps-polea', 'Tríceps en polea', 'triceps', 'polea', 'triceps', '',
     'triceps polea|tricep pushdown|triceps pushdown|pushdown|extension de triceps en polea|triceps con cuerda|triceps cuerda|jalon de triceps|triceps con barra'),
    ('triceps-frances', 'Tríceps francés', 'triceps', 'barra', 'triceps', '',
     'skull crusher|skull crushers|press frances|rompecraneos|triceps frances|frances'),
    ('triceps-copa', 'Extensión de tríceps sobre la cabeza', 'triceps', 'mancuerna', 'triceps', '',
     'overhead triceps extension|overhead triceps|overhead tricep|triceps copa|copa|extension sobre la cabeza|triceps tras nuca|extension de triceps tras nuca|triceps por encima de la cabeza'),
    ('patada-triceps', 'Patada de tríceps', 'triceps', 'mancuerna', 'triceps', '',
     'triceps kickback|kickback|patada de triceps|patadas de triceps'),
    ('press-cerrado', 'Press banca agarre cerrado', 'triceps', 'barra', 'triceps', 'pecho deltoide_anterior',
     'close grip bench press|press cerrado|press banca cerrado'),
    ('triceps-maquina', 'Tríceps en máquina', 'triceps', 'maquina', 'triceps', '',
     'triceps machine|fondos en maquina|triceps maquina|extension de triceps en maquina'),
    ('curl-muneca', 'Curl de muñeca', 'antebrazo', 'mancuerna', 'antebrazo', '',
     'wrist curl|curl de antebrazo|antebrazo|antebrazos|flexion de muneca'),
    ('curl-invertido', 'Curl invertido', 'antebrazo', 'barra', 'antebrazo biceps', '',
     'reverse curl|curl inverso|curl agarre prono'),
    ('paseo-granjero', 'Paseo del granjero', 'antebrazo', 'mancuerna', 'antebrazo trapecio', 'abdomen gluteos',
     'farmer walk|farmers walk|caminata del granjero|paseo granjero'),

    # ── Piernas ──
    ('sentadilla', 'Sentadilla', 'sentadilla', 'barra', 'cuadriceps gluteos', 'aductores lumbar isquios',
     'squat|sentadilla con barra|back squat|sentadilla libre|sentadilla trasera|sentadilla profunda'),
    ('sentadilla-frontal', 'Sentadilla frontal', 'sentadilla', 'barra', 'cuadriceps', 'gluteos abdomen',
     'front squat|sentadilla delantera'),
    ('sentadilla-goblet', 'Sentadilla goblet', 'sentadilla', 'mancuerna', 'cuadriceps gluteos', 'aductores abdomen',
     'goblet squat|sentadilla con mancuerna|sentadilla copa|sentadilla con kettlebell'),
    ('sentadilla-smith', 'Sentadilla en Smith', 'sentadilla', 'smith', 'cuadriceps gluteos', 'aductores',
     'smith squat|sentadilla multipower|sentadilla smith'),
    ('sentadilla-hack', 'Sentadilla hack', 'sentadilla', 'maquina', 'cuadriceps', 'gluteos',
     'hack squat|hack|sentadilla jaca|maquina hack'),
    ('sentadilla-pendulo', 'Sentadilla péndulo', 'sentadilla', 'maquina', 'cuadriceps', 'gluteos',
     'pendulum squat|pendulo'),
    ('sentadilla-bulgara', 'Sentadilla búlgara', 'zancadas', 'mancuerna', 'cuadriceps gluteos', 'gluteo_medio aductores isquios',
     'bulgarian split squat|bulgaras|bulgara|split squat|sentadilla bulgara con mancuernas|zancadas bulgaras|zancada bulgara'),
    ('sentadilla-sumo', 'Sentadilla sumo', 'sentadilla', 'mancuerna', 'cuadriceps gluteos aductores', 'isquios',
     'sumo squat|sentadilla sumo con mancuerna|sentadilla plie|sentadilla zumo'),
    ('sentadilla-sin-peso', 'Sentadilla sin peso', 'sentadilla', 'peso_corporal', 'cuadriceps gluteos', '',
     'air squat|sentadilla con peso corporal|sentadillas libres sin peso'),
    ('prensa', 'Prensa de pierna', 'prensa', 'maquina', 'cuadriceps gluteos', 'isquios aductores',
     'leg press|prensa|prensa 45|prensa inclinada|prensa de piernas|prensa horizontal'),
    ('zancadas', 'Zancadas', 'zancadas', 'mancuerna', 'cuadriceps gluteos', 'gluteo_medio isquios aductores',
     'lunges|lunge|estocadas|desplantes|zancada|zancadas caminando|walking lunges|zancadas con mancuernas'),
    ('step-up', 'Subidas al cajón', 'zancadas', 'mancuerna', 'cuadriceps gluteos', 'gluteo_medio isquios',
     'step up|step ups|subida al banco|subidas al banco|subida al cajon'),
    ('extension-cuadriceps', 'Extensión de cuádriceps', 'extension-cuadriceps', 'maquina', 'cuadriceps', '',
     'leg extension|leg extensions|extensiones|extension de piernas|extensiones de cuadriceps|cuadriceps en maquina|silla de cuadriceps|extension de cuadricep'),
    ('curl-femoral', 'Curl femoral', 'curl-femoral', 'maquina', 'isquios', 'pantorrillas',
     'leg curl|femoral|femorales|curl femoral acostado|lying leg curl|curl de isquios|isquios en maquina|curl femoral tumbado'),
    ('curl-femoral-sentado', 'Curl femoral sentado', 'curl-femoral', 'maquina', 'isquios', '',
     'seated leg curl|femoral sentado|curl de isquios sentado'),
    ('hip-thrust', 'Hip thrust', 'hip-thrust', 'barra', 'gluteos', 'isquios',
     'hip thrusts|empuje de cadera|hip thrust con barra|puente de gluteo con barra|elevacion de cadera con barra'),
    ('hip-thrust-maquina', 'Hip thrust en máquina', 'hip-thrust', 'maquina', 'gluteos', 'isquios',
     'glute drive|hip thrust maquina|hip thrust en maquina'),
    ('puente-gluteo', 'Puente de glúteo', 'hip-thrust', 'peso_corporal', 'gluteos', 'isquios',
     'glute bridge|puente|puente gluteos|puente de gluteos|elevacion de cadera'),
    ('patada-gluteo', 'Patada de glúteo', 'gluteo', 'polea', 'gluteos', 'isquios',
     'glute kickback|patada de gluteo en polea|kickback de gluteo|patada trasera|patada de gluteo en maquina|patada de burro|donkey kick'),
    ('aductor-abductor', 'Aductor / abductor', 'aductores', 'maquina', 'aductores gluteo_medio', '',
     'aductor abductor|abductor aductor|aductores y abductores'),
    ('aductores-maquina', 'Aductores en máquina', 'aductores', 'maquina', 'aductores', '',
     'hip adduction|aductores|aductor|maquina de aductores'),
    ('abductores-maquina', 'Abductores en máquina', 'aductores', 'maquina', 'gluteo_medio', 'gluteos',
     'hip abduction|abductores|abductor|maquina de abductores|abduccion de cadera'),
    ('abduccion-polea', 'Abducción de cadera en polea', 'gluteo', 'polea', 'gluteo_medio', 'gluteos',
     'cable hip abduction|abduccion en polea|abduccion de cadera con polea|patada lateral en polea|abduccion lateral en polea'),
    ('caminata-lateral', 'Caminata lateral con banda', 'gluteo', 'otro', 'gluteo_medio', 'gluteos',
     'lateral band walk|band walk|monster walk|caminata lateral|pasos laterales con banda|caminata con banda|caminata de cangrejo'),
    ('almejas', 'Almejas', 'gluteo', 'peso_corporal', 'gluteo_medio', 'gluteos',
     'clamshell|clamshells|almeja|almejas con banda|apertura de rodillas de lado'),
    ('pantorrilla-pie', 'Pantorrilla de pie', 'pantorrilla', 'maquina', 'pantorrillas', 'soleo',
     'standing calf raise|calf raise|calf raises|gemelos|gemelos de pie|elevacion de talones|pantorrillas|pantorrilla|pantorrilla unipodal|pantorrilla a una pierna'),
    ('pantorrilla-sentado', 'Pantorrilla sentado', 'pantorrilla', 'maquina', 'soleo', 'pantorrillas',
     'seated calf raise|gemelos sentado|soleo|pantorrilla sentada'),
    ('pantorrilla-prensa', 'Pantorrilla en prensa', 'pantorrilla', 'maquina', 'pantorrillas', 'soleo',
     'calf press|gemelos en prensa|pantorrillas en prensa'),
    ('buenos-dias', 'Buenos días', 'bisagra', 'barra', 'isquios lumbar', 'gluteos',
     'good morning|good mornings'),
    ('swing-kettlebell', 'Swing con kettlebell', 'bisagra', 'kettlebell', 'gluteos isquios', 'lumbar deltoide_anterior',
     'kettlebell swing|swing|swing con pesa rusa|pesa rusa'),

    # ── Core ──
    ('plancha', 'Plancha', 'plancha', 'peso_corporal', 'abdomen', 'oblicuos deltoide_anterior',
     'plank|plancha frontal|plancha abdominal|planchas'),
    ('plancha-lateral', 'Plancha lateral', 'plancha', 'peso_corporal', 'oblicuos', 'abdomen',
     'side plank|plancha de lado|plancha con rotacion|plancha rotacion'),
    ('crunch', 'Crunch', 'crunch', 'peso_corporal', 'abdomen', '',
     'abdominales|abs|crunch abdominal|crunches|sit ups|sit up|encogimientos abdominales|abdominales en el suelo'),
    ('crunch-polea', 'Crunch en polea', 'crunch', 'polea', 'abdomen', 'oblicuos',
     'cable crunch|crunch polea|abdominales en polea|crunch de rodillas en polea'),
    ('crunch-maquina', 'Crunch en máquina', 'crunch', 'maquina', 'abdomen', '',
     'ab machine|abdominales en maquina|crunch maquina'),
    ('crunch-bicicleta', 'Crunch bicicleta', 'crunch', 'peso_corporal', 'oblicuos abdomen', '',
     'bicycle crunch|bicicleta abdominal|abdominales bicicleta'),
    ('elevacion-piernas', 'Elevación de piernas', 'elevacion-piernas', 'peso_corporal', 'abdomen', '',
     'leg raises|leg raise|elevaciones de piernas|elevacion de piernas acostado|levantamiento de piernas'),
    ('elevacion-piernas-colgado', 'Elevación de piernas colgado', 'elevacion-piernas', 'peso_corporal', 'abdomen', 'oblicuos antebrazo',
     'hanging leg raise|elevaciones colgado|elevacion de piernas en barra|toes to bar'),
    ('elevacion-rodillas', 'Elevación de rodillas en paralelas', 'elevacion-piernas', 'peso_corporal', 'abdomen', '',
     'captain chair|knee raise|knee raises|silla romana|elevacion de rodillas|rodillas al pecho'),
    ('rueda-abdominal', 'Rueda abdominal', 'core', 'otro', 'abdomen', 'dorsales',
     'ab wheel|ab roller|rueda|rodillo abdominal'),
    ('giros-rusos', 'Giros rusos', 'rotacion', 'peso_corporal', 'oblicuos', 'abdomen',
     'russian twist|russian twists|giro ruso|twist ruso'),
    ('pallof', 'Pallof press', 'rotacion', 'polea', 'oblicuos abdomen', '',
     'pallof|press pallof|antirrotacion'),
    ('lenador', 'Leñador en polea', 'rotacion', 'polea', 'oblicuos', 'abdomen',
     'woodchopper|wood chop|lenador|lenadores'),
    ('escaladores', 'Escaladores', 'core', 'peso_corporal', 'abdomen', 'cuadriceps deltoide_anterior',
     'mountain climbers|mountain climber|escalador'),
    ('dead-bug', 'Dead bug', 'core', 'peso_corporal', 'abdomen', '',
     'bicho muerto|deadbug'),

    # ── Cardio (sin músculos: el mapa no lo pinta) ──
    ('caminadora', 'Caminadora', 'cardio', 'maquina', '', '',
     'treadmill|cinta|trotadora|cinta de correr|correr en cinta|caminadora inclinada'),
    ('caminata', 'Caminata', 'cardio', 'otro', '', '',
     'caminar|walking|paseo|salir a caminar'),
    ('correr', 'Correr', 'cardio', 'otro', '', '',
     'running|trotar|carrera|jogging|trote'),
    ('bicicleta-estatica', 'Bicicleta estática', 'cardio', 'maquina', '', '',
     'stationary bike|bici estatica|bicicleta|spinning|ciclismo indoor'),
    ('eliptica', 'Elíptica', 'cardio', 'maquina', '', '',
     'elliptical|maquina eliptica'),
    ('natacion', 'Natación', 'cardio', 'otro', '', '',
     'swimming|nadar|natacion libre|piscina|nado'),
    ('saltar-lazo', 'Saltar lazo', 'cardio', 'otro', '', '',
     'jump rope|saltar la cuerda|saltar cuerda|comba|lazo|cuerda para saltar'),
    ('remo-ergometro', 'Remo ergómetro', 'cardio', 'maquina', '', '',
     'rowing machine|maquina de remo|remo indoor|ergometro'),
    ('escaladora', 'Escaladora', 'cardio', 'maquina', '', '',
     'stair climber|stairmaster|escaleras|subir escaleras'),
    ('hiit', 'HIIT', 'cardio', 'otro', '', '',
     'intervalos|tabata|circuito|entrenamiento por intervalos'),
    ('burpees', 'Burpees', 'cardio', 'peso_corporal', '', '',
     'burpee'),
]


def _armar():
    ejercicios = {}
    for id_, nombre, familia, equipo, prim, sec, alias in _DATOS:
        primarios, secundarios = prim.split(), sec.split()
        ejercicios[id_] = {
            'id': id_, 'nombre': nombre, 'familia': familia, 'equipo': equipo,
            'grupo': MUSCULOS[primarios[0]][1] if primarios else 'Cardio',
            'primarios': primarios, 'secundarios': secundarios,
            'alias': [a for a in alias.split('|') if a],
        }
    return ejercicios


EJERCICIOS = _armar()


# ── Lo que se manda a la app (una vez; queda guardado en el navegador) ──────
def datos_app():
    return _DATOS_APP


_DATOS_APP = {
    'musculos': [{'id': k, 'nombre': n, 'grupo': g} for k, (n, g) in MUSCULOS.items()],
    'familias': FAMILIAS,
    'ejercicios': list(EJERCICIOS.values()),
}
VERSION = hashlib.sha1(json.dumps(_DATOS_APP, sort_keys=True).encode()).hexdigest()[:10]
_DATOS_APP['version'] = VERSION


# ── Músculos: validar, nombrar y derivar el grupo ───────────────────────────
def limpiar_musculos(datos):
    """{primarios, secundarios} con solo claves conocidas, sin repetir, con
    límites. 'cardio' va solo. Devuelve None si no se puede leer o queda vacío."""
    if not isinstance(datos, dict):
        return None
    vistos = set()

    def lista(valor, maximo):
        salida = []
        for m in valor if isinstance(valor, list) else []:
            m = str(m).strip().lower()
            if (m in MUSCULOS or m == CARDIO) and m not in vistos and len(salida) < maximo:
                vistos.add(m)
                salida.append(m)
        return salida

    primarios = lista(datos.get('primarios'), MAX_PRIMARIOS)
    secundarios = lista(datos.get('secundarios'), MAX_SECUNDARIOS)
    if CARDIO in primarios + secundarios:
        return {'primarios': [CARDIO], 'secundarios': []}
    if not primarios and secundarios:
        primarios, secundarios = secundarios[:1], secundarios[1:]
    return {'primarios': primarios, 'secundarios': secundarios} if primarios else None


def musculos_de(catalogo_id, musculos=None):
    """Músculos de un ejercicio: los del catálogo si está enlazado; si no, los propios."""
    e = EJERCICIOS.get(catalogo_id or '')
    if e:
        return {'primarios': list(e['primarios']), 'secundarios': list(e['secundarios'])}
    limpio = limpiar_musculos(musculos or {})
    return limpio or {'primarios': [], 'secundarios': []}


def grupo_de(catalogo_id, musculos=None):
    """El grupo grueso (Piernas, Pecho…) o None si no hay de dónde sacarlo."""
    e = EJERCICIOS.get(catalogo_id or '')
    if e:
        return e['grupo']
    primarios = musculos_de('', musculos)['primarios']
    if not primarios:
        return None
    return 'Cardio' if primarios[0] == CARDIO else MUSCULOS[primarios[0]][1]


def nombres_musculos(claves):
    return [MUSCULOS[m][0] if m in MUSCULOS else 'Cardio' for m in claves]


# ── Buscar: de un nombre escrito a mano al ejercicio del catálogo ───────────
_PALABRAS_VACIAS = {'de', 'del', 'la', 'el', 'las', 'los', 'con', 'en', 'al', 'a', 'y', 'para', 'por', 'un', 'una',
                    # unidades: "Caminadora 20 min" es la caminadora
                    'min', 'minuto', 'seg', 'segundo', 'kg', 'km', 'rep', 'serie', 'x'}
_CANTIDAD = re.compile(r'\d+[a-z]{0,3}\d*')


def normalizar(texto):
    """Minúsculas, sin tildes ni signos, sin palabras vacías y en singular simple."""
    t = unicodedata.normalize('NFKD', str(texto or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    palabras = re.sub(r'[^a-z0-9]+', ' ', t).split()
    palabras = [p[:-1] if len(p) > 3 and p.endswith('s') else p for p in palabras if not _CANTIDAD.fullmatch(p)]
    return ' '.join(p for p in palabras if p not in _PALABRAS_VACIAS)


def _indice():
    claves = {}
    for e in EJERCICIOS.values():
        for texto in [e['nombre'], *e['alias']]:
            clave = normalizar(texto)
            if clave:
                claves.setdefault(clave, e['id'])
    # Una palabra que sale en pocos ejercicios ("mag", "supino") dice más que una común ("jalon")
    frecuencia = {}
    for id_ in EJERCICIOS:
        palabras = {p for clave, i in claves.items() if i == id_ for p in clave.split()}
        for p in palabras:
            frecuencia[p] = frecuencia.get(p, 0) + 1
    total = len(EJERCICIOS)
    idf = {p: math.log(1 + total / f) for p, f in frecuencia.items()}
    por_palabra = {}
    for clave in claves:
        for p in clave.split():
            por_palabra.setdefault(p, set()).add(clave)
    return claves, idf, por_palabra, math.log(1 + total)


_CLAVES, _IDF, _POR_PALABRA, _IDF_MAX = _indice()
SEGURO = 0.8     # se enlaza solo
POSIBLE = 0.55   # se sugiere, la persona decide


def _peso(palabras):
    return sum(_IDF.get(p, _IDF_MAX) for p in palabras)


@lru_cache(maxsize=4096)
def _corregir(palabra):
    """Una palabra que no está en el catálogo se cambia por la más parecida si
    claramente es un error de tipeo ("jalom" → "jalon"). Las cortas no se tocan."""
    if palabra in _IDF or len(palabra) < 4:
        return palabra
    cercana = get_close_matches(palabra, _IDF.keys(), n=1, cutoff=0.8)
    return cercana[0] if cercana else palabra


@lru_cache(maxsize=2048)
def buscar(nombre):
    """(id, confianza de 0 a 1) del ejercicio del catálogo más parecido, o (None, 0)."""
    texto = normalizar(nombre)
    if not texto:
        return None, 0.0
    if texto in _CLAVES:
        return _CLAVES[texto], 1.0
    texto = ' '.join(_corregir(p) for p in texto.split())
    if texto in _CLAVES:
        return _CLAVES[texto], 0.95
    palabras = set(texto.split())
    candidatas = set().union(*(_POR_PALABRA.get(p, set()) for p in palabras))
    mejor, puntaje = None, 0.0
    for clave in candidatas:
        de_clave = set(clave.split())
        parecido = _peso(palabras & de_clave) / _peso(palabras | de_clave)
        p = 0.7 * parecido + 0.3 * SequenceMatcher(None, texto, clave).ratio()
        if p > puntaje:
            mejor, puntaje = clave, p
    return (_CLAVES[mejor], round(puntaje, 3)) if mejor else (None, 0.0)


def enlace_seguro(nombre):
    """El id del catálogo si el nombre se parece lo bastante como para enlazarlo sin preguntar."""
    id_, confianza = buscar(nombre)
    return id_ if confianza >= SEGURO else ''
