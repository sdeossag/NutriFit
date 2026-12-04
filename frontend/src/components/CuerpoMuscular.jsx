// Cuerpo de frente y de espaldas con los 17 músculos del catálogo.
//
// Dibujo propio, estilizado: cada músculo es una forma separada por un hueco
// del color del fondo (como un glifo), sin contorno. Se dibuja solo la mitad
// izquierda y se refleja; los del centro (abdomen, lumbar) también se reflejan.
// El verde sube por escalones según las series de la semana (meta: 10).
import { memo } from 'react'
import { opacidadDe } from '../lib/catalogo'

const ANCHO = 120
const ALTO = 242
const NEUTRO = 'rgba(235, 235, 245, 0.10)'   // músculo sin trabajar
const PIEL = 'rgba(235, 235, 245, 0.05)'     // cabeza, manos, rodillas, pies

// ── Formas (mitad izquierda, centro en x = 60) ──
const CABEZA = <ellipse cx='60' cy='16' rx='9.5' ry='11.5' />
const CUELLO = 'M54.6 24L60 24L60 37.5L55.2 37.5C55.4 33 55.2 28 54.6 24Z'
const MANO = 'M23.5 132.5C21.5 138 21.5 145 24 150C26 151.5 28.5 150 29 147C29.5 142 29.5 137 29 133Z'
const PIE = 'M45 231C43 233 42.5 237 44.5 238.5L52 238.5C53 236 52.5 233 51 231Z'
const RODILLA = { cx: 47.5, cy: 173, rx: 5.5, ry: 3.5 }

const LATERAL = 'M39 38.2C31 38.5 25.5 43 25 50C24.8 55 26 60 28.5 64C28.5 57 29.5 49 33 43.5C35 41 37 39.5 39 38.2Z'
const BRAZO = 'M31 66C28.5 72 27.5 80 28.5 88C29.5 91 33.5 91.5 35.5 89C37 82 37.5 74 36 67.5C35 65 32.5 64.5 31 66Z'
const ANTEBRAZO = 'M28 95C25 104 23 116 23.5 129L28.8 130C30.5 118 33.5 106 35.5 96C33 93.5 30 93.5 28 95Z'

const FRENTE = [
  ['trapecio', 'M54.5 28.5C52.5 33 47.5 36 40.5 38.3L46 40.5C50 39.2 53.2 37.8 55.8 36.6Z'],
  ['deltoide_lateral', LATERAL],
  ['deltoide_anterior', 'M40.5 39.6C36 41.5 33 45.5 31.5 51C30.5 55.5 30.5 60 31.5 63.5C34 59 37 55.5 39.3 52C41 49 42.5 45 44.2 41.4Z'],
  ['pecho', 'M45.8 41C50 40.4 55 40.8 58.8 41.4L58.8 63C54 65.6 47 65.6 42 62C39.6 60 38.6 57.5 39.2 55C40.6 50 42.8 45 45.8 41Z'],
  ['biceps', BRAZO],
  ['antebrazo', ANTEBRAZO],
  ['abdomen', 'M53.5 67H57A2 2 0 0 1 59 69V75A2 2 0 0 1 57 77H53.5A2 2 0 0 1 51.5 75V69A2 2 0 0 1 53.5 67Z'],
  ['abdomen', 'M53.5 79H57A2 2 0 0 1 59 81V87A2 2 0 0 1 57 89H53.5A2 2 0 0 1 51.5 87V81A2 2 0 0 1 53.5 79Z'],
  ['abdomen', 'M53.5 91H57A2 2 0 0 1 59 93V99A2 2 0 0 1 57 101H53.5A2 2 0 0 1 51.5 99V93A2 2 0 0 1 53.5 91Z'],
  ['abdomen', 'M53.5 103H59V119.5C56.5 119.5 53.5 116.5 52 112.5L51.5 105A2 2 0 0 1 53.5 103Z'],
  ['oblicuos', 'M49.8 68.5C45 72.5 42.6 80 42.2 90C42 98 42.8 105.5 45.2 112.5C47 114.5 49 114 50 112Z'],
  ['cuadriceps', 'M41 121C37.5 132 36.5 146 38.5 160C39.5 166 43 169 47 169C51 169 54 166 54.5 161C55.5 150 55 138 52.5 128C50 123 45 120 41 121Z'],
  ['aductores', 'M54.6 125.5C57.2 127.6 59 131 59.2 136C59 144.5 57.8 151.5 56.3 156C56.3 146 55.8 136 54.6 125.5Z'],
  ['pantorrillas', 'M41.5 178C39 188 39 200 41.5 212C43 220 44.5 226 45.5 229L50 229C51 220 52.5 208 52.5 196C52.5 188 51.5 182 50.5 178C47.5 176 44 176 41.5 178Z'],
]

const ESPALDA = [
  ['trapecio', 'M60 27.5L60 74C56 66 51 56 45 47C43 44.5 41.2 42 39.8 40.2C45 38.6 50 36 53.6 32C55.2 30 57.4 28.2 60 27.5Z'],
  ['deltoide_lateral', LATERAL],
  ['deltoide_posterior', 'M40.4 40.6C36 42 33 45.5 31.5 51C30.5 55.5 30.5 60 31.5 63.5C34.5 59 38 55.5 41 52.6C43 49.8 44 46.5 44.4 44.2Z'],
  ['dorsales', 'M45.6 49.4C42 54.5 40 60.5 40.5 68C41 79 44 89.5 48.8 98.5C50.8 101 53.3 101.6 55 99.6L59 90.5L59 78.5C54 70.5 49.6 60.5 45.6 49.4Z'],
  ['lumbar', 'M59 93L55.4 101.6C53.8 105.4 53.2 110 53.6 114.2L59 115.8Z'],
  ['oblicuos', 'M44 98.5C43 104 43 109.5 44.6 114.2L52 115.2C51.5 110 51.7 105 52.8 102C50 101.5 47 100.5 44 98.5Z'],
  ['triceps', BRAZO],
  ['antebrazo', ANTEBRAZO],
  ['gluteos', 'M59.2 117.2L59.2 138C54 141 46 141 41.5 136C39 132 39 125 41.5 120.2C44 117.4 50 116.4 59.2 117.2Z'],
  ['isquios', 'M40 141.4C38.5 150 39 160 41.5 168C44 170.2 52 170.2 54.5 168C56 160 57.5 150 58 143.2C52 145.2 45.5 144.8 40 141.4Z'],
  ['pantorrillas', 'M41 177C38.5 185 38.5 196 41 205C42.5 209 44.5 211 46.5 211C49 211 51 208 51.8 204C53 195 52.5 185 50.5 177C47 175 44 175 41 177Z'],
]
const TALON = 'M44.2 213L50.6 213L50 229L45.6 229Z'

const ESPEJO = `matrix(-1 0 0 1 ${ANCHO} 0)`

// Mujer: hombros algo más estrechos y cadera más ancha (alrededor del centro)
const escalaX = (k) => `translate(60 0) scale(${k} 1) translate(-60 0)`
const TORSO_ALTO = new Set(['trapecio', 'deltoide_lateral', 'deltoide_anterior', 'deltoide_posterior', 'pecho', 'biceps', 'triceps', 'antebrazo', 'dorsales'])
const CADERA = new Set(['gluteos', 'cuadriceps', 'isquios', 'aductores'])

// capa 'halo': todas las formas, engordadas y en un solo tono, debajo de todo:
// rellena los huecos y une las piezas en una silueta. capa 'color': los músculos.
function Mitad({ capa, partes, vista, valores, seleccionado, onMusculo, mujer }) {
  const halo = capa === 'halo'
  const forma = (clave, d, i) => {
    if (halo) return <path key={`${clave}-${i}`} d={d} />
    const series = valores[clave] ?? 0
    const o = opacidadDe(series)
    const activo = seleccionado === clave
    return (
      <path
        key={`${clave}-${i}`}
        d={d}
        data-musculo={clave}
        fill={o ? 'var(--green)' : NEUTRO}
        fillOpacity={o || 1}
        stroke={activo ? 'var(--label)' : 'none'}
        strokeWidth={activo ? 1.2 : 0}
        style={{ transition: 'fill 240ms ease, fill-opacity 240ms ease', cursor: onMusculo ? 'pointer' : undefined }}
        onClick={onMusculo ? () => onMusculo(clave) : undefined}
      />
    )
  }
  const grupo = (filtro, transform) => (
    <g transform={transform}>{partes.filter(([c]) => filtro(c)).map(([c, d], i) => forma(c, d, i))}</g>
  )
  return (
    <>
      <g fill={halo ? undefined : PIEL}>
        <path d={CUELLO} />
        <path d={MANO} transform={mujer ? escalaX(0.93) : undefined} />
        <path d={PIE} />
        <ellipse {...RODILLA} transform={mujer ? escalaX(1.04) : undefined} />
        {vista === 'espalda' && <path d={TALON} />}
      </g>
      {grupo(c => TORSO_ALTO.has(c), mujer ? escalaX(0.93) : undefined)}
      {grupo(c => CADERA.has(c), mujer ? escalaX(1.05) : undefined)}
      {grupo(c => !TORSO_ALTO.has(c) && !CADERA.has(c))}
    </>
  )
}

function Figura({ vista, valores, seleccionado, onMusculo, mujer, alto, etiqueta }) {
  const partes = vista === 'frente' ? FRENTE : ESPALDA
  const props = { partes, vista, valores, seleccionado, onMusculo, mujer }
  return (
    <svg
      viewBox={`0 0 ${ANCHO} ${ALTO}`}
      height={alto}
      width={(alto * ANCHO) / ALTO}
      role='img'
      aria-label={etiqueta}
      style={{ display: 'block', overflow: 'visible' }}
    >
      {/* La opacidad va en el grupo: así lo que se superpone no se ve más claro */}
      <g opacity={0.055} fill='#ebebf5' stroke='#ebebf5' strokeWidth={3.4} strokeLinejoin='round'>
        {CABEZA}
        <Mitad capa='halo' {...props} />
        <g transform={ESPEJO}><Mitad capa='halo' {...props} /></g>
      </g>
      <g fill={PIEL}>{CABEZA}</g>
      <Mitad capa='color' {...props} />
      <g transform={ESPEJO}><Mitad capa='color' {...props} /></g>
    </svg>
  )
}

// valores: { clave: series }. onMusculo: al tocar un músculo (opcional).
function CuerpoMuscular({ valores = {}, alto = 120, gap = 6, seleccionado = null, onMusculo, sexo, etiquetas = false }) {
  const mujer = sexo === 'F'
  const comun = { valores, seleccionado, onMusculo, mujer, alto }
  const leyenda = (texto) => etiquetas && (
    <span className='nf-caption' style={{ display: 'block', textAlign: 'center', marginTop: '6px', color: 'var(--label-3)' }}>{texto}</span>
  )
  return (
    <div style={{ display: 'flex', gap: `${gap}px`, justifyContent: 'center' }}>
      <div><Figura vista='frente' etiqueta='Músculos, vista de frente' {...comun} />{leyenda('Frente')}</div>
      <div><Figura vista='espalda' etiqueta='Músculos, vista de espaldas' {...comun} />{leyenda('Espalda')}</div>
    </div>
  )
}

export default memo(CuerpoMuscular)
