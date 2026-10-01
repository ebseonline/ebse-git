import type { ReactNode } from 'react'

interface AlertProps {
  tone?: 'error' | 'success' | 'info' | 'warning'
  children: ReactNode
}

export function Alert({ tone = 'info', children }: AlertProps) {
  return (
    <div className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
