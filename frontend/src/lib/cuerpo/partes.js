import { useEffect, useState } from 'react'

// Partes del dibujo de frente y de espaldas → músculos del catálogo. Un
// deltoide del dibujo junta cabezas: se pinta con la más trabajada de las que
// se ven desde ese lado. Lo que no está aquí (cabeza, cuello, manos, rodillas,
// tibial, pies) es piel; el pelo va aparte.
export const MUSCULOS_PARTE = {
  frente: {
    chest: ['pecho', 'pecho_superior'], deltoids: ['deltoide_anterior', 'deltoide_lateral'], biceps: ['biceps'],
    triceps: ['triceps'], forearm: ['antebrazo'], abs: ['abdomen'], obliques: ['oblicuos'], trapezius: ['trapecio'],
    quadriceps: ['cuadriceps'], adductors: ['aductores'], calves: ['pantorrillas', 'soleo'],
  },
  espalda: {
    trapezius: ['trapecio', 'espalda_alta'], deltoids: ['deltoide_posterior', 'deltoide_lateral'],
    'upper-back': ['dorsales', 'espalda_alta'], 'lower-back': ['lumbar'], triceps: ['triceps'], forearm: ['antebrazo'],
    gluteal: ['gluteos', 'gluteo_medio'], hamstring: ['isquios'], adductors: ['aductores'], calves: ['pantorrillas', 'soleo'],
  },
}

// Partes que el dibujo trae en una pieza pero que se entrenan por separado.
// · corte: se parten en dos por una línea que pasa por el centro del cuerpo
//   (x, y) y baja (o sube) hacia los lados: a `lado` px del centro está a la
//   altura `yLado`. Entre las dos mitades queda un surco como los del dibujo.
// · trazos: cada trazo de la parte es un músculo (el orden cambia por sexo).
const D = 'dorsales', EA = 'espalda_alta', GM = 'gluteo_medio', G = 'gluteos', GE = 'pantorrillas', SO = 'soleo'
const DIVIDIDAS = {
  frente: {
    chest: {
      corte: { M: { x: 363, y: 342, lado: 113, yLado: 372 }, F: { x: 320.5, y: 345, lado: 106, yLado: 368 } },
      arriba: ['pecho_superior'], abajo: ['pecho'],
    },
  },
  espalda: {
    trapezius: {
      corte: { M: { x: 1083.5, y: 350, lado: 80, yLado: 350 }, F: { x: 1142.5, y: 318, lado: 108, yLado: 318 } },
      arriba: ['trapecio'], abajo: [EA],
    },
    'upper-back': { trazos: { M: [EA, D, EA, EA, EA, D], F: [EA, D, EA, D] } },
    gluteal: { trazos: { M: [GM, G, GM, G], F: [GM, G, G, GM] } },
    calves: { trazos: { M: [GE, SO, GE, SO, GE, GE, SO, SO], F: [GE, SO, GE, SO, GE, SO, SO, GE] } },
  },
}
const SURCO = 7

// Cómo se pinta el trazo i de una parte: [{ claves, corte }]. claves es null
// si es piel; corte es null o la mitad ('arriba' / 'abajo') que se ve de él.
export function piezasDe(vista, sexo, parte, i) {
  const claves = MUSCULOS_PARTE[vista][parte] ?? null
  const div = DIVIDIDAS[vista]?.[parte]
  if (!div) return [{ claves, corte: null }]
  if (div.trazos) {
    const propia = div.trazos[claveSexo(sexo)][i]
    return [{ claves: propia ? [propia] : claves, corte: null }]
  }
  return [{ claves: div.arriba, corte: 'arriba' }, { claves: div.abajo, corte: 'abajo' }]
}

// Los recortes de las partes con corte, en coordenadas del dibujo:
// { parte: { arriba: d, abajo: d } } para usar en <clipPath>
export function recortes(vista, sexo, viewBox) {
  const [x, y, w, h] = viewBox.split(' ').map(Number)
  const salida = {}
  for (const [parte, div] of Object.entries(DIVIDIDAS[vista] ?? {})) {
    if (!div.corte) continue
    const c = div.corte[claveSexo(sexo)]
    // La línea, de izquierda a derecha: recta desde el borde del dibujo (con la
    // misma pendiente) y del lado al centro una curva apenas combada, como los
    // surcos del dibujo. dy la baja (la mitad de abajo empieza un surco después).
    const borde = c.y + ((c.yLado - c.y) / c.lado) * Math.max(c.x - x, x + w - c.x)
    const comba = c.yLado === c.y ? 0 : 5
    const medio = (c.y + c.yLado) / 2 + comba
    const linea = (dy) => `L${x},${borde + dy} L${c.x - c.lado},${c.yLado + dy} ` +
      `Q${c.x - c.lado / 2},${medio + dy} ${c.x},${c.y + dy} ` +
      `Q${c.x + c.lado / 2},${medio + dy} ${c.x + c.lado},${c.yLado + dy} L${x + w},${borde + dy}`
    salida[parte] = {
      arriba: `M${x},${y} ${linea(0)} L${x + w},${y} Z`,
      abajo: `M${x},${y + h} ${linea(SURCO)} L${x + w},${y + h} Z`,
    }
  }
  return salida
}

// Las zonas de una vista: los trazos agrupados por lo que pintan
// ([{ id, parte, claves, corte, trazos: [d] }]). Se arma una vez por dibujo.
const zonasHechas = new WeakMap()
export function zonasDe(vista, sexo, partes) {
  let zonas = zonasHechas.get(partes)
  if (zonas) return zonas
  const porId = new Map()
  for (const [parte, lista] of Object.entries(partes)) {
    lista.forEach((d, i) => {
      for (const { claves, corte } of piezasDe(vista, sexo, parte, i)) {
        const id = `${parte}|${claves?.join(',') ?? ''}|${corte ?? ''}`
        if (!porId.has(id)) porId.set(id, { id, parte, claves, corte, trazos: [] })
        porId.get(id).trazos.push(d)
      }
    })
  }
  zonas = [...porId.values()]
  zonasHechas.set(partes, zonas)
  return zonas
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
