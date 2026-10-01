import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <section className="panel narrow">
      <h1>Page not found</h1>
      <p className="muted">The page you're looking for doesn't exist or isn't available.</p>
      <Link to="/" className="button">
        Go home
      </Link>
    </section>
  )
}
