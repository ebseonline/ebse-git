import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { PageLoader } from '../components/PageLoader'
import { useAuth } from '../hooks/useAuth'
import { verifyEmail } from '../services/auth'
import { parseApiError } from '../services/errors'

type State = { kind: 'verifying' } | { kind: 'done' } | { kind: 'failed'; message: string }

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const { status, refreshUser } = useAuth()
  const [state, setState] = useState<State>(
    token ? { kind: 'verifying' } : { kind: 'failed', message: 'This verification link is incomplete.' },
  )
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true
    verifyEmail(token)
      .then(() => setState({ kind: 'done' }))
      .catch((error) => setState({ kind: 'failed', message: parseApiError(error).message }))
  }, [token])

  // Once verified, update the logged-in user so the banner and guards react immediately.
  useEffect(() => {
    if (state.kind === 'done' && status === 'authenticated') {
      refreshUser().catch(() => {})
    }
  }, [state.kind, status, refreshUser])

  if (state.kind === 'verifying') return <PageLoader />

  return (
    <section className="panel narrow">
      <h1>Email verification</h1>
      {state.kind === 'done' ? (
        <>
          <Alert tone="success">Your email address is verified. Thank you!</Alert>
          <p>
            <Link to={status === 'authenticated' ? '/become-creator' : '/login'} className="button">
              {status === 'authenticated' ? 'Become a Creator' : 'Log in'}
            </Link>
          </p>
        </>
      ) : (
        <>
          <Alert tone="error">{state.message}</Alert>
          <p className="muted">
            Log in and use “Resend email” in the banner at the top of the page to get a new link.
          </p>
        </>
      )}
    </section>
  )
}
