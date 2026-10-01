import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { useSubmit } from '../hooks/useSubmit'
import { confirmPasswordReset } from '../services/auth'

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const uid = params.get('uid')
  const token = params.get('token')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [mismatch, setMismatch] = useState(false)
  const [done, setDone] = useState(false)
  const { submitting, error, run } = useSubmit()

  if (!uid || !token) {
    return (
      <section className="panel narrow">
        <h1>Reset password</h1>
        <Alert tone="error">This reset link is incomplete.</Alert>
        <p className="form-links">
          <Link to="/forgot-password">Request a new link</Link>
        </p>
      </section>
    )
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (password !== confirm) {
      setMismatch(true)
      return
    }
    setMismatch(false)
    const ok = await run(async () => {
      await confirmPasswordReset(uid, token, password)
      return true
    })
    if (ok) setDone(true)
  }

  return (
    <section className="panel narrow">
      <h1>Choose a new password</h1>
      {done ? (
        <>
          <Alert tone="success">Your password has been changed. You've been signed out everywhere.</Alert>
          <p>
            <Link to="/login" className="button">
              Log in
            </Link>
          </p>
        </>
      ) : (
        <form onSubmit={handleSubmit} noValidate>
          {error && !error.fieldErrors.new_password && (
            <Alert tone="error">
              {error.message} {error.code === 'invalid_token' && <Link to="/forgot-password">Request a new link</Link>}
            </Alert>
          )}
          <FormField
            label="New password"
            name="new_password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={error?.fieldErrors.new_password}
            required
          />
          <FormField
            label="Confirm new password"
            name="confirm_password"
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            error={mismatch ? 'Passwords do not match.' : undefined}
            required
          />
          <button type="submit" className="button button-block" disabled={submitting}>
            {submitting ? 'Saving…' : 'Set new password'}
          </button>
        </form>
      )}
    </section>
  )
}
