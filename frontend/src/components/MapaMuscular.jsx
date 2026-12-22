// Mapa muscular de Gym: la tarjeta de la semana (arriba), su detalle en una
// hoja y "Hoy trabajaste" debajo de las rutinas del día.
//
// Los datos ({ musculos, cardio, aportes }) los calcula GymScreen con
// seriesPorMusculo() a partir de lo marcado: se pintan al instante, sin esperar
// al servidor.
import { useEffect, useRef, useState } from 'react'
import { IconChevronRight } from '@tabler/icons-react'
import Sheet, { SheetHeader } from './Sheet'
import CuerpoMuscular from './CuerpoMuscular'
import { JUNTOS, META_SERIES, NIVELES, opacidadDe, textoSeries } from '../lib/catalogo'
import { haptic } from '../lib/motion'

// En los textos cortos las partes de un músculo van juntas (los tres deltoides
// son "hombros"; el pecho superior y el medio, "pecho"…), contadas como dice
// lib/catalogo.js · JUNTOS. El detalle las separa.
const EN_GRUPO = new Set(Object.values(JUNTOS).flatMap(g => g.claves))
function resumido({ musculos, juntos = {} }, catalogo) {
  const salida = {}
  for (const [clave, n] of Object.entries(musculos)) if (!EN_GRUPO.has(clave)) salida[clave] = n
  Object.assign(salida, juntos)
  const nombre = (clave) => JUNTOS[clave]?.nombre ?? catalogo?.nombreMusculo[clave] ?? clave
  return { valores: salida, nombre }
}

// Los que importan para decir "te falta": los chicos (antebrazo, oblicuos…)
// suelen trabajarse de rebote y llenarían el aviso de ruido
const PRINCIPALES = ['pecho', 'dorsales', 'espalda_alta', 'cuadriceps', 'isquios', 'gluteos', 'hombros', 'biceps', 'triceps', 'abdomen', 'pantorrillas']

const lista = (nombres) => (nombres.length <= 1 ? (nombres[0] ?? '') : `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}`)

function masTrabajados(valores, max) {
  return Object.entries(valores).sort((a, b) => b[1] - a[1]).slice(0, max)
}

// ── Tarjeta de la semana (reemplaza al resumen semanal) ──
export function TarjetaMapa({ datos, diasActivos, pasada, sexo, catalogo, onAbrir }) {
  const hay = Object.keys(datos.musculos).length > 0 || datos.cardio > 0
  const { valores, nombre } = resumido(datos, catalogo)
  const top = masTrabajados(valores, 3)
  const faltan = PRINCIPALES.filter(c => !(valores[c] >= 1)).map(c => nombre(c).toLowerCase())

  return (
    <button
      type='button'
      onClick={() => { haptic(6); onAbrir() }}
      className='nf-card nf-press-soft'
      aria-label='Ver el mapa muscular de la semana'
      style={{ width: '100%', textAlign: 'left', display: 'flex', alignItems: 'center', gap: '14px', padding: '14px 12px 14px 14px', marginBottom: '16px' }}
    >
      <CuerpoMuscular valores={datos.musculos} alto={104} gap={2} sexo={sexo} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '6px' }}>
          <span className='nf-num' style={{ fontSize: '30px', fontWeight: 700, lineHeight: 1, letterSpacing: '-0.02em', color: diasActivos > 0 ? 'var(--green)' : 'var(--label-3)' }}>
            {diasActivos}
          </span>
          <span className='nf-caption' style={{ fontWeight: 600 }}>
            {diasActivos === 1 ? 'día' : 'días'} {pasada ? 'entrenados' : 'esta semana'}
          </span>
        </div>
        {hay ? (
          <>
            {top.length > 0 && (
              <p className='nf-footnote nf-num' style={{ marginTop: '8px', color: 'var(--label)' }}>
                {top.map(([c, n]) => `${nombre(c)} ${textoSeries(n)}`).join(' · ')}
              </p>
            )}
            {datos.cardio > 0 && top.length < 3 && (
              <p className='nf-caption' style={{ marginTop: '2px' }}>Cardio: {datos.cardio} {datos.cardio === 1 ? 'vez' : 'veces'}</p>
            )}
            {faltan.length > 0 && (
              <p className='nf-caption' style={{ marginTop: '4px' }}>
                Sin tocar: {faltan.length > 3 ? `${faltan.slice(0, 3).join(', ')} y ${faltan.length - 3} más` : lista(faltan)}
              </p>
            )}
          </>
        ) : (
          <p className='nf-footnote' style={{ marginTop: '8px' }}>
            {pasada ? 'Sin sesiones registradas esa semana.' : 'Aún sin actividad. El primer set es el más difícil.'}
          </p>
        )}
      </div>
      <IconChevronRight size={18} color='var(--label-4)' aria-hidden='true' style={{ flexShrink: 0 }} />
    </button>
  )
}

// ── Detalle: el cuerpo grande y las series de cada músculo ──
function Leyenda() {
  return (
    <div style={{ display: 'flex', justifyContent: 'center', gap: '12px', flexWrap: 'wrap', margin: '14px 0 4px' }}>
      {[...NIVELES].reverse().map(n => (
        <span key={n.texto} className='nf-caption nf-num' style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
          <span aria-hidden='true' style={{ width: '10px', height: '10px', borderRadius: '3px', background: 'var(--green)', opacity: n.opacidad }} />
          {n.texto}
        </span>
      ))}
      <span className='nf-caption' style={{ color: 'var(--label-3)' }}>series</span>
    </div>
  )
}

function FilaMusculo({ clave, nombre, series, aportes, abierta, onTocar }) {
  const progreso = Math.min(series / META_SERIES, 1)
  return (
    <div className='nf-row' style={{ display: 'block', padding: 0 }}>
      <button
        type='button'
        onClick={onTocar}
        aria-expanded={abierta}
        className='nf-press-soft'
        style={{ width: '100%', textAlign: 'left', padding: '11px 16px', display: 'flex', alignItems: 'center', gap: '12px' }}
      >
        <span style={{ width: '136px', flexShrink: 0, whiteSpace: 'nowrap', fontSize: '15px', fontWeight: abierta ? 600 : 500 }}>{nombre}</span>
        <span aria-hidden='true' style={{ flex: 1, height: '6px', borderRadius: '3px', background: 'rgba(235,235,245,0.1)', overflow: 'hidden' }}>
          <span style={{
            display: 'block', height: '100%', width: `${progreso * 100}%`, borderRadius: '3px',
            background: 'var(--green)', opacity: series ? Math.max(opacidadDe(series), 0.32) : 0,
            transition: 'width 300ms cubic-bezier(0.23, 1, 0.32, 1)',
          }} />
        </span>
        <span className='nf-num nf-caption' style={{ width: '44px', textAlign: 'right', flexShrink: 0, color: series >= META_SERIES ? 'var(--green)' : 'var(--label-2)', fontWeight: 600 }}>
          {textoSeries(series)}<span style={{ color: 'var(--label-4)', fontWeight: 500 }}>/{META_SERIES}</span>
        </span>
      </button>
      {abierta && (
        <div className='nf-reveal' style={{ padding: '0 16px 12px', marginTop: '-2px' }} data-musculo={clave}>
          {aportes?.length ? aportes.map(a => (
            <p key={a.nombre} className='nf-caption nf-num' style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', padding: '2px 0' }}>
              <span style={{ color: 'var(--label-2)', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{a.nombre}</span>
              <span style={{ flexShrink: 0 }}>{textoSeries(a.series)} {a.series === 1 ? 'serie' : 'series'}</span>
            </p>
          )) : <p className='nf-caption'>Nada todavía.</p>}
        </div>
      )}
    </div>
  )
}

export function MapaSheet({ open, onClose, datos, titulo, sexo, catalogo }) {
  const [elegido, setElegido] = useState(null)
  // Elegido desde la figura: debajo queda solo su ficha, sin tener que buscarla en la lista
  const [solo, setSolo] = useState(false)
  const fichaRef = useRef(null)
  const limpiar = () => { setElegido(null); setSolo(false) }
  const cerrar = () => { limpiar(); onClose() }
  const tocar = (clave) => { haptic(4); setElegido(prev => (prev === clave ? null : clave)) }
  const tocarFigura = (clave) => {
    haptic(4)
    if (solo && elegido === clave) limpiar()
    else { setElegido(clave); setSolo(true) }
  }
  const ficha = solo ? catalogo?.musculos.find(m => m.id === elegido) : null

  // En pantallas bajas la ficha puede quedar cortada: se acerca lo justo
  useEffect(() => {
    if (solo) fichaRef.current?.scrollIntoView({ block: 'nearest' })
  }, [solo, elegido])

  const grupos = []
  for (const m of catalogo?.musculos ?? []) {
    const g = grupos.find(x => x.nombre === m.grupo)
    if (g) g.musculos.push(m)
    else grupos.push({ nombre: m.grupo, musculos: [m] })
  }

  return (
    <Sheet
      open={open}
      onClose={cerrar}
      large
      label='Mapa muscular'
      header={<SheetHeader title='Mapa muscular' right={<button className='nf-btn nf-btn--plain' onClick={cerrar}>Listo</button>} />}
    >
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 32px)' }}>
        <p className='nf-footnote' style={{ textAlign: 'center', margin: '0 0 16px' }}>{titulo}</p>
        <CuerpoMuscular valores={datos.musculos} alto={270} gap={16} sexo={sexo} etiquetas seleccionado={elegido} onMusculo={tocarFigura} />
        {ficha && (
          <section ref={fichaRef} className='nf-reveal' aria-live='polite' style={{ marginTop: '18px' }}>
            <h3 className='nf-section-label'>{ficha.grupo}</h3>
            <div className='nf-card' style={{ overflow: 'hidden' }}>
              <FilaMusculo
                clave={ficha.id}
                nombre={ficha.nombre}
                series={datos.musculos[ficha.id] ?? 0}
                aportes={datos.aportes[ficha.id]}
                abierta
                onTocar={() => tocarFigura(ficha.id)}
              />
            </div>
            <button type='button' className='nf-btn nf-btn--plain nf-btn--block' style={{ marginTop: '8px' }} onClick={() => { haptic(4); limpiar() }}>
              Ver todos los músculos
            </button>
          </section>
        )}
        {!ficha && <Leyenda />}
        {!ficha && datos.cardio > 0 && (
          <p className='nf-caption' style={{ textAlign: 'center', marginTop: '6px' }}>
            Además, cardio {datos.cardio} {datos.cardio === 1 ? 'vez' : 'veces'}
          </p>
        )}

        {!ficha && grupos.map(g => (
          <section key={g.nombre} style={{ marginTop: '20px' }}>
            <h3 className='nf-section-label'>{g.nombre}</h3>
            <div className='nf-card' style={{ overflow: 'hidden' }}>
              {g.musculos.map(m => (
                <FilaMusculo
                  key={m.id}
                  clave={m.id}
                  nombre={m.nombre}
                  series={datos.musculos[m.id] ?? 0}
                  aportes={datos.aportes[m.id]}
                  abierta={elegido === m.id}
                  onTocar={() => tocar(m.id)}
                />
              ))}
            </div>
          </section>
        ))}

        <p className='nf-caption' style={{ margin: '18px 4px 0', lineHeight: 1.45 }}>
          Cada serie suma 1 al músculo principal del ejercicio y ½ a los que ayudan.
          Unas {META_SERIES} series por músculo a la semana es una buena meta para crecer.
          Los ejercicios propios sin músculos marcados no cuentan.
        </p>
      </div>
    </Sheet>
  )
}

// ── Debajo de las rutinas del día: lo que se trabajó ──
export function HoyTrabajaste({ datos, titulo, sexo, catalogo }) {
  const { valores, nombre } = resumido(datos, catalogo)
  const top = masTrabajados(valores, 4).map(([c]) => nombre(c).toLowerCase())
  if (!top.length && !datos.cardio) return null
  const texto = top.length ? lista(top) : 'cardio'
  return (
    <div className='nf-card nf-reveal' style={{ display: 'flex', alignItems: 'center', gap: '14px', padding: '12px 14px', marginTop: '12px' }}>
      <CuerpoMuscular valores={datos.musculos} alto={76} gap={2} sexo={sexo} />
      <div style={{ minWidth: 0 }}>
        <p className='nf-caption' style={{ fontWeight: 600, color: 'var(--green)' }}>{titulo}</p>
        <p style={{ fontSize: '15px', fontWeight: 600, marginTop: '2px', letterSpacing: '-0.01em' }}>
          {texto.charAt(0).toUpperCase() + texto.slice(1)}
        </p>
        {top.length > 0 && datos.cardio > 0 && <p className='nf-caption' style={{ marginTop: '2px' }}>y cardio</p>}
      </div>
    </div>
  )
}
