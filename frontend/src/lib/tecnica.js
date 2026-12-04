// Cómo se hace cada ejercicio del catálogo (viene del servidor: api/tecnica.py).
//
// Se pide la primera vez que se abre una ficha y queda en memoria el resto de
// la sesión (el navegador lo revalida con su versión: casi siempre es un 304).
import { useEffect, useState } from 'react'
import { getTecnica } from '../api'

let memoria = null
let promesa = null

export function cargarTecnica() {
  if (memoria) return Promise.resolve(memoria)
  promesa ??= getTecnica()
    .then(datos => (memoria = datos.ejercicios))
    .catch(e => { promesa = null; throw e })
  return promesa
}

// { tecnicas, fallo }: tecnicas es null mientras llega; fallo = sin conexión.
// `pedir` = false no la trae (un ejercicio propio sin enlace no tiene pasos).
export function useTecnica(pedir = true) {
  const [estado, setEstado] = useState({ tecnicas: memoria, fallo: false })
  useEffect(() => {
    if (!pedir || memoria) return
    let vivo = true
    cargarTecnica()
      .then(tecnicas => { if (vivo) setEstado({ tecnicas, fallo: false }) })
      .catch(() => { if (vivo) setEstado({ tecnicas: null, fallo: true }) })
    return () => { vivo = false }
  }, [pedir])
  return estado
}
