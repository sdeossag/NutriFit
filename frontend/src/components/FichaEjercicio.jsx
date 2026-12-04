// Ficha de un ejercicio para quien empieza: cómo se mueve (la animación con
// nuestro cuerpo), qué músculos trabaja, los pasos, los errores comunes y un
// consejo de seguridad. Se carga aparte, al abrir la primera ficha (Ficha.jsx).
import { useMemo } from 'react'
import { IconArrowUpRight, IconBrandYoutube, IconShieldCheck, IconX } from '@tabler/icons-react'
import AnimacionEjercicio from './AnimacionEjercicio'
import CuerpoMuscular from './CuerpoMuscular'
import { EsqueletoFicha } from './Ficha'
import { useCatalogoEstado, musculosDe } from '../lib/catalogo'
import { useTecnica } from '../lib/tecnica'
import { animacionDe } from '../lib/animacion/ejercicios'

const EQUIPO = {
  barra: 'Barra', mancuerna: 'Mancuernas', maquina: 'Máquina', polea: 'Polea',
  peso_corporal: 'Peso corporal', kettlebell: 'Kettlebell', smith: 'Máquina Smith',
}

// Mismos tonos que el mapa muscular: principal = verde lleno, ayuda = medio
const OPACIDAD = { primarios: 1, secundarios: 0.55 }
const SERIES = { primarios: 10, secundarios: 3 }

// Solo viaja el nombre del ejercicio: nada de la persona
const enlaceVideo = (nombre) =>
  `https://www.youtube.com/results?search_query=${encodeURIComponent(`cómo hacer ${nombre} técnica correcta`)}`

/**
 * id: el ejercicio del catálogo ('' si es propio y sin enlace). nombre: como lo
 * llama la persona. musculos: los propios, si no está enlazado. sexo: 'F' o 'M'.
 */
export default function FichaEjercicio({ id = '', nombre, musculos: propios, sexo }) {
  const { catalogo, fallo: falloCatalogo } = useCatalogoEstado()
  const { tecnicas, fallo: falloTecnica } = useTecnica(!!id)
  const base = (id && catalogo?.porId[id]) || null
  // Objetos estables: la animación y el cuerpo no se vuelven a pintar sin motivo
  const musculos = useMemo(() => musculosDe(catalogo, base ? base.id : '', propios), [catalogo, base, propios])
  const esCardio = base ? base.grupo === 'Cardio' : musculos.primarios[0] === 'cardio'
  const conMusculos = !esCardio && musculos.primarios.length > 0
  const animacion = animacionDe(base)
  const verdes = useMemo(() => tonos(musculos, OPACIDAD), [musculos])
  const valores = useMemo(() => tonos(musculos, SERIES), [musculos])

  if (id && (falloCatalogo || falloTecnica)) {
    return (
      <div className='nf-card' style={{ padding: '24px 16px', textAlign: 'center' }}>
        <p className='nf-headline' style={{ marginBottom: '4px' }}>No se pudo cargar la ficha</p>
        <p className='nf-footnote'>Revisa tu conexión e inténtalo de nuevo.</p>
      </div>
    )
  }
  if (id && (!catalogo || !tecnicas)) return <EsqueletoFicha />

  const tecnica = base ? tecnicas?.[id] : null
  const nombreMusculo = (m) => catalogo?.nombreMusculo[m] ?? m
  const lista = (claves) => claves.map((m, i) => (i ? nombreMusculo(m).toLowerCase() : nombreMusculo(m))).join(', ')
  const subtitulo = [
    base && base.nombre.toLowerCase() !== String(nombre).toLowerCase() ? base.nombre : null,
    EQUIPO[base?.equipo], base?.grupo,
  ].filter(Boolean).join(' · ')

  return (
    <article>
      {/* Lo primero: cómo se mueve. Sin animación, el cuerpo con sus músculos */}
      {animacion ? (
        <div className='nf-card' style={{ padding: '14px 12px 10px' }}>
          <AnimacionEjercicio animacion={animacion} verdes={verdes} sexo={sexo} alto={250} nombre={`Cómo se hace ${nombre}`} />
        </div>
      ) : conMusculos && (
        <div className='nf-card' style={{ padding: '20px 12px 14px' }}>
          <CuerpoMuscular valores={valores} alto={210} gap={18} sexo={sexo} etiquetas />
        </div>
      )}

      <h2 className='nf-title-2' style={{ margin: animacion || conMusculos ? '18px 4px 2px' : '4px 4px 2px' }}>{nombre}</h2>
      {subtitulo && <p className='nf-footnote' style={{ margin: '0 4px' }}>{subtitulo}</p>}

      {conMusculos && (
        <>
          <h3 className='nf-section-label' style={{ marginTop: '22px' }}>Músculos que trabaja</h3>
          <div className='nf-card' style={{ padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '16px' }}>
            {animacion && (
              <div style={{ flexShrink: 0 }}>
                <CuerpoMuscular valores={valores} alto={112} gap={4} sexo={sexo} />
              </div>
            )}
            <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <Musculo tono={OPACIDAD.primarios} titulo='Principales' texto={lista(musculos.primarios)} />
              {musculos.secundarios.length > 0 && (
                <Musculo tono={OPACIDAD.secundarios} titulo='También ayudan' texto={lista(musculos.secundarios)} />
              )}
            </div>
          </div>
        </>
      )}

      {tecnica ? (
        <>
          <h3 className='nf-section-label' style={{ marginTop: '22px' }}>Cómo se hace</h3>
          <ol className='nf-card' style={{ listStyle: 'none', overflow: 'hidden' }}>
            {tecnica.pasos.map((paso, i) => (
              <li key={i} className='nf-row' style={{ alignItems: 'flex-start', '--row-inset': '52px' }}>
                <span className='nf-num' aria-hidden='true' style={{
                  width: '24px', height: '24px', borderRadius: '50%', flexShrink: 0, marginTop: '1px',
                  display: 'grid', placeItems: 'center', fontSize: '13px', fontWeight: 700,
                  color: 'var(--green)', background: 'color-mix(in srgb, var(--green) 15%, transparent)',
                }}>{i + 1}</span>
                <span style={{ flex: 1, minWidth: 0, fontSize: '15px', lineHeight: 1.4 }}>{paso}</span>
              </li>
            ))}
          </ol>

          <h3 className='nf-section-label' style={{ marginTop: '22px' }}>Errores comunes</h3>
          <ul className='nf-card' style={{ listStyle: 'none', overflow: 'hidden' }}>
            {tecnica.errores.map((error, i) => (
              <li key={i} className='nf-row' style={{ alignItems: 'flex-start', '--row-inset': '52px' }}>
                <span aria-hidden='true' style={{
                  width: '24px', height: '24px', borderRadius: '50%', flexShrink: 0, marginTop: '1px',
                  display: 'grid', placeItems: 'center', color: 'var(--orange)',
                  background: 'color-mix(in srgb, var(--orange) 15%, transparent)',
                }}><IconX size={14} strokeWidth={2.6} /></span>
                <span style={{ flex: 1, minWidth: 0, fontSize: '15px', lineHeight: 1.4 }}>{error}</span>
              </li>
            ))}
          </ul>

          <div role='note' style={{
            marginTop: '14px', padding: '12px 16px', borderRadius: 'var(--r-lg)', display: 'flex', gap: '12px', alignItems: 'flex-start',
            background: 'color-mix(in srgb, var(--blue) 12%, var(--surface-1))',
          }}>
            <IconShieldCheck size={22} color='var(--blue)' aria-hidden='true' style={{ flexShrink: 0, marginTop: '1px' }} />
            <p style={{ fontSize: '15px', lineHeight: 1.4 }}>
              <span style={{ fontWeight: 600 }}>Seguridad: </span>{tecnica.seguridad}
            </p>
          </div>
        </>
      ) : (
        <div className='nf-card' style={{ padding: '14px 16px', marginTop: '22px' }}>
          <p className='nf-footnote'>
            Este ejercicio es tuyo y no está enlazado al catálogo, así que no tiene pasos guardados.
            Enlázalo a uno parecido al editarlo, o pregúntale a Bruce cómo se hace.
          </p>
        </div>
      )}

      <a
        href={enlaceVideo(base?.nombre ?? nombre)}
        target='_blank' rel='noopener noreferrer'
        className='nf-btn nf-btn--tinted nf-btn--block nf-press'
        style={{ '--tint': 'var(--red)', marginTop: '20px', textDecoration: 'none' }}
      >
        <IconBrandYoutube size={19} aria-hidden='true' /> Ver video en YouTube
        <IconArrowUpRight size={15} aria-hidden='true' style={{ opacity: 0.7 }} />
      </a>
      <p className='nf-caption' style={{ textAlign: 'center', marginTop: '8px' }}>Abre una búsqueda de este ejercicio en YouTube.</p>
    </article>
  )
}

// { primarios, secundarios } → { musculo: valor }; si uno está en las dos, gana principal
function tonos({ primarios, secundarios }, valor) {
  const out = {}
  for (const m of secundarios) out[m] = valor.secundarios
  for (const m of primarios) out[m] = valor.primarios
  return out
}

function Musculo({ tono, titulo, texto }) {
  return (
    <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
      <span aria-hidden='true' style={{
        width: '10px', height: '10px', borderRadius: '50%', flexShrink: 0, marginTop: '4px',
        background: `color-mix(in srgb, var(--green) ${tono * 100}%, var(--surface-1))`,
      }} />
      <p style={{ minWidth: 0 }}>
        <span className='nf-caption' style={{ display: 'block' }}>{titulo}</span>
        <span style={{ fontSize: '15px', lineHeight: 1.35 }}>{texto}</span>
      </p>
    </div>
  )
}
