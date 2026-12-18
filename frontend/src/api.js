// Cliente API — NutriFit

const BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api'

// ── Token helpers ─────────────────────────────────────────────────────────────

export const guardarTokens = ({ access, refresh }) => {
  localStorage.setItem('access_token', access)
  localStorage.setItem('refresh_token', refresh)
}

export const limpiarTokens = () => {
  localStorage.removeItem('access_token')
  localStorage.removeItem('refresh_token')
}

export const getAccessToken  = () => localStorage.getItem('access_token')
export const getRefreshToken = () => localStorage.getItem('refresh_token')

// El servidor rota el refresh token en cada uso e invalida el anterior: hay que
// guardar el nuevo, y si varias peticiones vencen a la vez, renovar una sola vez
// (si no, la segunda usa un token ya invalidado y cierra la sesión).
let renovando = null

export const refrescarToken = () => {
  renovando ??= renovar().finally(() => { renovando = null })
  return renovando
}

const renovar = async () => {
  const refresh = getRefreshToken()
  if (!refresh) throw Object.assign(new Error('Sin refresh token'), { sesionExpirada: true })
  const res = await fetch(`${BASE}/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh }),
  })
  if (!res.ok) {
    // Solo un token rechazado cierra la sesión. Si el servidor está caído o
    // reiniciándose (un deploy), la sesión se conserva y se reintenta luego.
    const error = new Error(`Refresh → ${res.status}`)
    error.sesionExpirada = res.status === 400 || res.status === 401
    if (error.sesionExpirada) limpiarTokens()
    throw error
  }
  const data = await res.json()
  localStorage.setItem('access_token', data.access)
  if (data.refresh) localStorage.setItem('refresh_token', data.refresh)
  return data.access
}

// ── Helpers internos ──────────────────────────────────────────────────────────

const apiFetch = async (url, options = {}) => {
  const token = getAccessToken()
  const isFormData = options.body instanceof FormData

  const headers = {
    ...options.headers,
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
  }

  let res = await fetch(url, { ...options, headers })

  if (res.status === 401) {
    try {
      const newToken = await refrescarToken()
      res = await fetch(url, {
        ...options,
        headers: { ...headers, Authorization: `Bearer ${newToken}` },
      })
    } catch (e) {
      if (e.sesionExpirada) window.location.reload()
      // Sin conexión: se devuelve el 401 original y quien llamó muestra el error
    }
  }

  return res
}

// Envío con cuerpo. Si falla, el error trae status y el mensaje del backend
// (pensado para mostrarse, ej. límite de la IA o un dato inválido).
// opciones: { signal } para poder cancelar la espera (parar a Bruce)
const enviar = (method) => (path, body, opciones = {}) =>
  apiFetch(`${BASE}${path}`, {
    method,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    signal: opciones.signal,
  }).then(async (r) => {
    if (!r.ok) {
      const error = new Error(`${method} ${path} → ${r.status}`)
      error.status = r.status
      try {
        const cuerpo = await r.json()
        // DRF manda {campo: ['mensaje']} cuando un dato no pasa la validación
        const deCampo = Object.values(cuerpo || {}).find(v => Array.isArray(v) && typeof v[0] === 'string')
        error.mensaje = cuerpo.error || deCampo?.[0]
      } catch { /* sin cuerpo JSON */ }
      throw error
    }
    return r.status === 204 ? null : r.json()
  })

const get   = (path) => enviar('GET')(path)
const post  = enviar('POST')
const patch = enviar('PATCH')
const put   = enviar('PUT')
const del_  = (path, body) => enviar('DELETE')(path, body)

// ── Auth ──────────────────────────────────────────────────────────────────────

export const loginGoogle = async (idToken) => {
  const res = await fetch(`${BASE}/auth/google/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: idToken }),
  })
  if (!res.ok) throw new Error('Error al iniciar sesión con Google')
  const data = await res.json()
  guardarTokens(data)
  return data   // { access, refresh, usuario, nuevo }
}

export const loginApple = async ({ token, email, first_name, last_name }) => {
  const res = await fetch(`${BASE}/auth/apple/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, email, first_name, last_name }),
  })
  if (!res.ok) throw new Error('Error al iniciar sesión con Apple')
  const data = await res.json()
  guardarTokens(data)
  return data
}

export const logout = async () => {
  const refresh = getRefreshToken()
  if (refresh) {
    await post('/auth/logout/', { refresh }).catch(() => {})
  }
  limpiarTokens()
}

// ── Perfil ────────────────────────────────────────────────────────────────────

export const getMiPerfil = () => get('/auth/perfil/')

export const actualizarPerfil = (datos) => {
  let body
  if (datos.avatar instanceof File) {
    body = new FormData()
    Object.entries(datos).forEach(([k, v]) => v !== undefined && body.append(k, v))
  } else {
    body = datos
  }
  return patch('/auth/perfil/update/', body)
}

export const actualizarMetas    = (metas) => patch('/auth/perfil/metas/', metas)
export const actualizarPreferencias = (datos) => patch('/auth/perfil/preferencias/', datos)
export const actualizarObjetivo = (data)  => patch('/auth/perfil/objetivo/', data)

// ── Onboarding ────────────────────────────────────────────────────────────────

export const completarOnboarding = (datos) => patch('/onboarding/', datos)
export const generarPlanGroq     = ()       => post('/onboarding/plan/', {})

// ── Home ──────────────────────────────────────────────────────────────────────

export const getResumenHoy = () => get('/resumen/')

// ── Food ──────────────────────────────────────────────────────────────────────

export const getComidas      = (fecha) => get(`/comidas/?fecha=${fecha}`)
export const agregarComida   = (data)  => post('/comidas/', data)
export const eliminarComida  = (id)    => del_(`/comidas/${id}/`)
// Reemplaza las dos funciones existentes:
export const analizarFoto     = (data) => post('/analizar-foto/',    data)
export const analizarEtiqueta = (data) => post('/analizar-etiqueta/', data)

// ── Gym ───────────────────────────────────────────────────────────────────────

export const getSesionesSemana = ()       => get('/sesiones/')
export const sesionDeHoy       = ()       => get('/sesiones/hoy/')
export const getSesionFecha    = (fecha)  => get(`/sesiones/fecha/${fecha}/`)
export const registrarSesion   = (data)   => post('/sesiones/registrar/', data)
export const logEjercicio      = (data)   => post('/ejercicios/log/', data)

// ── Progress ──────────────────────────────────────────────────────────────────

export const getProgresoSemanal  = ()     => get('/progreso/')
export const getProgresoCompleto = ()     => get('/progreso-completo/')
export const registrarPeso       = (data) => post('/peso/', data)
export const getGastoReal        = ()     => get('/metas/gasto-real/')

// ── Alacena ───────────────────────────────────────────────────────────────────

export const getAlacena       = ()          => get('/alacena/')
export const agregarAAlacena  = (data)      => post('/alacena/', data)
export const editarAlacena    = (id, data)  => patch(`/alacena/${id}/`, data)
export const eliminarAlacena  = (id)        => del_(`/alacena/${id}/`)
export const usarAlacena      = (id, data)  => post(`/alacena/${id}/usar/`, data)
export const getBruceFrase = (contexto) => post('/bruce/frase/', contexto)

// ── Chat Bruce ────────────────────────────────────────────────────────────
export const getSesionesChatBruce  = ()        => get('/chat/')
export const crearSesionChat       = ()        => post('/chat/', {})
export const getSesionChat         = (id)      => get(`/chat/${id}/`)
export const eliminarSesionChat    = (id)      => del_(`/chat/${id}/`)
export const enviarMensajeBruce    = (id, msg, imagen, signal) => post(`/chat/${id}/mensaje/`, imagen ? { mensaje: msg, imagen } : { mensaje: msg }, { signal })
// Otra respuesta para el último mensaje (msgId es el de la persona)
export const reintentarBruce       = (id, msgId, signal) => post(`/chat/${id}/mensaje/`, { reintentar: msgId }, { signal })
export const detenerBruce          = (id) => post(`/chat/${id}/detener/`)
export const deshacerEntrenoBruce  = (msgId, indice) => post(`/chat/mensajes/${msgId}/deshacer-entreno/`, { indice })
export const valorarMensajeBruce   = (id, valor) => post(`/chat/mensajes/${id}/valorar/`, { valor })
export const getMemoriasBruce      = ()          => get('/bruce/memorias/')
export const borrarMemoriaBruce    = (id)        => del_(`/bruce/memorias/${id}/`)
// sesionDeHoy ya existe en tu api.js
export const getHistorialEjercicios = () => get('/ejercicios/historial/')

// ── Rutinas (paquetes) y la semana que las asigna ────────────────────────
export const getRutinas       = ()         => get('/rutinas/')
export const crearRutina      = (data)     => post('/rutinas/', data)
export const editarRutina     = (id, data) => patch(`/rutinas/${id}/`, data)
export const eliminarRutina   = (id)       => del_(`/rutinas/${id}/`)
export const asignarSemana    = (semana)   => put('/rutinas/semana/', { semana })

// ── Logros ───────────────────────────────────────────────────────────────
export const getLogros           = () => get('/logros/')
export const marcarLogrosVistos  = () => post('/logros/vistos/', {})

// ── Plan del día (Bruce) ─────────────────────────────────────────────────
export const getPlan             = (fecha)         => get(`/plan/?fecha=${fecha}`)
export const generarPlan         = (fecha)         => post('/plan/', { fecha })
export const cambiarComidaPlan   = (fecha, indice) => post('/plan/cambiar/', { fecha, indice })
export const deshacerComidaPlan  = (fecha, indice) => post('/plan/deshacer/', { fecha, indice })
export const registrarComidaPlan =(fecha, indice, ajuste) => post('/plan/registrar/', { fecha, indice, ajuste })
export const fotoComidaPlan      = (fecha, indice, imagen) => post('/plan/foto/', { fecha, indice, imagen })

// ── Notificaciones ───────────────────────────────────────────────────────
export const registrarPush        = (sub)      => post('/push/subscribe/', sub)
export const quitarPush           = (endpoint) => del_(`/push/unsubscribe/`, { endpoint })
export const estadoPush           = (endpoint) => get(`/push/estado/?endpoint=${encodeURIComponent(endpoint)}`)
export const getAjustesNotif      = ()         => get('/notificaciones/ajustes/')
export const guardarAjustesNotif  = (datos)    => patch('/notificaciones/ajustes/', datos)
export const probarNotificacion   = ()         => post('/notificaciones/prueba/', {})

// ── Ejercicios personalizados del pool ───────────────────────────────────
// Biblioteca de ejercicios (la base + los propios; todo editable)
export const getEjercicios     = ()         => get('/ejercicios/')
export const crearEjercicio    = (data)     => post('/ejercicios/', data)
export const editarEjercicio   = (id, data) => patch(`/ejercicios/${id}/`, data)
export const eliminarEjercicio = (id)       => del_(`/ejercicios/${id}/`)
// ?v=2: antes se guardaba un día sin preguntar (max-age); con otra dirección
// nadie se queda con esa copia vieja
export const getCatalogo       = ()         => get('/ejercicios/catalogo/?v=2')
export const getTecnica        = ()         => get('/ejercicios/tecnica/')
export const detectarMusculos  = (nombre)   => post('/ejercicios/musculos/', { nombre })
export const generarRutina     = (datos)    => post('/rutinas/generar/', datos)

// ── Agua ──────────────────────────────────────────────────────────────────────
export const getAgua       = (fecha) => get(`/agua/?fecha=${fecha}`)
export const registrarAgua = (data)  => post('/agua/', data)
export const eliminarAgua  = (id)    => del_(`/agua/${id}/`)
// ── Amigos ────────────────────────────────────────────────────────────────────
export const getAmigos          = ()          => get('/amigos/')
export const agregarAmigo       = (codigo)    => post('/amigos/agregar/', { codigo })
export const nuevoCodigoAmigo   = ()          => post('/amigos/codigo/', {})
export const guardarCompartir   = (datos)     => patch('/amigos/compartir/', datos)
export const getPerfilAmigo     = (id)        => get(`/amigos/${id}/`)
export const aceptarAmigo       = (id)        => post(`/amigos/${id}/aceptar/`, {})
export const quitarAmigo        = (id)        => del_(`/amigos/${id}/`)
export const bloquearAmigo      = (id)        => post(`/amigos/${id}/bloquear/`, {})
export const desbloquearAmigo   = (id)        => del_(`/amigos/bloqueos/${id}/`)
export const chocarPunos        = (id)        => post(`/amigos/${id}/choque/`, {})
export const getAmigosPendientes = ()         => get('/amigos/pendientes/')
