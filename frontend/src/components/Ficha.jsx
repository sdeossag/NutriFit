// La ficha de un ejercicio: dentro de una página (biblioteca) o en su propia
// hoja (chat con Bruce). El contenido llega aparte (lib/ficha.js).
import Sheet, { SheetHeader } from './Sheet'
import { useModuloFicha } from '../lib/ficha'

export function EsqueletoFicha() {
  return (
    <div aria-busy='true' aria-label='Cargando la ficha'>
      <div className='nf-skeleton' style={{ height: '280px', borderRadius: 'var(--r-lg)' }} />
      <div className='nf-skeleton' style={{ height: '26px', width: '60%', borderRadius: '8px', marginTop: '18px' }} />
      <div className='nf-skeleton' style={{ height: '160px', borderRadius: 'var(--r-lg)', marginTop: '22px' }} />
    </div>
  )
}

/** { id, nombre, musculos, sexo }: ver FichaEjercicio. */
export function Ficha(props) {
  const { Ficha: Contenido, fallo } = useModuloFicha()
  if (fallo) {
    return (
      <div className='nf-card' style={{ padding: '24px 16px', textAlign: 'center' }}>
        <p className='nf-headline' style={{ marginBottom: '4px' }}>No se pudo abrir la ficha</p>
        <p className='nf-footnote'>Revisa tu conexión e inténtalo de nuevo.</p>
      </div>
    )
  }
  if (!Contenido) return <EsqueletoFicha />
  return <Contenido {...props} />
}

/** La ficha en su propia hoja (desde el chat con Bruce). */
export function FichaSheet({ open, onClose, ...ficha }) {
  return (
    <Sheet
      open={open}
      onClose={onClose}
      large
      label={`Cómo se hace: ${ficha.nombre}`}
      header={<SheetHeader title='' right={<button className='nf-btn nf-btn--plain' onClick={onClose}>Listo</button>} />}
    >
      <div style={{ padding: '0 16px calc(var(--safe-bottom) + 32px)' }}>
        <Ficha {...ficha} />
      </div>
    </Sheet>
  )
}
