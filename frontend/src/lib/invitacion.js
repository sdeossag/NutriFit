// Invitación de un amigo (?amigo=CÓDIGO) y "abrir Progreso → Amigos".
//
// La invitación se guarda en localStorage por 7 días: sobrevive al inicio de
// sesión, al onboarding, a recargar y a cerrar la pestaña. Se borra solo
// cuando se usa (se envía, el código no sirve o la persona dice "Ahora no").
const CLAVE = 'nf-invitacion'
const DURA_MS = 7 * 24 * 60 * 60 * 1000

export const limpiarCodigo = (texto) => String(texto ?? '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 16)

export function guardarInvitacion(codigo) {
  const limpio = limpiarCodigo(codigo)
  if (!limpio) return
  try { localStorage.setItem(CLAVE, JSON.stringify({ codigo: limpio, ts: Date.now() })) } catch { /* sin almacenamiento */ }
}

export function leerInvitacion() {
  try {
    const guardada = JSON.parse(localStorage.getItem(CLAVE) ?? 'null')
    if (guardada?.codigo && Date.now() - guardada.ts < DURA_MS) return guardada.codigo
    if (guardada) localStorage.removeItem(CLAVE)
  } catch { /* dato dañado o sin almacenamiento */ }
  return null
}

export function borrarInvitacion() {
  try { localStorage.removeItem(CLAVE) } catch { /* sin almacenamiento */ }
}

// Sección de Progreso que se pidió abrir (una notificación de amigos con la
// app cerrada): Progreso aún no existe cuando llega el pedido, así que lo lee
// al montarse. Con la app abierta, además llega el evento nf:abrir-amigos.
let pedida = null
export const pedirSeccion = (seccion) => { pedida = seccion }
export const seccionPedida = () => pedida
export const olvidarSeccion = () => { pedida = null }
