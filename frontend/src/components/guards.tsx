import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'

import { useAuth } from '../hooks/useAuth'
import { PageLoader } from './PageLoader'

/** Logged-in users only; others go to /login and come back afterwards. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { status, sessionExpired } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <PageLoader />
  if (status === 'anonymous') {
    const next = `${location.pathname}${location.search}`
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} state={{ expired: sessionExpired }} replace />
  }
  return <>{children}</>
}

/** Verified email required (Become a Creator, and later orders/messages/requirements). */
export function RequireVerifiedEmail({ children, action }: { children: ReactNode; action: string }) {
  const { user } = useAuth()

  if (user && !user.is_email_verified) {
    return (
      <section className="panel narrow">
        <h1>Verify your email first</h1>
        <p>
          You need a verified email address to {action}. We sent a link to <strong>{user.email}</strong>. You can
          request a new one from the banner above.
        </p>
        <Link to="/account" className="button button-secondary">
          Go to my account
        </Link>
      </section>
    )
  }
  return <>{children}</>
}

/** Users with a creator profile only; others are sent to Become a Creator. */
export function RequireCreator({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  if (user && !user.is_creator) return <Navigate to="/become-creator" replace />
  return <>{children}</>
}

/**
 * Approved (verified) creators only: the people allowed to create and publish listings.
 * Everyone else is sent to the step they still need. The API enforces the same rule.
 */
export function RequireApprovedCreator({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  if (user && !user.is_creator) return <Navigate to="/become-creator" replace />
  if (user && !user.is_verified_creator) return <Navigate to="/creator" replace state={{ approvalNeeded: true }} />
  return <>{children}</>
}
