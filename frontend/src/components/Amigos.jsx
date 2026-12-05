// Amigos (Progreso → Amigos): tu código para invitar, las solicitudes, la
// lista y el perfil de cada amigo con solo lo que él decidió compartir.
//
// Nada de peso, calorías ni comidas: eso nunca sale del servidor.
import { useEffect, useRef, useState } from 'react'
import {
  IconBan, IconBarbell, IconCalendarCheck, IconCheck, IconChevronRight, IconCopy, IconDroplet, IconFlame, IconLock,
  IconMeat, IconNotebook, IconShare, IconTarget, IconTrophy, IconUserPlus, IconX,
} from '@tabler/icons-react'
import {
  aceptarAmigo, agregarAmigo, bloquearAmigo, chocarPunos, desbloquearAmigo, getAmigos, getPerfilAmigo,
  guardarCompartir, nuevoCodigoAmigo, quitarAmigo,
} from '../api'
import Sheet, { SheetHeader } from './Sheet'
import CuerpoMuscular from './CuerpoMuscular'
import UserAvatar from './UserAvatar'
import { useCatalogo, textoSeries } from '../lib/catalogo'
import { borrarInvitacion, leerInvitacion } from '../lib/invitacion'
import { avisosVistos } from '../lib/avisosAmigos'
import { haptic } from '../lib/motion'
import { toast } from '../lib/toast'

const OPCIONES = [
  { id: 'racha',   titulo: 'Racha y entrenos',     desc: 'Días seguidos y qué días entrenaste esta semana' },
  { id: 'logros',  titulo: 'Logros',               desc: 'Tus medallas, menos las de peso. Las de comida y agua, solo si compartes la calidad' },
  { id: 'mapa',    titulo: 'Mapa muscular',        desc: 'Qué músculos trabajaste esta semana, sobre tu silueta' },
  { id: 'marcas',  titulo: 'Marcas en ejercicios', desc: 'Tu mejor serie del último año en los ejercicios que tienen en común' },
  { id: 'calidad', titulo: 'Calidad de la semana', desc: 'El puntaje de lo que comes y tus logros de comida y agua; nunca comidas ni calorías' },
]
const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D']
const MARCAS_VISIBLES = 8
const CONFIRMAR_MS = 3000   // un toque arma la confirmación; si no se toca otra vez, se desarma

// El enlace siempre apunta a la app publicada (no a una vista previa de Vercel)
const URL_APP = import.meta.env.VITE_APP_URL || window.location.origin

const conGuion = (c) => (c ? `${c.slice(0, 4)}-${c.slice(4)}` : '')
const kilos = (p) => `${String(p).replace('.', ',')} kg`
const primerNombre = (n) => n.split(' ')[0]
const error = (e, texto) => toast.error(e?.mensaje ?? texto)

// Lo último que se vio: al volver a Amigos se muestra al instante mientras llega lo nuevo
let guardado = null

// Confirmación de dos toques que se desarma sola (en Safari un botón no pierde el foco al tocar fuera)
function useConfirmar() {
  const [armado, setArmado] = useState(null)
  const reloj = useRef(null)
  useEffect(() => () => clearTimeout(reloj.current), [])
  const armar = (que) => {
    clearTimeout(reloj.current)
    setArmado(que)
    reloj.current = setTimeout(() => setArmado(null), CONFIRMAR_MS)
  }
  const desarmar = () => { clearTimeout(reloj.current); setArmado(null) }
  return [armado, armar, desarmar]
}

export default function Amigos({ activo }) {
  const [datos, setDatos] = useState(guardado)
  const [fallo, setFallo] = useState(false)
  // Si se llegó por un enlace de invitación, el código ya viene escrito
  const [invitacion, setInvitacion] = useState(leerInvitacion)
  const [codigo, setCodigo] = useState(() => conGuion(leerInvitacion() ?? ''))
  const [enviando, setEnviando] = useState(false)
  const [ocupados, setOcupados] = useState(() => new Set())
  const [perfil, setPerfil] = useState(null)        // id de la amistad abierta
  const [ajustes, setAjustes] = useState(false)

  const poner = (d) => {
    guardado = d
    setDatos(d)
    avisosVistos({ solicitudes: d.recibidas.length, choques: d.amigos.filter(a => a.choque_recibido).length })
  }
  const cargar = () => getAmigos().then(d => { poner(d); setFallo(false) }).catch(() => setFallo(true))

  useEffect(() => {
    if (activo) cargar()
  }, [activo])  // eslint-disable-line react-hooks/exhaustive-deps -- cargar solo usa setters estables

  // Tu propio enlace no es una invitación
  const propia = Boolean(invitacion && datos && invitacion === datos.codigo)
  const invitado = Boolean(invitacion) && !propia

  const descartar = () => { borrarInvitacion(); setInvitacion(null); setCodigo('') }
  if (propia) descartar()

  const enviar = async (e) => {
    e?.preventDefault()
    if (!codigo.trim() || enviando) return
    setEnviando(true)
    try {
      const r = await agregarAmigo(codigo)
      haptic(20)
      toast.success(r.estado === 'amigos' ? `Ahora eres amigo de ${r.nombre}` : `Solicitud enviada a ${r.nombre}`)
      descartar()
      document.activeElement?.blur?.()
      cargar()
    } catch (err) {
      // Un código que no sirve no se vuelve a ofrecer
      if (invitado && [400, 404, 409].includes(err.status)) { borrarInvitacion(); setInvitacion(null) }
      error(err, 'No se pudo enviar. Revisa tu conexión.')
    } finally { setEnviando(false) }
  }

  // Cada acción sobre una persona, una sola vez aunque se toque dos veces
  const responder = async (id, accion, texto) => {
    if (ocupados.has(id)) return null
    setOcupados(s => new Set(s).add(id))
    try {
      const r = await accion(id)
      haptic(10)
      if (texto) toast.success(texto)
      await cargar()
      return r
    } catch (err) { error(err, 'No se pudo. Intenta de nuevo.'); return null }
    finally { setOcupados(s => { const n = new Set(s); n.delete(id); return n }) }
  }

  // Bloquear desde una solicitud: al instante, con "Deshacer"
  const bloquearSolicitud = async (s) => {
    const r = await responder(s.id, bloquearAmigo)
    if (!r) return
    toast(`Bloqueaste a ${s.nombre}`, {
      action: { label: 'Deshacer', onClick: () => desbloquearAmigo(r.bloqueo).then(cargar).catch(() => toast.error('No se pudo deshacer')) },
    })
  }

  if (!datos) {
    if (fallo) {
      return (
        <div className='nf-card' role='alert' style={{ padding: '24px 20px', textAlign: 'center' }}>
          <p className='nf-headline' style={{ marginBottom: '4px' }}>No pudimos cargar tus amigos</p>
          <p className='nf-footnote' style={{ marginBottom: '14px' }}>Revisa tu conexión e intenta de nuevo.</p>
          <button className='nf-btn nf-btn--tinted' onClick={cargar}>Reintentar</button>
        </div>
      )
    }
    return (
      <div aria-busy='true'>
        <div className='nf-skeleton' style={{ height: '150px', borderRadius: 'var(--r-lg)', marginBottom: '12px' }} />
        <div className='nf-skeleton' style={{ height: '110px', borderRadius: 'var(--r-lg)' }} />
      </div>
    )
  }

  const formulario = (
    <form onSubmit={enviar} className='nf-card' style={{ padding: '16px', marginBottom: '12px', boxShadow: invitado ? 'inset 0 0 0 1px var(--green)' : undefined }}>
      <div style={{ display: 'flex', alignItems: 'flex-start' }}>
        <label htmlFor='codigo-amigo' className='nf-headline' style={{ flex: 1, display: 'block', marginBottom: '4px' }}>
          {invitado ? 'Tienes una invitación' : 'Agregar un amigo'}
        </label>
        {invitado && (
          <button type='button' className='nf-btn nf-btn--plain nf-btn--sm nf-toque-44' onClick={descartar} style={{ marginTop: '-6px', marginLeft: '8px' }}>Ahora no</button>
        )}
      </div>
      <p className='nf-footnote' style={{ marginBottom: '12px' }}>
        {invitado ? 'Envía la solicitud y, cuando la acepte, verán su progreso.' : 'Escribe el código de tu amigo.'}
      </p>
      <div style={{ display: 'flex' }}>
        <input
          id='codigo-amigo'
          className='nf-input nf-num'
          value={codigo}
          onChange={e => setCodigo(e.target.value.toUpperCase())}
          placeholder='ABCD-1234'
          autoComplete='off' autoCapitalize='characters' spellCheck={false} maxLength={12}
          style={{ flex: 1, minWidth: 0, letterSpacing: '0.08em', fontWeight: 600, marginRight: '8px' }}
        />
        <button type='submit' className={`nf-btn ${invitado ? 'nf-btn--primary' : 'nf-btn--tinted'}`}
          disabled={!codigo.trim() || enviando} aria-busy={enviando}>
          <IconUserPlus size={18} /> Enviar
        </button>
      </div>
    </form>
  )

  return (
    <div>
      {invitado && formulario}
      <TuCodigo codigo={datos.codigo} onNuevo={(c) => poner({ ...guardado, codigo: c })} />
      {!invitado && formulario}

      {datos.recibidas.length > 0 && (
        <section>
          <h2 className='nf-section-label'>Solicitudes</h2>
          <div className='nf-card' style={{ overflow: 'hidden' }}>
            {datos.recibidas.map(s => (
              <div key={s.id} className='nf-row' style={{ '--row-inset': '64px', paddingRight: '10px' }}>
                <UserAvatar src={s.avatar} nombre={s.nombre} size={38} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '16px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.nombre}</span>
                  <span className='nf-footnote'>Quiere ser tu amigo</span>
                </span>
                <button className='nf-icon-btn' aria-label={`Bloquear a ${s.nombre}`} disabled={ocupados.has(s.id)}
                  onClick={() => bloquearSolicitud(s)}>
                  <IconBan size={19} color='var(--label-3)' />
                </button>
                <button className='nf-icon-btn' aria-label={`Rechazar a ${s.nombre}`} disabled={ocupados.has(s.id)}
                  onClick={() => responder(s.id, quitarAmigo)}>
                  <IconX size={19} />
                </button>
                <button className='nf-btn nf-btn--tinted' style={{ padding: '0 14px', marginLeft: '4px' }} aria-label={`Aceptar a ${s.nombre}`}
                  disabled={ocupados.has(s.id)} onClick={() => responder(s.id, aceptarAmigo, `Ahora eres amigo de ${s.nombre}`)}>
                  <IconCheck size={17} /> Aceptar
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section>
        <h2 className='nf-section-label'>{datos.amigos.length ? `Amigos · ${datos.amigos.length}` : 'Amigos'}</h2>
        {datos.amigos.length ? (
          <div className='nf-card' style={{ overflow: 'hidden' }}>
            {datos.amigos.map(a => (
              <button key={a.id} type='button' className='nf-row nf-press-soft' style={{ '--row-inset': '64px' }}
                onClick={() => { haptic(6); setPerfil(a.id) }}>
                <UserAvatar src={a.avatar} nombre={a.nombre} size={38} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '16px', fontWeight: 600 }}>{a.nombre}</span>
                  <span className='nf-footnote nf-num' style={{ color: a.choque_recibido ? 'var(--green)' : undefined }}>
                    {a.choque_recibido ? '👊 Te mandó un choque hoy'
                      : a.entrenos_semana == null ? 'Ver perfil'
                        : a.entrenos_semana ? `${a.entrenos_semana} ${a.entrenos_semana === 1 ? 'entreno' : 'entrenos'} esta semana`
                          : 'Sin entrenos esta semana'}
                  </span>
                </span>
                <IconChevronRight size={18} color='var(--label-4)' aria-hidden='true' />
              </button>
            ))}
          </div>
        ) : (
          <div className='nf-card' style={{ padding: '20px', textAlign: 'center' }}>
            <p className='nf-headline' style={{ marginBottom: '4px' }}>Entrenar acompañado rinde más</p>
            <p className='nf-footnote'>Comparte tu código con tus amigos del gym. Verán tu constancia y tus marcas, nunca tu peso ni lo que comes.</p>
          </div>
        )}
      </section>

      {datos.enviadas.length > 0 && (
        <section>
          <h2 className='nf-section-label'>Solicitudes enviadas</h2>
          <div className='nf-card' style={{ overflow: 'hidden' }}>
            {datos.enviadas.map(s => (
              <div key={s.id} className='nf-row' style={{ '--row-inset': '64px' }}>
                <UserAvatar src={s.avatar} nombre={s.nombre} size={38} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '16px', fontWeight: 600 }}>{s.nombre}</span>
                  <span className='nf-footnote'>Esperando respuesta</span>
                </span>
                <button className='nf-btn nf-btn--plain' aria-label={`Cancelar la solicitud a ${s.nombre}`} disabled={ocupados.has(s.id)}
                  onClick={() => responder(s.id, quitarAmigo)}>Cancelar</button>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className='nf-card' style={{ overflow: 'hidden', marginTop: '28px' }}>
        <button type='button' className='nf-row nf-press-soft' style={{ '--row-inset': '60px' }} onClick={() => setAjustes(true)}>
          <span className='nf-row-icon' style={{ '--tint': 'var(--blue)' }} aria-hidden='true'><IconLock size={18} /></span>
          <span style={{ flex: 1, minWidth: 0 }}>
            <span style={{ display: 'block', fontSize: '16px' }}>Privacidad y bloqueados</span>
            <span className='nf-footnote nf-num'>
              Compartes {Object.values(datos.compartir).filter(Boolean).length} de {OPCIONES.length}
              {datos.bloqueados.length > 0 && ` · ${datos.bloqueados.length} ${datos.bloqueados.length === 1 ? 'bloqueado' : 'bloqueados'}`}
            </span>
          </span>
          <IconChevronRight size={18} color='var(--label-4)' aria-hidden='true' />
        </button>
      </div>

      <PerfilAmigo id={perfil} onClose={() => setPerfil(null)} onCambio={cargar} />
      <AjustesCompartir
        open={ajustes} onClose={() => setAjustes(false)}
        compartir={datos.compartir} bloqueados={datos.bloqueados}
        onCompartir={(c) => poner({ ...guardado, compartir: c })}
        onDesbloquear={(b) => responder(b.id, desbloquearAmigo, `Desbloqueaste a ${b.nombre}`)}
      />
    </div>
  )
}

// ── Tu código ──────────────────────────────────────────────────────────────
function TuCodigo({ codigo, onNuevo }) {
  const [confirmar, armar, desarmar] = useConfirmar()
  const enlace = `${URL_APP}/?amigo=${codigo}`

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(enlace)
      haptic(8)
      toast.success('Enlace copiado')
    } catch { toast.error('No se pudo copiar') }
  }
  const compartir = async () => {
    if (!navigator.share) return copiar()
    try {
      await navigator.share({
        title: 'NutriFit',
        text: `Agrégame en NutriFit: abre el enlace o, si ya tienes la app, escribe mi código ${conGuion(codigo)} en Progreso → Amigos.`,
        url: enlace,
      })
    } catch { /* la persona cerró la hoja de compartir */ }
  }
  const cambiar = async () => {
    if (!confirmar) { armar('cambiar'); return }
    desarmar()
    try {
      const r = await nuevoCodigoAmigo()
      onNuevo(r.codigo)
      haptic(10)
      toast.success('Código nuevo. El anterior ya no sirve.')
    } catch (err) { error(err, 'No se pudo cambiar el código') }
  }

  return (
    <div className='nf-card' style={{ padding: '18px 16px 8px', textAlign: 'center', marginBottom: '12px' }}>
      <p className='nf-caption' style={{ fontWeight: 600 }}>Tu código</p>
      <p className='nf-num' style={{ fontSize: '32px', fontWeight: 700, letterSpacing: '0.12em', margin: '4px 0 14px', userSelect: 'all' }}>
        <span aria-hidden='true'>{conGuion(codigo)}</span>
        <span className='nf-solo-lector'>{codigo.split('').join(' ')}</span>
      </p>
      <div style={{ display: 'flex' }}>
        <button className='nf-btn nf-btn--primary' style={{ flex: 1, marginRight: '8px' }} onClick={compartir}><IconShare size={18} /> Invitar</button>
        <button className='nf-btn nf-btn--tinted' style={{ flex: 1 }} onClick={copiar}><IconCopy size={18} /> Copiar enlace</button>
      </div>
      <p className='nf-caption' style={{ margin: '10px 8px 0', lineHeight: 1.4 }}>
        Quien tenga tu código ve tu nombre y foto al enviarte la solicitud.
      </p>
      <button className='nf-btn nf-btn--plain' onClick={cambiar} aria-live='polite'
        style={{ whiteSpace: 'normal', color: confirmar ? 'var(--red)' : undefined, lineHeight: 1.3 }}>
        {confirmar ? 'El código actual dejará de servir. Toca otra vez para cambiarlo' : 'Cambiar código'}
      </button>
    </div>
  )
}

// ── Privacidad y bloqueados ────────────────────────────────────────────────
function AjustesCompartir({ open, onClose, compartir, bloqueados, onCompartir, onDesbloquear }) {
  // Los cambios van en fila y solo la respuesta del último se aplica: tocar
  // varios interruptores rápido nunca deja la pantalla distinta del servidor
  const cola = useRef(Promise.resolve())
  const ultimo = useRef(0)
  const actual = useRef(compartir)
  useEffect(() => { actual.current = compartir }, [compartir])

  const alternar = (id) => {
    const nuevo = { ...actual.current, [id]: !actual.current[id] }
    actual.current = nuevo
    onCompartir(nuevo)   // al instante
    haptic(4)
    const turno = ++ultimo.current
    cola.current = cola.current.then(async () => {
      try {
        const r = await guardarCompartir({ [id]: nuevo[id] })
        if (turno === ultimo.current) onCompartir(r.compartir)
      } catch {
        toast.error('No se pudo guardar. Revisa tu conexión.')
        if (turno === ultimo.current) {
          const revertido = { ...actual.current, [id]: !nuevo[id] }
          actual.current = revertido
          onCompartir(revertido)
        }
      }
    })
  }
  return (
    <Sheet open={open} onClose={onClose} label='Privacidad y bloqueados'
      header={<SheetHeader title='Privacidad' right={<button className='nf-btn nf-btn--plain' onClick={onClose}>Listo</button>} />}>
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 28px)' }}>
        <h3 className='nf-section-label' style={{ marginTop: 0 }}>Qué ven tus amigos</h3>
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          {OPCIONES.map(o => (
            <div key={o.id} className='nf-row'>
              <span style={{ flex: 1, minWidth: 0, marginRight: '12px' }}>
                <span style={{ display: 'block', fontSize: '15px' }}>{o.titulo}</span>
                <span id={`compartir-${o.id}`} className='nf-footnote' style={{ display: 'block' }}>{o.desc}</span>
              </span>
              <button role='switch' aria-checked={compartir[o.id]} aria-label={o.titulo} aria-describedby={`compartir-${o.id}`}
                className='nf-switch' onClick={() => alternar(o.id)} style={{ flexShrink: 0 }} />
            </div>
          ))}
        </div>
        <p className='nf-footnote' style={{ margin: '10px 4px 0', lineHeight: 1.45 }}>
          Tu peso, tus calorías y tus comidas nunca se comparten. Los cambios se aplican a todos tus amigos.
        </p>
        <h3 className='nf-section-label'>Bloqueados</h3>
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          {bloqueados.length ? bloqueados.map(b => (
            <div key={b.id} className='nf-row'>
              <span style={{ flex: 1, fontSize: '15px' }}>{b.nombre}</span>
              <button className='nf-btn nf-btn--plain' aria-label={`Desbloquear a ${b.nombre}`} onClick={() => onDesbloquear(b)}>Desbloquear</button>
            </div>
          )) : (
            <p className='nf-footnote' style={{ padding: '14px 16px' }}>Nadie. Quien bloquees no podrá volver a enviarte solicitudes.</p>
          )}
        </div>
      </div>
    </Sheet>
  )
}

// ── Perfil del amigo ───────────────────────────────────────────────────────
function PerfilAmigo({ id, onClose, onCambio }) {
  // Al cerrar se sigue viendo el último perfil mientras la hoja baja
  const [mostrado, setMostrado] = useState(id)
  const [titulo, setTitulo] = useState('')
  if (id != null && id !== mostrado) { setMostrado(id); setTitulo('') }
  return (
    <Sheet open={id != null} onClose={onClose} large label='Perfil de tu amigo'
      header={<SheetHeader title={titulo} right={<button className='nf-btn nf-btn--plain' onClick={onClose}>Listo</button>} />}>
      {mostrado != null && <ContenidoPerfil key={mostrado} id={mostrado} onNombre={setTitulo} onClose={onClose} onCambio={onCambio} />}
    </Sheet>
  )
}

function ContenidoPerfil({ id, onNombre, onClose, onCambio }) {
  const [p, setP] = useState(null)
  const [fallo, setFallo] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [confirmar, armar, desarmar] = useConfirmar()   // 'eliminar' | 'bloquear'
  const catalogo = useCatalogo()

  useEffect(() => {
    let vivo = true
    getPerfilAmigo(id)
      .then(d => {
        if (!vivo) return
        onNombre(d.nombre)
        setP(d)
      })
      .catch(() => { if (vivo) setFallo(true) })
    return () => { vivo = false }
  }, [id, onNombre])

  const chocar = async () => {
    if (p.choque_enviado) return
    setP(d => ({ ...d, choque_enviado: true }))
    haptic([12, 40, 18])
    try {
      await chocarPunos(id)
      toast.success(`Le mandaste un choque de puños a ${primerNombre(p.nombre)}`)
      onCambio()
    } catch (err) { if (err.status !== 409) { setP(d => ({ ...d, choque_enviado: false })); error(err, 'No se pudo enviar') } }
  }

  const terminar = async (tipo) => {
    if (confirmar !== tipo) { armar(tipo); return }
    desarmar()
    if (ocupado) return
    setOcupado(true)
    try {
      await (tipo === 'bloquear' ? bloquearAmigo(id) : quitarAmigo(id))
      toast.success(tipo === 'bloquear' ? `Bloqueaste a ${p.nombre}` : `${p.nombre} ya no está en tus amigos`)
      onClose()
      onCambio()
    } catch (err) { error(err, 'No se pudo. Intenta de nuevo.') }
    finally { setOcupado(false) }
  }

  if (!p) {
    return (
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 32px)' }}>
        {fallo
          ? <p className='nf-footnote' role='alert' style={{ textAlign: 'center', padding: '40px 0' }}>No pudimos cargar su perfil. Revisa tu conexión.</p>
          : <div className='nf-skeleton' style={{ height: '320px', borderRadius: 'var(--r-lg)' }} aria-busy='true' />}
      </div>
    )
  }

  const nada = !Object.values(p.comparte).some(Boolean)
  const nombre = primerNombre(p.nombre)

  return (
    <div className='nf-fade' style={{ padding: '0 16px calc(var(--safe-bottom) + 32px)' }}>
      <div style={{ textAlign: 'center' }}>
        <UserAvatar src={p.avatar} nombre={p.nombre} size={84} style={{ margin: '0 auto 10px' }} />
        <p style={{ fontSize: '22px', fontWeight: 700, letterSpacing: '-0.02em' }}>{p.nombre}</p>
        <p className='nf-footnote' style={{ marginTop: '2px' }}>
          Amigos desde {new Date(p.amigos_desde + 'T12:00:00').toLocaleDateString('es-CO', { month: 'long', year: 'numeric' })}
        </p>
        {p.choque_recibido && (
          <p className='nf-footnote' style={{ marginTop: '10px', color: 'var(--green)', fontWeight: 600 }}>👊 {nombre} te mandó un choque de puños hoy</p>
        )}
        {p.choque_enviado ? (
          <p className='nf-btn' role='status' style={{ display: 'inline-flex', marginTop: '12px', minWidth: '210px', background: 'rgba(48, 209, 88, 0.14)', color: 'var(--green)', cursor: 'default' }}>
            <IconCheck size={18} /> Choque enviado hoy
          </p>
        ) : (
          <button className='nf-btn nf-btn--primary' onClick={chocar} style={{ marginTop: '12px', minWidth: '210px' }}>
            <span aria-hidden='true' style={{ fontSize: '18px' }}>👊</span>
            {p.choque_recibido ? 'Devolver el choque' : 'Chocar puños'}
          </button>
        )}
      </div>

      {p.racha && <Racha racha={p.racha} />}
      {p.mapa && <Mapa mapa={p.mapa} catalogo={catalogo} />}
      {p.marcas && <Marcas marcas={p.marcas} nombre={nombre} />}
      {p.logros && <LogrosAmigo logros={p.logros} />}
      {p.calidad && <Calidad calidad={p.calidad} />}
      {nada && <p className='nf-footnote' style={{ textAlign: 'center', marginTop: '24px' }}>{nombre} no comparte nada por ahora.</p>}

      <div className='nf-card' style={{ overflow: 'hidden', marginTop: '28px' }}>
        <button className='nf-row nf-press-soft' style={{ color: 'var(--red)', justifyContent: 'center', textAlign: 'center' }}
          onClick={() => terminar('eliminar')} disabled={ocupado} aria-live='polite'>
          {confirmar === 'eliminar' ? `Toca otra vez para eliminar a ${nombre}` : 'Eliminar amigo'}
        </button>
        <button className='nf-row nf-press-soft' style={{ color: 'var(--red)', justifyContent: 'center', textAlign: 'center' }}
          onClick={() => terminar('bloquear')} disabled={ocupado} aria-live='polite'>
          {confirmar === 'bloquear' ? 'Toca otra vez: no podrá volver a agregarte' : 'Bloquear'}
        </button>
      </div>
    </div>
  )
}

function Seccion({ titulo, children }) {
  return (
    <section>
      <h3 className='nf-section-label'>{titulo}</h3>
      {children}
    </section>
  )
}

function Racha({ racha }) {
  const hoy = (new Date().getDay() + 6) % 7
  return (
    <Seccion titulo='Constancia'>
      <div className='nf-card' style={{ padding: '14px 16px', display: 'flex', alignItems: 'center' }}>
        <IconFlame size={30} color={racha.racha_gym ? 'var(--orange)' : 'var(--label-4)'} aria-hidden='true' style={{ marginRight: '14px', flexShrink: 0 }} />
        <div style={{ flex: 1 }}>
          <p className='nf-num' style={{ fontSize: '22px', fontWeight: 700, letterSpacing: '-0.02em', lineHeight: 1.1 }}>
            {racha.racha_gym} <span className='nf-footnote' style={{ fontWeight: 600 }}>{racha.racha_gym === 1 ? 'día de racha' : 'días de racha'}</span>
          </p>
          <div style={{ display: 'flex', justifyContent: 'space-between', maxWidth: '240px', marginTop: '8px' }} role='img'
            aria-label={`Entrenó ${racha.semana.filter(Boolean).length} días esta semana`}>
            {DIAS.map((d, i) => (
              <span key={d} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                <span style={{
                  width: '24px', height: '24px', borderRadius: '50%', marginBottom: '3px',
                  background: racha.semana[i] ? 'var(--green)' : 'rgba(235,235,245,0.08)',
                  boxShadow: i === hoy && !racha.semana[i] ? 'inset 0 0 0 1px var(--label-3)' : undefined,
                }} />
                <span style={{ fontSize: '11px', fontWeight: 600, color: i === hoy ? 'var(--label)' : 'var(--label-2)' }}>{d}</span>
              </span>
            ))}
          </div>
        </div>
      </div>
    </Seccion>
  )
}

function Mapa({ mapa, catalogo }) {
  const top = Object.entries(mapa.musculos).sort((a, b) => b[1] - a[1]).slice(0, 4)
  return (
    <Seccion titulo='Mapa muscular de la semana'>
      <div className='nf-card' style={{ padding: '16px' }}>
        <CuerpoMuscular valores={mapa.musculos} alto={190} gap={14} sexo={mapa.sexo} />
        {top.length ? (
          <ul style={{ listStyle: 'none', margin: '12px 0 0', padding: 0, textAlign: 'center' }}>
            {top.map(([c, n]) => (
              <li key={c} className='nf-footnote nf-num' style={{ color: 'var(--label)' }}>
                {catalogo?.nombreMusculo[c] ?? c} · {textoSeries(n)} {n === 1 ? 'serie' : 'series'}
              </li>
            ))}
          </ul>
        ) : (
          <p className='nf-footnote' style={{ textAlign: 'center', marginTop: '12px' }}>Aún no entrena esta semana.</p>
        )}
        {mapa.cardio > 0 && <p className='nf-footnote' style={{ textAlign: 'center', marginTop: '2px' }}>Cardio: {mapa.cardio} {mapa.cardio === 1 ? 'vez' : 'veces'}</p>}
      </div>
    </Seccion>
  )
}

// Quién va adelante, solo si es el mismo ejercicio y no hay empate
function ganador(m) {
  if (!m.misma) return null
  const a = [Number(m.yo.peso), m.yo.reps], b = [Number(m.amigo.peso), m.amigo.reps]
  if (a[0] === b[0] && a[1] === b[1]) return null
  return a[0] > b[0] || (a[0] === b[0] && a[1] > b[1]) ? 'yo' : 'amigo'
}

function Serie({ s, gana }) {
  return (
    <span className='nf-num' style={{ width: '88px', textAlign: 'right', flexShrink: 0 }}>
      <span style={{ display: 'block', fontSize: '15px', fontWeight: 700, color: gana ? 'var(--green)' : 'var(--label)' }}>{kilos(s.peso)}</span>
      {s.reps > 0 && <span className='nf-caption' style={{ display: 'block' }}>× {s.reps} reps</span>}
    </span>
  )
}

function Marcas({ marcas, nombre }) {
  const [todas, setTodas] = useState(false)
  const visibles = todas ? marcas : marcas.slice(0, MARCAS_VISIBLES)
  return (
    <Seccion titulo='Marcas en común'>
      {marcas.length ? (
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          <div className='nf-row' style={{ minHeight: '34px', padding: '8px 16px 4px' }}>
            <span style={{ flex: 1 }} />
            <span className='nf-footnote' style={{ width: '88px', textAlign: 'right', fontWeight: 600 }}>Tú</span>
            <span className='nf-footnote' style={{ width: '88px', textAlign: 'right', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{nombre}</span>
          </div>
          {visibles.map(m => {
            const gana = ganador(m)
            return (
              <div key={m.catalogo} className='nf-row' style={{ alignItems: 'flex-start' }}>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '15px', fontWeight: 500 }}>{m.nombre}</span>
                  {!m.misma && <span className='nf-caption' style={{ display: 'block' }}>Tú: {m.yo.variante} · {nombre}: {m.amigo.variante}</span>}
                </span>
                <Serie s={m.yo} gana={gana === 'yo'} />
                <Serie s={m.amigo} gana={gana === 'amigo'} />
              </div>
            )
          })}
          {marcas.length > MARCAS_VISIBLES && (
            <button className='nf-row nf-press-soft' style={{ justifyContent: 'center', color: 'var(--green)', fontWeight: 600, fontSize: '15px' }}
              onClick={() => setTodas(v => !v)} aria-expanded={todas}>
              {todas ? 'Ver menos' : `Ver todas (${marcas.length})`}
            </button>
          )}
        </div>
      ) : (
        <div className='nf-card' style={{ padding: '16px' }}>
          <p className='nf-footnote'>Aún no tienen ejercicios en común con peso registrado.</p>
        </div>
      )}
    </Seccion>
  )
}

// Bronce, plata, oro, diamante, leyenda (como en tus logros)
const COLOR_NIVEL = ['#c98a5a', '#cbd5e1', '#fbbf24', '#67e8f9', '#c084fc']
const ICONO_LOGRO = {
  barbell: IconBarbell, flame: IconFlame, calendar: IconCalendarCheck, trophy: IconTrophy,
  meat: IconMeat, target: IconTarget, notebook: IconNotebook, droplet: IconDroplet,
}

function LogrosAmigo({ logros }) {
  return (
    <Seccion titulo='Logros'>
      {logros.length ? (
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          {logros.map(l => {
            const Icono = ICONO_LOGRO[l.icono] ?? IconTrophy
            return (
              <div key={l.clave} className='nf-row' style={{ '--row-inset': '60px' }}>
                <span aria-hidden='true' style={{
                  width: '32px', height: '32px', borderRadius: '50%', flexShrink: 0,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  background: `${l.color}22`, boxShadow: `inset 0 0 0 2px ${COLOR_NIVEL[l.nivel - 1]}`,
                }}><Icono size={17} color={l.color} strokeWidth={1.9} /></span>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '15px', fontWeight: 600 }}>{l.titulo}</span>
                  <span className='nf-footnote'>{l.descripcion}</span>
                </span>
                <span className='nf-badge' style={{ '--tint': COLOR_NIVEL[l.nivel - 1] }}>{l.nivel_nombre}</span>
              </div>
            )
          })}
        </div>
      ) : (
        <div className='nf-card' style={{ padding: '16px' }}><p className='nf-footnote'>Todavía no tiene logros.</p></div>
      )}
    </Seccion>
  )
}

function Calidad({ calidad }) {
  return (
    <Seccion titulo='Calidad de la semana'>
      <div className='nf-card' style={{ padding: '14px 16px', display: 'flex', alignItems: 'baseline' }}>
        {calidad.promedio == null ? (
          <p className='nf-footnote'>Sin datos esta semana.</p>
        ) : (
          <>
            <span className='nf-num' style={{ fontSize: '26px', fontWeight: 700, letterSpacing: '-0.02em', marginRight: '8px' }}>{calidad.promedio}</span>
            <span className='nf-footnote'>{calidad.nivel_texto} · {calidad.dias_con_dato} {calidad.dias_con_dato === 1 ? 'día' : 'días'} con datos</span>
          </>
        )}
      </div>
    </Seccion>
  )
}
