// Cuerpo de frente y de espaldas, pintado según las series de cada músculo.
//
// Los trazos anatómicos vienen de react-native-body-highlighter (MIT, ver
// lib/cuerpo/LICENSE-body-highlighter.txt) y se cargan aparte, uno por sexo,
// para no engordar la app: ~20 KB comprimidos la primera vez que se ve el mapa.
// Aquí solo se decide el color: gris para lo no trabajado y verde por
// escalones (lib/catalogo.js · NIVELES) para lo trabajado.
import { Fragment, memo, useId, useMemo } from 'react'
import { opacidadDe } from '../lib/catalogo'
import { recortes, useTrazos, zonasDe } from '../lib/cuerpo/partes'

const NEUTRO = 'rgba(235, 235, 245, 0.13)'    // músculo sin trabajar
const PIEL = 'rgba(235, 235, 245, 0.07)'      // cabeza, manos, rodillas, pies
const PELO = 'rgba(235, 235, 245, 0.16)'
const CONTORNO = 'rgba(235, 235, 245, 0.16)'

const SIN_MUSCULO = { hair: PELO }   // el resto (cabeza, cuello, manos, rodillas, tibial, pies): PIEL

const medidas = (viewBox, alto) => {
  const [, , w, h] = viewBox.split(' ').map(Number)
  return { width: (alto * w) / h, height: alto }
}

function Figura({ vista, sexo, trazos, valores, seleccionado, onMusculo, alto, etiqueta }) {
  const { viewBox, contorno, partes } = trazos[vista]
  const uid = useId().replace(/:/g, '')
  const zonas = useMemo(() => zonasDe(vista, sexo, partes), [vista, sexo, partes])
  const cortes = useMemo(() => recortes(vista, sexo, viewBox), [vista, sexo, viewBox])
  return (
    <svg viewBox={viewBox} {...medidas(viewBox, alto)} role='img' aria-label={etiqueta} style={{ display: 'block', overflow: 'visible' }}>
      {/* Las partes que el dibujo trae enteras y se pintan por mitades (pecho superior y medio…):
          un recorte por mitad y la forma entera, para cerrar el borde del elegido por el corte */}
      <defs>
        {Object.entries(cortes).map(([parte, mitades]) => (
          <g key={parte}>
            {Object.entries(mitades).map(([mitad, d]) => <clipPath key={mitad} id={`${uid}${parte}-${mitad}`}><path d={d} /></clipPath>)}
            <clipPath id={`${uid}${parte}-forma`}>{partes[parte].map((d, i) => <path key={i} d={d} />)}</clipPath>
          </g>
        ))}
      </defs>
      <path d={contorno} fill='none' stroke={CONTORNO} strokeWidth={1} vectorEffect='non-scaling-stroke' />
      {zonas.map(({ id, parte, claves, corte, trazos: lista }) => {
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
          <Fragment key={id}>
            <g
              clipPath={corte ? `url(#${uid}${parte}-${corte})` : undefined}
              fill={relleno}
              fillOpacity={opacidad}
              stroke={activo ? 'var(--label)' : 'none'}
              strokeWidth={activo ? 1.5 : 0}
              onClick={tocar}
              style={{ transition: 'fill 240ms ease, fill-opacity 240ms ease', cursor: tocar ? 'pointer' : undefined }}
            >
              {lista.map((d, i) => <path key={i} d={d} vectorEffect='non-scaling-stroke' />)}
            </g>
            {/* El recorte deja abierto el borde del corte: se cierra con su línea */}
            {activo && corte && (
              <path d={cortes[parte][corte]} clipPath={`url(#${uid}${parte}-forma)`} fill='none'
                stroke='var(--label)' strokeWidth={1.5} vectorEffect='non-scaling-stroke' pointerEvents='none' />
            )}
          </Fragment>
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
  const comun = { trazos, sexo, valores, seleccionado, onMusculo, alto }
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
