// Cuánto se comió de un alimento de la alacena: en porciones o por peso.

// Lo que acepta el servidor (views.alacena_usar)
export const PORCION_MIN = 0.1
export const PORCION_MAX = 20

const PESO = /(\d+(?:[.,]\d+)?)\s*(gramos|grs?|g|ml)(?![a-záéíóúñ])/gi
const MEZCLA = /[+&]|\s(?:y|con)\s/i

// Peso de UNA porción si la descripción lo dice sin dudas: { cantidad, unidad } o null.
//   "unidad (125g)" → 125 g · "3 galletas 34 g" → 34 g
// Ante la duda, null: "2 huevos, 20g de queso" pesa solo el queso, y
// "13 unidades de 12g" pesa cada una. Un peso mal leído daría calorías falsas.
export function pesoPorcion({ nombre = '', descripcion = '', es_plato } = {}) {
  if (es_plato || !descripcion) return null
  const pesos = [...descripcion.matchAll(PESO)]
  if (pesos.length !== 1 || MEZCLA.test(descripcion)) return null

  const [texto, numero, unidad] = pesos[0]
  const antes = descripcion.slice(0, pesos[0].index)
  const despues = descripcion.slice(pesos[0].index + texto.length)
  const parentesis = /\(\s*[≈~]?\s*$/.test(antes)
  if (antes.includes(',')) return null
  if (/c\/u|cada/i.test(descripcion)) return null
  if (/^\s*(?:[2-9]|\d{2,})\b.*\bde\s*$/i.test(antes)) return null                     // "13 unidades de 12g"
  if (!parentesis && /[a-z]/i.test(antes) && /^\s*de\s/i.test(despues)) return null    // "huevos 20g de queso"
  if (!parentesis && MEZCLA.test(nombre) && /[a-z]/i.test(despues)) return null        // "Pasta con pollo" · "150g pasta"

  const cantidad = Number(numero.replace(',', '.'))
  if (!(cantidad >= 1 && cantidad <= 5000)) return null
  return { cantidad, unidad: unidad.toLowerCase() === 'ml' ? 'ml' : 'g' }
}

// Siguiente marca de la escala: desde 1.33 con paso 0.25 → 1.5 (o 1.25 bajando)
export function siguientePaso(valor, paso, sentido, min, max) {
  const marcas = valor / paso
  const n = sentido > 0 ? Math.floor(marcas + 1e-6) + 1 : Math.ceil(marcas - 1e-6) - 1
  return Math.min(max, Math.max(min, +(n * paso).toFixed(2)))
}

const FRACCION = { 0.25: '¼', 0.5: '½', 0.75: '¾' }
// 0.5 → "½", 1.25 → "1¼", 1.33 → "1.33"
export function fmtPorcion(n) {
  const entero = Math.floor(n)
  const f = FRACCION[+(n - entero).toFixed(2)]
  return f ? `${entero || ''}${f}` : String(+n.toFixed(2))
}
