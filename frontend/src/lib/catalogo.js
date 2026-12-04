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
