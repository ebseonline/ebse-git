import { useEffect, useRef, type ReactNode } from 'react'

interface AlertProps {
  tone?: 'error' | 'success' | 'info' | 'warning'
  children: ReactNode
}

export function Alert({ tone = 'info', children }: AlertProps) {
  const element = useRef<HTMLDivElement>(null)

  // A form's result ("Saved", an error) appears at its top, often off-screen from the button.
  useEffect(() => {
    if ((tone === 'error' || tone === 'success') && element.current?.closest('form')) {
      element.current.scrollIntoView({ block: 'nearest' })
    }
  }, [tone])

  return (
    <div ref={element} className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
