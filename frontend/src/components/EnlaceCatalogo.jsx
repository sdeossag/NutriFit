// Qué ejercicio es y qué músculos trabaja. Se usa al crear y al editar un ejercicio.
//
// Mientras se escribe el nombre aparecen ejercicios del catálogo común (se
// buscan aquí mismo, sin servidor). Elegir uno lo enlaza: sus músculos salen
// del catálogo y se puede comparar con amigos. Si no es ninguno, queda como
// ejercicio propio y sus músculos se marcan a mano o los propone Bruce.
import { useMemo, useState } from 'react'
import { IconCheck, IconSparkles, IconX, IconHandFinger } from '@tabler/icons-react'
import { detectarMusculos } from '../api'
import { useCatalogoEstado, sugerir, textoMusculos, SIN_MUSCULOS } from '../lib/catalogo'
import { toast } from '../lib/toast'
import { haptic } from '../lib/motion'
import Segmented from './Segmented'

const MAX = { p: 3, s: 4 }

function Etiqueta({ children, derecha }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', margin: '0 0 6px 4px', minHeight: '24px' }}>
      <span className='nf-caption' style={{ fontWeight: 600 }}>{children}</span>
      {derecha}
    </div>
  )
}

// Punto de la leyenda: relleno = principal, anillo = secundario (como los chips)
const Punto = ({ hueco }) => (
  <span aria-hidden='true' style={{
    width: '8px', height: '8px', borderRadius: '50%', flexShrink: 0,
    background: hueco ? 'transparent' : 'var(--green)',
    boxShadow: hueco ? 'inset 0 0 0 1.5px var(--green)' : 'none',
  }} />
)

export default function EnlaceCatalogo({ nombre, enlace, musculos, onCambio, existentes, onUsarExistente }) {
  const { catalogo, fallo } = useCatalogoEstado()
  const [modo, setModo] = useState('p')
  const [aMano, setAMano] = useState(false)
  const [detectando, setDetectando] = useState(false)

  const elegido = enlace ? catalogo?.porId[enlace] : null
  const sugerencias = useMemo(() => (enlace ? [] : sugerir(catalogo, nombre, 3)), [catalogo, nombre, enlace])
  const propios = musculos?.primarios ? musculos : SIN_MUSCULOS
  const hayMusculos = propios.primarios.length + propios.secundarios.length > 0

  // Formulario vacío otra vez (se creó un ejercicio): vuelve a ofrecer las dos opciones
  // (se ajusta al pintar, sin efecto: es el patrón de React para estado que depende de props)
  const vacio = !nombre.trim() && !enlace && !hayMusculos
  const [vacioAntes, setVacioAntes] = useState(vacio)
  if (vacio !== vacioAntes) {
    setVacioAntes(vacio)
    if (vacio) setAMano(false)
  }

  // ── Enlazado: una tarjeta con lo que es y sus músculos ──
  if (enlace) {
    if (!catalogo && !fallo) return <div className='nf-skeleton' style={{ height: '58px' }} aria-hidden='true' />
    const texto = catalogo ? textoMusculos(catalogo, elegido ?? {}) || 'Cardio' : 'Sin conexión: no pude cargar sus músculos'
    return (
      <div className='nf-reveal' style={{
        display: 'flex', alignItems: 'center', gap: '10px', padding: '10px 4px 10px 12px', borderRadius: '14px',
        background: 'color-mix(in srgb, var(--green) 10%, transparent)',
        boxShadow: 'inset 0 0 0 0.5px color-mix(in srgb, var(--green) 40%, transparent)',
      }}>
        <span aria-hidden='true' style={{
          width: '24px', height: '24px', borderRadius: '50%', background: 'var(--green)', color: '#000',
          display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0,
        }}>
          <IconCheck size={15} strokeWidth={3} />
        </span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <p style={{ fontSize: '15px', fontWeight: 600, letterSpacing: '-0.01em' }}>{elegido?.nombre ?? 'Ejercicio del catálogo'}</p>
          <p className='nf-caption' style={{ color: 'var(--label-2)' }}>{texto}</p>
        </div>
        <button
          type='button'
          className='nf-icon-btn nf-icon-btn--sm'
          aria-label='No es este ejercicio: marcar los músculos a mano'
          onClick={() => {
            haptic(6)
            setAMano(true)
            // Se parte de los músculos que tenía: casi siempre solo hay que retocarlos
            const base = elegido?.primarios.length
              ? { primarios: elegido.primarios, secundarios: elegido.secundarios }
              : elegido?.grupo === 'Cardio' ? { primarios: ['cardio'], secundarios: [] } : SIN_MUSCULOS
            onCambio({ enlace: '', musculos: base, ejercicio: null })
          }}
        >
          <IconX size={18} />
        </button>
      </div>
    )
  }

  const elegir = (e) => {
    haptic(10)
    const existente = existentes?.[e.id]
    if (existente && onUsarExistente) onUsarExistente(existente)
    else onCambio({ enlace: e.id, musculos: SIN_MUSCULOS, ejercicio: e })
  }

  const detectar = async () => {
    setDetectando(true)
    try {
      const m = await detectarMusculos(nombre.trim())
      if (m.primarios?.length) {
        haptic(10)
        onCambio({ enlace: '', musculos: m, ejercicio: null })
      } else {
        toast('No reconocí ese ejercicio. Márcalos a mano.')
      }
    } catch (e) {
      toast.error(e.mensaje || 'No pude detectarlos. Márcalos a mano.')
    } finally {
      setDetectando(false)
      setAMano(true)
    }
  }

  const tocar = (id) => {
    const estaba = propios.primarios.includes(id) ? 'p' : propios.secundarios.includes(id) ? 's' : null
    const destino = id === 'cardio' ? 'p' : modo
    let primarios = propios.primarios.filter(m => m !== id)
    let secundarios = propios.secundarios.filter(m => m !== id)
    if (estaba !== destino) {
      if (id === 'cardio') {
        primarios = ['cardio']
        secundarios = []
      } else {
        primarios = primarios.filter(m => m !== 'cardio')
        const lista = destino === 'p' ? primarios : secundarios
        if (lista.length >= MAX[destino]) {
          toast(`Máximo ${MAX[destino]} ${destino === 'p' ? 'principales' : 'secundarios'}`)
          return
        }
        if (destino === 'p') primarios = [...primarios, id]
        else secundarios = [...secundarios, id]
      }
    }
    haptic(4)
    onCambio({ enlace: '', musculos: { primarios, secundarios }, ejercicio: null })
  }

  const puedeDetectar = nombre.trim().length >= 3 && !detectando
  const botonDetectar = (estilo) => (
    <button type='button' onClick={detectar} disabled={!puedeDetectar} className='nf-btn nf-btn--tinted nf-btn--sm' aria-busy={detectando} style={estilo}>
      <IconSparkles size={15} className={detectando ? 'nf-spinner' : undefined} />
      {detectando ? 'Detectando…' : 'Detectar con Bruce'}
    </button>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      {sugerencias.length > 0 && (
        <div>
          <Etiqueta>¿Es alguno de estos?</Etiqueta>
          <div className='nf-card' style={{ overflow: 'hidden', background: 'var(--surface-2)' }}>
            {sugerencias.map(e => {
              const existente = existentes?.[e.id]
              return (
                <button
                  key={e.id}
                  type='button'
                  onClick={() => elegir(e)}
                  className='nf-row nf-press-soft'
                  style={{ width: '100%', textAlign: 'left', display: 'flex', alignItems: 'center', gap: '10px', padding: '10px 14px' }}
                >
                  <span style={{ flex: 1, minWidth: 0 }}>
                    <span style={{ display: 'block', fontSize: '15px', fontWeight: 500 }}>{e.nombre}</span>
                    <span className='nf-caption' style={{ display: 'block' }}>
                      {existente ? `Ya está en tu biblioteca como «${existente.nombre}»` : textoMusculos(catalogo, e) || 'Cardio'}
                    </span>
                  </span>
                  <span className='nf-caption' style={{ color: 'var(--green)', fontWeight: 600, flexShrink: 0 }}>
                    {existente ? 'Usar' : 'Elegir'}
                  </span>
                </button>
              )
            })}
          </div>
        </div>
      )}

      {hayMusculos || aMano ? (
        <div className='nf-reveal'>
          <Etiqueta derecha={botonDetectar()}>Músculos que trabaja</Etiqueta>
          <Segmented
            label='Qué marcas al tocar un músculo'
            value={modo}
            onChange={(m) => { haptic(4); setModo(m) }}
            style={{ marginBottom: '10px' }}
            options={[
              { id: 'p', label: <><Punto /> Principal</> },
              { id: 's', label: <><Punto hueco /> Secundario</> },
            ]}
          />
          {catalogo && <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            {catalogo.musculos.concat({ id: 'cardio', nombre: 'Cardio' }).map(m => {
              const estado = propios.primarios.includes(m.id) ? 'p' : propios.secundarios.includes(m.id) ? 's' : null
              return (
                <button
                  key={m.id}
                  type='button'
                  onClick={() => tocar(m.id)}
                  aria-pressed={estado !== null}
                  aria-label={`${m.nombre}${estado === 'p' ? ', principal' : estado === 's' ? ', secundario' : ''}`}
                  className={estado === 's' ? 'nf-chip nf-chip--soft' : 'nf-chip'}
                  style={{ '--tint': 'var(--green)', minHeight: '34px', padding: '0 12px', fontSize: '13px' }}
                >
                  {m.nombre}
                </button>
              )
            })}
          </div>}
          {!catalogo && !fallo && <div className='nf-skeleton' style={{ height: '110px' }} aria-hidden='true' />}
          {fallo && (
            <p className='nf-caption' style={{ margin: '8px 4px 0', color: 'var(--orange)' }}>
              No pude cargar la lista de músculos. Revisa tu conexión y vuelve a abrir el formulario.
            </p>
          )}
        </div>
      ) : (
        <div>
          <Etiqueta>{sugerencias.length ? '¿No es ninguno? Di qué músculos trabaja' : 'Músculos que trabaja'}</Etiqueta>
          <div style={{ display: 'flex', gap: '8px' }}>
            {botonDetectar({ flex: 1 })}
            <button type='button' onClick={() => { haptic(6); setAMano(true) }} className='nf-btn nf-btn--gray nf-btn--sm' style={{ flex: 1 }}>
              <IconHandFinger size={15} /> Marcar a mano
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
