import { useState, type ChangeEvent, type FormEvent } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { safeNext } from '../utils/navigation'

const EMPTY = {
  username: '',
  email: '',
  first_name: '',
  last_name: '',
  phone: '',
  password: '',
  confirm_password: '',
}

export function RegisterPage() {
  const { register, status } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const [form, setForm] = useState(EMPTY)
  const [mismatch, setMismatch] = useState(false)
  const { submitting, error, run } = useSubmit()

  if (status === 'authenticated') return <Navigate to={next} replace />

  const update = (event: ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (form.password !== form.confirm_password) {
      setMismatch(true)
      return
    }
    setMismatch(false)
    const user = await run(() =>
      register({
        username: form.username,
        email: form.email,
        first_name: form.first_name,
        last_name: form.last_name,
        password: form.password,
        ...(form.phone ? { phone: form.phone } : {}),
      }),
    )
    if (user) navigate(next, { replace: true })
  }

  const fieldError = (name: string) => error?.fieldErrors[name]

  return (
    <section className="panel narrow">
      <h1>Create your EBSE account</h1>
      <p className="muted">One account to buy as a customer and, whenever you like, sell as a creator.</p>
      {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}
      <form onSubmit={handleSubmit} noValidate>
        <div className="field-row">
          <FormField label="First name" name="first_name" autoComplete="given-name" value={form.first_name} onChange={update} error={fieldError('first_name')} required />
          <FormField label="Last name" name="last_name" autoComplete="family-name" value={form.last_name} onChange={update} error={fieldError('last_name')} required />
        </div>
        <FormField
          label="Username"
          name="username"
          autoComplete="username"
          value={form.username}
          onChange={update}
          error={fieldError('username')}
          hint="3–30 characters: letters, numbers, dots, underscores or hyphens."
          required
        />
        <FormField label="Email" name="email" type="email" autoComplete="email" value={form.email} onChange={update} error={fieldError('email')} required />
        <FormField
          label="Phone (optional)"
          name="phone"
          type="tel"
          autoComplete="tel"
          value={form.phone}
          onChange={update}
          error={fieldError('phone')}
        />
        <FormField
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={update}
          error={fieldError('password')}
          hint="At least 8 characters. Avoid common passwords and your name."
          required
        />
        <FormField
          label="Confirm password"
          name="confirm_password"
          type="password"
          autoComplete="new-password"
          value={form.confirm_password}
          onChange={update}
          error={mismatch ? 'Passwords do not match.' : undefined}
          required
        />
        <button type="submit" className="button button-block" disabled={submitting}>
          {submitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>
      <p className="form-links">
        <span>
          Already have an account? <Link to="/login">Log in</Link>
        </span>
      </p>
    </section>
  )
}
