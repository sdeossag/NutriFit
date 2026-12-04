// Cuerpo de frente y de espaldas, pintado según las series de cada músculo.
//
// Los trazos anatómicos vienen de react-native-body-highlighter (MIT, ver
// lib/cuerpo/LICENSE-body-highlighter.txt) y se cargan aparte, uno por sexo,
// para no engordar la app: ~20 KB comprimidos la primera vez que se ve el mapa.
// Aquí solo se decide el color: gris para lo no trabajado y verde por
// escalones (lib/catalogo.js · NIVELES) para lo trabajado.
import { memo, useEffect, useState } from 'react'
import { opacidadDe } from '../lib/catalogo'

const NEUTRO = 'rgba(235, 235, 245, 0.13)'    // músculo sin trabajar
const PIEL = 'rgba(235, 235, 245, 0.07)'      // cabeza, manos, rodillas, pies
const PELO = 'rgba(235, 235, 245, 0.16)'
const CONTORNO = 'rgba(235, 235, 245, 0.16)'

// Partes del dibujo → músculos del catálogo. Un deltoide del dibujo junta
// cabezas: se pinta con la más trabajada de las que se ven desde ese lado.
const MUSCULOS = {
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
const SIN_MUSCULO = { hair: PELO }   // el resto (cabeza, cuello, manos, rodillas, tibial, pies): PIEL

// ── Carga de los trazos (una vez por sexo y sesión) ──
const cache = {}
const listos = {}
const cargar = (clave) => (cache[clave] ??= (clave === 'F' ? import('../lib/cuerpo/mujer.js') : import('../lib/cuerpo/hombre.js'))
  .then(m => (listos[clave] = m.default))
  .catch(e => { delete cache[clave]; throw e }))

function useTrazos(sexo) {
  const clave = sexo === 'F' ? 'F' : 'M'
  const [, setListo] = useState(0)
  useEffect(() => {
    if (listos[clave]) return
    let vivo = true
    cargar(clave).then(() => { if (vivo) setListo(n => n + 1) }).catch(() => {})
    return () => { vivo = false }
  }, [clave])
  return listos[clave] ?? null
}

const medidas = (viewBox, alto) => {
  const [, , w, h] = viewBox.split(' ').map(Number)
  return { width: (alto * w) / h, height: alto }
}

function Figura({ vista, trazos, valores, seleccionado, onMusculo, alto, etiqueta }) {
  const { viewBox, contorno, partes } = trazos[vista]
  const mapa = MUSCULOS[vista]
  return (
    <svg viewBox={viewBox} {...medidas(viewBox, alto)} role='img' aria-label={etiqueta} style={{ display: 'block', overflow: 'visible' }}>
      <path d={contorno} fill='none' stroke={CONTORNO} strokeWidth={1} vectorEffect='non-scaling-stroke' />
      {Object.entries(partes).map(([parte, lista]) => {
        const claves = mapa[parte]
        let relleno = SIN_MUSCULO[parte] ?? PIEL, opacidad = 1, activo = false
        if (claves) {
          const series = Math.max(...claves.map(c => valores[c] ?? 0))
          const o = opacidadDe(series)
          relleno = o ? 'var(--green)' : NEUTRO
          opacidad = o || 1
          activo = claves.includes(seleccionado)
        }
        // Al tocar: el músculo principal de esa parte (o el seleccionado, si ya era uno de ellos)
        const tocar = claves && onMusculo ? () => onMusculo(activo ? seleccionado : claves[0]) : undefined
        return (
          <g
            key={parte}
            fill={relleno}
            fillOpacity={opacidad}
            stroke={activo ? 'var(--label)' : 'none'}
            strokeWidth={activo ? 1.5 : 0}
            onClick={tocar}
            style={{ transition: 'fill 240ms ease, fill-opacity 240ms ease', cursor: tocar ? 'pointer' : undefined }}
          >
            {lista.map((d, i) => <path key={i} d={d} vectorEffect='non-scaling-stroke' />)}
          </g>
        )
      })}
    </svg>
  )
}

// valores: { clave: series }. onMusculo: al tocar un músculo (opcional).
function CuerpoMuscular({ valores = {}, alto = 120, gap = 6, seleccionado = null, onMusculo, sexo, etiquetas = false }) {
  const trazos = useTrazos(sexo)
  const leyenda = (texto) => etiquetas && (
    <span className='nf-caption' style={{ display: 'block', textAlign: 'center', marginTop: '6px', color: 'var(--label-3)' }}>{texto}</span>
  )
  const comun = { trazos, valores, seleccionado, onMusculo, alto }
  return (
    <div style={{ display: 'flex', gap: `${gap}px`, justifyContent: 'center' }}>
      {['frente', 'espalda'].map(vista => (
        <div key={vista}>
          {trazos
            ? <Figura vista={vista} etiqueta={`Músculos, vista de ${vista === 'frente' ? 'frente' : 'espaldas'}`} {...comun} />
            // Mientras llegan los trazos: el mismo espacio, para que nada salte
            : <div aria-hidden='true' style={{ width: alto * (sexo === 'F' ? 0.45 : 0.506), height: alto }} />}
          {leyenda(vista === 'frente' ? 'Frente' : 'Espalda')}
        </div>
      ))}
    </div>
  )
}

export default memo(CuerpoMuscular)
