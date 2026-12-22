// Cantidad de un alimento: botones − y +, atajos y número que se puede escribir,
// en porciones o (si se sabe cuánto pesa una) en gramos.
//
// Los números no se animan: son datos que se leen mientras se toca muchas veces.
// Lo que responde es el botón al presionarlo.
import { useEffect, useRef, useState } from 'react'
import { IconMinus, IconPlus } from '@tabler/icons-react'
import Segmented from './Segmented'
import { haptic } from '../lib/motion'
import { aNumero, limpiarNumero } from '../lib/numeros'
import { PORCION_MAX, PORCION_MIN, fmtPorcion, siguientePaso } from '../lib/cantidad'

const ATAJOS = [0.5, 1, 1.5, 2, 3]
const PASO = 0.25

// Botón que repite mientras se mantiene presionado, como el stepper de iOS
export function BotonPaso({ onPaso, disabled, children, ...props }) {
  const timer = useRef(0)
  const repetido = useRef(false)
  const accion = useRef(onPaso)
  useEffect(() => { accion.current = onPaso })

  const parar = () => clearTimeout(timer.current)
  useEffect(() => { if (disabled) { clearTimeout(timer.current); repetido.current = false } }, [disabled])
  useEffect(() => () => clearTimeout(timer.current), [])

  const repetir = () => {
    repetido.current = true
    accion.current()
    timer.current = setTimeout(repetir, 110)
  }

  return (
    <button
      type='button'
      disabled={disabled}
      onPointerDown={(e) => {
        if (e.button !== 0) return
        repetido.current = false
        parar()
        timer.current = setTimeout(repetir, 420)
      }}
      onPointerUp={parar}
      onPointerLeave={parar}
      onPointerCancel={parar}
      onClick={() => {
        // El click que llega al soltar después de repetir no cuenta como otro paso
        if (repetido.current) { repetido.current = false; return }
        onPaso()
      }}
      {...props}
    >
      {children}
    </button>
  )
}

const redondear = (n) => Math.round(n * 100) / 100

// peso: { cantidad, unidad } de una porción, o null. onCambio recibe las porciones
// (con 2 decimales, como las guarda el servidor) o null si lo escrito no sirve.
export default function Cantidad({ peso, porciones, onCambio }) {
  const [modo, setModo] = useState('porciones')
  const [gramos, setGramos] = useState(0)
  const [texto, setTexto] = useState(null)   // lo que se está escribiendo; null = no se edita
  const porPeso = modo === 'peso' && !!peso
  const unidad = peso?.unidad ?? 'g'

  const valor = porPeso ? gramos : porciones
  const paso = !porPeso ? PASO : peso.cantidad >= 60 ? 10 : peso.cantidad >= 20 ? 5 : 1
  const min = porPeso ? Math.max(1, Math.ceil(peso.cantidad * PORCION_MIN)) : PASO
  const max = porPeso ? Math.floor(peso.cantidad * PORCION_MAX) : PORCION_MAX

  const poner = (n) => {
    if (porPeso) setGramos(n)
    const p = n == null ? null : redondear(porPeso ? n / peso.cantidad : n)
    onCambio(p != null && p >= PORCION_MIN && p <= PORCION_MAX ? p : null)
  }
  const mover = (sentido) => {
    haptic(4)
    setTexto(null)
    poner(siguientePaso(valor ?? 0, paso, sentido, min, max))
  }
  const cambiarModo = (nuevo) => {
    if (nuevo === modo) return
    haptic(4)
    const p = porciones ?? 1
    setTexto(null)
    setModo(nuevo)
    onCambio(p)
    if (nuevo === 'peso') setGramos(Math.round(p * peso.cantidad))
  }

  const mostrado = texto ?? (valor == null ? '' : String(valor))
  const invalido = porciones == null
  const equivale = invalido
    ? (porPeso ? `Entre ${min} y ${max} ${unidad}` : `Entre ${PORCION_MIN} y ${PORCION_MAX} porciones`)
    : porPeso
      ? `${fmtPorcion(porciones)} ${porciones === 1 ? 'porción' : 'porciones'}`
      : `${porciones === 1 ? 'porción' : 'porciones'}${peso ? ` · ${Math.round(porciones * peso.cantidad)} ${unidad}` : ''}`

  return (
    <div>
      {peso && (
        <Segmented
          label='Cómo medir la cantidad'
          value={modo}
          onChange={cambiarModo}
          options={[{ id: 'porciones', label: 'Porciones' }, { id: 'peso', label: unidad === 'ml' ? 'Mililitros' : 'Gramos' }]}
          style={{ marginBottom: '24px' }}
        />
      )}

      <div className='nf-cantidad'>
        <BotonPaso className='nf-paso' onPaso={() => mover(-1)} disabled={valor != null && valor <= min} aria-label='Menos'>
          <IconMinus size={24} stroke={2.2} />
        </BotonPaso>
        <label className='nf-cantidad-valor'>
          <input
            className='nf-num'
            type='text'
            inputMode={porPeso ? 'numeric' : 'decimal'}
            enterKeyHint='done'
            autoComplete='off'
            aria-label={porPeso ? `Cantidad en ${unidad === 'ml' ? 'mililitros' : 'gramos'}` : 'Porciones'}
            aria-invalid={invalido}
            value={mostrado}
            style={{ width: `${Math.max(1, mostrado.replace('.', '').length) + (mostrado.includes('.') ? 0.5 : 0) + 0.1}ch` }}
            onFocus={(e) => { setTexto(mostrado); e.target.select() }}
            onChange={(e) => {
              const t = limpiarNumero(e.target.value, porPeso ? 0 : 2)
              setTexto(t)
              poner(aNumero(t))
            }}
            onBlur={() => {
              setTexto(null)
              if (invalido) poner(porPeso ? Math.round(peso.cantidad) : 1)   // vacío o fuera de rango: vuelve a una porción
            }}
            onKeyDown={(e) => { if (e.key === 'Enter') e.target.blur() }}
          />
          <span aria-hidden='true'>{porPeso ? unidad : '×'}</span>
        </label>
        <BotonPaso className='nf-paso' onPaso={() => mover(1)} disabled={valor != null && valor >= max} aria-label='Más'>
          <IconPlus size={24} stroke={2.2} />
        </BotonPaso>
      </div>
      <p className='nf-footnote nf-num' aria-live='polite' style={{ textAlign: 'center', marginTop: '6px', color: invalido ? 'var(--orange)' : 'var(--label-2)' }}>
        {equivale}
      </p>

      <div role='group' aria-label='Cantidades rápidas' className='nf-atajos'>
        {ATAJOS.map(n => {
          const v = porPeso ? Math.round(n * peso.cantidad) : n
          return (
            <button
              key={n}
              type='button'
              className='nf-chip nf-num'
              aria-pressed={valor === v}
              aria-label={porPeso ? `${v} ${unidad}` : `${n} ${n === 1 ? 'porción' : 'porciones'}`}
              onClick={() => { haptic(4); setTexto(null); poner(v) }}
            >
              {porPeso ? v : `${fmtPorcion(n)}×`}
            </button>
          )
        })}
      </div>
    </div>
  )
}
