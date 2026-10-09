import { Link } from 'react-router-dom'

import { Alert } from '../components/Alert'

/** Explains the planned "I Need…" feature. Nothing can be submitted until it is built. */
export function NeedsPage() {
  return (
    <section className="page narrow-page">
      <h1>I Need…</h1>
      <Alert tone="info">This feature isn't available yet. You can't post a request for now.</Alert>
      <p className="lead">
        Can't find what you're looking for? "I Need…" will let you describe it and let creators come to you.
      </p>
      <ol className="mini-steps">
        <li>You describe what you need: the product or service, where, when and your budget.</li>
        <li>Creators who offer that in your area see your request.</li>
        <li>They reply with quotations, and you choose the one you like.</li>
      </ol>
      <p>Until then, you can browse what creators already offer.</p>
      <p className="hero-actions">
        <Link to="/explore" className="button">
          Explore products and services
        </Link>
        <Link to="/categories" className="button button-secondary">
          Browse categories
        </Link>
      </p>
    </section>
  )
}
