// Progreso → calidad de la semana: el puntaje de cada día (lunes a domingo),
// los hábitos promediados contra la semana pasada y un consejo para la próxima.
// En "Mes", la tendencia de las últimas 4 semanas.
//
// Mismo tono que "Calidad de hoy": naranja en vez de rojo y siempre algo que sumar.
import { IconLeaf, IconBulb, IconSparkles, IconArrowUpRight, IconArrowDownRight } from '@tabler/icons-react'

const COLOR_NIVEL = {
  excelente:   'var(--green)',
  buena:       'var(--green)',
  regular:     'var(--yellow)',
  por_mejorar: 'var(--orange)',
}
const nivelDe = (p) => (p == null ? null : p >= 85 ? 'excelente' : p >= 70 ? 'buena' : p >= 50 ? 'regular' : 'por_mejorar')
const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D']
const fechaLocal = () => new Date().toLocaleDateString('en-CA')

const num = (v, clave) => (clave === 'sodio' ? Math.round(v).toLocaleString('es-CO') : `${+Number(v).toFixed(1)}`)
const NOMBRE_CORTO = { frutas_verduras: 'Frutas y verduras', fibra: 'Fibra', azucar: 'Azúcar añadido', sodio: 'Sodio' }

function Label({ children, style }) {
  return <p className='nf-footnote' style={{ fontWeight: 600, marginBottom: '8px', ...style }}>{children}</p>
}

// Un día = una barra: alto según el puntaje, color según el nivel
function BarrasDias({ dias, animado }) {
  const H = 56
  const hoy = fechaLocal()
  return (
    <div style={{ display: 'flex', gap: '6px', alignItems: 'flex-end' }}>
      {dias.map((d, i) => {
        const esHoy = d.fecha === hoy
        const color = COLOR_NIVEL[d.nivel] ?? 'var(--label-4)'
        return (
          <div key={d.fecha} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px' }}>
            <div
              title={d.puntaje != null ? `${d.puntaje}/100` : d.futuro ? '' : 'Sin datos de calidad'}
              style={{ width: '100%', height: H, display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}
            >
              {d.puntaje != null ? (
                <div style={{
                  width: '100%', maxWidth: '28px', height: '100%', background: color, borderRadius: '5px 5px 2px 2px',
                  transform: `scaleY(${animado ? Math.max(d.puntaje, 6) / 100 : 0})`, transformOrigin: 'bottom',
                  transition: `transform 600ms var(--ease-out) ${i * 40}ms`,
                }} />
              ) : (
                // Sin datos: un punto; los días que no han llegado, solo el contorno
                <span style={{
                  width: '6px', height: '6px', borderRadius: '50%',
                  background: d.futuro ? 'transparent' : 'rgba(255,255,255,0.12)',
                  boxShadow: d.futuro ? 'inset 0 0 0 1px rgba(255,255,255,0.14)' : 'none',
                }} />
              )}
            </div>
            <span className='nf-caption nf-num' style={{ fontWeight: esHoy ? 700 : 500, color: esHoy ? 'var(--green)' : undefined, opacity: d.futuro ? 0.45 : 1 }}>
              {esHoy ? 'Hoy' : DIAS[d.dia_sem ?? i]}
            </span>
          </div>
        )
      })}
    </div>
  )
}

// ¿Mejoró frente a la semana pasada? En las metas, subir es mejor; en los límites, bajar
function Cambio({ h }) {
  if (h.valor == null || h.anterior == null) return null
  const diff = h.valor - h.anterior
  if (Math.abs(diff) < h.meta * 0.05) return null
  const mejor = h.tipo === 'meta' ? diff > 0 : diff < 0
  const Icono = diff > 0 ? IconArrowUpRight : IconArrowDownRight
  return (
    <span
      className='nf-num'
      aria-label={`${mejor ? 'Mejor' : 'Peor'} que la semana pasada (${num(h.anterior, h.clave)})`}
      style={{ display: 'inline-flex', alignItems: 'center', color: mejor ? 'var(--green)' : 'var(--orange)' }}
    >
      <Icono size={13} strokeWidth={2.5} />
    </span>
  )
}

function Habito({ h, animado }) {
  const r = h.valor == null ? 0 : h.valor / h.meta
  const color = h.valor == null ? 'var(--label-4)'
    : h.tipo === 'meta' ? 'var(--green)'
    : r <= 0.8 ? 'var(--green)' : r <= 1 ? 'var(--yellow)' : 'var(--orange)'
  const meta = h.clave === 'sodio' ? Number(h.meta).toLocaleString('es-CO') : h.meta
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '6px', marginBottom: '6px' }}>
        <span className='nf-caption' style={{ fontWeight: 600, color: 'var(--label-2)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {NOMBRE_CORTO[h.clave] ?? h.nombre}
        </span>
        <span className='nf-caption nf-num' style={{ flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: '2px' }}>
          {h.valor == null ? '—' : num(h.valor, h.clave)}
          {h.valor != null && <span style={{ color: 'var(--label-3)' }}>/{meta}</span>}
          <Cambio h={h} />
        </span>
      </div>
      <div aria-hidden='true' style={{ height: 4, background: 'rgba(255,255,255,0.08)', borderRadius: 2, overflow: 'hidden' }}>
        <div style={{
          width: '100%', height: '100%', background: color, borderRadius: 2,
          transform: `scaleX(${animado ? Math.min(r, 1) : 0})`, transformOrigin: 'left',
          transition: 'transform 700ms var(--ease-out), background-color 300ms ease',
        }} />
      </div>
    </div>
  )
}

export default function CalidadSemana({ calidad, animado, className, style }) {
  if (!calidad) return null
  const { promedio, nivel, nivel_texto: nivelTexto, anterior, dias = [], habitos = [], consejo, flojo, fuerte, hay_comidas: hayComidas } = calidad
  const color = COLOR_NIVEL[nivel] ?? 'var(--label-3)'

  if (promedio == null) {
    return (
      <section className={className} style={style}>
        <Label style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
          <IconLeaf size={15} color='var(--green)' aria-hidden='true' /> Calidad de la semana
        </Label>
        <p className='nf-footnote'>
          {hayComidas
            ? 'Lo que registraste esta semana no trae fibra, azúcar ni sodio. Las fotos, etiquetas, la alacena y el plan de Bruce sí los traen.'
            : 'Registra tus comidas y aquí verás qué tan nutritiva va tu semana, no solo cuántas calorías.'}
        </p>
      </section>
    )
  }

  const diff = anterior != null ? promedio - anterior : null

  return (
    <section className={className} style={style} aria-label={`Calidad de la semana: ${promedio} de 100, ${nivelTexto}`}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px', marginBottom: '16px' }}>
        <div>
          <Label style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px' }}>
            <IconLeaf size={15} color='var(--green)' aria-hidden='true' /> Calidad de la semana
          </Label>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: '6px' }}>
            <span className='nf-num' style={{ fontSize: '32px', fontWeight: 700, letterSpacing: '-0.03em', lineHeight: 1, color }}>{promedio}</span>
            <span className='nf-footnote'>/100 · {nivelTexto}</span>
          </div>
        </div>
        {diff != null && diff !== 0 && (
          <div style={{ textAlign: 'right' }}>
            <p className='nf-caption'>vs. semana pasada</p>
            <p className='nf-num' style={{ fontSize: '16px', fontWeight: 700, color: diff > 0 ? 'var(--green)' : 'var(--orange)' }}>
              {diff > 0 ? '+' : ''}{diff}
            </p>
          </div>
        )}
      </div>

      <BarrasDias dias={dias} animado={animado} />

      {habitos.some(h => h.valor != null) && (
        <>
          <p className='nf-caption' style={{ fontWeight: 600, margin: '18px 0 10px' }}>Promedio por día</p>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px 16px' }}>
            {habitos.map(h => <Habito key={h.clave} h={h} animado={animado} />)}
          </div>
        </>
      )}

      {(consejo || fuerte) && (
        <div style={{ marginTop: '16px', padding: '12px', borderRadius: '12px', background: 'rgba(255,255,255,0.05)', display: 'flex', flexDirection: 'column', gap: '8px' }}>
          {consejo && (
            <p className='nf-footnote' style={{ display: 'flex', gap: '8px', color: 'var(--label)' }}>
              <IconBulb size={16} color='var(--yellow)' aria-hidden='true' style={{ flexShrink: 0, marginTop: '1px' }} />
              <span><strong style={{ fontWeight: 600 }}>{flojo.nombre}:</strong> {consejo}</span>
            </p>
          )}
          {fuerte && (
            <p className='nf-footnote' style={{ display: 'flex', gap: '8px' }}>
              <IconSparkles size={16} color='var(--green)' aria-hidden='true' style={{ flexShrink: 0, marginTop: '1px' }} />
              <span>Lo mejor de tu semana: {fuerte.nombre.toLowerCase()} ({fuerte.promedio_dia}).</span>
            </p>
          )}
        </div>
      )}
    </section>
  )
}

// Mes: el promedio de cada una de las últimas semanas
const ETIQUETA_SEMANA = (i, n) => (i === n - 1 ? 'Esta' : i === n - 2 ? 'Pasada' : `Hace ${n - 1 - i}`)

export function TendenciaCalidad({ semanas = [], animado, className, style }) {
  if (!semanas.some(s => s.promedio != null)) return null
  const H = 72
  const conDato = semanas.filter(s => s.promedio != null)
  const primera = conDato[0].promedio
  const ultima = conDato[conDato.length - 1].promedio
  return (
    <section className={className} style={style}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px', marginBottom: '14px' }}>
        <div>
          <Label style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '2px' }}>
            <IconLeaf size={15} color='var(--green)' aria-hidden='true' /> Calidad por semana
          </Label>
          <p className='nf-caption'>Últimas {semanas.length} semanas</p>
        </div>
        {conDato.length >= 2 && ultima !== primera && (
          <p className='nf-footnote nf-num' style={{ fontWeight: 600, color: ultima > primera ? 'var(--green)' : 'var(--orange)' }}>
            {ultima > primera ? 'Subiendo' : 'Bajando'} ({ultima > primera ? '+' : ''}{ultima - primera})
          </p>
        )}
      </div>
      <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-end' }}>
        {semanas.map((s, i) => {
          const color = COLOR_NIVEL[nivelDe(s.promedio)] ?? 'var(--label-4)'
          return (
            <div key={s.inicio} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px' }}>
              <span className='nf-caption nf-num' style={{ fontWeight: 600, color: s.promedio != null ? 'var(--label)' : 'var(--label-4)' }}>
                {s.promedio ?? '—'}
              </span>
              <div style={{ width: '100%', height: H, display: 'flex', alignItems: 'flex-end' }}>
                <div style={{
                  width: '100%', height: '100%', borderRadius: '6px 6px 2px 2px',
                  background: s.promedio != null ? color : 'rgba(255,255,255,0.06)',
                  transform: `scaleY(${animado ? (s.promedio != null ? Math.max(s.promedio, 6) / 100 : 0.06) : 0})`,
                  transformOrigin: 'bottom', transition: `transform 600ms var(--ease-out) ${i * 60}ms`,
                }} />
              </div>
              <span className='nf-caption' style={{ fontWeight: i === semanas.length - 1 ? 700 : 500 }}>
                {ETIQUETA_SEMANA(i, semanas.length)}
              </span>
            </div>
          )
        })}
      </div>
    </section>
  )
}
