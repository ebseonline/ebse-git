import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { safeNext } from '../utils/navigation'

export function LoginPage() {
  const { login, status, sessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const expired = sessionExpired || Boolean((location.state as { expired?: boolean } | null)?.expired)

  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const { submitting, error, run } = useSubmit()

  if (status === 'authenticated') return <Navigate to={next} replace />

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const user = await run(() => login(identifier, password))
    if (user) navigate(next, { replace: true })
  }

  return (
    <section className="panel narrow">
      <h1>Log in</h1>
      {expired && !error && <Alert tone="info">Your session expired. Please log in again.</Alert>}
      {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}
      <form onSubmit={handleSubmit} noValidate>
        <FormField
          label="Username or email"
          name="identifier"
          autoComplete="username"
          value={identifier}
          onChange={(e) => setIdentifier(e.target.value)}
          error={error?.fieldErrors.identifier}
          required
        />
        <FormField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={error?.fieldErrors.password}
          required
        />
        <button type="submit" className="button button-block" disabled={submitting}>
          {submitting ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="form-links">
        <Link to="/forgot-password">Forgot your password?</Link>
        <span>
          New to EBSE? <Link to={`/register${next !== '/' ? `?next=${encodeURIComponent(next)}` : ''}`}>Sign up</Link>
        </span>
      </p>
    </section>
  )
}
