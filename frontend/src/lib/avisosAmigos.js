// El punto rojo de Amigos (pestaña Progreso y segmento Amigos): hay una
// solicitud sin responder o un choque de puños de hoy que aún no se vio.
// Se consulta al abrir la app y al volver a ella (2 consultas pequeñas).
import { useSyncExternalStore } from 'react'
import { getAmigosPendientes } from '../api'

const CLAVE_VISTOS = 'nf-choques-vistos'
let estado = { solicitudes: 0, choques: 0 }
const oyentes = new Set()
const hoy = () => new Date().toLocaleDateString('en-CA')

function vistos() {
  try {
    const v = JSON.parse(localStorage.getItem(CLAVE_VISTOS) ?? 'null')
    return v?.fecha === hoy() ? v.n : 0
  } catch { return 0 }
}

let hay = false
function publicar() {
  hay = estado.solicitudes > 0 || estado.choques > vistos()
  oyentes.forEach(fn => fn())
}

export function refrescarAvisos() {
  return getAmigosPendientes().then(d => { estado = d; publicar() }).catch(() => {})
}

// Al ver Amigos: las solicitudes siguen marcando hasta responderlas; los choques ya se vieron
export function avisosVistos({ solicitudes, choques }) {
  try { localStorage.setItem(CLAVE_VISTOS, JSON.stringify({ fecha: hoy(), n: choques })) } catch { /* sin almacenamiento */ }
  estado = { solicitudes, choques }
  publicar()
}

export function useAvisosAmigos() {
  return useSyncExternalStore(
    (fn) => { oyentes.add(fn); return () => oyentes.delete(fn) },
    () => hay,
  )
}
