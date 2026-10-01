import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { useSubmit } from '../hooks/useSubmit'
import { requestPasswordReset } from '../services/auth'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const { submitting, error, run } = useSubmit()

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const ok = await run(async () => {
      await requestPasswordReset(email)
      return true
    })
    if (ok) setSent(true)
  }

  return (
    <section className="panel narrow">
      <h1>Forgot your password?</h1>
      {sent ? (
        <Alert tone="success">
          If an EBSE account uses <strong>{email}</strong>, we've sent a link to reset the password. The link is
          valid for a limited time.
        </Alert>
      ) : (
        <form onSubmit={handleSubmit} noValidate>
          <p className="muted">Enter your account email and we'll send you a reset link.</p>
          {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}
          <FormField
            label="Email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            error={error?.fieldErrors.email}
            required
          />
          <button type="submit" className="button button-block" disabled={submitting}>
            {submitting ? 'Sending…' : 'Send reset link'}
          </button>
        </form>
      )}
      <p className="form-links">
        <Link to="/login">Back to log in</Link>
      </p>
    </section>
  )
}
