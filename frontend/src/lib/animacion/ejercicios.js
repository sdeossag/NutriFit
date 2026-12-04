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

// Acostado boca arriba en el banco plano (press, pullover, francés)
const ACOSTADO = { pierna: -20, muslo: -88, tronco: -90 }

const rad = (g) => (g * Math.PI) / 180
const redondo = ([x, y]) => [Math.round(x), Math.round(y)]

// Respaldo detrás de la espalda, para un tronco con ese ángulo y la cadera
// ahí: va de `desde` a `hasta` (distancia por la columna desde la cadera)
function respaldo([cx, cy], tronco, { desde = -20, hasta = 540, atras = 88, poste } = {}) {
  const u = [Math.sin(rad(tronco)), -Math.cos(rad(tronco))]    // hacia la cabeza
  const n = [-Math.cos(rad(tronco)), -Math.sin(rad(tronco))]   // hacia la espalda
  const p = (d) => redondo([cx + n[0] * atras + u[0] * d, cy + n[1] * atras + u[1] * d])
  return { tipo: 'tabla', a: p(desde), b: p(hasta), ...(poste != null ? { poste: p(poste) } : {}) }
}

// Asiento bajo la cadera (sentado derecho), con su poste al suelo
const asiento = ([cx, cy], de = -130, a = 150) =>
  ({ tipo: 'tabla', a: [cx + de, cy + 112], b: [cx + a, cy + 112], poste: [cx + 10, cy + 112] })

// Sentado en una máquina o banco: cadera ahí y los pies en el suelo
const SENTADO = [0, 720]

// Barra para colgarse vista de punta, con su soporte detrás
const BARRA_COLGAR = [
  { tipo: 'tabla', a: [-10, -290], b: [-330, -290], grosor: 18 },
  { tipo: 'tabla', a: [-330, -290], b: [-330, 1002], grosor: 22 },
  { tipo: 'barra', c: [-10, -290], r: 20 },
]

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

  // ── Pecho ──
  'press-inclinado': {
    vista: 'lado', pesa: 'barra', raiz: 'cadera',
    accesorios: [asiento([-300, 715], -110, 90), respaldo([-300, 715], -55, { poste: 260 })],
    desde: { cadera: [-300, 715], tobillo: [-20, 958], tronco: -55 }, hasta: {},
    agarre: { desde: [-560, 140], hasta: { pieza: 'tronco', punto: [150, 235] } },
    ritmo: ritmo('Baja a la parte alta del pecho', 'Roza el pecho', 'Empuja', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'chest-press': {
    vista: 'lado', pesa: 'mango', raiz: 'cadera',
    accesorios: [asiento(SENTADO), respaldo(SENTADO, -6, { hasta: 470 })],
    desde: { cadera: SENTADO, tobillo: [210, 958], tronco: -6 }, hasta: {},
    agarre: { desde: { pieza: 'tronco', punto: [150, 340] }, hasta: { pieza: 'hombro', punto: [395, 30] } },
    ritmo: ritmo('Empuja al frente', 'Aprieta el pecho', 'Vuelve controlado', 'Atrás', [1, 0.3, 1.4, 0.5]),
  },
  flexiones: {
    vista: 'lado', raiz: 'punta',
    desde: { pierna: 64, muslo: 64, tronco: 64, pie: 60 }, hasta: { pierna: 84, muslo: 84, tronco: 84 },
    agarre: { desde: [720, 985] },
    ritmo: ritmo('Baja con el cuerpo recto', 'Abajo', 'Empuja el suelo', 'Arriba', [1.3, 0.25, 1, 0.5]),
  },
  fondos: {
    vista: 'lado', raiz: 'cadera',
    accesorios: [{ tipo: 'tabla', a: [-110, 545], b: [240, 545], grosor: 22, poste: [210, 545] }],
    desde: { cadera: [0, 420], tronco: 12, muslo: -20, pierna: 100, pie: 125 }, hasta: { cadera: [30, 640], tronco: 30 },
    agarre: { desde: [70, 532] },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Empuja hacia arriba', 'Arriba', [1.3, 0.3, 1, 0.5]),
  },
  'fondos-banco': {
    vista: 'lado', raiz: 'cadera',
    accesorios: [{ tipo: 'banco', x1: -420, x2: -40, y: 760 }],
    desde: { cadera: [-10, 665], tobillo: [331, 958], tronco: 0 }, hasta: { cadera: [10, 840], tronco: 5 },
    agarre: { desde: [-80, 755] },
    ritmo: ritmo('Baja doblando los codos', 'Abajo', 'Empuja hacia arriba', 'Arriba', [1.3, 0.3, 1, 0.5]),
  },
  pullover: {
    vista: 'lado', pesa: 'vertical', pesaGiro: 0, accesorios: [BANCO_PRESS],
    desde: { ...ACOSTADO, brazo: 185, antebrazo: 173 }, hasta: { brazo: 95, antebrazo: 83 },
    ritmo: ritmo('Baja detrás de la cabeza', 'Estira', 'Sube con los brazos casi rectos', 'Arriba', [1.5, 0.3, 1.2, 0.5]),
  },
  'pullover-polea': {
    vista: 'lado', pesa: 'agarre', polea: [560, -120],
    desde: { pierna: 4, muslo: -6, tronco: 22, brazo: -140, antebrazo: -145 }, hasta: { brazo: -12, antebrazo: -16 },
    ritmo: ritmo('Baja con los brazos rectos', 'Aprieta', 'Sube controlado', 'Arriba', [1, 0.3, 1.4, 0.5]),
  },

  // ── Espalda ──
  'remo-polea': {
    vista: 'lado', pesa: 'agarre', raiz: 'cadera', polea: [610, 820],
    accesorios: [{ tipo: 'banco', x1: -240, x2: 230, y: 865 }, { tipo: 'tabla', a: [462, 760], b: [462, 1002], grosor: 30 }],
    desde: { cadera: [0, 770], tobillo: [400, 870], pie: -85, tronco: 18 }, hasta: { tronco: -6 },
    agarre: { desde: { pieza: 'hombro', punto: [395, 70] }, hasta: { pieza: 'tronco', punto: [110, 410] } },
    ritmo: ritmo('Tira hacia el abdomen', 'Aprieta la espalda', 'Estira controlado', 'Brazos estirados', [1, 0.35, 1.4, 0.5]),
  },
  'remo-maquina': {
    vista: 'lado', pesa: 'mango', raiz: 'cadera',
    accesorios: [asiento(SENTADO), { tipo: 'tabla', a: [178, 380], b: [178, 560], grosor: 34, poste: [178, 560] }],
    desde: { cadera: SENTADO, tobillo: [230, 958], tronco: 4 }, hasta: {},
    agarre: { desde: { pieza: 'hombro', punto: [380, 40] }, hasta: { pieza: 'tronco', punto: [40, 385] } },
    ritmo: ritmo('Tira con los codos', 'Aprieta la espalda', 'Estira controlado', 'Brazos estirados', [1, 0.35, 1.4, 0.5]),
  },
  'remo-invertido': {
    vista: 'lado',
    accesorios: [{ tipo: 'tabla', a: [-530, 470], b: [-530, 1002], grosor: 18 }, { tipo: 'barra', c: [-530, 470], r: 22, delante: true }],
    desde: { tobillo: [0, 954], pierna: -80, muslo: -80, tronco: -80, pie: -80 }, hasta: { pierna: -56, muslo: -56, tronco: -56, pie: -56 },
    agarre: { desde: [-530, 470] },
    ritmo: ritmo('Lleva el pecho a la barra', 'Aprieta', 'Baja controlado', 'Brazos estirados', [1, 0.35, 1.4, 0.5]),
  },
  hiperextension: {
    vista: 'lado',
    accesorios: [
      { tipo: 'tabla', a: [-60, 990], b: [460, 990], grosor: 20 },
      { tipo: 'tabla', a: [400, 990], b: [370, 700], grosor: 24 },
      { tipo: 'tabla', pieza: 'muslo', a: [98, 515], b: [98, 650], grosor: 44 },
      { tipo: 'tabla', pieza: 'pie', a: [-50, 1022], b: [130, 1022], grosor: 24 },
      { tipo: 'rodillo', pieza: 'pierna', c: [-68, 905], r: 28 },
    ],
    desde: { tobillo: [0, 880], pierna: 45, muslo: 45, pie: 45, tronco: 125, brazo: 95, antebrazo: 275 },
    hasta: { tronco: 45, brazo: 15, antebrazo: 195 },
    ritmo: ritmo('Sube hasta alinear el cuerpo', 'Aprieta', 'Baja controlado', 'Abajo', [1.1, 0.4, 1.4, 0.5]),
  },
  superman: {
    vista: 'lado', raiz: 'cadera',
    desde: { cadera: [0, 935], tronco: 84, muslo: 92, pierna: 92, pie: 170, brazo: -92, antebrazo: -92 },
    hasta: { tronco: 70, muslo: 106, pierna: 108, pie: 182, brazo: -106, antebrazo: -108 },
    ritmo: ritmo('Sube brazos y piernas', 'Mantén', 'Baja despacio', 'Abajo', [1, 1, 1.2, 0.6]),
  },
  'face-pull': {
    vista: 'lado', pesa: 'agarre', polea: [640, 140],
    desde: { tronco: -4 }, hasta: {},
    agarre: { desde: { pieza: 'hombro', punto: [400, 20] }, hasta: { pieza: 'tronco', punto: [70, 60] }, codo: -1 },
    ritmo: ritmo('Tira hacia la frente', 'Codos altos', 'Estira controlado', 'Brazos estirados', [1, 0.4, 1.3, 0.5]),
  },

  // ── Brazos ──
  'curl-predicador': {
    vista: 'lado', pesa: 'barra', raiz: 'cadera',
    accesorios: [asiento(SENTADO), { tipo: 'tabla', a: [150, 640], b: [150, 1002], grosor: 26 },
      { tipo: 'tabla', pieza: 'brazo', a: [-72, 212], b: [-72, 405], grosor: 40, delante: true }],
    desde: { cadera: SENTADO, tobillo: [210, 958], tronco: 12, brazo: -42, antebrazo: -60 }, hasta: { antebrazo: -165 },
    ritmo: ritmo('Sube', 'Aprieta', 'Baja controlado', 'Abajo', [1, 0.35, 1.5, 0.5]),
  },
  'curl-inclinado': {
    vista: 'lado', pesa: 'mancuerna', raiz: 'cadera',
    accesorios: [asiento(SENTADO), respaldo(SENTADO, -35, { poste: 250 })],
    desde: { cadera: SENTADO, tobillo: [230, 958], tronco: -35, brazo: 2, antebrazo: -2 }, hasta: { antebrazo: -135 },
    ritmo: ritmo('Sube sin mover el codo', 'Aprieta', 'Baja hasta estirar', 'Abajo', [1, 0.35, 1.5, 0.5]),
  },
  'curl-concentrado': {
    vista: 'lado', pesa: 'mancuerna', raiz: 'cadera',
    accesorios: [{ tipo: 'banco', x1: -260, x2: 110, y: 815 }],
    desde: { cadera: SENTADO, tobillo: [250, 958], tronco: 38, brazo: -6, antebrazo: -8 }, hasta: { antebrazo: -150 },
    ritmo: ritmo('Sube', 'Aprieta', 'Baja controlado', 'Abajo', [1, 0.35, 1.5, 0.5]),
  },
  'triceps-frances': {
    vista: 'lado', pesa: 'barra', accesorios: [BANCO_PRESS],
    desde: { ...ACOSTADO, brazo: 168, antebrazo: 172 }, hasta: { antebrazo: 62 },
    ritmo: ritmo('Baja hacia la frente', 'Abajo', 'Estira los brazos', 'Arriba', [1.4, 0.3, 1, 0.5]),
  },
  'triceps-copa': {
    vista: 'lado', pesa: 'vertical', pesaGiro: 0,
    desde: { brazo: 176, antebrazo: 172 }, hasta: { antebrazo: 22 },
    ritmo: ritmo('Baja detrás de la cabeza', 'Abajo', 'Estira los brazos', 'Arriba', [1.4, 0.3, 1, 0.5]),
  },
  'patada-triceps': {
    vista: 'lado', pesa: 'mancuerna',
    desde: { pierna: 10, muslo: -30, tronco: 68, brazo: 78, antebrazo: 2 }, hasta: { antebrazo: 80 },
    ritmo: ritmo('Estira el brazo atrás', 'Aprieta', 'Vuelve controlado', 'Codo quieto', [0.9, 0.35, 1.3, 0.5]),
  },

  // ── Piernas ──
  zancada: {
    vista: 'lado', pesa: 'mancuerna', raiz: 'cadera',
    desde: { cadera: [-240, 600], tobillo: [0, 958], tronco: 2, brazo: 0, antebrazo: -3 }, hasta: { cadera: [-250, 745], tronco: 4 },
    otra: { desde: { punta: [-520, 1000], pie: 40 }, hasta: { pie: 62 } },
    ritmo: ritmo('Baja recto', 'Rodilla cerca del suelo', 'Sube empujando adelante', 'Arriba', [1.3, 0.3, 1, 0.5]),
  },
  bulgara: {
    vista: 'lado', pesa: 'mancuerna', raiz: 'cadera',
    accesorios: [{ tipo: 'banco', x1: -760, x2: -470, y: 790 }],
    desde: { cadera: [-220, 560], tobillo: [0, 958], tronco: 8, brazo: 0, antebrazo: -3 }, hasta: { cadera: [-250, 735], tronco: 14 },
    otra: { desde: { punta: [-560, 788], pie: 70 } },
    ritmo: ritmo('Baja recto', 'Abajo', 'Sube con la pierna de adelante', 'Arriba', [1.3, 0.3, 1, 0.5]),
  },
  'step-up': {
    vista: 'lado', pesa: 'mancuerna', raiz: 'cadera',
    accesorios: [{ tipo: 'caja', x1: -70, x2: 210, y: 852 }],
    desde: { cadera: [-150, 560], tobillo: [0, 808], tronco: 14, brazo: 0, antebrazo: -3 }, hasta: { cadera: [-10, 355], tronco: 4 },
    otra: { desde: { punta: [-330, 1000], pie: 30 }, hasta: { punta: [-40, 860], pie: 40 } },
    ritmo: ritmo('Sube empujando con la pierna de arriba', 'Arriba', 'Baja controlado', 'Abajo', [1.1, 0.3, 1.3, 0.5]),
  },
  prensa: {
    vista: 'lado', raiz: 'cadera',
    accesorios: [asiento(SENTADO, -150, 130), respaldo(SENTADO, -55, { hasta: 520, poste: 120 }),
      { tipo: 'tabla', a: [205, 615], b: [600, 220], grosor: 22, poste: [255, 565] },
      { tipo: 'tabla', pieza: 'pie', a: [-80, 1022], b: [160, 1022], grosor: 26 }],
    desde: { cadera: SENTADO, tobillo: [180, 540], pie: -135, tronco: -55 },
    hasta: { tobillo: [305, 415] },
    agarre: { desde: [-40, 770] },
    ritmo: ritmo('Empuja la plataforma', 'Sin bloquear las rodillas', 'Baja controlado', 'Rodillas al pecho', [1, 0.3, 1.5, 0.5]),
  },
  'extension-cuadriceps': {
    vista: 'lado', raiz: 'cadera',
    accesorios: [asiento(SENTADO, -140, 180), respaldo(SENTADO, -12, { hasta: 430 }),
      { tipo: 'tabla', pieza: 'pierna', a: [64, 745], b: [64, 900], grosor: 14 }, { tipo: 'rodillo', pieza: 'pierna', c: [64, 902], r: 30 }],
    desde: { cadera: SENTADO, tronco: -12, muslo: -88, pierna: 8, pie: 8, brazo: 10, antebrazo: -20 }, hasta: { pierna: -84, pie: -84 },
    ritmo: ritmo('Estira las piernas', 'Aprieta', 'Baja controlado', 'Abajo', [1, 0.4, 1.5, 0.5]),
  },
  'curl-femoral': {
    vista: 'lado', raiz: 'cadera',
    accesorios: [{ tipo: 'banco', x1: -200, x2: 720, y: 880 }, { tipo: 'rodillo', pieza: 'pierna', c: [-58, 905], r: 30 }],
    desde: { cadera: [0, 800], tronco: 86, muslo: 92, pierna: 94, pie: 94, brazo: -60, antebrazo: -95 }, hasta: { pierna: 172, pie: 172 },
    ritmo: ritmo('Lleva los talones arriba', 'Aprieta', 'Baja controlado', 'Abajo', [1, 0.35, 1.5, 0.5]),
  },
  'curl-femoral-sentado': {
    vista: 'lado', raiz: 'cadera',
    accesorios: [asiento(SENTADO, -140, 180), respaldo(SENTADO, -14, { hasta: 430 }),
      { tipo: 'rodillo', c: [205, 630], r: 30 }, { tipo: 'rodillo', pieza: 'pierna', c: [-58, 905], r: 30 }],
    desde: { cadera: SENTADO, tronco: -14, muslo: -88, pierna: -80, pie: -80, brazo: 10, antebrazo: -20 }, hasta: { pierna: 18, pie: 18 },
    ritmo: ritmo('Lleva los talones abajo', 'Aprieta', 'Vuelve controlado', 'Piernas estiradas', [1, 0.35, 1.5, 0.5]),
  },
  'patada-gluteo': {
    vista: 'lado', polea: [380, 960], cable: 'tobillo2',
    accesorios: [
      { tipo: 'tabla', a: [420, 300], b: [420, 1002], grosor: 34 },
      { tipo: 'tabla', a: [300, 480], b: [420, 480], grosor: 16 },
      { tipo: 'barra', c: [300, 480], r: 20, delante: true },
    ],
    desde: { pierna: 4, muslo: -6, tronco: 30 }, hasta: {},
    otra: { delante: true, desde: { muslo: -4, pierna: 6, pie: 0 }, hasta: { muslo: 42, pierna: 40, pie: 30 } },
    agarre: { desde: [300, 480] },
    ritmo: ritmo('Lleva la pierna atrás', 'Aprieta el glúteo', 'Vuelve controlado', 'Abajo', [0.9, 0.4, 1.3, 0.4]),
  },
  'pantorrilla-pie': {
    vista: 'lado', raiz: 'punta',
    accesorios: [{ tipo: 'caja', x1: 10, x2: 230, y: 960 }, { tipo: 'tabla', pieza: 'tronco', a: [-170, 168], b: [170, 168], grosor: 30 }],
    desde: { punta: [82, 958], pie: -14 }, hasta: { pie: 26 },
    agarre: { desde: { pieza: 'tronco', punto: [70, 165] } },
    ritmo: ritmo('Sube en puntas', 'Aprieta arriba', 'Baja estirando', 'Abajo', [0.8, 0.5, 1.2, 0.4]),
  },
  'pantorrilla-sentado': {
    vista: 'lado', raiz: 'cadera',
    accesorios: [asiento(SENTADO), { tipo: 'caja', x1: 190, x2: 330, y: 962 }, { tipo: 'rodillo', pieza: 'muslo', c: [86, 700], r: 30 }],
    desde: { cadera: SENTADO, tobillo: [153, 930], pie: -8, tronco: 4 }, hasta: { tobillo: [185, 886], pie: 26 },
    ritmo: ritmo('Sube los talones', 'Aprieta arriba', 'Baja estirando', 'Abajo', [0.8, 0.5, 1.2, 0.4]),
  },
  'sentadilla-hack': {
    vista: 'lado',
    accesorios: [{ tipo: 'tabla', pieza: 'tronco', a: [-98, 470], b: [-98, 110], grosor: 38 }],
    desde: { pierna: -12, muslo: -8, tronco: -18, brazo: -10, antebrazo: -160 }, hasta: { pierna: 30, muslo: -95 },
    ritmo: ritmo('Baja controlado', 'Abajo', 'Empuja la plataforma', 'Arriba', [1.5, 0.3, 1.1, 0.6]),
  },
  'buenos-dias': {
    vista: 'lado', pesa: 'barra',
    desde: {}, hasta: { pierna: 4, muslo: -20, tronco: 72 },
    agarre: { desde: { pieza: 'tronco', punto: [-40, 182] } },
    ritmo: ritmo('Cadera atrás, espalda recta', 'Siente los isquios', 'Sube empujando la cadera', 'Arriba', [1.5, 0.3, 1.2, 0.6]),
  },
  swing: {
    vista: 'lado', pesa: 'kettlebell', pesaGiro: 0,
    desde: { pierna: 14, muslo: -40, tronco: 62, brazo: 22, antebrazo: 18 }, hasta: { pierna: 0, muslo: 0, tronco: -3, brazo: -92, antebrazo: -95 },
    ritmo: ritmo('Empuja con la cadera', 'Arriba', 'Deja que baje entre las piernas', 'Atrás', [0.6, 0.15, 0.7, 0.15]),
  },

  // ── Abdomen ──
  plancha: {
    vista: 'lado', raiz: 'punta',
    desde: { pierna: 78, muslo: 78, tronco: 78, pie: 64, brazo: 2, antebrazo: -88 }, hasta: {},
    ritmo: ritmo('Cuerpo recto', 'Aprieta abdomen y glúteos', 'Respira', 'Mantén', [1.5, 1.5, 1.5, 1.5]),
  },
  crunch: {
    vista: 'lado', raiz: 'cadera',
    desde: { cadera: [0, 925], tobillo: [330, 958], tronco: -90, brazo: -120, antebrazo: 60 }, hasta: { tronco: -60, brazo: -90, antebrazo: 90 },
    ritmo: ritmo('Sube los hombros', 'Aprieta', 'Baja despacio', 'Abajo', [0.9, 0.4, 1.2, 0.4]),
  },
  'crunch-polea': {
    vista: 'lado', pesa: 'agarre', raiz: 'cadera', polea: [250, -300],
    desde: { cadera: [60, 745], tobillo: [-170, 970], pie: 175, tronco: 12 }, hasta: { tronco: 58 },
    agarre: { desde: { pieza: 'tronco', punto: [62, 40] } },
    ritmo: ritmo('Enrolla el tronco hacia abajo', 'Aprieta', 'Sube controlado', 'Arriba', [1, 0.4, 1.3, 0.4]),
  },
  'crunch-maquina': {
    vista: 'lado', pesa: 'mango', raiz: 'cadera',
    accesorios: [asiento(SENTADO), { tipo: 'tabla', pieza: 'tronco', a: [132, 185], b: [132, 320], grosor: 30 }],
    desde: { cadera: SENTADO, tobillo: [200, 958], tronco: -5 }, hasta: { tronco: 35 },
    agarre: { desde: { pieza: 'tronco', punto: [60, 165] } },
    ritmo: ritmo('Enrolla el tronco', 'Aprieta', 'Vuelve controlado', 'Arriba', [1, 0.4, 1.3, 0.4]),
  },
  'crunch-bicicleta': {
    vista: 'lado', raiz: 'cadera',
    desde: { cadera: [0, 925], tronco: -72, muslo: -100, pierna: -100, pie: -100 }, hasta: { muslo: -195, pierna: -100 },
    otra: { desde: { muslo: -195, pierna: -100, pie: -100 }, hasta: { muslo: -100, pierna: -100 } },
    agarre: { desde: { pieza: 'tronco', punto: [-20, 50] } },
    ritmo: ritmo('Codo a la rodilla contraria', 'Gira', 'Cambia de lado', 'Gira', [0.8, 0.2, 0.8, 0.2]),
  },
  'elevacion-piernas': {
    vista: 'lado', raiz: 'cadera',
    desde: { cadera: [0, 925], tronco: -90, muslo: -94, pierna: -94, pie: -94, brazo: -90, antebrazo: -90 },
    hasta: { muslo: -178, pierna: -178, pie: -178 },
    ritmo: ritmo('Sube las piernas rectas', 'Arriba', 'Baja sin tocar el suelo', 'Abajo', [1.1, 0.3, 1.5, 0.4]),
  },
  'elevacion-colgado': {
    vista: 'lado', raiz: 'cadera',
    accesorios: BARRA_COLGAR,
    desde: { cadera: [0, 440], tronco: -4, muslo: 0, pierna: 0, pie: 0 }, hasta: { muslo: -92, pierna: -92, pie: -92 },
    agarre: { desde: [-10, -278] },
    ritmo: ritmo('Sube las piernas sin balancearte', 'Arriba', 'Baja controlado', 'Abajo', [1.1, 0.3, 1.5, 0.4]),
  },
  'elevacion-rodillas': {
    vista: 'lado', raiz: 'cadera',
    accesorios: BARRA_COLGAR,
    desde: { cadera: [0, 440], tronco: -4, muslo: 0, pierna: 6, pie: 0 }, hasta: { muslo: -100, pierna: 0, pie: -20 },
    agarre: { desde: [-10, -278] },
    ritmo: ritmo('Sube las rodillas al pecho', 'Arriba', 'Baja controlado', 'Abajo', [1, 0.3, 1.4, 0.4]),
  },
  rueda: {
    vista: 'lado', pesa: 'rueda',
    desde: { tobillo: [-250, 965], pie: 95, pierna: 90, muslo: 20, tronco: 50 }, hasta: { muslo: 62, tronco: 85 },
    agarre: { desde: [300, 946], hasta: [875, 946] },
    ritmo: ritmo('Rueda al frente sin arquear', 'Estirado', 'Vuelve con el abdomen', 'Rodillas', [1.6, 0.3, 1.3, 0.5]),
  },
  escaladores: {
    vista: 'lado', raiz: 'punta',
    desde: { pierna: 64, muslo: 64, tronco: 64, pie: 60 }, hasta: {},
    otra: { delante: true, desde: { muslo: 64, pierna: 64, pie: 60 }, hasta: { muslo: -70, pierna: 80, pie: 110 } },
    agarre: { desde: [755, 985] },
    ritmo: ritmo('Rodilla al pecho', 'Rápido', 'Atrás', 'Cambia de pierna', [0.4, 0.05, 0.4, 0.1]),
  },

  // ── De frente ──
  'cruce-poleas': {
    vista: 'frente', pesa: 'agarre', polea: 'lados',
    desde: { hombro: 118, codo: 22 }, hasta: { hombro: -28, codo: 14 },
    ritmo: ritmo('Junta las manos abajo', 'Aprieta el pecho', 'Abre controlado', 'Arriba', [1, 0.35, 1.4, 0.5]),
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

// Variantes que solo cambian el peso (o el equipo)
const A = ANIMACIONES
A['press-militar'] = { ...A['press-hombros'], pesa: 'barra' }
A['press-hombros-maquina'] = { ...A['press-hombros'], pesa: 'agarre' }
A['press-banca-mancuernas'] = { ...A['press-banca'], pesa: 'mancuerna' }
A['press-inclinado-mancuernas'] = { ...A['press-inclinado'], pesa: 'mancuerna' }
A['chest-press-inclinado'] = { ...A['chest-press'], agarre: { desde: { pieza: 'tronco', punto: [150, 300] }, hasta: { pieza: 'hombro', punto: [330, -220] } } }
A['remo-mancuerna'] = { ...A.remo, pesa: 'mancuerna' }
A['hip-thrust-maquina'] = { ...A['hip-thrust'], pesa: null }
A['curl-barra'] = { ...A.curl, pesa: 'barra' }
A['curl-martillo'] = { ...A.curl, pesa: 'vertical', pesaGiro: 90 }
A['curl-polea'] = { ...A.curl, pesa: 'agarre', polea: [230, 990] }
A['curl-maquina'] = { ...A['curl-predicador'], pesa: 'mango' }
A['elevaciones-laterales-sin-peso'] = { ...A['elevaciones-laterales'], pesa: null }
A['jalon-unilateral'] = { ...A.jalon, pesa: 'agarre', solo: 'der' }

const POR_FAMILIA = {
  'curl-biceps': 'curl', 'elevaciones-frontales': 'elevacion-frontal', triceps: 'triceps-polea',
  sentadilla: 'sentadilla-barra', 'peso-muerto': 'peso-muerto', remo: 'remo', 'press-banca': 'press-banca',
  'hip-thrust': 'hip-thrust', 'press-hombros': 'press-hombros', 'elevaciones-laterales': 'elevaciones-laterales',
  jalon: 'jalon', dominadas: 'dominadas', encogimientos: 'encogimientos',
  'chest-press': 'chest-press', flexiones: 'flexiones', fondos: 'fondos', pullover: 'pullover',
  lumbares: 'hiperextension', zancadas: 'zancada', prensa: 'prensa',
  'extension-cuadriceps': 'extension-cuadriceps', 'curl-femoral': 'curl-femoral', gluteo: 'patada-gluteo',
  pantorrilla: 'pantorrilla-pie', plancha: 'plancha', crunch: 'crunch', 'elevacion-piernas': 'elevacion-piernas',
}

// Cada ejercicio que se hace distinto a su familia: su animación, o null
// (todavía no tiene una que se vea bien; la ficha muestra el cuerpo y los pasos)
const POR_EJERCICIO = {
  'sentadilla-frontal': 'sentadilla-frontal', 'sentadilla-goblet': 'sentadilla-goblet', 'sentadilla-sumo': 'sentadilla-goblet',
  'sentadilla-sin-peso': 'sentadilla-libre', 'sentadilla-hack': 'sentadilla-hack', 'sentadilla-pendulo': 'sentadilla-hack',
  'peso-muerto-rumano': 'peso-muerto-rumano',
  'remo-mancuerna': 'remo-mancuerna', 'remo-pecho-apoyado': 'remo-mancuerna',
  'remo-maquina': 'remo-maquina', 'remo-polea-baja': 'remo-polea', 'remo-mag': 'remo-polea', 'remo-invertido': 'remo-invertido',
  'press-mancuernas-plano': 'press-banca-mancuernas', 'press-cerrado': 'press-banca',
  'press-banca-inclinado': 'press-inclinado', 'press-smith-inclinado': 'press-inclinado',
  'press-mancuernas-inclinado': 'press-inclinado-mancuernas', 'press-banca-declinado': null,
  'chest-press-inclinado': 'chest-press-inclinado', 'fondos-banco': 'fondos-banco', 'pullover-polea': 'pullover-polea',
  'cruce-poleas': 'cruce-poleas', 'aperturas-maquina': null, 'aperturas-mancuernas': null,
  'hip-thrust-maquina': 'hip-thrust-maquina', 'puente-gluteo': 'puente',
  'press-militar': 'press-militar', 'press-hombros-maquina': 'press-hombros-maquina', 'press-arnold': null,
  'elevaciones-laterales-polea': 'elevaciones-laterales-sin-peso', 'elevaciones-laterales-maquina': 'elevaciones-laterales-sin-peso',
  'face-pull': 'face-pull', 'pajaros': null, 'pec-fly-inverso': null, 'superman': 'superman',
  'curl-barra': 'curl-barra', 'curl-martillo': 'curl-martillo', 'curl-predicador': 'curl-predicador', 'curl-inclinado': 'curl-inclinado',
  'curl-concentrado': 'curl-concentrado', 'curl-maquina': 'curl-maquina', 'curl-polea': 'curl-polea',
  'triceps-frances': 'triceps-frances', 'triceps-copa': 'triceps-copa', 'patada-triceps': 'patada-triceps', 'triceps-maquina': null,
  'curl-invertido': 'curl-barra', 'curl-muneca': null, 'paseo-granjero': null,
  'jalon-unilateral': 'jalon-unilateral',
  'sentadilla-bulgara': 'bulgara', 'step-up': 'step-up',
  'curl-femoral-sentado': 'curl-femoral-sentado',
  'pantorrilla-sentado': 'pantorrilla-sentado', 'pantorrilla-prensa': null,
  'buenos-dias': 'buenos-dias', 'swing-kettlebell': 'swing',
  'plancha-lateral': null, 'crunch-polea': 'crunch-polea', 'crunch-maquina': 'crunch-maquina', 'crunch-bicicleta': 'crunch-bicicleta',
  'elevacion-piernas-colgado': 'elevacion-colgado', 'elevacion-rodillas': 'elevacion-rodillas',
  'rueda-abdominal': 'rueda', 'escaladores': 'escaladores',
}

/** La animación de un ejercicio del catálogo ({ id, familia }), o null. */
export function animacionDe(ejercicio) {
  if (!ejercicio) return null
  const clave = ejercicio.id in POR_EJERCICIO ? POR_EJERCICIO[ejercicio.id] : POR_FAMILIA[ejercicio.familia]
  return clave ? ANIMACIONES[clave] : null
}
