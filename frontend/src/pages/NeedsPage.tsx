import { Link } from 'react-router-dom'

import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useAuth } from '../hooks/useAuth'
import { getMyRequests } from '../services/marketplace'
import type { CustomerRequest } from '../types/marketplace'
import { formatDate, REQUEST_STATUS } from '../utils/marketplace'

function RequestRow({ request }: { request: CustomerRequest }) {
  const status = REQUEST_STATUS[request.status]
  const waiting = request.quotations.filter((q) => q.status === 'SENT').length
  return (
    <li>
      <Link to={`/needs/${request.id}`} className="request-row">
        <span className="request-row-main">
          <strong>{request.title}</strong>
          <span className="muted">
            {request.is_direct && request.creator ? `To ${request.creator.display_name} · ` : ''}
            {request.category.name} · posted {formatDate(request.created_at)}
          </span>
        </span>
        <span className="request-row-side">
          <span className={`tag ${status.tone}`}>{status.label}</span>
          <span className="muted">
            {request.quotation_count === 0
              ? 'No quotations yet'
              : `${request.quotation_count} quotation${request.quotation_count === 1 ? '' : 's'}${waiting ? ` · ${waiting} to review` : ''}`}
          </span>
        </span>
      </Link>
    </li>
  )
}

function MyRequests() {
  const { data, error, reload } = useAsync('my-requests', getMyRequests)
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <p className="muted">Loading your requests…</p>
  if (data.length === 0) {
    return (
      <EmptyState title="You haven't posted a request yet">
        <p>Describe what you need and creators will send you quotations.</p>
      </EmptyState>
    )
  }
  return (
    <ul className="request-list">
      {data.map((request) => (
        <RequestRow key={request.id} request={request} />
      ))}
    </ul>
  )
}

/** "I Need…": how it works, the customer's own requests, and the way to post one. */
export function NeedsPage() {
  const { status } = useAuth()

  return (
    <section className="page">
      <div className="page-heading">
        <h1>I Need…</h1>
        <Link to="/needs/new" className="button button-accent">
          Post a request
        </Link>
      </div>
      <p className="lead">Can't find what you're looking for? Describe it and let creators come to you.</p>

      <ol className="steps steps-compact">
        <li className="step">
          <span className="step-number" aria-hidden="true">1</span>
          <h3>Describe it</h3>
          <p>What you need, where, by when and your budget.</p>
        </li>
        <li className="step">
          <span className="step-number" aria-hidden="true">2</span>
          <h3>Creators reply</h3>
          <p>Verified creators who offer it near you send quotations.</p>
        </li>
        <li className="step">
          <span className="step-number" aria-hidden="true">3</span>
          <h3>Compare and choose</h3>
          <p>See every price line, message creators, accept the one you like.</p>
        </li>
      </ol>

      {status === 'authenticated' && (
        <section aria-labelledby="my-requests" className="section-block">
          <h2 id="my-requests">My requests</h2>
          <MyRequests />
        </section>
      )}
      {status === 'anonymous' && (
        <p>
          <Link to="/login?next=%2Fneeds">Log in</Link> to post a request and see the quotations you receive.
        </p>
      )}
    </section>
  )
}
