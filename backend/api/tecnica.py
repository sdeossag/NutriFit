"""Cómo se hace cada ejercicio del catálogo: pasos, errores comunes y un
consejo de seguridad, en lenguaje sencillo para quien empieza.

El texto va por familia (api/catalogo.py · FAMILIAS) y cada ejercicio puede
cambiarlo entero o solo algunos pasos cuando su variante se hace distinto.
Lo usa la ficha del ejercicio en la app y Bruce cuando le preguntan cómo se
hace uno.
"""
import hashlib
import json
import re
import unicodedata

from . import catalogo

# ── Por familia ─────────────────────────────────────────────────────────────
FAMILIAS = {
    'press-banca': {
        'pasos': [
            'Acuéstate con los ojos bajo la barra y los pies firmes en el suelo.',
            'Junta los omóplatos y saca un poco el pecho; agarra un poco más ancho que tus hombros.',
            'Baja el peso controlado hasta rozar el pecho, con los codos a unos 45° del cuerpo.',
            'Empuja hacia arriba hasta estirar los brazos, sin despegar la espalda del banco.',
        ],
        'errores': ['Rebotar el peso en el pecho.', 'Abrir los codos en línea con los hombros.',
                    'Levantar la cola del banco al empujar.'],
        'seguridad': 'Usa los seguros del rack o pide que alguien te asista cuando subas de peso.',
    },
    'chest-press': {
        'pasos': [
            'Ajusta el asiento para que las manijas queden a la altura de la mitad del pecho.',
            'Pega la espalda al respaldo y junta los omóplatos.',
            'Empuja hacia adelante hasta casi estirar los brazos.',
            'Regresa despacio hasta sentir el pecho estirado, sin que el peso choque.',
        ],
        'errores': ['Asiento muy alto o muy bajo: carga los hombros en vez del pecho.',
                    'Despegar la espalda del respaldo al empujar.'],
        'seguridad': 'Si sientes pinchazos en el hombro, acorta el recorrido y baja el peso.',
    },
    'aperturas': {
        'pasos': [
            'Empieza con los brazos al frente del pecho y los codos un poco flexionados.',
            'Abre los brazos en arco, sin cambiar el ángulo de los codos, hasta sentir el pecho estirado.',
            'Vuelve por el mismo arco apretando el pecho, como si abrazaras un árbol.',
        ],
        'errores': ['Doblar y estirar los codos: se vuelve un press.', 'Abrir demasiado y forzar el hombro.'],
        'seguridad': 'Usa un peso moderado: el hombro trabaja estirado y se lesiona fácil con mucho peso.',
    },
    'flexiones': {
        'pasos': [
            'Manos en el suelo un poco más anchas que los hombros y cuerpo recto de cabeza a talones.',
            'Aprieta el abdomen y los glúteos para no hundir la cadera.',
            'Baja el pecho hasta casi tocar el suelo, con los codos a unos 45° del cuerpo.',
            'Empuja el suelo hasta estirar los brazos.',
        ],
        'errores': ['Hundir la cadera o levantarla en pico.', 'Abrir los codos en cruz.', 'Hacer medio recorrido.'],
        'seguridad': 'Si aún no puedes con el cuerpo completo, apoya las rodillas o las manos en un banco.',
    },
    'fondos': {
        'pasos': [
            'Sujétate en las paralelas con los brazos estirados y los hombros lejos de las orejas.',
            'Inclina un poco el torso hacia adelante y cruza los pies.',
            'Baja doblando los codos hasta que el brazo quede paralelo al suelo.',
            'Empuja hasta estirar los brazos de nuevo.',
        ],
        'errores': ['Bajar demasiado: le exige mucho al hombro.', 'Encoger los hombros hacia las orejas.'],
        'seguridad': 'Si te duele el hombro, usa la máquina asistida o reduce el recorrido.',
    },
    'pullover': {
        'pasos': [
            'Apoya la espalda alta en el banco y sostén una mancuerna con ambas manos sobre el pecho.',
            'Con los codos un poco flexionados, lleva la mancuerna hacia atrás por encima de la cabeza.',
            'Baja hasta sentir estirados los dorsales y el pecho, sin arquear la espalda.',
            'Regresa por el mismo arco hasta encima del pecho.',
        ],
        'errores': ['Doblar y estirar los codos en cada repetición.', 'Arquear la espalda baja para bajar más.'],
        'seguridad': 'Baja solo hasta donde tus hombros se sientan cómodos.',
    },
    'jalon': {
        'pasos': [
            'Ajusta el rodillo para que los muslos queden fijos y agarra la barra un poco más ancho que los hombros.',
            'Saca el pecho e inclínate apenas hacia atrás.',
            'Baja la barra hacia la parte alta del pecho llevando los codos hacia abajo y atrás.',
            'Sube controlado hasta estirar los brazos.',
        ],
        'errores': ['Tirar con los brazos y balancear el cuerpo.', 'Bajar la barra detrás de la nuca.',
                    'Soltar el peso de golpe al subir.'],
        'seguridad': 'Baja la barra siempre por delante de la cara, nunca detrás de la nuca.',
    },
    'dominadas': {
        'pasos': [
            'Cuélgate de la barra con las manos un poco más anchas que los hombros.',
            'Baja los hombros, lejos de las orejas, y aprieta el abdomen.',
            'Sube llevando el pecho hacia la barra hasta pasar la barbilla.',
            'Baja controlado hasta estirar los brazos.',
        ],
        'errores': ['Balancearte o patear para subir.', 'Hacer medio recorrido.'],
        'seguridad': 'Si aún no puedes, usa la máquina asistida, una banda elástica o haz solo la bajada lenta.',
    },
    'remo': {
        'pasos': [
            'Colócate firme, con la espalda recta y el pecho afuera.',
            'Tira del peso llevando los codos hacia atrás, cerca del cuerpo.',
            'Aprieta los omóplatos un segundo al final.',
            'Estira los brazos despacio sin redondear la espalda.',
        ],
        'errores': ['Redondear la espalda.', 'Tirar con impulso del torso.', 'Subir los hombros hacia las orejas.'],
        'seguridad': 'Mantén la espalda recta todo el tiempo; si se redondea, baja el peso.',
    },
    'peso-muerto': {
        'pasos': [
            'Pies a lo ancho de la cadera, con la barra sobre la mitad del pie.',
            'Baja la cadera, agarra la barra y endereza la espalda con el pecho afuera.',
            'Empuja el suelo con las piernas y sube con la barra pegada al cuerpo.',
            'Arriba, aprieta los glúteos sin echarte hacia atrás; baja por el mismo camino.',
        ],
        'errores': ['Redondear la espalda.', 'Alejar la barra del cuerpo.',
                    'Subir primero la cadera y después la espalda.'],
        'seguridad': 'Aprende la técnica con poco peso. Si se te redondea la espalda, el peso es demasiado.',
    },
    'lumbares': {
        'pasos': [
            'Ajusta el banco para que el borde quede justo bajo la cadera.',
            'Cruza los brazos en el pecho y baja con la espalda recta.',
            'Sube hasta que el cuerpo quede en línea recta.',
            'Baja controlado.',
        ],
        'errores': ['Subir más allá de la línea recta y arquear la espalda.', 'Hacerlo con impulso.'],
        'seguridad': 'Si tienes dolor lumbar, consulta antes y hazlo lento y con poco recorrido.',
    },
    'encogimientos': {
        'pasos': [
            'De pie, con una mancuerna en cada mano y los brazos estirados a los lados.',
            'Sube los hombros hacia las orejas en línea recta.',
            'Aprieta un segundo arriba.',
            'Baja despacio.',
        ],
        'errores': ['Girar los hombros en círculo.', 'Doblar los codos para ayudarte.'],
        'seguridad': 'Mantén el cuello quieto, mirando al frente.',
    },
    'press-hombros': {
        'pasos': [
            'Siéntate o párate con la espalda recta y el peso a la altura de los hombros.',
            'Aprieta el abdomen y los glúteos.',
            'Empuja hacia arriba hasta estirar los brazos sobre la cabeza.',
            'Baja controlado hasta la altura de la barbilla.',
        ],
        'errores': ['Arquear la espalda baja para empujar.', 'Bajar el peso muy poco.'],
        'seguridad': 'Si te molesta el hombro, lleva los codos un poco hacia adelante, no del todo abiertos.',
    },
    'elevaciones-laterales': {
        'pasos': [
            'De pie, con una mancuerna en cada mano a los lados y los codos un poco flexionados.',
            'Sube los brazos hacia los lados hasta la altura de los hombros.',
            'Piensa en llevar el peso hacia afuera, no hacia arriba.',
            'Baja despacio, en unos 2 segundos.',
        ],
        'errores': ['Balancear el cuerpo para subir.', 'Subir los hombros hacia las orejas.', 'Usar demasiado peso.'],
        'seguridad': 'Aquí rinde el peso ligero: no subas más allá de la altura de los hombros.',
    },
    'elevaciones-frontales': {
        'pasos': [
            'De pie, con las mancuernas frente a los muslos.',
            'Sube los brazos al frente hasta la altura de los hombros, con los codos apenas flexionados.',
            'Baja despacio.',
        ],
        'errores': ['Balancear el torso.', 'Subir por encima de la cabeza.'],
        'seguridad': 'Peso ligero y controlado: el brazo estirado hace mucha palanca sobre el hombro.',
    },
    'deltoide-posterior': {
        'pasos': [
            'Inclina el torso hacia adelante con la espalda recta (o siéntate en la máquina).',
            'Con los codos un poco flexionados, abre los brazos hacia los lados.',
            'Aprieta la parte de atrás de los hombros arriba.',
            'Baja despacio.',
        ],
        'errores': ['Hacer el movimiento con la espalda en vez de con los hombros.', 'Usar impulso.'],
        'seguridad': 'Usa poco peso: es un músculo pequeño.',
    },
    'remo-menton': {
        'pasos': [
            'De pie, con la barra frente a los muslos y las manos a la anchura de los hombros.',
            'Sube la barra pegada al cuerpo llevando los codos hacia arriba y afuera.',
            'Para cuando los codos lleguen a la altura de los hombros.',
            'Baja despacio.',
        ],
        'errores': ['Agarrar la barra con las manos muy juntas.', 'Subir los codos por encima de los hombros.'],
        'seguridad': 'Si sientes pinchazos en el hombro, cámbialo por elevaciones laterales.',
    },
    'curl-biceps': {
        'pasos': [
            'De pie, con los brazos estirados y los codos pegados al cuerpo.',
            'Sube el peso doblando solo los codos.',
            'Aprieta el bíceps arriba un segundo.',
            'Baja despacio hasta estirar casi del todo.',
        ],
        'errores': ['Balancear el cuerpo para subir.', 'Mover los codos hacia adelante.', 'Bajar de golpe.'],
        'seguridad': 'Si necesitas impulso para subir, el peso es demasiado.',
    },
    'triceps': {
        'pasos': [
            'Frente a la polea alta, agarra la barra o la cuerda con los codos pegados al cuerpo.',
            'Estira los brazos hacia abajo sin mover los codos.',
            'Aprieta el tríceps abajo un segundo.',
            'Sube despacio hasta que los antebrazos queden paralelos al suelo.',
        ],
        'errores': ['Despegar los codos del cuerpo.', 'Echar el cuerpo encima del peso.'],
        'seguridad': 'Codos quietos: si se mueven, el peso es demasiado.',
    },
    'antebrazo': {
        'pasos': [
            'Sentado, apoya los antebrazos en los muslos con las muñecas por fuera de las rodillas.',
            'Deja bajar la mancuerna abriendo un poco los dedos.',
            'Sube doblando solo la muñeca.',
            'Baja despacio.',
        ],
        'errores': ['Mover el antebrazo.', 'Usar demasiado peso.'],
        'seguridad': 'Movimiento corto y lento: las muñecas se resienten con mucho peso.',
    },
    'sentadilla': {
        'pasos': [
            'Pies a la anchura de los hombros, con las puntas un poco hacia afuera.',
            'Saca el pecho, aprieta el abdomen y lleva la cadera hacia atrás y abajo.',
            'Baja hasta que los muslos queden paralelos al suelo, o hasta donde te deje tu movilidad.',
            'Sube empujando el suelo con todo el pie.',
        ],
        'errores': ['Juntar las rodillas hacia adentro.', 'Levantar los talones.', 'Redondear la espalda abajo.'],
        'seguridad': 'Con barra, usa el rack con los seguros a la altura de tu sentadilla.',
    },
    'zancadas': {
        'pasos': [
            'De pie, con una mancuerna en cada mano.',
            'Da un paso largo al frente.',
            'Baja la rodilla de atrás hacia el suelo hasta que ambas rodillas queden a unos 90°.',
            'Empuja con el pie de adelante para volver.',
        ],
        'errores': ['Que la rodilla de adelante se vaya hacia adentro.', 'Dar pasos muy cortos.'],
        'seguridad': 'Si pierdes el equilibrio, hazlo sin peso o cerca de una pared.',
    },
    'prensa': {
        'pasos': [
            'Espalda y cadera pegadas al respaldo; pies en la plataforma a la anchura de los hombros.',
            'Quita los seguros y baja la plataforma doblando las rodillas.',
            'Baja hasta unos 90° sin despegar la cola del asiento.',
            'Empuja con todo el pie, sin bloquear las rodillas arriba.',
        ],
        'errores': ['Bloquear las rodillas al estirar.', 'Despegar la cadera del asiento al bajar.'],
        'seguridad': 'Nunca estires las rodillas de golpe: se pueden doblar hacia atrás.',
    },
    'extension-cuadriceps': {
        'pasos': [
            'Ajusta el respaldo para que la rodilla quede alineada con el eje de la máquina.',
            'Pon el rodillo sobre los tobillos.',
            'Estira las piernas y aprieta el cuádriceps arriba.',
            'Baja despacio.',
        ],
        'errores': ['Patear el peso con impulso.', 'Levantar la cadera del asiento.'],
        'seguridad': 'Si te molesta la rodilla, acorta el recorrido y baja el peso.',
    },
    'curl-femoral': {
        'pasos': [
            'Ajusta la máquina para que la rodilla quede alineada con el eje.',
            'Pon el rodillo justo encima de los talones.',
            'Dobla las rodillas llevando los talones hacia la cola.',
            'Regresa despacio.',
        ],
        'errores': ['Levantar la cadera.', 'Soltar el peso de golpe.'],
        'seguridad': 'Movimiento controlado: los isquios se lesionan con los tirones.',
    },
    'hip-thrust': {
        'pasos': [
            'Apoya la parte alta de la espalda en el borde de un banco, con la barra sobre la cadera.',
            'Pies apoyados a la anchura de la cadera; arriba, las rodillas quedan a unos 90°.',
            'Sube la cadera apretando los glúteos hasta que el torso quede paralelo al suelo.',
            'Baja controlado sin sentarte en el suelo.',
        ],
        'errores': ['Arquear la espalda baja arriba.', 'Empujar con las puntas de los pies.'],
        'seguridad': 'Pon un cojín en la barra para no lastimarte la cadera.',
    },
    'gluteo': {
        'pasos': [
            'Ponte la tobillera de la polea baja en un tobillo y agárrate de la máquina.',
            'Con el torso un poco inclinado y el abdomen firme, lleva la pierna hacia atrás.',
            'Aprieta el glúteo al final, sin arquear la espalda.',
            'Regresa despacio.',
        ],
        'errores': ['Arquear la espalda baja.', 'Balancear la pierna.'],
        'seguridad': 'Recorrido corto y controlado: se mueve la cadera, no la espalda.',
    },
    'aductores': {
        'pasos': [
            'Siéntate en la máquina con la espalda apoyada y ajusta la apertura a tu movilidad.',
            'Junta (aductores) o abre (abductores) las piernas en un movimiento controlado.',
            'Aprieta un segundo al final.',
            'Regresa despacio, sin que el peso choque.',
        ],
        'errores': ['Abrir más de lo que tu cadera permite.', 'Hacerlo con impulso.'],
        'seguridad': 'Empieza con poca apertura y poco peso: la ingle se lesiona con facilidad.',
    },
    'pantorrilla': {
        'pasos': [
            'Apoya la punta de los pies en el borde de la plataforma.',
            'Baja los talones hasta sentir estirada la pantorrilla.',
            'Sube en puntas lo más alto que puedas.',
            'Aprieta arriba un segundo y baja despacio.',
        ],
        'errores': ['Rebotar abajo.', 'Hacer medio recorrido.'],
        'seguridad': 'Baja despacio: el tendón de Aquiles no se lleva bien con los rebotes.',
    },
    'bisagra': {
        'pasos': [
            'De pie, con la barra sobre la espalda alta y las rodillas un poco flexionadas.',
            'Lleva la cadera hacia atrás inclinando el torso con la espalda recta.',
            'Baja hasta sentir estirados los isquios.',
            'Sube empujando la cadera hacia adelante.',
        ],
        'errores': ['Redondear la espalda.', 'Doblar mucho las rodillas.'],
        'seguridad': 'Empieza con muy poco peso: la espalda trabaja con mucha palanca.',
    },
    'plancha': {
        'pasos': [
            'Apoya los antebrazos en el suelo con los codos bajo los hombros.',
            'Estira las piernas y apóyate en las puntas de los pies.',
            'Pon el cuerpo recto de cabeza a talones: aprieta el abdomen y los glúteos.',
            'Respira normal y aguanta mientras mantengas la postura.',
        ],
        'errores': ['Hundir la cadera.', 'Levantar la cola en pico.', 'Aguantar la respiración.'],
        'seguridad': 'Si te duele la espalda baja, para: es señal de que se hundió la cadera.',
    },
    'crunch': {
        'pasos': [
            'Boca arriba, con las rodillas dobladas y los pies apoyados.',
            'Pon las manos en el pecho o tocando las sienes, sin jalar la cabeza.',
            'Despega los hombros del suelo acercando las costillas a la cadera.',
            'Baja despacio.',
        ],
        'errores': ['Jalar el cuello con las manos.', 'Subir con impulso.'],
        'seguridad': 'Mira al techo y deja espacio entre la barbilla y el pecho.',
    },
    'elevacion-piernas': {
        'pasos': [
            'Boca arriba, con las manos bajo la cola o a los lados.',
            'Pega la espalda baja al suelo.',
            'Sube las piernas, estiradas o dobladas, hasta formar 90° con el cuerpo.',
            'Baja despacio sin que se despegue la espalda.',
        ],
        'errores': ['Arquear la espalda al bajar.', 'Usar impulso.'],
        'seguridad': 'Si se te arquea la espalda, dobla las rodillas o acorta el recorrido.',
    },
    'core': {
        'pasos': [
            'Mantén el abdomen firme y la espalda recta.',
            'Muévete despacio y con control.',
            'Respira sin aguantar el aire.',
        ],
        'errores': ['Arquear la espalda baja.', 'Ir rápido sin control.'],
        'seguridad': 'Si te duele la espalda baja, para y acorta el recorrido.',
    },
    'rotacion': {
        'pasos': [
            'Abdomen firme y espalda recta.',
            'Gira desde el tronco, no solo con los brazos.',
            'Ve y vuelve de forma controlada.',
        ],
        'errores': ['Redondear la espalda.', 'Girar con impulso.'],
        'seguridad': 'Empieza sin peso o con muy poco: a la columna no le gustan los giros bruscos.',
    },
    'cardio': {
        'pasos': [
            'Empieza con 5 minutos suaves para calentar.',
            'Mantén un ritmo en el que puedas hablar con frases cortas.',
            'Termina con unos minutos suaves para bajar el ritmo.',
        ],
        'errores': ['Empezar demasiado fuerte.', 'Olvidarte de tomar agua.'],
        'seguridad': 'Si sientes mareo, dolor en el pecho o te falta el aire más de lo normal, para.',
    },
}

# ── Variantes que se hacen distinto ─────────────────────────────────────────
# 'cambia' reemplaza pasos sueltos (por posición); 'pasos', 'errores' y
# 'seguridad' reemplazan la lista o el texto completo.
EJERCICIOS = {
    'press-banca-inclinado': {'cambia': {
        0: 'Ajusta el banco a 30–45° y acuéstate con los ojos bajo la barra.',
        2: 'Baja la barra controlada hasta la parte alta del pecho, con los codos a unos 45° del cuerpo.'}},
    'press-banca-declinado': {'cambia': {
        0: 'Asegura las piernas en el banco declinado y acuéstate con los ojos bajo la barra.',
        2: 'Baja la barra controlada hasta la parte baja del pecho.'}},
    'press-mancuernas-plano': {'pasos': [
        'Siéntate con las mancuernas sobre los muslos y acuéstate llevándolas al pecho.',
        'Junta los omóplatos y apoya bien los pies en el suelo.',
        'Baja las mancuernas controladas a los lados del pecho, con los codos a unos 45°.',
        'Empuja hacia arriba juntándolas un poco, sin chocarlas.'],
        'seguridad': 'Al terminar, lleva las mancuernas al pecho y siéntate con ellas; no las sueltes a los lados.'},
    'press-mancuernas-inclinado': {'pasos': [
        'Ajusta el banco a 30–45°, siéntate con las mancuernas sobre los muslos y recuéstate llevándolas al pecho.',
        'Junta los omóplatos y apoya bien los pies en el suelo.',
        'Baja las mancuernas controladas a los lados de la parte alta del pecho.',
        'Empuja hacia arriba juntándolas un poco, sin chocarlas.'],
        'seguridad': 'Al terminar, lleva las mancuernas al pecho y siéntate con ellas; no las sueltes a los lados.'},
    'press-smith-inclinado': {'cambia': {
        0: 'Pon el banco a 30–45° dentro de la Smith, de modo que la barra baje a la parte alta del pecho.',
        2: 'Gira la barra para soltarla y bájala controlada hasta rozar la parte alta del pecho.'},
        'seguridad': 'Ajusta los topes de la Smith un poco por encima de tu pecho.'},
    'aperturas-inclinadas': {'cambia': {
        0: 'Recuéstate en un banco a 30–45° con una mancuerna en cada mano sobre el pecho y los codos un poco flexionados.'}},
    'cruce-poleas-bajo': {'pasos': [
        'Pon las dos poleas abajo, agarra un agarre en cada mano y da un paso al frente.',
        'Con los codos un poco flexionados, sube las manos en arco hacia el frente hasta juntarlas a la altura del pecho alto.',
        'Aprieta el pecho un segundo arriba.',
        'Baja despacio por el mismo arco.']},
    'flexiones-diamante': {'cambia': {
        0: 'Manos juntas bajo el pecho, formando un rombo con los pulgares y los índices; cuerpo recto.',
        2: 'Baja el pecho hacia las manos con los codos pegados al cuerpo.'}},
    'fondos-banco': {'pasos': [
        'Siéntate al borde de un banco con las manos a los lados de la cadera y los dedos hacia adelante.',
        'Saca la cola del banco con las piernas dobladas (o estiradas, si quieres más dificultad).',
        'Baja doblando los codos hacia atrás hasta unos 90°.',
        'Empuja hasta estirar los brazos.'],
        'errores': ['Alejar mucho la espalda del banco.', 'Abrir los codos hacia los lados.', 'Bajar más de 90°.'],
        'seguridad': 'No bajes más de 90° si sientes molestia en la parte de adelante del hombro.'},
    'pullover-polea': {'pasos': [
        'De pie frente a la polea alta, agarra la barra o la cuerda con los brazos estirados.',
        'Inclina un poco el torso hacia adelante, con la espalda recta.',
        'Lleva la barra en arco hasta los muslos, con los codos casi estirados.',
        'Sube despacio hasta sentir estirados los dorsales.'],
        'errores': ['Doblar los codos: se convierte en un jalón.', 'Mover el torso para ayudarte.']},
    'remo-mancuerna': {'pasos': [
        'Apoya una rodilla y una mano en el banco, con la espalda recta y paralela al suelo.',
        'Deja colgar la mancuerna con el brazo estirado.',
        'Tira llevando el codo hacia la cadera, cerca del cuerpo.',
        'Baja despacio hasta estirar el brazo.']},
    'remo-barra': {'pasos': [
        'De pie, con las rodillas un poco flexionadas, inclina el torso unos 45° con la espalda recta.',
        'Agarra la barra un poco más ancho que los hombros, con los brazos estirados.',
        'Tira de la barra hacia el ombligo llevando los codos hacia atrás.',
        'Baja controlado sin mover el torso.']},
    'remo-polea-baja': {'pasos': [
        'Siéntate con los pies apoyados y las rodillas un poco flexionadas.',
        'Agarra el agarre con la espalda recta y el pecho afuera.',
        'Tira hacia el abdomen llevando los codos atrás, sin echar el torso hacia atrás.',
        'Regresa despacio estirando los brazos, sin redondear la espalda.']},
    'remo-invertido': {'pasos': [
        'Acuéstate bajo una barra baja y agárrala con los brazos estirados.',
        'Pon el cuerpo recto de cabeza a talones, apoyado en los talones.',
        'Tira del pecho hacia la barra juntando los omóplatos.',
        'Baja controlado hasta estirar los brazos.'],
        'errores': ['Dejar caer la cadera.', 'Tirar solo con los brazos, sin juntar los omóplatos.']},
    'peso-muerto-rumano': {'pasos': [
        'De pie, con la barra en las manos y las rodillas un poco flexionadas.',
        'Lleva la cadera hacia atrás y baja la barra pegada a las piernas, con la espalda recta.',
        'Baja hasta sentir estirados los isquios, más o menos a media pierna.',
        'Sube empujando la cadera hacia adelante y aprieta los glúteos.'],
        'errores': ['Doblar mucho las rodillas: se vuelve una sentadilla.', 'Redondear la espalda para bajar más.']},
    'peso-muerto-sumo': {'cambia': {
        0: 'Pies bastante más abiertos que los hombros, puntas hacia afuera y la barra sobre la mitad del pie.',
        1: 'Baja la cadera, agarra la barra por dentro de las piernas y endereza la espalda.'}},
    'superman': {'pasos': [
        'Acuéstate boca abajo con los brazos estirados al frente.',
        'Levanta a la vez brazos, pecho y piernas unos centímetros.',
        'Sostén 2 segundos apretando los glúteos y la espalda.',
        'Baja despacio.'],
        'errores': ['Subir demasiado y forzar la espalda baja.', 'Doblar el cuello para mirar al frente.']},
    'press-arnold': {'cambia': {
        0: 'Sentado, empieza con las mancuernas frente a la cara y las palmas mirándote.',
        2: 'Empuja hacia arriba girando las palmas hasta que miren al frente.',
        3: 'Baja girando de nuevo hasta la posición inicial.'}},
    'face-pull': {'pasos': [
        'Pon la polea a la altura de la cara, con una cuerda.',
        'Tira de la cuerda hacia la frente separando las manos.',
        'Termina con los codos altos y las manos a los lados de la cabeza.',
        'Regresa despacio.'],
        'errores': ['Bajar los codos y tirar hacia el pecho.', 'Echar el cuerpo hacia atrás.']},
    'curl-predicador': {'cambia': {0: 'Apoya la parte de atrás de los brazos en el banco predicador, con los brazos casi estirados.'}},
    'curl-concentrado': {'cambia': {0: 'Sentado, apoya el codo en la cara interna del muslo, con el brazo estirado.'}},
    'curl-inclinado': {'cambia': {0: 'Recuéstate en un banco inclinado con los brazos colgando y estirados.'}},
    'curl-martillo': {'cambia': {1: 'Sube el peso doblando solo los codos, con las palmas mirándose entre sí.'}},
    'triceps-frances': {'pasos': [
        'Acuéstate con la barra sobre el pecho y los brazos estirados.',
        'Baja la barra hacia la frente doblando solo los codos.',
        'Mantén los codos apuntando al techo, sin abrirlos.',
        'Estira los brazos de nuevo.'],
        'errores': ['Abrir los codos.', 'Mover los hombros para ayudarte.'],
        'seguridad': 'Baja despacio: la barra va hacia tu cabeza. Con barra Z cuidas las muñecas.'},
    'triceps-copa': {'pasos': [
        'Sentado o de pie, sostén una mancuerna con ambas manos sobre la cabeza.',
        'Baja la mancuerna detrás de la cabeza doblando los codos.',
        'Mantén los codos apuntando al frente, cerca de la cabeza.',
        'Estira los brazos hacia arriba.'],
        'errores': ['Abrir los codos.', 'Arquear la espalda baja.']},
    'patada-triceps': {'pasos': [
        'Inclina el torso con apoyo en un banco y sube el codo hasta la altura del torso.',
        'Estira el brazo hacia atrás hasta dejarlo recto.',
        'Aprieta un segundo.',
        'Regresa despacio sin mover el codo.'],
        'errores': ['Mover el hombro en vez del codo.', 'Usar impulso.']},
    'press-cerrado': {'pasos': [
        'Acostado en el banco, agarra la barra a la anchura de los hombros.',
        'Baja la barra a la parte baja del pecho con los codos pegados al cuerpo.',
        'Empuja hasta estirar los brazos.'],
        'errores': ['Agarrar demasiado cerrado: carga las muñecas.', 'Abrir los codos.'],
        'seguridad': 'Usa seguros o pide asistencia, como en el press banca.'},
    'triceps-maquina': {'pasos': [
        'Ajusta el asiento para que los codos queden alineados con el eje de la máquina.',
        'Agarra las manijas con los codos pegados al cuerpo.',
        'Estira los brazos y aprieta el tríceps.',
        'Regresa despacio.']},
    'curl-invertido': {'pasos': [
        'De pie, agarra la barra con las palmas hacia abajo.',
        'Sube doblando los codos, sin despegarlos del cuerpo.',
        'Baja despacio.'],
        'errores': ['Doblar las muñecas.', 'Balancear el cuerpo.']},
    'paseo-granjero': {'pasos': [
        'Agarra una mancuerna pesada en cada mano.',
        'Párate derecho: hombros atrás y abdomen firme.',
        'Camina con pasos cortos y controlados.',
        'Suelta las mancuernas doblando las rodillas, no la espalda.'],
        'errores': ['Inclinarte hacia un lado.', 'Encoger los hombros.'],
        'seguridad': 'Levántalas y suéltalas como en un peso muerto, con la espalda recta.'},
    'sentadilla-frontal': {'cambia': {
        1: 'Con la barra apoyada delante de los hombros y los codos altos, saca el pecho y baja la cadera.'}},
    'sentadilla-goblet': {'cambia': {
        1: 'Sostén la mancuerna pegada al pecho, saca el pecho y lleva la cadera hacia atrás y abajo.'},
        'seguridad': 'Mantén la mancuerna pegada al cuerpo: si se aleja, te tira hacia adelante.'},
    'sentadilla-sumo': {'cambia': {
        0: 'Pies bastante más abiertos que los hombros, con las puntas hacia afuera.'},
        'seguridad': 'Las rodillas siguen la dirección de las puntas de los pies.'},
    'sentadilla-hack': {'cambia': {0: 'Apoya la espalda y los hombros en la máquina, pies a la anchura de los hombros.'},
                        'seguridad': 'Quita y pon los seguros de la máquina con las piernas estiradas.'},
    'sentadilla-pendulo': {'cambia': {0: 'Apoya la espalda y los hombros en la máquina, pies a la anchura de los hombros.'},
                           'seguridad': 'Quita y pon los seguros de la máquina con las piernas estiradas.'},
    'sentadilla-smith': {'seguridad': 'Ajusta los topes de la Smith a la altura de tu sentadilla.'},
    'sentadilla-sin-peso': {'seguridad': 'Si te cuesta el equilibrio, estira los brazos al frente o baja hasta una silla.'},
    'sentadilla-bulgara': {'pasos': [
        'Apoya el empeine del pie de atrás en un banco.',
        'Pon el pie de adelante lo bastante lejos para bajar recto.',
        'Baja la cadera hasta que el muslo de adelante quede paralelo al suelo.',
        'Sube empujando con el talón de adelante.']},
    'step-up': {'pasos': [
        'Ponte frente a un banco o cajón estable.',
        'Sube un pie completo al banco.',
        'Empuja con esa pierna hasta quedar de pie arriba.',
        'Baja controlado con la misma pierna.'],
        'errores': ['Impulsarte con el pie de abajo.', 'Usar un cajón demasiado alto.']},
    'curl-femoral-sentado': {'cambia': {1: 'Pon el rodillo de abajo justo encima de los talones y baja el de arriba sobre los muslos.'}},
    'hip-thrust-maquina': {'cambia': {
        0: 'Siéntate en la máquina con la espalda alta en el respaldo y el cinturón sobre la cadera.'},
        'seguridad': 'Ajusta el cinturón para que no se mueva al subir.'},
    'puente-gluteo': {'pasos': [
        'Acuéstate boca arriba con las rodillas dobladas y los pies apoyados.',
        'Aprieta el abdomen y sube la cadera hasta alinear hombros, cadera y rodillas.',
        'Aprieta los glúteos 1 o 2 segundos arriba.',
        'Baja despacio.'],
        'seguridad': 'No arquees la espalda: el movimiento sale de la cadera.'},
    'aductores-maquina': {'cambia': {1: 'Junta las piernas en un movimiento controlado.'}},
    'abductores-maquina': {'cambia': {1: 'Abre las piernas hacia afuera en un movimiento controlado.'}},
    'abduccion-polea': {'cambia': {
        0: 'De lado a la polea baja, ponte la tobillera en el tobillo más lejano y agárrate de la máquina.',
        1: 'Con el torso recto y el abdomen firme, lleva esa pierna hacia afuera, alejándola de la otra.',
        2: 'Aprieta el glúteo al final, sin inclinar el torso.'},
        'errores': ['Inclinar el torso hacia el lado contrario.', 'Balancear la pierna.']},
    'caminata-lateral': {'pasos': [
        'Ponte una banda elástica alrededor de las piernas, arriba de las rodillas o en los tobillos.',
        'Flexiona un poco las rodillas y la cadera, con el pecho afuera.',
        'Da pasos cortos hacia un lado sin juntar del todo los pies, con la banda siempre tensa.',
        'Haz los mismos pasos de regreso hacia el otro lado.'],
        'errores': ['Dejar que las rodillas se vayan hacia adentro.', 'Balancear el torso de lado a lado.']},
    'almejas': {'pasos': [
        'Acuéstate de lado con las rodillas dobladas, los pies juntos y la cabeza apoyada en el brazo.',
        'Con los pies siempre juntos, abre la rodilla de arriba como una almeja.',
        'Aprieta el glúteo un segundo arriba, sin girar la cadera hacia atrás.',
        'Baja despacio.'],
        'errores': ['Girar la cadera hacia atrás para abrir más.', 'Separar los pies.'],
        'seguridad': 'Cuando te quede fácil, ponte una banda arriba de las rodillas en vez de ir más rápido.'},
    'pantorrilla-sentado': {'cambia': {0: 'Siéntate con la punta de los pies en la plataforma y el rodillo sobre las rodillas.'}},
    'swing-kettlebell': {'pasos': [
        'Pies un poco más anchos que los hombros, con la pesa en el suelo delante de ti.',
        'Llévala hacia atrás entre las piernas, con la cadera atrás y la espalda recta.',
        'Empuja la cadera hacia adelante con fuerza: la pesa sube sola hasta el pecho.',
        'Déjala caer y repite el movimiento de cadera.'],
        'errores': ['Subir la pesa con los brazos.', 'Hacer una sentadilla en vez de llevar la cadera atrás.'],
        'seguridad': 'Espalda recta siempre: el impulso sale de la cadera.'},
    'plancha-lateral': {'pasos': [
        'De lado, apoya un antebrazo con el codo bajo el hombro.',
        'Pon los pies uno sobre otro y sube la cadera.',
        'Deja el cuerpo recto de cabeza a pies.',
        'Aguanta y cambia de lado.'],
        'errores': ['Dejar caer la cadera.', 'Girar el torso hacia el suelo.']},
    'crunch-bicicleta': {'pasos': [
        'Boca arriba, con las manos en las sienes y las piernas levantadas.',
        'Lleva un codo hacia la rodilla contraria mientras estiras la otra pierna.',
        'Cambia de lado como si pedalearas.',
        'Hazlo lento y controlado.'],
        'errores': ['Jalar el cuello.', 'Ir muy rápido sin girar el torso.']},
    'crunch-polea': {'pasos': [
        'Arrodíllate frente a la polea alta con la cuerda a los lados de la cabeza.',
        'Enrolla el torso llevando los codos hacia los muslos.',
        'Aprieta el abdomen abajo.',
        'Sube despacio sin mover la cadera.'],
        'errores': ['Bajar con la cadera en vez de enrollar el torso.', 'Tirar con los brazos.']},
    'crunch-maquina': {'cambia': {
        0: 'Siéntate en la máquina y ajusta el asiento para que las manijas queden a la altura del pecho.',
        1: 'Agarra las manijas sin tirar con los brazos.'}},
    'elevacion-piernas-colgado': {'pasos': [
        'Cuélgate de la barra con los brazos estirados.',
        'Sin balancearte, sube las piernas al frente.',
        'Llega a la altura de la cadera o más.',
        'Baja despacio.'],
        'errores': ['Balancear el cuerpo.', 'Bajar de golpe.']},
    'elevacion-rodillas': {'pasos': [
        'Apoya los antebrazos en la silla romana o cuélgate de la barra.',
        'Sube las rodillas hacia el pecho enrollando un poco la cadera.',
        'Baja despacio, sin balancearte.'],
        'errores': ['Balancear el cuerpo.', 'Subir solo las rodillas sin enrollar la cadera.']},
    'rueda-abdominal': {'pasos': [
        'De rodillas, agarra la rueda bajo los hombros.',
        'Rueda hacia adelante con el abdomen firme y la espalda recta.',
        'Llega hasta donde puedas sin hundir la cadera.',
        'Regresa tirando con el abdomen.'],
        'errores': ['Hundir la cadera.', 'Ir más lejos de lo que puedes controlar.']},
    'escaladores': {'pasos': [
        'En posición de flexión, con las manos bajo los hombros.',
        'Lleva una rodilla al pecho y regrésala.',
        'Alterna las piernas a buen ritmo.',
        'Mantén la cadera baja y el cuerpo recto.'],
        'errores': ['Subir la cadera.', 'Adelantar los hombros por delante de las manos.']},
    'dead-bug': {'pasos': [
        'Boca arriba, con los brazos hacia el techo y las rodillas dobladas a 90° en el aire.',
        'Pega la espalda baja al suelo.',
        'Estira a la vez un brazo hacia atrás y la pierna contraria.',
        'Regresa y cambia de lado.'],
        'errores': ['Despegar la espalda baja.', 'Ir rápido.']},
    'giros-rusos': {'pasos': [
        'Sentado, inclina el torso hacia atrás con la espalda recta y los pies apoyados o levantados.',
        'Junta las manos o sostén un peso frente al pecho.',
        'Gira el torso de un lado a otro.',
        'Mueve los hombros, no solo los brazos.']},
    'pallof': {'pasos': [
        'De lado a la polea, a la altura del pecho, agarra el agarre con ambas manos.',
        'Aléjate hasta sentir tensión, con los pies a la anchura de los hombros.',
        'Estira los brazos al frente sin dejar que la polea te gire.',
        'Regresa las manos al pecho y repite.'],
        'errores': ['Dejar que el torso gire.', 'Arquear la espalda.']},
    'lenador': {'pasos': [
        'De lado a la polea alta, agarra el agarre con ambas manos.',
        'Tira en diagonal hacia la cadera contraria girando el torso.',
        'Gira el pie de atrás para acompañar el movimiento.',
        'Regresa despacio.']},
    'burpees': {'pasos': [
        'De pie, baja en cuclillas y apoya las manos en el suelo.',
        'Lleva los pies atrás hasta quedar en plancha.',
        'Regresa los pies hacia las manos.',
        'Ponte de pie y salta con los brazos arriba.'],
        'errores': ['Hundir la cadera en la plancha.', 'Caer duro del salto.']},
    'saltar-lazo': {'pasos': [
        'Codos cerca del cuerpo: el lazo gira con las muñecas.',
        'Salta poco, en las puntas de los pies.',
        'Empieza con series cortas y descansa entre ellas.'],
        'errores': ['Saltar demasiado alto.', 'Girar el lazo con los brazos enteros.']},
}


def _armar():
    tecnicas = {}
    for id_, e in catalogo.EJERCICIOS.items():
        base, propia = FAMILIAS[e['familia']], EJERCICIOS.get(id_, {})
        pasos = list(propia.get('pasos', base['pasos']))
        for i, texto in propia.get('cambia', {}).items():
            pasos[i] = texto
        tecnicas[id_] = {
            'pasos': pasos,
            'errores': list(propia.get('errores', base['errores'])),
            'seguridad': propia.get('seguridad', base['seguridad']),
        }
    return tecnicas


TECNICAS = _armar()
VERSION = hashlib.sha1(json.dumps(TECNICAS, sort_keys=True).encode()).hexdigest()[:10]


def datos_app():
    return {'version': VERSION, 'ejercicios': TECNICAS}


def tecnica_de(id_):
    return TECNICAS.get(id_)


# ── Bruce: ¿le están preguntando cómo se hace un ejercicio? ────────────────
_INTENCION = re.compile(
    r'\b(como (se )?(ha[cg]\w*|realiz\w*|ejecut\w*|deb\w*)'
    r'|tecnica|forma correcta|bien hech[oa]|postura|ensena|ensename|explica|explicame'
    r'|que musculos?|que trabaja|para que sirve)\b'
)


def _plano(texto):
    t = unicodedata.normalize('NFKD', str(texto or '').lower())
    return ''.join(c for c in t if not unicodedata.combining(c))


def _indice_frases():
    """Frase normalizada → id: nombres y alias de cada ejercicio y, de respaldo,
    el nombre de la familia (que lleva al primer ejercicio de esa familia)."""
    frases = {}
    for e in catalogo.EJERCICIOS.values():
        if e['familia'] == 'cardio':   # una ficha de cardio no le dice nada a quien pregunta técnica
            continue
        for texto in [e['nombre'], *e['alias']]:
            clave = catalogo.normalizar(texto)
            if clave:
                frases.setdefault(clave, e['id'])
    for familia, nombre in catalogo.FAMILIAS.items():
        clave = catalogo.normalizar(nombre)
        primero = next((e['id'] for e in catalogo.EJERCICIOS.values() if e['familia'] == familia), None)
        if clave and primero and familia != 'cardio':
            frases.setdefault(clave, primero)
    return frases


_FRASES = _indice_frases()
_MAX_PALABRAS = max(len(f.split()) for f in _FRASES)


def ejercicio_pedido(mensaje):
    """El id del ejercicio del catálogo por el que pregunta cómo se hace, o None.
    Se queda con la frase más larga que aparezca ("peso muerto rumano" antes que
    "peso muerto")."""
    if not _INTENCION.search(_plano(mensaje)):
        return None
    palabras = catalogo.normalizar(mensaje).split()
    for largo in range(min(_MAX_PALABRAS, len(palabras)), 0, -1):
        for i in range(len(palabras) - largo + 1):
            id_ = _FRASES.get(' '.join(palabras[i:i + largo]))
            if id_:
                return id_
    return None


def texto_bruce(id_):
    """La ficha para el prompt de Bruce."""
    e, t = catalogo.EJERCICIOS[id_], TECNICAS[id_]
    musculos = ', '.join(catalogo.nombres_musculos(e['primarios']))
    return (f"FICHA QUE VE DEBAJO DE TU MENSAJE: {e['nombre']} (trabaja {musculos}).\n"
            f"Pasos: {' '.join(t['pasos'])}\n"
            f"Errores comunes: {' '.join(t['errores'])}\n"
            f"Seguridad: {t['seguridad']}\n"
            'Ya ve en la tarjeta el cuerpo con los músculos y todos los pasos: responde en 2 o 3 '
            'oraciones con las 2 claves que más importan y el error más común. No enumeres los pasos.')
