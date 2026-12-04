// Números que escribe la persona.
//
// El teclado decimal del iPhone en español solo trae coma, y otros teclados
// traen punto. Por eso los campos son type='text' (un type='number' en iOS vacía
// el valor si lleva coma: "70,8" llegaba como nada) y se aceptan los dos signos.
// Se guarda siempre con punto, así todos los números de la app se ven igual.

// Deja solo dígitos y un separador decimal (como punto), con `decimales` como
// máximo. Con decimales = 0 corta en el separador: "70,8" → "70".
export function limpiarNumero(texto, decimales = 1) {
  const t = String(texto ?? '').replace(/,/g, '.').replace(/[^\d.]/g, '')
  const i = t.indexOf('.')
  if (i === -1) return t
  if (!decimales) return t.slice(0, i)
  return t.slice(0, i + 1) + t.slice(i + 1).replace(/\./g, '').slice(0, decimales)
}

// Texto → número, o null si está vacío o no se puede leer. Acepta coma.
export function aNumero(texto) {
  const t = String(texto ?? '').trim().replace(',', '.')
  if (!t || t === '.') return null
  const n = Number(t)
  return Number.isFinite(n) ? n : null
}
