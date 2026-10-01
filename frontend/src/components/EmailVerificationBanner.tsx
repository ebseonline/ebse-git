import { useState } from 'react'

import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { resendVerificationEmail } from '../services/auth'

/** Reminder for logged-in users whose email isn't verified yet. */
export function EmailVerificationBanner() {
  const { user } = useAuth()
  const { submitting, error, run } = useSubmit()
  const [sent, setSent] = useState(false)

  if (!user || user.is_email_verified) return null

  const resend = async () => {
    const result = await run(async () => {
      await resendVerificationEmail()
      return true
    })
    if (result) setSent(true)
  }

  return (
    <div className="verify-banner" role="status">
      <div className="container verify-banner-inner">
        <span>
          Please verify your email address (<strong>{user.email}</strong>). Check your inbox for the link.
        </span>
        {sent ? (
          <span className="verify-banner-note">Email sent.</span>
        ) : (
          <button type="button" className="button button-small" onClick={resend} disabled={submitting}>
            {submitting ? 'Sending…' : 'Resend email'}
          </button>
        )}
        {error && <span className="verify-banner-note">{error.message}</span>}
      </div>
    </div>
  )
}
