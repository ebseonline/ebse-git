import { Link } from 'react-router-dom'

import { useAuth } from '../hooks/useAuth'

const STEPS = [
  { title: 'Discover', text: 'Find products, services and creators near you.' },
  { title: 'Connect', text: 'Talk to creators about exactly what you need.' },
  { title: 'Buy / Customise', text: 'Buy ready-made, or ask for changes and get a quotation.' },
  { title: 'Receive', text: 'Pick up, get it delivered, or have the creator come to you.' },
]

export function HomePage() {
  const { user, status } = useAuth()

  return (
    <>
      <section className="hero">
        <div className="container hero-inner">
          <h1>Everyone Buys. Everyone Sells.</h1>
          <p className="hero-lead">Find products, creators &amp; services near you.</p>
          <p className="hero-sub">
            One EBSE account lets you buy as a customer today and sell as a creator tomorrow, or both.
          </p>
          <div className="hero-actions">
            {status === 'anonymous' && (
              <Link to="/register" className="button button-large">
                Join EBSE
              </Link>
            )}
            {status !== 'loading' && (
              <Link
                to={user?.is_creator ? '/creator' : '/become-creator'}
                className="button button-large button-secondary"
              >
                {user?.is_creator ? 'Go to Creator Dashboard' : 'Become a Creator'}
              </Link>
            )}
          </div>
        </div>
      </section>

      <section className="section" aria-labelledby="how-it-works">
        <div className="container">
          <h2 id="how-it-works">How EBSE Works</h2>
          <ol className="steps">
            {STEPS.map((step, index) => (
              <li key={step.title} className="step">
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </>
  )
}
