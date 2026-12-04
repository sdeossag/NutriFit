// Demostración animada de un ejercicio con el cuerpo anatómico: de lado (el
// cuerpo dibujado para NutriFit) o de frente/espaldas (los trazos MIT con los
// brazos sueltos). Los músculos que trabaja se pintan en verde, igual que en el
// mapa muscular.
//
// Se carga aparte (React.lazy desde la ficha). La animación corre con
// requestAnimationFrame cambiando solo atributos transform, se pausa cuando no
// se ve y, con "reducir movimiento", muestra el inicio y el final quietos.
import { memo, useEffect, useId, useMemo, useRef, useState } from 'react'
import { AIRE, BORDE, DE_PIEL, HOMBRE, MUJER, SURCO, aMundo, cajaPose, curva, posar } from '../lib/animacion/lado'
import { armar, posarFrente } from '../lib/animacion/frente'
import { enFase } from '../lib/animacion/ejercicios'
import { MUSCULOS_PARTE, piezasDe, recortes, useTrazos } from '../lib/cuerpo/partes'
import { prefersReducedMotion } from '../lib/motion'

// Los mismos tonos del mapa muscular, pero opacos (sobre --surface-1) para que
// un brazo tape lo que tiene detrás.
const FONDO = 'var(--surface-1)'
const MUSCULO = 'rgb(48, 48, 51)'
const PIEL = 'rgb(36, 36, 39)'
const PELO = 'rgb(55, 55, 58)'
const CONTORNO = 'rgb(56, 56, 60)'
const PESA = 'rgb(100, 100, 106)'
const EQUIPO = 'rgb(42, 42, 46)'
const DISCO = 128          // radio del disco de una barra (45 cm para alguien de 1,75 m)
const ALIAS_LADO = { braquial: 'biceps' }   // el braquial trabaja con el bíceps

const muestras = [0, 0.2, 0.4, 0.6, 0.8, 1]
const unir = (a, b) => ({ x1: Math.min(a.x1, b.x1), y1: Math.min(a.y1, b.y1), x2: Math.max(a.x2, b.x2), y2: Math.max(a.y2, b.y2) })
const crecer = (c, [x, y], r) => unir(c, { x1: x - r, y1: y - r, x2: x + r, y2: y + r })
const aViewBox = (c, margen = 30) => [c.x1 - margen, c.y1 - margen, c.x2 - c.x1 + 2 * margen, c.y2 - c.y1 + 2 * margen].map((n) => Math.round(n)).join(' ')

// Corre el ciclo mientras la figura se ve. aplicar(p) mueve los trazos.
function useCiclo(ref, ritmo, aplicar, quieto) {
  const [texto, setTexto] = useState(ritmo[0][1])
  useEffect(() => {
    if (quieto != null) return
    let id = 0, inicio = performance.now(), pausado = 0, ultimo = ''
    const cuadro = (ahora) => {
      const [p, t] = enFase(ritmo, (ahora - inicio) / 1000)
      aplicar(p)
      if (t !== ultimo) { ultimo = t; setTexto(t) }
      id = requestAnimationFrame(cuadro)
    }
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting && !id) {
        inicio += performance.now() - pausado   // sigue donde iba
        id = requestAnimationFrame(cuadro)
      } else if (!e.isIntersecting && id) {
        cancelAnimationFrame(id)
        id = 0
        pausado = performance.now()
      }
    })
    pausado = performance.now()
    io.observe(ref.current)
    return () => { io.disconnect(); cancelAnimationFrame(id) }
  }, [ref, ritmo, aplicar, quieto])
  return quieto != null ? null : texto
}

// ── Pesas y equipo ──
function PesaLado({ tipo }) {
  if (tipo === 'barra') {
    return (
      <g>
        <circle r={DISCO} fill={PESA} fillOpacity={0.12} stroke={PESA} strokeWidth={6} />
        <circle r={DISCO - 30} fill='none' stroke={PESA} strokeOpacity={0.5} strokeWidth={3} />
        <circle r={16} fill={PESA} />
      </g>
    )
  }
  if (tipo === 'vertical') {
    return (
      <g fill={PESA}>
        <rect x={-30} y={-58} width={60} height={22} rx={8} />
        <rect x={-7} y={-40} width={14} height={80} rx={6} />
        <rect x={-30} y={36} width={60} height={22} rx={8} />
      </g>
    )
  }
  if (tipo === 'agarre') return <rect x={-30} y={-8} width={60} height={16} rx={8} fill={PESA} />
  if (tipo === 'kettlebell') {
    return (
      <g fill={PESA}>
        <path d='M -24 -6 C -24 -40 24 -40 24 -6' fill='none' stroke={PESA} strokeWidth={10} strokeLinecap='round' />
        <circle cy={30} r={38} />
      </g>
    )
  }
  if (tipo === 'mango') return <g><circle r={22} fill={PESA} /><circle r={8} fill={FONDO} /></g>
  if (tipo === 'rueda') return <g><circle r={56} fill={EQUIPO} stroke={PESA} strokeWidth={8} /><circle r={14} fill={PESA} /></g>
  return <g><circle r={30} fill={PESA} /><circle r={11} fill={FONDO} /></g>   // mancuerna, vista de punta
}

// Equipo: en coordenadas del mundo, o de una pieza del cuerpo (`pieza`) para
// que se mueva con ella (el rodillo de la extensión, la plataforma de la prensa)
function Accesorio({ a }) {
  const estilo = { fill: EQUIPO, stroke: CONTORNO, strokeWidth: 3 }
  if (a.tipo === 'banco') {
    const { x1, x2, y } = a
    return (
      <g {...estilo}>
        <rect x={x1 + 50} y={y + 30} width={26} height={1002 - y - 30} rx={6} />
        <rect x={x2 - 80} y={y + 30} width={26} height={1002 - y - 30} rx={6} />
        <rect x={x1} y={y} width={x2 - x1} height={34} rx={12} />
      </g>
    )
  }
  if (a.tipo === 'tabla') {
    // Una tabla acolchada de a a b (respaldo, asiento, atril), con poste opcional al suelo
    const [ax, ay] = a.a, [bx, by] = a.b, g = a.grosor ?? 34
    const largo = Math.hypot(bx - ax, by - ay), giro = (Math.atan2(by - ay, bx - ax) * 180) / Math.PI
    return (
      <g {...estilo}>
        {a.poste && <rect x={a.poste[0] - 13} y={a.poste[1]} width={26} height={(a.suelo ?? 1002) - a.poste[1]} rx={6} />}
        <rect x={0} y={-g / 2} width={largo} height={g} rx={Math.min(12, g / 2)} transform={`translate(${ax} ${ay}) rotate(${giro.toFixed(2)})`} />
      </g>
    )
  }
  if (a.tipo === 'caja') return <rect x={a.x1} y={a.y} width={a.x2 - a.x1} height={(a.suelo ?? 1002) - a.y} rx={10} {...estilo} />
  if (a.tipo === 'rodillo') return <g {...estilo}><circle cx={a.c[0]} cy={a.c[1]} r={a.r ?? 30} /><circle cx={a.c[0]} cy={a.c[1]} r={7} fill={PESA} stroke='none' /></g>
  if (a.tipo === 'barra') return <circle cx={a.c[0]} cy={a.c[1]} r={a.r ?? 16} fill={PESA} />
  return null
}

// Puntos que ocupa un accesorio (para encuadrar), en sus coordenadas
function puntosAccesorio(a) {
  if (a.tipo === 'banco') return [[a.x1, a.y], [a.x2, 1002]]
  if (a.tipo === 'caja') return [[a.x1, a.y], [a.x2, a.suelo ?? 1002]]
  if (a.tipo === 'tabla') return [a.a, a.b, ...(a.poste ? [[a.poste[0], a.suelo ?? 1002]] : [])]
  const r = a.r ?? 30
  return [[a.c[0] - r, a.c[1] - r], [a.c[0] + r, a.c[1] + r]]
}

// ── De lado ──
// Pasada 1: el borde claro de todas las piezas. Pasada 2: cada pieza tapa lo
// de atrás con un surco del color del fondo y pinta su cuerpo encima.
function Pieza({ pz, nombre, verdes, pase, uid, refCola, giro }) {
  if (pase === 'borde') {
    return (
      <g fill='none' stroke={CONTORNO} strokeWidth={2 * (AIRE + BORDE)} strokeLinejoin='round'>
        {pz.formas.map((f, i) => <path key={i} d={curva(f.pts)} />)}
      </g>
    )
  }
  const clip = `${uid}-${nombre}`
  const surco = { stroke: FONDO, strokeWidth: SURCO, strokeLinejoin: 'round' }
  const verde = (clave) => verdes[clave] ?? verdes[ALIAS_LADO[clave]]
  return (
    <g>
      <clipPath id={clip}><path d={curva(pz.formas[0].pts)} /></clipPath>
      {pz.formas.map((f, i) => <path key={'a' + i} d={curva(f.pts)} fill='none' stroke={FONDO} strokeWidth={2 * AIRE} strokeLinejoin='round' />)}
      {pz.formas.map((f, i) => <path key={'f' + i} d={curva(f.pts)} fill={f.piel ? PIEL : MUSCULO} />)}
      <g clipPath={`url(#${clip})`}>
        {pz.piel?.map((pts, i) => <path key={'p' + i} d={curva(pts)} fill={PIEL} {...surco} />)}
        {pz.musculos?.map(([clave, pts], i) => {
          const d = curva(pts)
          const v = verde(clave)
          if (v) return <g key={i}><path d={d} fill={FONDO} {...surco} /><path d={d} fill='var(--green)' fillOpacity={v} /></g>
          return <path key={i} d={d} fill={DE_PIEL.has(clave) ? PIEL : MUSCULO} {...surco} />
        })}
      </g>
      {pz.cola && <path ref={refCola} transform={giro} d={curva(pz.cola.pts)} fill={PELO} {...surco} />}
      {pz.pelo?.map((pts, i) => <path key={'h' + i} d={curva(pts)} fill={PELO} {...surco} />)}
      {pz.oreja && <path d={curva(pz.oreja)} fill={PIEL} {...surco} strokeWidth={SURCO * 0.8} />}
      {pz.lineas?.map((pts, i) => <path key={'l' + i} d={curva(pts, false)} fill='none' stroke={FONDO} strokeWidth={SURCO * 0.8} strokeLinecap='round' />)}
    </g>
  )
}

// La cola de caballo cuelga: gira en el moño lo contrario que el tronco
const giroCola = (piezas, pose) => {
  const c = piezas.tronco.cola
  return c ? `rotate(${(-pose.angulos.tronco * 0.85).toFixed(1)} ${c.pivote[0]} ${c.pivote[1]})` : ''
}

// La pierna de atrás se oscurece un poco: da profundidad sin otro color
const OSCURO = 0.42
const PIERNA = ['pie', 'pierna', 'muslo']
const PIERNA2 = ['pie2', 'pierna2', 'muslo2']
const sinDos = (n) => n.replace('2', '')

function FiguraLado({ animacion, verdes, sexo, quieto, alto, etiqueta }) {
  const piezas = sexo === 'F' ? MUJER : HOMBRE
  const uid = useId().replace(/:/g, '')
  const contenedor = useRef(null)
  // Los nodos que mueve la animación (un objeto estable, no estado)
  const [nodos] = useState(() => ({}))
  const { pesa, polea, cable = 'mano', pesaGiro, accesorios = [], otra } = animacion

  // Orden de pintado: la pierna de atrás, la de adelante, el tronco y el brazo
  const [atras, orden] = useMemo(() => {
    if (!otra) return [[], [...PIERNA, 'tronco', 'brazo', 'antebrazo']]
    const [a, b] = otra.delante ? [PIERNA, PIERNA2] : [PIERNA2, PIERNA]
    return [a, [...a, ...b, 'tronco', 'brazo', 'antebrazo']]
  }, [otra])

  const viewBox = useMemo(() => {
    let c = { x1: Infinity, y1: Infinity, x2: -Infinity, y2: -Infinity }
    for (const p of muestras) {
      const pose = posar(animacion, p)
      c = unir(c, cajaPose(piezas, pose))
      if (pesa) c = crecer(c, pose.mano, pesa === 'barra' ? DISCO + 4 : 60)
      for (const a of accesorios) {
        for (const pt of puntosAccesorio(a)) {
          const [x, y] = a.pieza ? aMundo(pose.marcos[a.pieza], pt) : pt
          c = unir(c, { x1: x, y1: y, x2: x, y2: y })
        }
      }
    }
    if (polea) c = crecer(c, polea, 20)
    // Ni muy angosta ni muy plana: la tarjeta se ve pareja entre ejercicios
    const ancho = c.x2 - c.x1, minimo = (c.y2 - c.y1) * 0.62
    if (ancho < minimo) { c.x1 -= (minimo - ancho) / 2; c.x2 += (minimo - ancho) / 2 }
    return aViewBox(c)
  }, [animacion, piezas, pesa, polea, accesorios])

  const inicial = useMemo(() => posar(animacion, quieto ?? 0), [animacion, quieto])
  const pesaEn = (pose) => `translate(${pose.mano[0].toFixed(1)} ${pose.mano[1].toFixed(1)})` +
    (pesaGiro != null ? ` rotate(${(pose.angulos.antebrazo + pesaGiro).toFixed(1)})` : '')
  const extremo = (pose) => pose[cable] ?? pose.mano

  const aplicar = useMemo(() => (p) => {
    const pose = posar(animacion, p)
    const r = nodos
    for (const k of orden) {
      r[`${k}:borde`]?.setAttribute('transform', pose[k])
      r[`${k}:relleno`]?.setAttribute('transform', pose[k])
      r[`${k}:sombra`]?.setAttribute('transform', pose[k])
    }
    accesorios.forEach((a, i) => { if (a.pieza) r[`acc${i}`]?.setAttribute('transform', pose[a.pieza]) })
    r.cola?.setAttribute('transform', giroCola(piezas, pose))
    r.pesa?.setAttribute('transform', pesaEn(pose))
    if (r.cable) {
      const [x, y] = extremo(pose)
      r.cable.setAttribute('x1', x.toFixed(1))
      r.cable.setAttribute('y1', y.toFixed(1))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [animacion, piezas, orden, accesorios, nodos])

  const texto = useCiclo(contenedor, animacion.ritmo, aplicar, quieto)
  const [vx, , vw] = viewBox.split(' ').map(Number)
  const ref = (clave) => (el) => { nodos[clave] = el }
  const accesorio = (a, i) => (
    <g key={'acc' + i} ref={ref(`acc${i}`)} transform={a.pieza ? inicial[a.pieza] : undefined}><Accesorio a={a} /></g>
  )

  return (
    <div ref={contenedor}>
      <svg viewBox={viewBox} style={{ width: '100%', height: alto, display: 'block' }} role='img' aria-label={etiqueta}>
        <line x1={vx + 24} x2={vx + vw - 24} y1={1005} y2={1005} stroke={CONTORNO} strokeWidth={3} strokeLinecap='round' />
        {accesorios.map((a, i) => (a.delante ? null : accesorio(a, i)))}
        {orden.map((n) => (
          <g key={'b' + n} transform={inicial[n]} ref={ref(`${n}:borde`)}>
            <Pieza pz={piezas[sinDos(n)]} nombre={n} verdes={verdes} pase='borde' uid={uid} />
          </g>
        ))}
        {orden.map((n) => (
          <g key={'r' + n}>
            <g transform={inicial[n]} ref={ref(`${n}:relleno`)}>
              <Pieza pz={piezas[sinDos(n)]} nombre={n} verdes={verdes} pase='relleno' uid={uid}
                refCola={ref('cola')} giro={giroCola(piezas, inicial)} />
            </g>
            {atras.includes(n) && (
              <g transform={inicial[n]} ref={ref(`${n}:sombra`)} fill={FONDO} fillOpacity={OSCURO}>
                {piezas[sinDos(n)].formas.map((f, i) => <path key={i} d={curva(f.pts)} />)}
              </g>
            )}
          </g>
        ))}
        {accesorios.map((a, i) => (a.delante ? accesorio(a, i) : null))}
        {polea && (
          <g>
            <line ref={ref('cable')} x1={extremo(inicial)[0]} y1={extremo(inicial)[1]} x2={polea[0]} y2={polea[1]}
              stroke={PESA} strokeWidth={3} strokeOpacity={0.7} />
            <circle cx={polea[0]} cy={polea[1]} r={18} fill={EQUIPO} stroke={PESA} strokeWidth={4} />
          </g>
        )}
        {pesa && (
          <g ref={ref('pesa')} transform={pesaEn(inicial)}>
            <PesaLado tipo={pesa} />
          </g>
        )}
      </svg>
      {texto != null && <Fase texto={texto} />}
    </div>
  )
}

// ── De frente o de espaldas ──
function relleno(claves, slug, verdes) {
  if (!claves) return { color: slug === 'hair' ? PELO : PIEL }
  const v = Math.max(0, ...claves.map((k) => verdes[k] ?? 0))
  return v ? { color: 'var(--green)', opacidad: v } : { color: MUSCULO }
}

// claves: los músculos que pinta (por defecto, los de su parte). clip: el id
// del recorte cuando el trazo se pinta por mitades (pecho superior y medio…)
function Trazo({ slug, d, verdes, vista, claves = MUSCULOS_PARTE[vista][slug] ?? null, clip }) {
  const { color, opacidad } = relleno(claves, slug, verdes)
  const dibujo = opacidad
    ? <><path d={d} fill={FONDO} /><path d={d} fill={color} fillOpacity={opacidad} /></>
    : <path d={d} fill={color} />
  return clip ? <g clipPath={`url(#${clip})`}>{dibujo}</g> : dibujo
}

function MancuernaFrente({ centro: [x, y] }) {
  return (
    <g fill={PESA}>
      <rect x={x - 62} y={y - 8} width={124} height={16} rx={8} />
      <rect x={x - 84} y={y - 32} width={26} height={64} rx={9} />
      <rect x={x + 58} y={y - 32} width={26} height={64} rx={9} />
    </g>
  )
}

// La barra une las dos manos; los discos se ven de canto
function barraEntre(izq, der) {
  const y = (izq[1] + der[1]) / 2
  return { x1: izq[0] - 110, x2: der[0] + 110, y }
}

function FiguraFrente({ animacion, verdes, sexo, quieto, alto, etiqueta }) {
  const trazos = useTrazos(sexo)
  const vistaNombre = animacion.vista
  const contenedor = useRef(null)
  const refs = useRef({})
  const armado = useMemo(() => (trazos ? armar(trazos[vistaNombre]) : null), [trazos, vistaNombre])
  const uid = useId().replace(/:/g, '')
  const cortes = useMemo(() => (trazos ? Object.entries(recortes(vistaNombre, sexo, trazos[vistaNombre].viewBox)) : []),
    [trazos, vistaNombre, sexo])
  const { pesa, polea, colgado, solo } = animacion

  const poseEn = useMemo(() => (p) => {
    if (!armado) return null
    const A = { hombro: 0, codo: 0, sube: 0, ...animacion.desde }
    const B = { ...A, ...animacion.hasta }
    const pose = posarFrente(armado, Object.fromEntries(Object.keys(A).map((k) => [k, A[k] + (B[k] - A[k]) * p])), solo)
    // Colgado (dominadas): las manos quedan en la barra y el cuerpo sube y baja
    pose.dy = colgado ? (posarFrente(armado, A, solo).manos.izq[1] - pose.manos.izq[1]) : 0
    return pose
  }, [armado, animacion, colgado, solo])

  // Poleas sin barra: arriba de la mano que tira (jalón a una mano) o, en el
  // cruce, en la prolongación del brazo al empezar
  const poleas = useMemo(() => {
    if (!armado || !polea || pesa === 'barra') return null
    const p0 = poseEn(0)
    return Object.fromEntries(['izq', 'der'].filter((l) => !solo || l === solo).map((l) => {
      const [hx, hy] = p0[l + 'Hombro'], [mx, my] = p0.manos[l]
      return [l, polea === 'lados' ? [hx + (mx - hx) * 1.5, hy + (my - hy) * 1.5] : [mx, my - 360]]
    }))
  }, [armado, polea, pesa, solo, poseEn])

  const viewBox = useMemo(() => {
    if (!armado) return null
    const [x, y, w, h] = trazos[vistaNombre].viewBox.split(' ').map(Number)
    let c = { x1: x, y1: y, x2: x + w, y2: y + h }
    for (const p of muestras) {
      const pose = poseEn(p)
      c = unir(c, { x1: x, y1: y + pose.dy, x2: x + w, y2: y + h + pose.dy })
      for (const m of Object.values(pose.manos)) c = crecer(c, [m[0], m[1] + pose.dy], pesa === 'barra' ? 90 : 70)
      if (pesa === 'barra') {
        const b = barraEntre(pose.manos.izq, pose.manos.der)
        c = unir(c, { x1: b.x1 - 20, y1: b.y + pose.dy - 80, x2: b.x2 + 20, y2: b.y + pose.dy + 80 })
      }
    }
    if (polea && pesa === 'barra') c.y1 -= 120
    for (const pt of Object.values(poleas ?? {})) c = crecer(c, pt, 24)
    return aViewBox(c, 20)
  }, [armado, trazos, vistaNombre, poseEn, pesa, polea, poleas])

  const aplicar = useMemo(() => (p) => {
    const pose = poseEn(p)
    if (!pose) return
    const r = refs.current
    r.cuerpo?.setAttribute('transform', `translate(0 ${pose.dy.toFixed(1)})`)
    for (const lado of ['izq', 'der']) {
      r[lado + 'Brazo']?.setAttribute('transform', pose[lado + 'Brazo'])
      r[lado + 'Antebrazo']?.setAttribute('transform', pose[lado + 'Antebrazo'])
      r[lado + 'Deltoide']?.setAttribute('transform', pose[lado + 'Deltoide'])
      if (r[lado + 'Cable']) {
        r[lado + 'Cable'].setAttribute('x2', pose.manos[lado][0].toFixed(1))
        r[lado + 'Cable'].setAttribute('y2', (pose.manos[lado][1] + pose.dy).toFixed(1))
      }
    }
    if (r.barra) {
      const b = barraEntre(pose.manos.izq, pose.manos.der)
      r.barra.setAttribute('transform', `translate(0 ${(b.y + pose.dy).toFixed(1)})`)
      r.barraLinea.setAttribute('x1', b.x1.toFixed(1))
      r.barraLinea.setAttribute('x2', b.x2.toFixed(1))
      r.discoIzq?.setAttribute('x', (b.x1 - 6).toFixed(1))
      r.discoDer?.setAttribute('x', (b.x2 - 20).toFixed(1))
      r.cable?.setAttribute('x1', ((b.x1 + b.x2) / 2).toFixed(1))
      r.cable?.setAttribute('x2', ((b.x1 + b.x2) / 2).toFixed(1))
    }
  }, [poseEn])

  const texto = useCiclo(contenedor, animacion.ritmo, aplicar, armado ? quieto : 0)

  if (!armado) return <div ref={contenedor} style={{ height: alto }} aria-hidden='true' />
  const inicial = poseEn(quieto ?? 0)
  const barra = pesa === 'barra' ? barraEntre(inicial.manos.izq, inicial.manos.der) : null
  const vy = Number(viewBox.split(' ')[1])
  return (
    <div ref={contenedor}>
      <svg viewBox={viewBox} style={{ width: '100%', height: alto, display: 'block' }} role='img' aria-label={etiqueta}>
        {barra && polea && (
          <line ref={(el) => { refs.current.cable = el }} x1={(barra.x1 + barra.x2) / 2} x2={(barra.x1 + barra.x2) / 2}
            y1={vy} y2={barra.y} stroke={PESA} strokeWidth={4} strokeOpacity={0.7} />
        )}
        {poleas && Object.entries(poleas).map(([lado, [px, py]]) => (
          <g key={lado}>
            <line ref={(el) => { refs.current[lado + 'Cable'] = el }} x1={px} y1={py}
              x2={inicial.manos[lado][0]} y2={inicial.manos[lado][1] + inicial.dy} stroke={PESA} strokeWidth={4} strokeOpacity={0.7} />
            <circle cx={px} cy={py} r={20} fill={EQUIPO} stroke={PESA} strokeWidth={4} />
          </g>
        ))}
        {barra && colgado && (
          <line x1={barra.x1 - 40} x2={barra.x2 + 40} y1={barra.y} y2={barra.y} stroke={EQUIPO} strokeWidth={18} strokeLinecap='round' />
        )}
        <g ref={(el) => { refs.current.cuerpo = el }} transform={`translate(0 ${inicial.dy.toFixed(1)})`}>
          <defs>
            {cortes.flatMap(([parte, mitades]) => Object.entries(mitades).map(([mitad, d]) => (
              <clipPath key={parte + mitad} id={`${uid}${parte}-${mitad}`}><path d={d} /></clipPath>
            )))}
          </defs>
          {armado.quietas.flatMap(({ slug, d, i }, n) => piezasDe(vistaNombre, sexo, slug, i).map((p, k) => (
            <Trazo key={`${n}-${k}`} slug={slug} d={d} verdes={verdes} vista={vistaNombre}
              claves={p.claves} clip={p.corte ? `${uid}${slug}-${p.corte}` : null} />
          )))}
          {['izq', 'der'].map((lado) => {
            const a = armado.lados[lado]
            const pintar = (items) => items.map((it, i) => <Trazo key={it.slug + i} slug={it.slug} d={it.d} verdes={verdes} vista={vistaNombre} />)
            return (
              <g key={lado}>
                <g ref={(el) => { refs.current[lado + 'Brazo'] = el }} transform={inicial[lado + 'Brazo']}>
                  {pintar(a.arriba)}
                  <g ref={(el) => { refs.current[lado + 'Antebrazo'] = el }} transform={inicial[lado + 'Antebrazo']}>
                    {pintar(a.abajo.filter((i) => i.slug !== 'hands'))}
                    {pesa === 'mancuerna' && (!solo || solo === lado) && <MancuernaFrente centro={a.mano} />}
                    {pesa === 'agarre' && (!solo || solo === lado) && <rect x={a.mano[0] - 30} y={a.mano[1] - 9} width={60} height={18} rx={9} fill={PESA} />}
                    {pintar(a.abajo.filter((i) => i.slug === 'hands'))}
                  </g>
                </g>
                <g ref={(el) => { refs.current[lado + 'Deltoide'] = el }} transform={inicial[lado + 'Deltoide']}>{pintar(a.deltoide)}</g>
              </g>
            )
          })}
        </g>
        {barra && !colgado && (
          <g ref={(el) => { refs.current.barra = el }} transform={`translate(0 ${barra.y + inicial.dy})`}>
            <line ref={(el) => { refs.current.barraLinea = el }} x1={barra.x1} x2={barra.x2} y1={0} y2={0} stroke={PESA} strokeWidth={12} strokeLinecap='round' />
            {!polea && <>   {/* la barra del jalón no lleva discos */}
              <rect ref={(el) => { refs.current.discoIzq = el }} x={barra.x1 - 6} y={-75} width={26} height={150} rx={8} fill={PESA} fillOpacity={0.35} stroke={PESA} strokeWidth={4} />
              <rect ref={(el) => { refs.current.discoDer = el }} x={barra.x2 - 20} y={-75} width={26} height={150} rx={8} fill={PESA} fillOpacity={0.35} stroke={PESA} strokeWidth={4} />
            </>}
          </g>
        )}
      </svg>
      {texto != null && <Fase texto={texto} />}
    </div>
  )
}

function Fase({ texto }) {
  return <p className='nf-footnote' aria-hidden='true' style={{ textAlign: 'center', marginTop: '8px', minHeight: '18px' }}>{texto}</p>
}

/**
 * animacion: de lib/animacion/ejercicios.js. verdes: { musculo: opacidad }.
 * sexo: 'F' para el cuerpo de mujer.
 */
function AnimacionEjercicio({ animacion, verdes, sexo, alto = 240, nombre = '', quieto }) {
  const [quieta] = useState(prefersReducedMotion)
  const Figura = animacion.vista === 'lado' ? FiguraLado : FiguraFrente
  const comun = { animacion, verdes, sexo }
  if (quieto != null) return <Figura {...comun} quieto={quieto} alto={alto} etiqueta={nombre} />
  if (quieta) {
    return (
      <div style={{ display: 'flex', gap: '8px' }}>
        {[[0, 'Inicio'], [1, 'Final']].map(([p, t]) => (
          <figure key={t} style={{ flex: 1, minWidth: 0, margin: 0 }}>
            <Figura {...comun} quieto={p} alto={alto * 0.8} etiqueta={`${nombre}: ${t.toLowerCase()} del movimiento`} />
            <figcaption className='nf-footnote' style={{ textAlign: 'center', marginTop: '6px' }}>{t}</figcaption>
          </figure>
        ))}
      </div>
    )
  }
  return <Figura {...comun} alto={alto} etiqueta={`Demostración de ${nombre}`} />
}

export default memo(AnimacionEjercicio)
