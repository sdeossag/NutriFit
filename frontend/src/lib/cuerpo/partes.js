import { useEffect, useState } from 'react'

// Partes del dibujo de frente y de espaldas → músculos del catálogo. Un
// deltoide del dibujo junta cabezas: se pinta con la más trabajada de las que
// se ven desde ese lado. Lo que no está aquí (cabeza, cuello, manos, rodillas,
// tibial, pies) es piel; el pelo va aparte.
export const MUSCULOS_PARTE = {
  frente: {
    chest: ['pecho'], deltoids: ['deltoide_anterior', 'deltoide_lateral'], biceps: ['biceps'], triceps: ['triceps'],
    forearm: ['antebrazo'], abs: ['abdomen'], obliques: ['oblicuos'], trapezius: ['trapecio'],
    quadriceps: ['cuadriceps'], adductors: ['aductores'], calves: ['pantorrillas'],
  },
  espalda: {
    trapezius: ['trapecio'], deltoids: ['deltoide_posterior', 'deltoide_lateral'], 'upper-back': ['dorsales'],
    'lower-back': ['lumbar'], triceps: ['triceps'], forearm: ['antebrazo'], gluteal: ['gluteos'],
    hamstring: ['isquios'], adductors: ['aductores'], calves: ['pantorrillas'],
  },
}

// Los trazos se cargan aparte, uno por sexo (~20 KB comprimidos la primera vez)
const cache = {}
const listos = {}
export const claveSexo = (sexo) => (sexo === 'F' ? 'F' : 'M')
export const trazosListos = (sexo) => listos[claveSexo(sexo)] ?? null
export function cargarTrazos(sexo) {
  const clave = claveSexo(sexo)
  return (cache[clave] ??= (clave === 'F' ? import('./mujer.js') : import('./hombre.js'))
    .then((m) => (listos[clave] = m.default))
    .catch((e) => { delete cache[clave]; throw e }))
}

// Los trazos del sexo pedido: null mientras llegan (la primera vez)
export function useTrazos(sexo) {
  const [, setListo] = useState(0)
  useEffect(() => {
    if (trazosListos(sexo)) return
    let vivo = true
    cargarTrazos(sexo).then(() => { if (vivo) setListo((n) => n + 1) }).catch(() => {})
    return () => { vivo = false }
  }, [sexo])
  return trazosListos(sexo)
}
