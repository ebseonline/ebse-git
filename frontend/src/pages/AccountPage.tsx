import { useState, type ChangeEvent, type FormEvent } from 'react'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { changePassword, updateMe } from '../services/auth'
import type { User } from '../types/auth'

function ProfileForm({ user }: { user: User }) {
  const { setUser } = useAuth()
  const [form, setForm] = useState({
    first_name: user.first_name,
    last_name: user.last_name,
    phone: user.phone ?? '',
  })
  const [saved, setSaved] = useState(false)
  const { submitting, error, run } = useSubmit()

  const update = (event: ChangeEvent<HTMLInputElement>) => {
    setSaved(false)
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const updated = await run(() => updateMe({ ...form, phone: form.phone || null }))
    if (updated) {
      setUser(updated)
      setSaved(true)
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="card">
      <h2>Profile</h2>
      {saved && <Alert tone="success">Saved.</Alert>}
      {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}
      <dl className="details">
        <div>
          <dt>Username</dt>
          <dd>{user.username}</dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd>
            {user.email}{' '}
            <span className={user.is_email_verified ? 'tag tag-success' : 'tag tag-warning'}>
              {user.is_email_verified ? 'Verified' : 'Not verified'}
            </span>
          </dd>
        </div>
      </dl>
      <div className="field-row">
        <FormField label="First name" name="first_name" value={form.first_name} onChange={update} error={error?.fieldErrors.first_name} required />
        <FormField label="Last name" name="last_name" value={form.last_name} onChange={update} error={error?.fieldErrors.last_name} required />
      </div>
      <FormField label="Phone (optional)" name="phone" type="tel" value={form.phone} onChange={update} error={error?.fieldErrors.phone} />
      <button type="submit" className="button" disabled={submitting}>
        {submitting ? 'Saving…' : 'Save changes'}
      </button>
    </form>
  )
}

function PasswordForm() {
  const { acceptTokens } = useAuth()
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm_password: '' })
  const [mismatch, setMismatch] = useState(false)
  const [changed, setChanged] = useState(false)
  const { submitting, error, run } = useSubmit()

  const update = (event: ChangeEvent<HTMLInputElement>) =>
    setForm((current) => ({ ...current, [event.target.name]: event.target.value }))

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (form.new_password !== form.confirm_password) {
      setMismatch(true)
      return
    }
    setMismatch(false)
    const tokens = await run(() => changePassword(form.current_password, form.new_password))
    if (tokens) {
      acceptTokens(tokens)
      setChanged(true)
      setForm({ current_password: '', new_password: '', confirm_password: '' })
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="card">
      <h2>Change password</h2>
      {changed && <Alert tone="success">Password changed. Other devices have been signed out.</Alert>}
      {error && Object.keys(error.fieldErrors).length === 0 && <Alert tone="error">{error.message}</Alert>}
      <FormField label="Current password" name="current_password" type="password" autoComplete="current-password" value={form.current_password} onChange={update} error={error?.fieldErrors.current_password} required />
      <FormField label="New password" name="new_password" type="password" autoComplete="new-password" value={form.new_password} onChange={update} error={error?.fieldErrors.new_password} required />
      <FormField label="Confirm new password" name="confirm_password" type="password" autoComplete="new-password" value={form.confirm_password} onChange={update} error={mismatch ? 'Passwords do not match.' : undefined} required />
      <button type="submit" className="button" disabled={submitting}>
        {submitting ? 'Changing…' : 'Change password'}
      </button>
    </form>
  )
}

export function AccountPage() {
  const { user } = useAuth()
  if (!user) return null

  return (
    <section className="page">
      <h1>My account</h1>
      <div className="stack">
        <ProfileForm user={user} />
        <PasswordForm />
      </div>
    </section>
  )
}
