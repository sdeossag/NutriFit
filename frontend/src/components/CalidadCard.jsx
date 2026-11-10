// Inicio → "Calidad de hoy": qué tan nutritivo es lo que se ha comido, no
// cuánto. El puntaje lo calcula el servidor (densidad por caloría); las barras
// muestran los totales del día contra las metas diarias.
//
// Tono: avisa sin regañar. Lo que va alto se pinta naranja, nunca rojo, y el
// consejo siempre dice qué agregar o cambiar.
import { useState } from 'react'
import { IconLeaf, IconChevronRight, IconBulb, IconSparkles } from '@tabler/icons-react'
import Sheet, { SheetHeader } from './Sheet'

const COLOR_NIVEL = {
  excelente:   'var(--green)',
  buena:       'var(--green)',
  regular:     'var(--yellow)',
  por_mejorar: 'var(--orange)',
}

const RESUMEN = ['frutas_verduras', 'fibra', 'azucar', 'sodio']

const fmt = (c) => {
  if (c.valor == null) return '—'
  if (c.clave === 'ultraprocesados') return `${c.valor} %`
  if (c.clave === 'sodio') return `${Math.round(c.valor).toLocaleString('es-CO')}`
  return `${+Number(c.valor).toFixed(1)}`
}

const num = (v, clave) => (clave === 'sodio' ? Math.round(v).toLocaleString('es-CO') : `${+Number(v).toFixed(1)}`)

// Por qué tiene esos puntos: el puntaje mide proporción, no el total del día
function explicacion(c) {
  if (c.clave === 'ultraprocesados') return `${c.valor} % de tus calorías · ideal máx. ${c.meta} %`
  if (c.pct_kcal != null) {
    const ideal = c.clave === 'azucar' ? 5 : 10
    return `${num(c.valor, c.clave)} ${c.unidad} · ${c.pct_kcal} % de lo que comiste · ideal máx. ${ideal} %`
  }
  const meta = num(c.meta, c.clave)
  if (c.proyeccion != null && Math.abs(c.proyeccion - c.valor) >= c.meta * 0.05) {
    return `${num(c.valor, c.clave)} ${c.unidad} · a este ritmo, ${num(c.proyeccion, c.clave)} en el día (${c.tipo === 'limite' ? 'máx.' : 'meta'} ${meta})`
  }
  return `${num(c.valor, c.clave)} ${c.unidad} · ${fmtMeta(c)}`
}

const fmtMeta = (c) => {
  if (c.clave === 'ultraprocesados') return `máx. ${c.meta} %`
  const meta = c.clave === 'sodio' ? Number(c.meta).toLocaleString('es-CO') : c.meta
  return `${c.tipo === 'limite' ? 'máx. ' : 'de '}${meta} ${c.unidad}`
}

// Relleno y color de la barra: las metas se llenan en verde; en los límites,
// verde mientras hay margen, amarillo cerca del tope y naranja al pasarlo
function barra(c) {
  if (c.valor == null) return { pct: 0, color: 'var(--label-4)' }
  if (c.clave === 'ultraprocesados') {
    return { pct: c.valor, color: c.valor <= 10 ? 'var(--green)' : c.valor <= 30 ? 'var(--yellow)' : 'var(--orange)' }
  }
  const r = c.valor / c.meta
  if (c.tipo === 'meta') return { pct: r * 100, color: 'var(--green)' }
  return { pct: r * 100, color: r <= 0.8 ? 'var(--green)' : r <= 1 ? 'var(--yellow)' : 'var(--orange)' }
}

function Barra({ c, alto = 4 }) {
  const { pct, color } = barra(c)
  return (
    <div aria-hidden='true' style={{ height: alto, background: 'rgba(255,255,255,0.08)', borderRadius: alto / 2, overflow: 'hidden' }}>
      <div style={{
        width: '100%', height: '100%', background: color, borderRadius: alto / 2,
        transform: `scaleX(${Math.max(0, Math.min(pct, 100)) / 100})`, transformOrigin: 'left',
        transition: 'transform 700ms var(--ease-out), background-color 300ms ease',
      }} />
    </div>
  )
}

function Anillo({ puntaje, color, size = 64, grosor = 6 }) {
  const r = (size - grosor) / 2
  const circ = 2 * Math.PI * r
  const pct = puntaje == null ? 0 : puntaje / 100
  return (
    <div style={{ position: 'relative', width: size, height: size, flexShrink: 0 }} aria-hidden='true'>
      <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
        <circle cx={size / 2} cy={size / 2} r={r} fill='none' stroke='rgba(255,255,255,0.07)' strokeWidth={grosor} />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill='none'
          stroke={color} strokeWidth={grosor} strokeLinecap='round'
          strokeDasharray={circ} strokeDashoffset={circ * (1 - pct)}
          style={{ transition: 'stroke-dashoffset 900ms var(--ease-out), stroke 300ms ease' }}
        />
      </svg>
      <span className='nf-num' style={{
        position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: size > 80 ? '30px' : '20px', fontWeight: 700, letterSpacing: '-0.03em',
        color: puntaje == null ? 'var(--label-3)' : color,
      }}>
        {puntaje ?? '—'}
      </span>
    </div>
  )
}

export default function CalidadCard({ calidad, entrar, cargando }) {
  const [abierta, setAbierta] = useState(false)

  if (cargando && !calidad) {
    return <div className='nf-skeleton' style={{ height: '168px', borderRadius: 'var(--r-lg)', marginTop: '10px' }} />
  }
  if (!calidad) return null

  const { puntaje, nivel, nivel_texto: nivelTexto, mejora, fuerte, componentes = [], cobertura } = calidad
  const color = COLOR_NIVEL[nivel] ?? 'var(--label-3)'
  const porClave = Object.fromEntries(componentes.map(c => [c.clave, c]))
  const resumen = RESUMEN.map(k => porClave[k]).filter(Boolean)

  // Sin puntaje: o no ha comido nada, o lo comido no trae datos de calidad
  if (puntaje == null) {
    return (
      <section className={`nf-card${entrar ? ' nf-enter' : ''}`} style={{ padding: '16px', marginTop: '10px', animationDelay: '300ms', display: 'flex', gap: '14px', alignItems: 'center' }}>
        <Anillo puntaje={null} color={color} size={52} grosor={5} />
        <div style={{ minWidth: 0 }}>
          <p className='nf-headline' style={{ marginBottom: '2px' }}>Calidad de hoy</p>
          <p className='nf-footnote'>
            {calidad.hay_comidas
              ? 'Lo que registraste hoy no trae fibra, azúcar ni sodio. Las fotos y etiquetas nuevas sí los traen.'
              : 'Registra una comida para ver qué tan nutritivo va tu día.'}
          </p>
        </div>
      </section>
    )
  }

  return (
    <>
      <button
        onClick={() => setAbierta(true)}
        className={`nf-card nf-press-soft${entrar ? ' nf-enter' : ''}`}
        aria-label={`Calidad de hoy: ${puntaje} de 100, ${nivelTexto}. Ver detalle`}
        style={{ display: 'block', width: '100%', textAlign: 'left', padding: '16px', marginTop: '10px', animationDelay: '300ms' }}
      >
        <div style={{ display: 'flex', gap: '14px', alignItems: 'center', marginBottom: '16px' }}>
          <Anillo puntaje={puntaje} color={color} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '2px' }}>
              <IconLeaf size={15} color='var(--green)' aria-hidden='true' />
              <span className='nf-footnote' style={{ fontWeight: 600 }}>Calidad de hoy</span>
            </div>
            <p className='nf-headline' style={{ color, marginBottom: '2px' }}>{nivelTexto}</p>
            <p className='nf-caption' style={{ display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
              {mejora || fuerte || 'Sigue así.'}
            </p>
          </div>
          <IconChevronRight size={18} color='var(--label-4)' aria-hidden='true' style={{ flexShrink: 0 }} />
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px 16px' }}>
          {resumen.map(c => (
            <div key={c.clave} style={{ minWidth: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: '6px', marginBottom: '6px' }}>
                <span className='nf-caption' style={{ fontWeight: 600, color: 'var(--label-2)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {c.clave === 'frutas_verduras' ? 'Frutas y verd.' : c.nombre}
                </span>
                <span className='nf-caption nf-num' style={{ flexShrink: 0 }}>
                  {fmt(c)}{c.valor != null && <span style={{ color: 'var(--label-3)' }}>/{c.clave === 'sodio' ? Number(c.meta).toLocaleString('es-CO') : c.meta}</span>}
                </span>
              </div>
              <Barra c={c} />
            </div>
          ))}
        </div>
      </button>

      <Sheet
        open={abierta}
        onClose={() => setAbierta(false)}
        label='Calidad de hoy'
        header={<SheetHeader title='Calidad de hoy' right={<button className='nf-btn nf-btn--plain' onClick={() => setAbierta(false)}>Listo</button>} />}
      >
        <div style={{ padding: '4px 16px calc(var(--safe-bottom) + 24px)' }}>
          <div style={{ display: 'flex', gap: '16px', alignItems: 'center', marginBottom: '16px' }}>
            <Anillo puntaje={puntaje} color={color} size={96} grosor={8} />
            <div style={{ minWidth: 0 }}>
              <p className='nf-title-2' style={{ color }}>{nivelTexto}</p>
              <p className='nf-footnote'>Mide qué tan nutritivo es lo que has comido, no cuánto: cuenta la proporción en cada bocado, así que vale desde el desayuno.</p>
              {cobertura < 0.6 && (
                <p className='nf-caption' style={{ marginTop: '4px' }}>
                  Calculado con el {Math.round(cobertura * 100)} % de lo que comiste: algunas comidas no traen estos datos.
                </p>
              )}
            </div>
          </div>

          {(mejora || fuerte) && (
            <div className='nf-card' style={{ padding: '12px 14px', marginBottom: '16px', background: 'var(--surface-3)', display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {fuerte && (
                <p className='nf-subhead' style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                  <IconSparkles size={17} color='var(--green)' style={{ flexShrink: 0, marginTop: '2px' }} aria-hidden='true' /> {fuerte}
                </p>
              )}
              {mejora && (
                <p className='nf-subhead' style={{ display: 'flex', gap: '8px', alignItems: 'flex-start' }}>
                  <IconBulb size={17} color='var(--yellow)' style={{ flexShrink: 0, marginTop: '2px' }} aria-hidden='true' /> {mejora}
                </p>
              )}
            </div>
          )}

          <ul className='nf-card' style={{ listStyle: 'none', overflow: 'hidden', background: 'var(--surface-3)' }}>
            {componentes.map((c, i) => (
              <li key={c.clave} style={{ padding: '12px 16px', borderBottom: i < componentes.length - 1 ? '0.5px solid var(--separator)' : 'none' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: '8px', marginBottom: '8px' }}>
                  <span style={{ fontSize: '15px', fontWeight: 500 }}>{c.nombre}</span>
                  <span className='nf-num nf-caption' style={{ fontWeight: 600, color: c.sin_dato ? 'var(--label-3)' : 'var(--label-2)' }}>
                    {c.sin_dato ? 'Sin dato' : `${Math.round(c.puntos)}/${c.max} pts`}
                  </span>
                </div>
                <Barra c={c} alto={6} />
                <p className='nf-caption nf-num' style={{ marginTop: '6px' }}>
                  {c.sin_dato ? 'Las comidas de hoy no traen este dato.' : explicacion(c)}
                </p>
              </li>
            ))}
          </ul>

          <p className='nf-caption' style={{ margin: '14px 4px 0' }}>
            Metas de la OMS y de las Guías Alimentarias para Colombia, ajustadas a tus calorías y a lo que pusiste en "Lesiones y condiciones". Los valores de las fotos son estimados; los de las etiquetas, exactos. No reemplaza a un nutricionista.
          </p>
        </div>
      </Sheet>
    </>
  )
}
