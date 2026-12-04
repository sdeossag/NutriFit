// Catálogo común de ejercicios (viene del servidor: api/catalogo.py).
//
// Se pide una sola vez por sesión (y el navegador lo guarda un día). Las
// sugerencias mientras se escribe se calculan aquí, sin llamar al servidor.
import { useEffect, useState } from 'react'
import { getCatalogo } from '../api'

let memoria = null
let promesa = null

const VACIAS = new Set(['de', 'del', 'la', 'el', 'las', 'los', 'con', 'en', 'al', 'a', 'y', 'para', 'por', 'un', 'una',
  'min', 'minuto', 'seg', 'segundo', 'kg', 'km', 'rep', 'serie', 'x'])

// Igual que normalizar() del servidor: minúsculas, sin tildes, sin palabras
// vacías ni cantidades ("20 min") y en singular simple. Devuelve las palabras.
export function normalizar(texto) {
  return String(texto ?? '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[^a-z0-9]+/g, ' ').trim().split(' ')
    .filter(p => p && !/^\d+[a-z]{0,3}\d*$/.test(p))
    .map(p => (p.length > 3 && p.endsWith('s') ? p.slice(0, -1) : p))
    .filter(p => !VACIAS.has(p))
}

function preparar(datos) {
  const ejercicios = datos.ejercicios.map(e => ({ ...e, claves: [e.nombre, ...e.alias].map(normalizar) }))
  return {
    version: datos.version,
    musculos: datos.musculos,                                         // [{id, nombre, grupo}] en orden
    nombreMusculo: Object.fromEntries(datos.musculos.map(m => [m.id, m.nombre])),
    grupoMusculo: Object.fromEntries(datos.musculos.map(m => [m.id, m.grupo])),
    ejercicios,
    porId: Object.fromEntries(ejercicios.map(e => [e.id, e])),
    // "jalon mag" → 'jalon-mag': para reconocer un nombre exacto (o un alias) sin buscar
    porClave: Object.fromEntries(ejercicios.flatMap(e => e.claves.map(c => [c.join(' '), e.id]))),
  }
}

export function cargarCatalogo() {
  if (memoria) return Promise.resolve(memoria)
  promesa ??= getCatalogo()
    .then(datos => (memoria = preparar(datos)))
    .catch(e => { promesa = null; throw e })
  return promesa
}

// { catalogo, fallo }: catalogo es null mientras llega (la primera vez) y
// después llega al instante. fallo = no se pudo traer (sin conexión): quien lo
// usa muestra un aviso en vez de cargar sin fin.
export function useCatalogoEstado() {
  const [estado, setEstado] = useState({ catalogo: memoria, fallo: false })
  useEffect(() => {
    if (!memoria) {
      cargarCatalogo()
        .then(catalogo => setEstado({ catalogo, fallo: false }))
        .catch(() => setEstado({ catalogo: null, fallo: true }))
    }
  }, [])
  return estado
}

export const useCatalogo = () => useCatalogoEstado().catalogo

// Hasta `max` ejercicios del catálogo que encajan con lo escrito. Cada palabra
// escrita debe ser el comienzo de alguna palabra del nombre o de un alias
// ("jal ma" → Jalón agarre MAG). Gana el que menos palabras deja sin cubrir.
export function sugerir(catalogo, texto, max = 3) {
  const q = normalizar(texto)
  if (!catalogo || !q.length) return []
  const exacto = q.join(' ')
  const resultados = []
  for (const e of catalogo.ejercicios) {
    let mejor = 0
    e.claves.forEach((clave, i) => {
      if (!clave.length || !q.every(t => clave.some(p => p.startsWith(t)))) return
      const cubiertas = clave.filter(p => q.some(t => p.startsWith(t))).length
      let puntaje = cubiertas / clave.length + (i === 0 ? 0.05 : 0)
      if (clave.join(' ') === exacto) puntaje += 1
      if (puntaje > mejor) mejor = puntaje
    })
    if (mejor > 0) resultados.push([mejor, e])
  }
  return resultados
    .sort((a, b) => b[0] - a[0] || a[1].nombre.length - b[1].nombre.length)
    .slice(0, max)
    .map(([, e]) => e)
}

export const SIN_MUSCULOS = { primarios: [], secundarios: [] }

// Músculos de un ejercicio: los del catálogo si está enlazado; si no, los propios
export function musculosDe(catalogo, id, propios) {
  const e = catalogo?.porId[id]
  if (e) return { primarios: e.primarios, secundarios: e.secundarios }
  return propios?.primarios ? { primarios: propios.primarios, secundarios: propios.secundarios ?? [] } : SIN_MUSCULOS
}

// El grupo grueso (Piernas, Pecho…), como lo deriva el servidor
export function grupoDe(catalogo, id, propios) {
  const e = catalogo?.porId[id]
  if (e) return e.grupo
  // Si solo hay secundarios, el servidor sube el primero a principal
  const primero = propios?.primarios?.[0] ?? propios?.secundarios?.[0]
  if (!primero) return null
  return primero === 'cardio' ? 'Cardio' : catalogo?.grupoMusculo[primero] ?? null
}

// "Dorsales · bíceps, trapecio": los principales delante del punto, los que ayudan detrás
export function textoMusculos(catalogo, { primarios = [], secundarios = [] } = {}) {
  const nombre = (m) => (m === 'cardio' ? 'Cardio' : catalogo?.nombreMusculo[m] ?? m)
  if (!primarios.length) return ''
  const p = primarios.map((m, i) => (i ? nombre(m).toLowerCase() : nombre(m))).join(', ')
  const s = secundarios.map(m => nombre(m).toLowerCase()).join(', ')
  return s ? `${p} · ${s}` : p
}

// ── Mapa muscular ──────────────────────────────────────────────────────────
// Misma regla que api/mapa.py: cada serie suma 1 a los músculos principales y
// ½ a los secundarios. Meta orientativa: ~10 series por músculo a la semana.
export const META_SERIES = 10

// Escalones de verde del mapa: se distinguen mejor que un degradado continuo
export const NIVELES = [
  { desde: 10, opacidad: 1, texto: '10+' },
  { desde: 6, opacidad: 0.78, texto: '6–9' },
  { desde: 3, opacidad: 0.55, texto: '3–5' },
  { desde: 0.5, opacidad: 0.32, texto: '1–2' },
]
export const opacidadDe = (series) => NIVELES.find(n => series >= n.desde)?.opacidad ?? 0

// En los textos cortos algunos músculos van juntos ("Pecho" = superior y
// medio). Cada serie cuenta una vez por grupo: 1 si alguno es principal y ½ si
// solo ayudan; sumar las partes contaría dos veces la misma serie.
export const JUNTOS = {
  hombros: { nombre: 'Hombros', claves: ['deltoide_anterior', 'deltoide_lateral', 'deltoide_posterior'] },
  pecho: { nombre: 'Pecho', claves: ['pecho_superior', 'pecho'] },
  gluteos: { nombre: 'Glúteos', claves: ['gluteos', 'gluteo_medio'] },
  pantorrillas: { nombre: 'Pantorrillas', claves: ['pantorrillas', 'soleo'] },
}

// Qué es un ejercicio de una rutina: lo dice la biblioteca (por nombre); si no
// está ahí pero el nombre es tal cual uno del catálogo, ese.
export function enlaceDe(catalogo, biblioteca, nombre) {
  const p = biblioteca.get(String(nombre).toLowerCase())
  if (p) return { enlace: p.catalogo || '', propios: p.musculos ?? null }
  return { enlace: catalogo?.porClave[normalizar(nombre).join(' ')] ?? '', propios: null }
}

// entradas: [{ nombre, enlace, propios, series }] → { musculos: {clave: series}, cardio,
// aportes: {clave: [{nombre, series}]}, juntos: {grupo de JUNTOS: series} }
export function seriesPorMusculo(catalogo, entradas) {
  const musculos = {}, aportes = {}, juntos = {}
  let cardio = 0
  const sumar = (clave, n, nombre) => {
    musculos[clave] = (musculos[clave] ?? 0) + n
    const lista = (aportes[clave] ??= [])
    const previo = lista.find(a => a.nombre === nombre)
    if (previo) previo.series += n
    else lista.push({ nombre, series: n })
  }
  for (const { nombre, enlace, propios, series } of entradas) {
    if (grupoDe(catalogo, enlace, propios) === 'Cardio') { cardio++; continue }
    const m = musculosDe(catalogo, enlace, propios)
    const n = Math.max(Number(series) || 0, 0)
    if (!n) continue
    m.primarios.forEach(c => sumar(c, n, nombre))
    m.secundarios.forEach(c => sumar(c, n / 2, nombre))
    for (const [grupo, { claves }] of Object.entries(JUNTOS)) {
      const peso = claves.some(c => m.primarios.includes(c)) ? 1 : claves.some(c => m.secundarios.includes(c)) ? 0.5 : 0
      if (peso) juntos[grupo] = (juntos[grupo] ?? 0) + n * peso
    }
  }
  for (const lista of Object.values(aportes)) lista.sort((a, b) => b.series - a.series)
  return { musculos, cardio, aportes, juntos }
}

// "8", "4.5" → "8", "4½": las mitades se leen mejor así
export const textoSeries = (n) => {
  const entero = Math.floor(n + 1e-9)
  return n - entero >= 0.5 - 1e-9 ? (entero ? `${entero}½` : '½') : String(entero)
}
