// Animaciones de los ejercicios: qué vista explica mejor el movimiento (de
// lado, de frente o de espaldas), la pose de inicio y la de final, con qué
// peso y en qué ritmo. Cada ejercicio usa la de su familia, salvo las
// variantes que se hacen distinto (su propia animación, o ninguna mientras
// no la tenga: la ficha muestra igual el cuerpo y los pasos).
//
// Lado: ángulos absolutos de lib/animacion/lado.js (0 = de pie, positivo =
// sentido del reloj; mirando a la derecha, negativo lleva el brazo al frente).
// Frente/espalda: hombro = abducción (0 colgando, 90 en cruz, 180 arriba),
// codo = flexión en el mismo plano. Las coordenadas son las de cada dibujo.

// Ritmo: [segundos, texto, tramo]. Tramos: 'ida' (de inicio a final),
// 'fin' (quieto en el final), 'vuelta' y 'inicio'.
const ritmo = (ida, fin, vuelta, inicio, t = [1, 0.35, 1.5, 0.6]) =>
  [[t[0], ida, 'ida'], [t[1], fin, 'fin'], [t[2], vuelta, 'vuelta'], [t[3], inicio, 'inicio']]

const suave = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
const TRAMO = { ida: (t) => suave(t), fin: () => 1, vuelta: (t) => 1 - suave(t), inicio: () => 0 }

export const duracion = (r) => r.reduce((n, f) => n + f[0], 0)

/** [p de 0 a 1, texto del tramo] en el segundo `seg` del ciclo. */
export function enFase(r, seg) {
  let t = seg % duracion(r)
  for (const [d, texto, tramo] of r) {
    if (t < d) return [TRAMO[tramo](t / d), texto]
    t -= d
  }
  return [0, r[0][1]]
}

// Banco plano bajo la espalda (press) y banco de apoyo (hip thrust)
const BANCO_PRESS = { tipo: 'banco', x1: -800, x2: -215, y: 826 }
const BANCO_HIP = { tipo: 'banco', x1: -800, x2: -515, y: 818 }

export const ANIMACIONES = {
  // ── De lado ──
  curl: {
    vista: 'lado', pesa: 'mancuerna',
    desde: { brazo: -2, antebrazo: -6 }, hasta: { brazo: -8, antebrazo: -142 },
    ritmo: ritmo('Sube', 'Aprieta', 'Baja controlado', 'Abajo'),
  },
  'elevacion-frontal': {
    vista: 'lado', pesa: 'mancuerna',
    desde: { brazo: -4, antebrazo: -10 }, hasta: { brazo: -88, antebrazo: -96 },
    ritmo: ritmo('Sube al frente', 'Arriba', 'Baja controlado', 'Abajo'),
  },
  'triceps-polea': {
    vista: 'lado', pesa: 'agarre', polea: [190, -40],
    desde: { tronco: 8, brazo: 6, antebrazo: -98 }, hasta: { tronco: 8, brazo: 4, antebrazo: -6 },
    ritmo: ritmo('Estira los brazos', 'Aprieta', 'Sube controlado', 'Arriba', [0.9, 0.35, 1.3, 0.5]),
  },
  'sentadilla-barra': {
    vista: 'lado', pesa: 'barra',
    desde: { pierna: 2, tronco: 6 }, hasta: { pierna: 30, muslo: -80, tronco: 40 },
    agarre: { desde: { pieza: 'tronco', punto: [-40, 182] } },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Sube empujando el suelo', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'sentadilla-frontal': {
    vista: 'lado', pesa: 'barra',
    desde: { pierna: 2, tronco: 2 }, hasta: { pierna: 34, muslo: -80, tronco: 24 },
    agarre: { desde: { pieza: 'tronco', punto: [62, 178] }, codo: -1 },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Sube empujando el suelo', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'sentadilla-goblet': {
    vista: 'lado', pesa: 'vertical',
    desde: { tronco: 2 }, hasta: { pierna: 32, muslo: -78, tronco: 34 },
    agarre: { desde: { pieza: 'tronco', punto: [104, 262] } },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Sube empujando el suelo', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'sentadilla-libre': {
    vista: 'lado',
    desde: { tronco: 2 }, hasta: { pierna: 32, muslo: -80, tronco: 32, brazo: -84, antebrazo: -88 },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Sube empujando el suelo', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'peso-muerto': {
    vista: 'lado', pesa: 'barra',
    desde: { pierna: 20, muslo: -72, tronco: 42 }, hasta: { pierna: 0, muslo: 0, tronco: 0 },
    agarre: { desde: [48, 873], hasta: [16, 618] },
    ritmo: ritmo('Sube con la barra pegada', 'Aprieta los glúteos', 'Baja controlado', 'Abajo', [1.2, 0.4, 1.4, 0.6]),
  },
  'peso-muerto-rumano': {
    vista: 'lado', pesa: 'barra',
    desde: {}, hasta: { pierna: 2, muslo: -24, tronco: 65 },
    agarre: { desde: [16, 618], hasta: [38, 765] },
    ritmo: ritmo('Cadera atrás, espalda recta', 'Siente los isquios', 'Sube empujando la cadera', 'Arriba', [1.5, 0.3, 1.2, 0.6]),
  },
  remo: {
    vista: 'lado', pesa: 'barra',
    desde: { pierna: 12, muslo: -42, tronco: 52 }, hasta: {},
    agarre: { desde: { pieza: 'hombro', punto: [6, 410] }, hasta: { pieza: 'tronco', punto: [78, 430] } },
    ritmo: ritmo('Tira con los codos', 'Aprieta la espalda', 'Baja controlado', 'Brazos estirados', [0.9, 0.35, 1.4, 0.5]),
  },
  'press-banca': {
    vista: 'lado', pesa: 'barra', accesorios: [BANCO_PRESS],
    desde: { pierna: -20, muslo: -88, tronco: -90 }, hasta: {},
    agarre: { desde: [-598, 336], hasta: [-536, 624] },
    ritmo: ritmo('Baja controlado', 'Roza el pecho', 'Empuja', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'hip-thrust': {
    vista: 'lado', pesa: 'barra', accesorios: [BANCO_HIP],
    fijo: { hombro: [-540, 740] }, desde: { tronco: -58 }, hasta: { tronco: -92 },
    agarre: { desde: { pieza: 'tronco', punto: [64, 500] } },
    ritmo: ritmo('Sube apretando los glúteos', 'Aprieta', 'Baja controlado', 'Abajo', [1, 0.5, 1.4, 0.4]),
  },
  puente: {
    vista: 'lado',
    fijo: { hombro: [-560, 912] }, desde: { tronco: -90, brazo: -80, antebrazo: -84 }, hasta: { tronco: -112 },
    ritmo: ritmo('Sube la cadera', 'Aprieta los glúteos', 'Baja despacio', 'Abajo', [1, 0.6, 1.4, 0.4]),
  },

  // ── De frente ──
  'press-hombros': {
    vista: 'frente', pesa: 'mancuerna',
    desde: { hombro: 80, codo: 100 }, hasta: { hombro: 160, codo: 16 },
    ritmo: ritmo('Empuja', 'Arriba', 'Baja controlado', 'Abajo', [1, 0.3, 1.5, 0.6]),
  },
  'elevaciones-laterales': {
    vista: 'frente', pesa: 'mancuerna',
    desde: { hombro: -8, codo: 2 }, hasta: { hombro: 80, codo: 10 },
    ritmo: ritmo('Sube hacia los lados', 'Arriba', 'Baja controlado', 'Abajo'),
  },

  // ── De espaldas (se ven los dorsales y el trapecio) ──
  jalon: {
    vista: 'espalda', pesa: 'barra', polea: true,
    desde: { hombro: 162, codo: 12 }, hasta: { hombro: 52, codo: 120 },
    ritmo: ritmo('Tira hacia el pecho', 'Aprieta', 'Sube controlado', 'Arriba', [1, 0.35, 1.5, 0.5]),
  },
  dominadas: {
    vista: 'espalda', pesa: 'barra', colgado: true,
    desde: { hombro: 162, codo: 12 }, hasta: { hombro: 52, codo: 120 },
    ritmo: ritmo('Sube', 'Arriba', 'Baja controlado', 'Colgado', [1, 0.35, 1.5, 0.5]),
  },
  encogimientos: {
    vista: 'espalda', pesa: 'mancuerna',
    desde: { hombro: 4, codo: 2 }, hasta: { hombro: 4, codo: 2, sube: 26 },
    ritmo: ritmo('Sube los hombros', 'Aprieta', 'Baja', 'Abajo', [0.7, 0.5, 1, 0.5]),
  },
}

// Variantes que solo cambian el peso
ANIMACIONES['press-militar'] = { ...ANIMACIONES['press-hombros'], pesa: 'barra' }
ANIMACIONES['press-banca-mancuernas'] = { ...ANIMACIONES['press-banca'], pesa: 'mancuerna' }
ANIMACIONES['remo-mancuerna'] = { ...ANIMACIONES.remo, pesa: 'mancuerna' }
ANIMACIONES['hip-thrust-maquina'] = { ...ANIMACIONES['hip-thrust'], pesa: null }

const POR_FAMILIA = {
  'curl-biceps': 'curl', 'elevaciones-frontales': 'elevacion-frontal', triceps: 'triceps-polea',
  sentadilla: 'sentadilla-barra', 'peso-muerto': 'peso-muerto', remo: 'remo', 'press-banca': 'press-banca',
  'hip-thrust': 'hip-thrust', 'press-hombros': 'press-hombros', 'elevaciones-laterales': 'elevaciones-laterales',
  jalon: 'jalon', dominadas: 'dominadas', encogimientos: 'encogimientos',
}

// null = se hace distinto a su familia y todavía no tiene animación
const POR_EJERCICIO = {
  'sentadilla-frontal': 'sentadilla-frontal', 'sentadilla-goblet': 'sentadilla-goblet', 'sentadilla-sumo': 'sentadilla-goblet',
  'sentadilla-sin-peso': 'sentadilla-libre', 'sentadilla-hack': null, 'sentadilla-pendulo': null,
  'peso-muerto-rumano': 'peso-muerto-rumano',
  'remo-mancuerna': 'remo-mancuerna', 'remo-pecho-apoyado': 'remo-mancuerna',
  'remo-maquina': null, 'remo-polea-baja': null, 'remo-mag': null, 'remo-invertido': null,
  'press-mancuernas-plano': 'press-banca-mancuernas', 'press-cerrado': 'press-banca',
  'press-banca-inclinado': null, 'press-banca-declinado': null, 'press-mancuernas-inclinado': null, 'press-smith-inclinado': null,
  'hip-thrust-maquina': 'hip-thrust-maquina', 'puente-gluteo': 'puente',
  'press-militar': 'press-militar', 'press-arnold': null,
  'elevaciones-laterales-polea': null, 'elevaciones-laterales-maquina': null,
  'curl-predicador': null, 'curl-inclinado': null, 'curl-concentrado': null, 'curl-maquina': null, 'curl-polea': null,
  'triceps-frances': null, 'triceps-copa': null, 'patada-triceps': null, 'triceps-maquina': null,
  'jalon-unilateral': null,
}

/** La animación de un ejercicio del catálogo ({ id, familia }), o null. */
export function animacionDe(ejercicio) {
  if (!ejercicio) return null
  const clave = ejercicio.id in POR_EJERCICIO ? POR_EJERCICIO[ejercicio.id] : POR_FAMILIA[ejercicio.familia]
  return clave ? ANIMACIONES[clave] : null
}
