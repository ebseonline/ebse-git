import { useState } from 'react'
import { Link } from 'react-router-dom'

import { useAuth } from '../hooks/useAuth'
import { useSubmit } from '../hooks/useSubmit'
import { resendVerificationEmail } from '../services/auth'
import type { User } from '../types/auth'

type StepState = 'done' | 'current' | 'todo'

interface Step {
  title: string
  state: StepState
  /** Shown under the current step. */
  detail?: string
  action?: { to: string; label: string }
  resendEmail?: boolean
}

/** The path from visitor to selling, and how far this user has come. */
function sellerSteps(user: User | null): Step[] {
  const status = user?.creator_status ?? null
  const done = [
    Boolean(user),
    Boolean(user?.is_email_verified),
    Boolean(user?.is_creator),
    Boolean(user?.is_verified_creator),
  ]
  const current = done.indexOf(false)
  const state = (index: number): StepState => (done[index] ? 'done' : index === current ? 'current' : 'todo')

  const approval: Step = { title: 'Get approved by EBSE', state: state(3) }
  if (status === 'PENDING_REVIEW') {
    approval.detail = 'EBSE is reviewing your creator profile. We will email you as soon as it is approved.'
    approval.action = { to: '/creator', label: 'View status' }
  } else if (status === 'REJECTED') {
    approval.detail = 'Your profile needs a few changes. See the note from EBSE, update it and submit it again.'
    approval.action = { to: '/creator', label: 'Update my profile' }
  } else if (status === 'SUSPENDED') {
    approval.detail = 'Your creator profile is suspended, so you can’t add or change listings.'
    approval.action = { to: '/creator', label: 'View details' }
  } else {
    approval.detail = 'Fill in your area, service radius and how customers get your work, then submit it for review.'
    approval.action = { to: '/creator', label: 'Finish and submit my profile' }
  }

  return [
    {
      title: 'Create your EBSE account',
      state: state(0),
      detail: 'The same account you shop with. Anyone can browse; only approved creators can list.',
      action: { to: `/register?next=${encodeURIComponent('/offer')}`, label: 'Sign up' },
    },
    {
      title: 'Verify your email address',
      state: state(1),
      detail: user ? `We sent a link to ${user.email}. Open it to verify your address.` : undefined,
      resendEmail: true,
    },
    {
      title: 'Create your creator profile',
      state: state(2),
      detail: 'Your name or business name, what you do and where you work. It takes a few minutes.',
      action: { to: '/become-creator', label: 'Become a Creator' },
    },
    approval,
    {
      title: 'Add your products and services',
      state: current === -1 ? 'current' : 'todo',
      detail: 'Published listings go live straight away.',
    },
  ]
}

function ResendEmailButton() {
  const { submitting, error, run } = useSubmit()
  const [sent, setSent] = useState(false)
  if (sent) return <span className="muted">Email sent. Check your inbox and spam folder.</span>

  const resend = async () => {
    const result = await run(async () => {
      await resendVerificationEmail()
      return true
    })
    if (result) setSent(true)
  }
  return (
    <>
      <button type="button" className="button button-small" onClick={resend} disabled={submitting}>
        {submitting ? 'Sending…' : 'Resend verification email'}
      </button>
      {error && <span className="field-error">{error.message}</span>}
    </>
  )
}

const STATE_LABEL: Record<StepState, string> = { done: 'Done', current: 'Next step', todo: 'Later' }

function SellerChecklist({ user }: { user: User | null }) {
  const steps = sellerSteps(user)
  return (
    <section className="panel seller-steps" aria-labelledby="seller-steps-title">
      <h2 id="seller-steps-title">Your steps to start selling</h2>
      <ol className="checklist">
        {steps.map((step, index) => (
          <li key={step.title} className={`checklist-item checklist-${step.state}`}>
            <span className="checklist-marker" aria-hidden="true">
              {step.state === 'done' ? '✓' : index + 1}
            </span>
            <div className="checklist-body">
              <strong>{step.title}</strong>
              <span className="visually-hidden"> ({STATE_LABEL[step.state]})</span>
              {step.state === 'current' && (
                <>
                  {step.detail && <p>{step.detail}</p>}
                  <div className="checklist-actions">
                    {step.action && (
                      <Link to={step.action.to} className="button button-small">
                        {step.action.label}
                      </Link>
                    )}
                    {step.resendEmail && <ResendEmailButton />}
                    {index === 0 && <Link to={`/login?next=${encodeURIComponent('/offer')}`}>I already have an account</Link>}
                  </div>
                </>
              )}
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function OfferPage() {
  const { user, status } = useAuth()
  const canList = status === 'authenticated' && Boolean(user?.is_verified_creator)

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

      {status !== 'loading' && !canList && <SellerChecklist user={user} />}

      <div className="option-grid">
        {options.map((option) => (
          <div key={option.title} className="option-card">
            <h2>{option.title}</h2>
            <p>{option.text}</p>
            {/* Not approved yet? The page itself sends them to the step they still need. */}
            <Link to={option.to} className="button">
              {option.action}
            </Link>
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
            <a href="#how-requests-work" className="button button-secondary">
              How requests work
            </a>
          )}
        </div>
      </div>

      {canList && (
        <p>
          <Link to="/creator/listings">Manage my listings</Link>
        </p>
      )}

      <section id="how-requests-work" className="section-block" aria-labelledby="how-requests-title">
        <h2 id="how-requests-title">How customer requests work</h2>
        <ol className="steps steps-compact">
          <li className="step">
            <span className="step-number" aria-hidden="true">1</span>
            <h3>Customers ask</h3>
            <p>
              They post an “I Need…” request with a budget and date, or ask you directly with “Customise this” or
              “Request a quote” on your listing.
            </p>
          </li>
          <li className="step">
            <span className="step-number" aria-hidden="true">2</span>
            <h3>You see matching requests</h3>
            <p>
              Requests in the categories you list in, within your service radius or city (or anywhere, if the
              customer is fine with remote work).
            </p>
          </li>
          <li className="step">
            <span className="step-number" aria-hidden="true">3</span>
            <h3>Send a quotation</h3>
            <p>Itemised: base price, customisation, travel and delivery, valid for up to 30 days.</p>
          </li>
          <li className="step">
            <span className="step-number" aria-hidden="true">4</span>
            <h3>The customer chooses</h3>
            <p>You get an email when your quotation is accepted, and you can talk it through in Messages.</p>
          </li>
        </ol>
      </section>
    </section>
  )
}
