// Cuerpo de lado para las animaciones de ejercicios (dibujado para NutriFit,
// con la técnica del cuerpo de frente: silueta cortada por surcos oscuros de
// grosor fijo, borde claro por fuera y piel aparte).
//
// Coordenadas de pie, mirando a la derecha: 1000 de alto, x = 0 en la línea
// tobillo–cadera–hombro. Las formas son listas de puntos unidas con curvas
// suaves; un tercer valor 1 marca una punta (tendón).
//
// Cada pieza gira en su articulación con ángulos absolutos (0 = de pie,
// positivo = sentido del reloj en pantalla). posar() convierte una pose en
// transformaciones; con `fijo` o `agarre` resuelve rodilla o codo para que el
// hombro se quede quieto (hip thrust) o la mano llegue a la barra.

export const SURCO = 5        // grosor de los surcos entre músculos
export const AIRE = 4.5       // surco entre el cuerpo y el borde
export const BORDE = 1.8      // grosor del borde claro

export function curva(puntos, cerrada = true) {
  const n = puntos.length
  const p = cerrada ? (i) => puntos[(i + n) % n] : (i) => puntos[Math.max(0, Math.min(n - 1, i))]
  let d = `M${p(0)[0]},${p(0)[1]}`
  for (let i = 0; i < (cerrada ? n : n - 1); i++) {
    const [p0, p1, p2, p3] = [p(i - 1), p(i), p(i + 1), p(i + 2)]
    const c1 = p1[2] ? p1 : [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6]
    const c2 = p2[2] ? p2 : [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6]
    d += `C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0]},${p2[1]}`
  }
  return cerrada ? d + 'Z' : d
}

// ── Piezas ──
// formas: siluetas de la pieza (la primera es el cuerpo, las demás piel).
// musculos: [clave del catálogo, puntos] en orden de pintado, recortados a la
// primera forma (pueden solaparse y salirse: cada uno lleva un trazo del color
// del fondo y lo que queda visible sale rodeado por un surco parejo).
// piel: detalles de piel recortados (rótula, cuello…). lineas: surcos sueltos.
export const HOMBRE = {
  pie: {
    pivote: [0, 958],
    formas: [{ piel: true, pts: [[-24, 938], [-38, 970], [-36, 994], [-14, 1002], [60, 1002], [104, 1001], [116, 992], [108, 981], [72, 968], [38, 952], [18, 936]] }],
    lineas: [[[86, 982], [88, 1000]], [[97, 984], [99, 1000]], [[-6, 966], [6, 974], [20, 972]]],
  },
  pierna: {
    pivote: [0, 958],
    // Arriba, una tapa redonda centrada en la rodilla: con la del muslo, la unión se ve igual en cualquier ángulo
    formas: [{ pts: [[-38, 748], [-58, 780], [-68, 824], [-60, 870], [-38, 914], [-24, 946], [-18, 966], [16, 966], [20, 930], [26, 870], [36, 806], [40, 774], [42, 748], [34, 722], [18, 706], [0, 700], [-20, 704], [-34, 722]] }],
    musculos: [
      ['soleo', [[-80, 820], [-4, 826], [6, 900], [-10, 970], [-44, 970], [-66, 900]]],
      ['pantorrillas', [[-90, 740], [-12, 746], [-6, 820], [-22, 880], [-42, 906, 1], [-90, 870]]],
      ['peroneo', [[-12, 752], [8, 752], [10, 880], [2, 966], [-12, 966], [-10, 860]]],
      ['tibial', [[8, 744], [70, 750], [44, 880], [20, 966], [10, 960], [10, 850]]],
    ],
    piel: [[[-70, 680], [70, 680], [70, 752], [-70, 746]], [[-6, 936], [8, 932], [14, 948], [4, 962], [-8, 956]]],
    lineas: [[[-60, 790], [-40, 830], [-30, 870]]],
  },
  muslo: {
    pivote: [0, 505],
    formas: [{ pts: [[-50, 512], [-64, 568], [-62, 630], [-54, 686], [-44, 722], [-38, 754], [-22, 774], [0, 781], [22, 775], [38, 758], [46, 732], [52, 688], [62, 628], [70, 568], [62, 520], [30, 500], [-10, 496]] }],
    musculos: [
      ['isquios', [[-100, 540], [-24, 548], [-20, 660], [-24, 742], [-40, 774], [-100, 784]]],
      ['isquios', [[-100, 636], [-42, 640], [-38, 740], [-52, 776], [-100, 784]]],
      ['cuadriceps', [[-30, 516], [30, 516], [36, 620], [38, 688], [22, 726], [-12, 734], [-30, 690], [-34, 640]]],
      ['cuadriceps', [[28, 500], [100, 510], [100, 640], [54, 708, 1], [38, 698], [30, 610]]],
    ],
    piel: [[[-80, 720], [80, 690], [80, 800], [-80, 800]], [[32, 712], [50, 716], [56, 740], [48, 762], [32, 760], [26, 736]]],
  },
  tronco: {
    pivote: [0, 505],
    formas: [
      { pts: [[-22, 100], [-30, 140], [-44, 172], [-62, 205], [-74, 240], [-78, 280], [-72, 330], [-58, 380], [-52, 420], [-60, 458], [-76, 492], [-90, 535], [-86, 576], [-66, 604], [-38, 612], [-10, 602], [20, 582], [48, 540], [58, 490], [60, 440], [56, 400], [58, 360], [70, 320], [88, 292], [94, 262], [88, 226], [68, 198], [46, 184], [32, 160], [26, 122], [14, 100]] },
      { piel: true, pts: [[-52, 58], [-48, 22], [-26, 2], [4, -4], [34, 2], [54, 22], [60, 46], [62, 58], [60, 64], [70, 80], [62, 86], [64, 92], [62, 98], [63, 104], [58, 112], [54, 122], [36, 128], [14, 124], [-4, 112], [-22, 104], [-40, 96], [-50, 80]] },
    ],
    piel: [
      [[-40, 90], [40, 90], [44, 186], [-40, 186]],
      [[16, 112], [36, 146], [44, 184], [28, 190], [2, 146], [-6, 112]],
    ],
    musculos: [
      ['lumbar', [[-100, 366], [-48, 392], [-34, 440], [-42, 486], [-100, 486]]],
      ['dorsales', [[-100, 210], [-30, 246], [10, 296], [4, 360], [-40, 412], [-64, 398], [-100, 330]]],
      ['espalda_alta', [[-100, 232], [-62, 236], [-60, 270], [-68, 322], [-82, 372], [-100, 384]]],
      ['espalda_alta', [[-100, 250], [-50, 246], [-36, 268], [-50, 290], [-100, 300]]],
      ['espalda_alta', [[-100, 206], [-50, 204], [-36, 226], [-46, 248], [-100, 252]]],
      ['trapecio', [[-24, 96], [-6, 150], [2, 176], [-28, 202], [-56, 230], [-100, 232], [-100, 140], [-60, 100]]],
      ['oblicuos', [[-40, 330], [0, 300], [50, 308], [56, 400], [52, 470], [30, 500], [-20, 486], [-54, 450], [-62, 380]]],
      ['oblicuos', [[-6, 288], [30, 280], [46, 292], [4, 308, 1]]],
      ['oblicuos', [[-10, 312], [32, 304], [48, 318], [0, 334, 1]]],
      ['oblicuos', [[-14, 338], [30, 332], [46, 346], [-4, 360, 1]]],
      ['abdomen', [[32, 312], [110, 312], [110, 356], [34, 358]]],
      ['abdomen', [[34, 362], [110, 362], [110, 402], [36, 404]]],
      ['abdomen', [[36, 408], [110, 408], [110, 448], [38, 450]]],
      ['abdomen', [[38, 454], [110, 454], [110, 560], [32, 560]]],
      ['pecho', [[40, 180], [110, 188], [120, 282], [94, 314], [40, 318], [8, 268], [10, 220]]],
      ['pecho_superior', [[34, 176], [116, 184], [126, 252], [98, 270], [52, 262], [12, 236], [8, 210]]],
      ['gluteo_medio', [[-78, 470], [-36, 458], [4, 470], [16, 500], [-30, 506, 1]]],
      ['cadera', [[16, 474], [44, 482], [60, 506], [36, 568, 1], [18, 520]]],
      ['gluteos', [[-120, 492], [-40, 494], [-8, 530], [-6, 590], [-50, 622], [-120, 618]]],
    ],
    lineas: [[[-62, 404], [-54, 440], [-60, 476]]],
    pelo: [[[-56, 62], [-54, 20], [-30, -4], [4, -10], [38, -4], [58, 18], [58, 30], [32, 22], [8, 22], [-8, 40], [-26, 46], [-42, 66]]],
    oreja: [[-14, 54], [-2, 52], [2, 66], [-2, 82], [-12, 86], [-16, 70]],
  },
  brazo: {
    pivote: [0, 200],
    formas: [{ pts: [[-40, 186], [-50, 222], [-50, 270], [-46, 320], [-40, 365], [-30, 395], [-12, 410], [14, 410], [32, 392], [44, 350], [50, 300], [54, 250], [50, 210], [36, 184], [12, 172], [-16, 174]] }],
    musculos: [
      ['triceps', [[-80, 250], [-10, 256], [0, 330], [-10, 420], [-80, 420]]],
      ['triceps', [[-80, 300], [-36, 300], [-28, 362], [-36, 420], [-80, 420]]],
      ['braquial', [[-10, 318], [12, 318], [18, 420], [-14, 420]]],
      ['biceps', [[10, 246], [80, 262], [70, 362], [24, 412, 1], [6, 400], [0, 320]]],
      ['deltoide_posterior', [[-80, 178], [-20, 172], [-6, 240], [4, 302, 1], [-70, 262]]],
      ['deltoide_anterior', [[14, 166], [80, 176], [80, 252], [10, 302, 1], [10, 232]]],
      ['deltoide_lateral', [[-24, 166], [18, 166], [16, 240], [4, 302, 1], [-12, 240]]],
    ],
  },
  antebrazo: {
    pivote: [0, 398],
    formas: [
      { pts: [[-34, 396], [-40, 430], [-34, 480], [-22, 540], [-16, 576], [14, 576], [22, 530], [34, 470], [42, 425], [36, 396], [0, 388]] },
      { piel: true, pts: [[-17, 570], [-22, 600], [-20, 640], [-10, 672], [4, 684], [14, 670], [16, 640], [20, 604], [16, 570]] },
    ],
    musculos: [
      ['antebrazo', [[-80, 380], [0, 392], [-4, 480], [-8, 590], [-80, 590]]],
      ['antebrazo', [[4, 380], [80, 396], [44, 480], [16, 590], [4, 590], [0, 470]]],
      ['antebrazo', [[-8, 440], [8, 430], [10, 520], [4, 590], [-10, 590], [-12, 500]]],
    ],
    lineas: [[[-16, 640], [0, 636], [15, 640]], [[-12, 658], [2, 656], [12, 660]], [[13, 594], [10, 616], [4, 630]]],
  },
}


// ── Mujer: el mismo esqueleto (mismas poses) con otras proporciones ──
// Brazos y piernas más finos, cuello más delgado, pecho, cintura con más curva
// lumbar, glúteo más redondo y cola de caballo.
const escalaX = (pts, f) => pts.map(([x, y, punta]) => (punta ? [Math.round(x * f(y)), y, 1] : [Math.round(x * f(y)), y]))
const conEscala = (pz, f) => ({
  ...pz,
  formas: pz.formas.map((fm) => ({ ...fm, pts: escalaX(fm.pts, f) })),
  musculos: pz.musculos?.map(([k, pts]) => [k, escalaX(pts, f)]),
  piel: pz.piel?.map((pts) => escalaX(pts, f)),
  lineas: pz.lineas?.map((pts) => escalaX(pts, f)),
})
const entre = (y, y0, y1, a, b) => (y <= y0 ? a : y >= y1 ? b : a + ((b - a) * (y - y0)) / (y1 - y0))

export const MUJER = (() => {
  const H = HOMBRE
  const tronco = conEscala(H.tronco, (y) => (y < 96 ? 0.97 : 0.93))
  tronco.formas = [
    { pts: [[-20, 100], [-26, 140], [-40, 174], [-56, 206], [-66, 240], [-68, 280], [-62, 330], [-50, 380], [-46, 420], [-56, 458], [-80, 494], [-98, 536], [-96, 580], [-76, 610], [-44, 620], [-12, 606], [18, 584], [44, 540], [52, 490], [52, 440], [48, 400], [50, 358], [58, 338], [78, 328], [96, 306], [100, 274], [92, 242], [72, 212], [52, 192], [30, 162], [22, 124], [12, 100]] },
    { piel: true, pts: escalaX(H.tronco.formas[1].pts, () => 0.97) },
  ]
  tronco.musculos = tronco.musculos.map(([k, pts]) => {
    if (k === 'pecho') return [k, [[38, 186], [88, 202], [106, 252], [102, 302], [84, 332], [50, 338], [12, 282], [12, 224]]]
    if (k === 'pecho_superior') return [k, [[32, 180], [92, 196], [106, 250], [104, 278], [80, 288], [44, 276], [12, 246], [8, 214]]]
    return [k, pts]
  })
  tronco.lineas = [[[-56, 404], [-50, 440], [-58, 476]]]
  // Pelo recogido: cubre la sien y deja ver la oreja
  tronco.pelo = [[[-48, 92], [-58, 56], [-52, 18], [-28, -8], [4, -14], [40, -6], [60, 16], [64, 38], [46, 28], [22, 26], [4, 34], [-8, 46], [-18, 64], [-26, 84]]]
  // Cola de caballo: gira en el moño para colgar siempre hacia abajo
  tronco.cola = { pivote: [-58, 44], pts: [[-54, 34], [-74, 30], [-94, 50], [-102, 90], [-98, 136], [-86, 172], [-80, 182, 1], [-78, 150], [-82, 108], [-76, 74], [-60, 60]] }
  tronco.oreja = escalaX(H.tronco.oreja, () => 0.97)
  return {
    pie: conEscala(H.pie, () => 0.92),
    pierna: conEscala(H.pierna, (y) => entre(y, 760, 900, 0.9, 0.86)),
    muslo: conEscala(H.muslo, (y) => entre(y, 560, 740, 1.02, 0.9)),
    tronco,
    brazo: conEscala(H.brazo, (y) => entre(y, 200, 260, 0.88, 0.84)),
    antebrazo: conEscala(H.antebrazo, (y) => (y > 568 ? 0.9 : 0.85)),
  }
})()


export const ORDEN = ['pie', 'pierna', 'muslo', 'tronco', 'brazo', 'antebrazo']
export const DE_PIEL = new Set(['tibial'])   // como en el dibujo de frente

// ── Cinemática ──
const R = (a, [x, y]) => {
  const r = (a * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r)
  return [x * c - y * s, x * s + y * c]
}
const resta = (a, b) => [a[0] - b[0], a[1] - b[1]]
const suma = (a, b) => [a[0] + b[0], a[1] + b[1]]
const largo = ([x, y]) => Math.hypot(x, y)
const grados = (r) => (r * 180) / Math.PI

const TOBILLO = [0, 958]
const RODILLA = [0, 740]
const CADERA = [0, 505]
const HOMBRO = [0, 200]
const CODO = [0, 398]
export const MANO = [0, 618]
export const PUNTA = [82, 1000]   // bola del pie: el pivote al subir los talones
const L_PIERNA = 218, L_MUSLO = 235, L_BRAZO = 198, L_ANTEBRAZO = 220

// Reposo: el brazo cuelga un poco adelantado y el codo apenas flexionado
export const REPOSO = { pierna: 0, muslo: 0, tronco: 0, brazo: -5, antebrazo: -12, pie: 0 }

// Ángulo de un segmento que en reposo apunta hacia arriba (pierna, muslo, tronco)
const anguloArriba = ([x, y]) => grados(Math.atan2(x, -y))
// …o hacia abajo (brazo, antebrazo)
const anguloAbajo = ([x, y]) => grados(Math.atan2(-x, y))

// Dos segmentos (a desde `origen`, b hasta `objetivo`): dónde queda la
// articulación del medio. `lado` elige hacia dónde dobla (+1 / -1). Si no
// alcanza, estira hacia el objetivo.
function dosHuesos(origen, objetivo, a, b, lado) {
  const d = resta(objetivo, origen)
  const dist = Math.min(Math.max(largo(d), Math.abs(a - b) + 0.01), a + b - 0.01)
  const base = Math.atan2(d[1], d[0])
  const alfa = Math.acos((a * a + dist * dist - b * b) / (2 * a * dist))
  const ang = base + lado * alfa
  return suma(origen, [a * Math.cos(ang), a * Math.sin(ang)])
}

// Un punto de agarre: [x, y] del mundo, { pieza: 'tronco', punto } en
// coordenadas del tronco, o { pieza: 'hombro', punto } como desplazamiento
// desde el hombro (para "brazos colgando").
function resolver(agarre, base) {
  if (Array.isArray(agarre)) return agarre
  if (agarre.pieza === 'hombro') return suma(base.hombro, agarre.punto)
  return suma(base.cadera, R(base.tronco, resta(agarre.punto, CADERA)))
}

const lerp = (a, b, p) => a + (b - a) * p
const lerpPunto = (a, b, p) => [lerp(a[0], b[0], p), lerp(a[1], b[1], p)]
// Un punto de la pose ({ desde: { cadera: [x, y] }, hasta: … }) en el instante p
const puntoEn = (anim, clave, p) => {
  const a = anim.desde?.[clave]
  return a ? lerpPunto(a, anim.hasta?.[clave] ?? a, p) : null
}

// Una pierna que cuelga de la cadera: por ángulos, o con el pie apoyado en
// `tobillo` (o en la bola del pie, `punta`, con el pie girado `pie`) y la
// rodilla resuelta entre los dos
function pierna(cadera, ang, apoyo, lado) {
  let tobillo, rodilla
  if (apoyo) {
    tobillo = apoyo
    rodilla = dosHuesos(tobillo, cadera, L_PIERNA, L_MUSLO, lado)
    ang.pierna = anguloArriba(resta(rodilla, tobillo))
    ang.muslo = anguloArriba(resta(cadera, rodilla))
  } else {
    rodilla = resta(cadera, R(ang.muslo, resta(CADERA, RODILLA)))
    tobillo = resta(rodilla, R(ang.pierna, resta(RODILLA, TOBILLO)))
  }
  return { tobillo, rodilla }
}
const desdePunta = (punta, pie) => suma(punta, R(pie, resta(TOBILLO, PUNTA)))

/**
 * Pose de una animación en el instante p (0 = desde, 1 = hasta).
 * anim: {
 *   desde, hasta: ángulos (REPOSO) y, según la raíz, puntos del mundo,
 *   raiz: 'tobillo' (de pie; desde.tobillo opcional) | 'punta' (sobre la bola
 *     del pie, desde.punta opcional: puntillas, flexiones) | 'cadera'
 *     (desde.cadera; con desde.tobillo los pies quedan apoyados),
 *   fijo?: { hombro: [x, y] }   (apoyado en un banco o en el suelo),
 *   agarre?: { desde, hasta, codo?: 1 | -1 },
 *   otra?: { desde, hasta, delante?, rodilla? }   (la otra pierna: ángulos o tobillo/punta),
 * }
 * (codo -1 dobla el codo hacia el otro lado: barra al frente con los codos altos).
 * Devuelve las transformaciones de cada pieza y los puntos útiles (mano,
 * hombro, cadera, tobillos) para dibujar la pesa, el banco o la polea.
 */
export function posar(anim, p) {
  const A = { ...REPOSO, ...anim.desde }, B = { ...REPOSO, ...anim.desde, ...anim.hasta }
  const ang = Object.fromEntries(Object.keys(REPOSO).map((k) => [k, lerp(A[k], B[k], p)]))
  const raiz = anim.raiz ?? 'tobillo'
  let tobillo, rodilla, cadera, hombro

  if (raiz === 'cadera') {
    cadera = puntoEn(anim, 'cadera', p)
    ;({ tobillo, rodilla } = pierna(cadera, ang, puntoEn(anim, 'tobillo', p), anim.rodilla ?? 1))
    hombro = suma(cadera, R(ang.tronco, resta(HOMBRO, CADERA)))
  } else {
    tobillo = raiz === 'punta' ? desdePunta(puntoEn(anim, 'punta', p) ?? PUNTA, ang.pie) : puntoEn(anim, 'tobillo', p) ?? TOBILLO
    if (anim.fijo?.hombro) {
      // El hombro no se mueve (apoyado en un banco o en el suelo): la cadera sale
      // del ángulo del tronco y la rodilla se resuelve entre tobillo y cadera.
      hombro = anim.fijo.hombro
      cadera = resta(hombro, R(ang.tronco, resta(HOMBRO, CADERA)))
      rodilla = dosHuesos(tobillo, cadera, L_PIERNA, L_MUSLO, 1)
      ang.pierna = anguloArriba(resta(rodilla, tobillo))
      ang.muslo = anguloArriba(resta(cadera, rodilla))
    } else {
      rodilla = suma(tobillo, R(ang.pierna, resta(RODILLA, TOBILLO)))
      cadera = suma(rodilla, R(ang.muslo, resta(CADERA, RODILLA)))
      hombro = suma(cadera, R(ang.tronco, resta(HOMBRO, CADERA)))
    }
  }

  let codo, mano
  if (anim.agarre) {
    const base = { hombro, cadera, tronco: ang.tronco }
    const objetivo = lerpPunto(resolver(anim.agarre.desde, base), resolver(anim.agarre.hasta ?? anim.agarre.desde, base), p)
    codo = dosHuesos(hombro, objetivo, L_BRAZO, L_ANTEBRAZO, anim.agarre.codo ?? 1)
    ang.brazo = anguloAbajo(resta(codo, hombro))
    ang.antebrazo = anguloAbajo(resta(objetivo, codo))
    mano = objetivo
  } else {
    codo = suma(hombro, R(ang.brazo, resta(CODO, HOMBRO)))
    mano = suma(codo, R(ang.antebrazo, resta(MANO, CODO)))
  }

  // Cada pieza gira `a` en su articulación (`local`) y queda en `mundo`
  const marcos = {
    pie: [tobillo, ang.pie, TOBILLO],
    pierna: [tobillo, ang.pierna, TOBILLO],
    muslo: [rodilla, ang.muslo, RODILLA],
    tronco: [cadera, ang.tronco, CADERA],
    brazo: [hombro, ang.brazo, HOMBRO],
    antebrazo: [codo, ang.antebrazo, CODO],
  }

  // La otra pierna cuelga de la misma cadera
  let tobillo2 = null
  if (anim.otra) {
    const O = { pierna: 0, muslo: 0, pie: 0, ...anim.otra.desde }, P = { ...O, ...anim.otra.hasta }
    const a2 = { pierna: lerp(O.pierna, P.pierna, p), muslo: lerp(O.muslo, P.muslo, p), pie: lerp(O.pie, P.pie, p) }
    const punta2 = puntoEn(anim.otra, 'punta', p)
    const apoyo = punta2 ? desdePunta(punta2, a2.pie) : puntoEn(anim.otra, 'tobillo', p)
    const r = pierna(cadera, a2, apoyo, anim.otra.rodilla ?? 1)
    tobillo2 = r.tobillo
    marcos.pie2 = [r.tobillo, a2.pie, TOBILLO]
    marcos.pierna2 = [r.tobillo, a2.pierna, TOBILLO]
    marcos.muslo2 = [r.rodilla, a2.muslo, RODILLA]
  }

  const t = ([mundo, a, local]) => `translate(${mundo[0].toFixed(1)} ${mundo[1].toFixed(1)}) rotate(${a.toFixed(2)}) translate(${-local[0]} ${-local[1]})`
  return {
    ...Object.fromEntries(Object.entries(marcos).map(([k, m]) => [k, t(m)])),
    marcos, angulos: ang,
    mano, codo, hombro, cadera, rodilla, tobillo, tobillo2,
  }
}

/** Un punto en coordenadas de una pieza, en el mundo. */
export const aMundo = ([mundo, a, local], punto) => suma(mundo, R(a, resta(punto, local)))

/** Caja de la figura en una pose (para encuadrar la animación). */
export function cajaPose(piezas, pose) {
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity
  for (const [nombre, marco] of Object.entries(pose.marcos)) {
    const pz = piezas[nombre.replace('2', '')]
    const extra = nombre === 'tronco' && pz.cola ? [pz.cola] : []
    for (const forma of [...pz.formas, ...extra]) {
      for (const pt of forma.pts) {
        const [x, y] = aMundo(marco, pt)
        x1 = Math.min(x1, x); y1 = Math.min(y1, y); x2 = Math.max(x2, x); y2 = Math.max(y2, y)
      }
    }
  }
  return { x1, y1, x2, y2 }
}
