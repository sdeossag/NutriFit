// La ficha de un ejercicio (components/FichaEjercicio.jsx) se carga aparte: la
// animación y el cuerpo de lado pesan. Se pide la primera vez que alguien abre
// una (o al tocar el botón, antes de soltar) y queda lista para las demás.
import { useEffect, useState } from 'react'

let modulo = null
let promesa = null

export function precargarFicha() {
  if (modulo) return Promise.resolve(modulo)
  promesa ??= import('../components/FichaEjercicio')
    .then(m => (modulo = m))
    .catch(e => { promesa = null; throw e })
  return promesa
}

// { Ficha, fallo }: Ficha es null mientras llega; fallo = no se pudo traer
export function useModuloFicha() {
  const [, setListo] = useState(0)
  const [fallo, setFallo] = useState(false)
  useEffect(() => {
    if (modulo) return
    let vivo = true
    precargarFicha().then(() => { if (vivo) setListo(n => n + 1) }).catch(() => { if (vivo) setFallo(true) })
    return () => { vivo = false }
  }, [])
  return { Ficha: modulo?.default ?? null, fallo }
}
