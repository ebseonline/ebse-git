import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { useAuth } from '../hooks/useAuth'
import type { User } from '../types/auth'

/** What this visitor still has to do before they can list something, with the link to do it. */
function nextStep(user: User | null): { message: ReactNode; to: string; action: string } | null {
  if (!user) {
    return {
      message: 'Log in or create an EBSE account to start. Anyone can browse; only approved creators can list.',
      to: `/login?next=${encodeURIComponent('/offer')}`,
      action: 'Log in or sign up',
    }
  }
  if (!user.is_email_verified) {
    return { message: 'Verify your email address first (see the banner above).', to: '/account', action: 'My account' }
  }
  if (!user.is_creator) {
    return {
      message: 'Create your creator profile first. It takes a few minutes and is reviewed by EBSE.',
      to: '/become-creator',
      action: 'Become a Creator',
    }
  }
  switch (user.creator_status) {
    case 'APPROVED':
      return null
    case 'PENDING_REVIEW':
      return { message: 'Your creator profile is being reviewed. You can list as soon as it is approved.', to: '/creator', action: 'View status' }
    case 'SUSPENDED':
      return { message: 'Your creator profile is suspended, so you can’t add or change listings.', to: '/creator', action: 'View details' }
    default:
      return { message: 'Finish your creator profile and submit it for review to start listing.', to: '/creator', action: 'Go to my creator profile' }
  }
}

export function OfferPage() {
  const { user, status } = useAuth()
  const step = status === 'loading' ? null : nextStep(user)
  const canList = status === 'authenticated' && step === null

  const options = [
    {
      title: 'Sell a product',
      text: 'Handmade items, gift hampers, bakes, artwork and more. Add photos, a price and how customers get it.',
      to: '/creator/listings/new/product',
      action: 'List a product',
    },
    {
      title: 'Provide a service',
      text: 'Photography, mehndi, tutoring, repairs, design and more. Set a starting price and where you work.',
      to: '/creator/listings/new/service',
      action: 'List a service',
    },
  ]

  return (
    <section className="page">
      <h1>Sell or offer a service</h1>
      <p className="lead">Reach customers on EBSE with the same account you shop with.</p>

      {step && (
        <Alert tone="info">
          {step.message} <Link to={step.to}>{step.action}</Link>
        </Alert>
      )}

      <div className="option-grid">
        {options.map((option) => (
          <div key={option.title} className="option-card">
            <h2>{option.title}</h2>
            <p>{option.text}</p>
            {canList && (
              <Link to={option.to} className="button">
                {option.action}
              </Link>
            )}
          </div>
        ))}
        <div className="option-card">
          <h2>See what people need</h2>
          <p>Customers post what they are looking for. Send a quotation for the requests that match your work.</p>
          {canList ? (
            <Link to="/creator/requests" className="button button-secondary">
              View customer requests
            </Link>
          ) : (
            <Link to="/needs" className="button button-secondary">
              How requests work
            </Link>
          )}
        </div>
      </div>

      {canList && (
        <p>
          <Link to="/creator/listings">Manage my listings</Link>
        </p>
      )}
    </section>
  )
}
