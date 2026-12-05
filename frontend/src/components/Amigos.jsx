// Amigos (Progreso → Amigos): tu código para invitar, las solicitudes, la
// lista y el perfil de cada amigo con solo lo que él decidió compartir.
//
// Nada de peso, calorías ni comidas: eso nunca sale del servidor.
import { useEffect, useState } from 'react'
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
import { haptic } from '../lib/motion'
import { toast } from '../lib/toast'

// El enlace de invitación (?amigo=CÓDIGO) se guarda aquí hasta que se ve Amigos
export const CLAVE_INVITACION = 'nf-amigo-codigo'

const OPCIONES = [
  { id: 'racha',   titulo: 'Racha y entrenos',     desc: 'Días seguidos y qué días entrenaste esta semana' },
  { id: 'logros',  titulo: 'Logros',               desc: 'Las medallas que ganaste (menos las de peso)' },
  { id: 'mapa',    titulo: 'Mapa muscular',        desc: 'Qué músculos trabajaste esta semana' },
  { id: 'marcas',  titulo: 'Marcas en ejercicios', desc: 'Tu mejor serie en los ejercicios que tienen en común' },
  { id: 'calidad', titulo: 'Calidad de la semana', desc: 'Solo el puntaje de lo que comes, sin comidas ni calorías' },
]
const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D']

const conGuion = (c) => (c ? `${c.slice(0, 4)}-${c.slice(4)}` : '')
const serie = (s) => `${String(s.peso).replace('.', ',')} kg${s.reps ? ` × ${s.reps}` : ''}`
const primerNombre = (n) => n.split(' ')[0]
const error = (e, texto) => toast.error(e?.mensaje ?? texto)

export default function Amigos({ activo }) {
  const [datos, setDatos] = useState(null)
  const [fallo, setFallo] = useState(false)
  // Si se llegó por un enlace de invitación, el código ya viene escrito
  const [codigo, setCodigo] = useState(() => conGuion(sessionStorage.getItem(CLAVE_INVITACION) ?? ''))
  const [invitado, setInvitado] = useState(() => Boolean(sessionStorage.getItem(CLAVE_INVITACION)))
  const [enviando, setEnviando] = useState(false)
  const [perfil, setPerfil] = useState(null)        // id de la amistad abierta
  const [ajustes, setAjustes] = useState(false)

  const cargar = () => getAmigos().then(d => { setDatos(d); setFallo(false) }).catch(() => setFallo(true))

  useEffect(() => { sessionStorage.removeItem(CLAVE_INVITACION) }, [])
  useEffect(() => {
    if (activo) cargar()
  }, [activo])

  const enviar = async (e) => {
    e?.preventDefault()
    if (!codigo.trim() || enviando) return
    setEnviando(true)
    try {
      const r = await agregarAmigo(codigo)
      haptic(20)
      toast.success(r.estado === 'amigos' ? `Ahora eres amigo de ${r.nombre}` : `Solicitud enviada a ${r.nombre}`)
      setCodigo('')
      setInvitado(false)
      document.activeElement?.blur?.()
      cargar()
    } catch (err) { error(err, 'No se pudo enviar. Revisa tu conexión.') }
    finally { setEnviando(false) }
  }

  const responder = async (accion, id, texto) => {
    try {
      await accion(id)
      haptic(10)
      if (texto) toast.success(texto)
      cargar()
    } catch (err) { error(err, 'No se pudo. Intenta de nuevo.') }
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
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }} aria-busy='true'>
        <div className='nf-skeleton' style={{ height: '150px', borderRadius: 'var(--r-lg)' }} />
        <div className='nf-skeleton' style={{ height: '110px', borderRadius: 'var(--r-lg)' }} />
      </div>
    )
  }

  const formulario = (
        <form onSubmit={enviar} className='nf-card' style={{ padding: '16px', boxShadow: invitado ? 'inset 0 0 0 1px var(--green)' : undefined }}>
          <label htmlFor='codigo-amigo' className='nf-headline' style={{ display: 'block', marginBottom: '4px' }}>
            {invitado ? 'Te invitaron a NutriFit' : 'Agregar un amigo'}
          </label>
          <p className='nf-footnote' style={{ marginBottom: '12px' }}>
            {invitado ? 'Envía la solicitud y, cuando la acepte, verán su progreso.' : 'Escribe el código que te pasó.'}
          </p>
          <div style={{ display: 'flex', gap: '8px' }}>
            <input
              id='codigo-amigo'
              className='nf-input nf-num'
              value={codigo}
              onChange={e => setCodigo(e.target.value.toUpperCase())}
              placeholder='ABCD-1234'
              autoComplete='off' autoCapitalize='characters' spellCheck={false} maxLength={12}
              style={{ flex: 1, letterSpacing: '0.08em', fontWeight: 600 }}
            />
            <button type='submit' className='nf-btn nf-btn--primary' disabled={!codigo.trim() || enviando} aria-busy={enviando}>
              <IconUserPlus size={18} /> Enviar
            </button>
          </div>
        </form>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {invitado && formulario}
      <TuCodigo codigo={datos.codigo} onNuevo={(c) => setDatos(d => ({ ...d, codigo: c }))} />

      {!invitado && formulario}

      {datos.recibidas.length > 0 && (
        <section>
          <h2 className='nf-section-label'>Solicitudes</h2>
          <div className='nf-card' style={{ overflow: 'hidden' }}>
            {datos.recibidas.map(s => (
              <div key={s.id} className='nf-row' style={{ '--row-inset': '64px' }}>
                <UserAvatar src={s.avatar} nombre={s.nombre} size={38} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '16px', fontWeight: 600 }}>{s.nombre}</span>
                  <span className='nf-caption'>Quiere ser tu amigo</span>
                </span>
                <button className='nf-icon-btn nf-icon-btn--sm' aria-label={`Bloquear a ${s.nombre}`}
                  onClick={() => responder(bloquearAmigo, s.id, `Bloqueaste a ${s.nombre}`)}>
                  <IconBan size={17} color='var(--label-3)' />
                </button>
                <button className='nf-icon-btn nf-icon-btn--sm' aria-label={`Rechazar a ${s.nombre}`}
                  onClick={() => responder(quitarAmigo, s.id)}>
                  <IconX size={17} />
                </button>
                <button className='nf-btn nf-btn--tinted nf-btn--sm' onClick={() => responder(aceptarAmigo, s.id, `Ahora eres amigo de ${s.nombre}`)}>
                  <IconCheck size={16} /> Aceptar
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
                  <span className='nf-caption nf-num'>
                    {a.choque_recibido ? '👊 Te mandó un choque de puños hoy'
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
          <h2 className='nf-section-label'>Enviadas</h2>
          <div className='nf-card' style={{ overflow: 'hidden' }}>
            {datos.enviadas.map(s => (
              <div key={s.id} className='nf-row' style={{ '--row-inset': '64px' }}>
                <UserAvatar src={s.avatar} nombre={s.nombre} size={38} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '16px', fontWeight: 600 }}>{s.nombre}</span>
                  <span className='nf-caption'>Esperando respuesta</span>
                </span>
                <button className='nf-btn nf-btn--plain nf-btn--sm' onClick={() => responder(quitarAmigo, s.id)}>Cancelar</button>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className='nf-card' style={{ overflow: 'hidden' }}>
        <button type='button' className='nf-row nf-press-soft' style={{ '--row-inset': '60px' }} onClick={() => setAjustes(true)}>
          <span className='nf-row-icon' style={{ '--tint': 'var(--blue)' }} aria-hidden='true'><IconLock size={18} /></span>
          <span style={{ flex: 1, fontSize: '16px' }}>Qué ven tus amigos</span>
          <span className='nf-caption nf-num'>{Object.values(datos.compartir).filter(Boolean).length} de {OPCIONES.length}</span>
          <IconChevronRight size={18} color='var(--label-4)' aria-hidden='true' />
        </button>
      </div>

      <PerfilAmigo id={perfil} onClose={() => setPerfil(null)} onCambio={cargar} />
      <AjustesCompartir
        open={ajustes} onClose={() => setAjustes(false)}
        compartir={datos.compartir} bloqueados={datos.bloqueados}
        onCompartir={(c) => setDatos(d => ({ ...d, compartir: c }))}
        onDesbloquear={(b) => responder(desbloquearAmigo, b.id, `Desbloqueaste a ${b.nombre}`)}
      />
    </div>
  )
}

// ── Tu código ──────────────────────────────────────────────────────────────
function TuCodigo({ codigo, onNuevo }) {
  const [confirmar, setConfirmar] = useState(false)
  const enlace = `${window.location.origin}/?amigo=${codigo}`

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
      await navigator.share({ title: 'NutriFit', text: `Agrégame en NutriFit con mi código ${conGuion(codigo)}`, url: enlace })
    } catch { /* la persona cerró la hoja de compartir */ }
  }
  const cambiar = async () => {
    if (!confirmar) { setConfirmar(true); return }
    try {
      const r = await nuevoCodigoAmigo()
      onNuevo(r.codigo)
      haptic(10)
      toast.success('Código nuevo. El anterior ya no sirve.')
    } catch (err) { error(err, 'No se pudo cambiar el código') }
    finally { setConfirmar(false) }
  }

  return (
    <div className='nf-card' style={{ padding: '18px 16px 14px', textAlign: 'center' }}>
      <p className='nf-caption' style={{ fontWeight: 600 }}>Tu código</p>
      <p className='nf-num' aria-label={`Tu código: ${codigo.split('').join(' ')}`}
        style={{ fontSize: '32px', fontWeight: 700, letterSpacing: '0.12em', margin: '4px 0 14px', userSelect: 'all' }}>
        {conGuion(codigo)}
      </p>
      <div style={{ display: 'flex', gap: '8px' }}>
        <button className='nf-btn nf-btn--primary' style={{ flex: 1 }} onClick={compartir}><IconShare size={18} /> Invitar</button>
        <button className='nf-btn nf-btn--tinted' style={{ flex: 1 }} onClick={copiar}><IconCopy size={18} /> Copiar enlace</button>
      </div>
      <button className='nf-btn nf-btn--plain nf-btn--sm' style={{ marginTop: '6px', color: confirmar ? 'var(--red)' : undefined }}
        onClick={cambiar} onBlur={() => setConfirmar(false)} aria-live='polite'>
        {confirmar ? 'El código actual dejará de servir. ¿Cambiarlo?' : 'Cambiar código'}
      </button>
    </div>
  )
}

// ── Qué ven tus amigos ─────────────────────────────────────────────────────
function AjustesCompartir({ open, onClose, compartir, bloqueados, onCompartir, onDesbloquear }) {
  const alternar = async (id) => {
    const anterior = compartir
    const nuevo = { ...compartir, [id]: !compartir[id] }
    onCompartir(nuevo)   // al instante; si falla, vuelve atrás
    haptic(4)
    try { onCompartir((await guardarCompartir({ [id]: nuevo[id] })).compartir) }
    catch { onCompartir(anterior); toast.error('No se pudo guardar') }
  }
  return (
    <Sheet open={open} onClose={onClose} label='Qué ven tus amigos'
      header={<SheetHeader title='Qué ven tus amigos' right={<button className='nf-btn nf-btn--plain' onClick={onClose}>Listo</button>} />}>
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 28px)' }}>
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          {OPCIONES.map(o => (
            <div key={o.id} className='nf-row'>
              <span style={{ flex: 1, minWidth: 0 }}>
                <span style={{ display: 'block', fontSize: '15px' }}>{o.titulo}</span>
                <span className='nf-caption' style={{ display: 'block' }}>{o.desc}</span>
              </span>
              <button role='switch' aria-checked={compartir[o.id]} aria-label={o.titulo} className='nf-switch'
                onClick={() => alternar(o.id)} style={{ flexShrink: 0 }} />
            </div>
          ))}
        </div>
        <p className='nf-caption' style={{ margin: '10px 4px 0', lineHeight: 1.45 }}>
          Tu peso, tus calorías y tus comidas nunca se comparten. Los cambios se aplican a todos tus amigos.
        </p>
        {bloqueados.length > 0 && (
          <section style={{ marginTop: '22px' }}>
            <h3 className='nf-section-label'>Bloqueados</h3>
            <div className='nf-card' style={{ overflow: 'hidden' }}>
              {bloqueados.map(b => (
                <div key={b.id} className='nf-row'>
                  <span style={{ flex: 1, fontSize: '15px' }}>{b.nombre}</span>
                  <button className='nf-btn nf-btn--plain nf-btn--sm' onClick={() => onDesbloquear(b)}>Desbloquear</button>
                </div>
              ))}
            </div>
          </section>
        )}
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
  const [confirmar, setConfirmar] = useState(null)   // 'eliminar' | 'bloquear'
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
    setP(d => ({ ...d, choque_enviado: true }))
    haptic([12, 40, 18])
    try { await chocarPunos(id); toast.success(`Le mandaste un choque de puños a ${primerNombre(p.nombre)}`) }
    catch (err) { if (err.status !== 409) { setP(d => ({ ...d, choque_enviado: false })); error(err, 'No se pudo enviar') } }
  }

  const terminar = async (tipo) => {
    if (confirmar !== tipo) { setConfirmar(tipo); return }
    try {
      await (tipo === 'bloquear' ? bloquearAmigo(id) : quitarAmigo(id))
      toast.success(tipo === 'bloquear' ? `Bloqueaste a ${p.nombre}` : `${p.nombre} ya no está en tus amigos`)
      onClose()
      onCambio()
    } catch (err) { error(err, 'No se pudo. Intenta de nuevo.') }
  }

  const nada = p && !Object.values(p.comparte).some(Boolean)

  return (
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 32px)' }}>
        {!p ? (
          fallo
            ? <p className='nf-footnote' role='alert' style={{ textAlign: 'center', padding: '40px 0' }}>No pudimos cargar su perfil. Revisa tu conexión.</p>
            : <div className='nf-skeleton' style={{ height: '320px', borderRadius: 'var(--r-lg)' }} aria-busy='true' />
        ) : (
          <div className='nf-fade' style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
            <div style={{ textAlign: 'center' }}>
              <UserAvatar src={p.avatar} nombre={p.nombre} size={76} style={{ margin: '0 auto 10px' }} />
              <p className='nf-caption'>
                Amigos desde {new Date(p.amigos_desde + 'T12:00:00').toLocaleDateString('es-CO', { month: 'long', year: 'numeric' })}
              </p>
              <button className={`nf-btn ${p.choque_enviado ? 'nf-btn--gray' : 'nf-btn--primary'}`} disabled={p.choque_enviado}
                onClick={chocar} style={{ marginTop: '14px', minWidth: '210px' }}>
                <span aria-hidden='true' style={{ fontSize: '18px' }}>👊</span>
                {p.choque_enviado ? 'Choque enviado hoy' : 'Chocar puños'}
              </button>
            </div>

            {p.racha && <Racha racha={p.racha} />}
            {p.mapa && <Mapa mapa={p.mapa} catalogo={catalogo} />}
            {p.marcas && <Marcas marcas={p.marcas} nombre={primerNombre(p.nombre)} />}
            {p.logros && <LogrosAmigo logros={p.logros} />}
            {p.calidad && <Calidad calidad={p.calidad} />}
            {nada && (
              <p className='nf-footnote' style={{ textAlign: 'center' }}>
                {primerNombre(p.nombre)} no comparte nada por ahora.
              </p>
            )}

            <div className='nf-card' style={{ overflow: 'hidden', marginTop: '6px' }}>
              <button className='nf-row nf-press-soft' style={{ color: 'var(--red)', justifyContent: 'center' }}
                onClick={() => terminar('eliminar')} onBlur={() => setConfirmar(null)} aria-live='polite'>
                {confirmar === 'eliminar' ? `¿Seguro? Toca otra vez para eliminar a ${primerNombre(p.nombre)}` : 'Eliminar amigo'}
              </button>
              <button className='nf-row nf-press-soft' style={{ color: 'var(--red)', justifyContent: 'center' }}
                onClick={() => terminar('bloquear')} onBlur={() => setConfirmar(null)} aria-live='polite'>
                {confirmar === 'bloquear' ? 'Toca otra vez: no podrá volver a agregarte' : 'Bloquear'}
              </button>
            </div>
          </div>
        )}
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
      <div className='nf-card' style={{ padding: '14px 16px', display: 'flex', alignItems: 'center', gap: '14px' }}>
        <IconFlame size={30} color={racha.racha_gym ? 'var(--orange)' : 'var(--label-4)'} aria-hidden='true' />
        <div style={{ flex: 1 }}>
          <p className='nf-num' style={{ fontSize: '22px', fontWeight: 700, letterSpacing: '-0.02em', lineHeight: 1.1 }}>
            {racha.racha_gym} <span className='nf-caption' style={{ fontWeight: 600 }}>{racha.racha_gym === 1 ? 'día de racha' : 'días de racha'}</span>
          </p>
          <div style={{ display: 'flex', gap: '6px', marginTop: '8px' }} role='img'
            aria-label={`Entrenó ${racha.semana.filter(Boolean).length} días esta semana`}>
            {DIAS.map((d, i) => (
              <span key={d} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '3px' }}>
                <span style={{
                  width: '22px', height: '22px', borderRadius: '50%',
                  background: racha.semana[i] ? 'var(--green)' : 'rgba(235,235,245,0.08)',
                  boxShadow: i === hoy && !racha.semana[i] ? 'inset 0 0 0 1px var(--label-3)' : undefined,
                }} />
                <span className='nf-caption' style={{ fontSize: '10px', color: i === hoy ? 'var(--label)' : 'var(--label-3)' }}>{d}</span>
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
        <p className='nf-footnote nf-num' style={{ textAlign: 'center', marginTop: '12px', color: top.length ? 'var(--label)' : undefined }}>
          {top.length
            ? top.map(([c, n]) => `${catalogo?.nombreMusculo[c] ?? c} ${textoSeries(n)}`).join(' · ')
            : 'Aún no entrena esta semana.'}
        </p>
        {mapa.cardio > 0 && <p className='nf-caption' style={{ textAlign: 'center', marginTop: '2px' }}>Cardio: {mapa.cardio} {mapa.cardio === 1 ? 'vez' : 'veces'}</p>}
      </div>
    </Seccion>
  )
}

function Marcas({ marcas, nombre }) {
  return (
    <Seccion titulo='Marcas en común'>
      {marcas.length ? (
        <div className='nf-card' style={{ overflow: 'hidden' }}>
          <div className='nf-row' style={{ minHeight: '34px', padding: '8px 16px 4px' }}>
            <span style={{ flex: 1 }} />
            <span className='nf-caption' style={{ width: '86px', textAlign: 'right', fontWeight: 600 }}>Tú</span>
            <span className='nf-caption' style={{ width: '86px', textAlign: 'right', fontWeight: 600 }}>{nombre}</span>
          </div>
          {marcas.map(m => {
            const gano = m.yo.peso === m.amigo.peso ? (m.yo.reps >= m.amigo.reps ? 'yo' : 'amigo') : m.yo.peso > m.amigo.peso ? 'yo' : 'amigo'
            const variante = m.yo.variante && m.yo.variante !== m.amigo.variante
            return (
              <div key={m.catalogo} className='nf-row' style={{ alignItems: 'flex-start' }}>
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: 'block', fontSize: '15px', fontWeight: 500 }}>{m.nombre}</span>
                  {variante && <span className='nf-caption' style={{ display: 'block' }}>Tú: {m.yo.variante} · {nombre}: {m.amigo.variante}</span>}
                </span>
                {['yo', 'amigo'].map(q => (
                  <span key={q} className='nf-num' style={{
                    width: '86px', textAlign: 'right', fontSize: '14px', fontWeight: 600, flexShrink: 0,
                    color: gano === q ? 'var(--green)' : 'var(--label-2)',
                  }}>{serie(m[q])}</span>
                ))}
              </div>
            )
          })}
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
                <span className='nf-caption'>{l.descripcion}</span>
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
      <div className='nf-card' style={{ padding: '14px 16px', display: 'flex', alignItems: 'baseline', gap: '8px' }}>
        {calidad.promedio == null ? (
          <p className='nf-footnote'>Sin datos esta semana.</p>
        ) : (
          <>
            <span className='nf-num' style={{ fontSize: '26px', fontWeight: 700, letterSpacing: '-0.02em' }}>{calidad.promedio}</span>
            <span className='nf-footnote'>{calidad.nivel_texto} · {calidad.dias_con_dato} {calidad.dias_con_dato === 1 ? 'día' : 'días'} con datos</span>
          </>
        )}
      </div>
    </Seccion>
  )
}
