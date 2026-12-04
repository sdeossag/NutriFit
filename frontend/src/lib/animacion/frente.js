// Cuerpo de frente o de espaldas (los trazos MIT de lib/cuerpo) con los
// brazos sueltos: cada brazo se parte en brazo (bíceps, tríceps) y antebrazo
// con la mano, que giran en el hombro y en el codo; el deltoides acompaña un
// poco. Sirve para movimientos que se ven de frente (press, elevaciones
// laterales, jalón).
//
// Las articulaciones salen de la caja de cada trazo, calculada aquí leyendo el
// trazo (sin medir en el DOM), y se guardan una vez por cuerpo y vista.

const ARRIBA = ['biceps', 'triceps']
const ABAJO = ['forearm', 'hands']
const MOVILES = new Set([...ARRIBA, ...ABAJO, 'deltoids'])

// Cuántos números lleva cada comando de un trazo SVG
const ARGUMENTOS = { m: 2, l: 2, h: 1, v: 1, c: 6, s: 4, q: 4, t: 2, a: 7, z: 0 }
const NUMERO = /-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/iy
const BANDERA = /[01]/y

/** Caja {x1, y1, x2, y2} de un trazo: puntos finales y de control (basta para ubicarlo). */
export function caja(d) {
  let x = 0, y = 0, x0 = 0, y0 = 0
  let x1 = Infinity, y1 = Infinity, x2 = -Infinity, y2 = -Infinity
  const ver = (px, py) => {
    if (px < x1) x1 = px
    if (px > x2) x2 = px
    if (py < y1) y1 = py
    if (py > y2) y2 = py
  }
  let i = 0, cmd = ''
  const saltar = () => { while (i < d.length && /[\s,]/.test(d[i])) i++ }
  const leer = (re) => {
    saltar()
    re.lastIndex = i
    const m = re.exec(d)
    if (!m) return null
    i = re.lastIndex
    return Number(m[0])
  }
  while (i < d.length) {
    saltar()
    if (i >= d.length) break
    if (/[a-z]/i.test(d[i])) cmd = d[i++]
    const tipo = cmd.toLowerCase()
    const rel = cmd !== cmd.toUpperCase()
    const n = ARGUMENTOS[tipo]
    if (n === undefined) break
    if (n === 0) { x = x0; y = y0; continue }
    const v = []
    for (let k = 0; k < n; k++) {
      const num = tipo === 'a' && (k === 3 || k === 4) ? leer(BANDERA) : leer(NUMERO)
      if (num === null) return { x1, y1, x2, y2 }
      v.push(num)
    }
    const bx = rel ? x : 0, by = rel ? y : 0
    if (tipo === 'h') { x = bx + v[0]; ver(x, y) } else if (tipo === 'v') { y = by + v[0]; ver(x, y) } else {
      // Puntos de control (de a pares) y el punto final; en un arco solo el final
      const pares = tipo === 'a' ? [[v[5], v[6]]] : Array.from({ length: n / 2 }, (_, k) => [v[2 * k], v[2 * k + 1]])
      for (const [px, py] of pares) ver(bx + px, by + py)
      x = bx + pares.at(-1)[0]; y = by + pares.at(-1)[1]
    }
    if (tipo === 'm') {
      x0 = x; y0 = y
      cmd = rel ? 'l' : 'L'   // los pares que siguen a un M son líneas
    }
  }
  return { x1, y1, x2, y2 }
}

const unir = (cajas) => cajas.reduce((u, b) => ({
  x1: Math.min(u.x1, b.x1), y1: Math.min(u.y1, b.y1), x2: Math.max(u.x2, b.x2), y2: Math.max(u.y2, b.y2),
}), { x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity })

const cache = new WeakMap()

/**
 * Parte una vista ({ viewBox, partes }) en lo que queda quieto y los dos
 * brazos. Cada brazo: { arriba, abajo, deltoide (listas de trazos), hombro, acromion, codo, mano }.
 */
export function armar(vista) {
  if (cache.has(vista)) return cache.get(vista)
  // La línea del medio: la cabeza (o el cuello, si la vista no trae cabeza)
  const centro = unir((vista.partes.head ?? vista.partes.neck).map(caja))
  const medio = (centro.x1 + centro.x2) / 2
  const quietas = []
  const lados = { izq: { arriba: [], abajo: [], deltoide: [] }, der: { arriba: [], abajo: [], deltoide: [] } }
  for (const [slug, lista] of Object.entries(vista.partes)) {
    for (const [i, d] of lista.entries()) {
      if (!MOVILES.has(slug)) { quietas.push({ slug, d, i }); continue }
      const b = caja(d)
      const lado = lados[(b.x1 + b.x2) / 2 < medio ? 'izq' : 'der']
      const item = { slug, d, b }
      lado[slug === 'deltoids' ? 'deltoide' : ARRIBA.includes(slug) ? 'arriba' : 'abajo'].push(item)
    }
  }
  for (const l of Object.values(lados)) {
    const dl = unir(l.deltoide.map((i) => i.b))
    l.hombro = [(dl.x1 + dl.x2) / 2, dl.y1 + (dl.y2 - dl.y1) * 0.35]
    l.acromion = [(dl.x1 + dl.x2) / 2, dl.y1 + (dl.y2 - dl.y1) * 0.1]
    const s = unir(l.arriba.map((i) => i.b))
    l.codo = [(s.x1 + s.x2) / 2, s.y2 - (s.y2 - s.y1) * 0.04]
    const m = unir(l.abajo.filter((i) => i.slug === 'hands').map((i) => i.b))
    l.mano = [(m.x1 + m.x2) / 2, m.y1 + (m.y2 - m.y1) * 0.42]
  }
  const armado = { quietas, lados, medio }
  cache.set(vista, armado)
  return armado
}

// Gira un punto alrededor de otro (grados, sentido del reloj en pantalla)
export function girar([x, y], [cx, cy], a) {
  const r = (a * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r)
  return [cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c]
}

// El deltoides acompaña poco hasta la cruz (se ve igual de lado a lado) y
// por encima de la cruz sigue al brazo casi entero: si se quedara colgando,
// entre el hombro y el brazo levantado quedaría un hueco.
const giroDeltoide = (h) => (h <= 90 ? Math.max(h, 0) * 0.4 : 36 + (h - 90) * 0.95)

/**
 * Pose de los brazos: hombro = abducción (0 colgando, 90 en cruz, 180 arriba),
 * codo = flexión en el mismo plano (positivo hacia arriba). sube = cuánto se
 * elevan los hombros (encogimientos). solo: 'izq' o 'der' si se mueve un brazo.
 * Devuelve transformaciones y dónde quedan las manos (y los hombros).
 */
export function posarFrente(armado, pose, solo) {
  const out = { manos: {} }
  for (const lado of ['izq', 'der']) {
    // Con `solo`, el otro brazo descansa colgando
    const { hombro = 0, codo = 0, sube = 0 } = !solo || solo === lado ? pose : { hombro: 3, codo: 4 }
    const s = lado === 'izq' ? 1 : -1
    const a = armado.lados[lado]
    const elevar = sube ? `translate(0 ${-sube}) ` : ''
    out[lado + 'Brazo'] = `${elevar}rotate(${(s * hombro).toFixed(2)} ${a.hombro[0]} ${a.hombro[1]})`
    out[lado + 'Antebrazo'] = `rotate(${(s * codo).toFixed(2)} ${a.codo[0]} ${a.codo[1]})`
    out[lado + 'Deltoide'] = `${elevar}rotate(${(s * giroDeltoide(hombro)).toFixed(2)} ${a.acromion[0]} ${a.acromion[1]})`
    const codoMundo = girar(a.codo, a.hombro, s * hombro)
    const mano = girar(girar(a.mano, a.codo, s * codo), a.hombro, s * hombro)
    out.manos[lado] = [mano[0], mano[1] - sube]
    out[lado + 'Codo'] = codoMundo
    out[lado + 'Hombro'] = a.hombro
  }
  return out
}
