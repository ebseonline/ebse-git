import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { PageLoader } from '../components/PageLoader'
import { QuotationCard } from '../components/QuotationCard'
import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useSubmit } from '../hooks/useSubmit'
import { acceptQuotation, closeRequest, declineQuotation, getMyRequest, startConversation } from '../services/marketplace'
import type { CustomerRequest, Quotation } from '../types/marketplace'
import { formatPrice } from '../utils/format'
import { daysLeft, formatDate, REQUEST_STATUS } from '../utils/marketplace'
import { NotFoundPage } from './NotFoundPage'

function Details({ request }: { request: CustomerRequest }) {
  const where = [request.area, request.city].filter(Boolean).join(', ')
  return (
    <dl className="details details-grid">
      <div>
        <dt>Category</dt>
        <dd>{request.category.parent ? `${request.category.parent.name} › ${request.category.name}` : request.category.name}</dd>
      </div>
      {request.listing && (
        <div>
          <dt>About</dt>
          <dd>
            <Link to={`/l/${request.listing.slug}`}>{request.listing.title}</Link>
          </dd>
        </div>
      )}
      <div>
        <dt>Where</dt>
        <dd>{[where, request.is_remote_ok ? 'online or shipped is fine' : null].filter(Boolean).join(' · ') || '—'}</dd>
      </div>
      {request.needed_by && (
        <div>
          <dt>Needed by</dt>
          <dd>{formatDate(request.needed_by)}</dd>
        </div>
      )}
      {request.duration && (
        <div>
          <dt>Duration</dt>
          <dd>{request.duration}</dd>
        </div>
      )}
      {request.budget && (
        <div>
          <dt>Budget</dt>
          <dd>{formatPrice(request.budget)}</dd>
        </div>
      )}
    </dl>
  )
}

export function RequestDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const justCreated = Boolean((useLocation().state as { created?: boolean } | null)?.created)
  const { data, error, reload } = useAsync(`my-request:${id}`, () => getMyRequest(id))
  const [request, setRequest] = useState<CustomerRequest | null>(null)
  const close = useSubmit()
  const current = request?.id === id ? request : data

  if (error?.status === 404) return <NotFoundPage />
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!current) return <PageLoader />

  const status = REQUEST_STATUS[current.status]
  const refresh = async () => setRequest(await getMyRequest(id))
  const accept = async (quotation: Quotation) => {
    await acceptQuotation(quotation.id)
    await refresh()
  }
  const decline = async (quotation: Quotation) => {
    await declineQuotation(quotation.id)
    await refresh()
  }
  const messageCreator = async (quotation: Quotation) => {
    const conversation = await startConversation({
      creator: quotation.creator.slug,
      body: `Hi! A question about your quotation for “${current.title}”.`,
    })
    navigate(`/messages/${conversation.id}`)
  }

  return (
    <section className="page narrow-page">
      <p>
        <Link to="/needs">← My requests</Link>
      </p>
      {justCreated && (
        <Alert tone="success">
          {current.is_direct
            ? `Request sent to ${current.creator?.display_name}. You'll get their quotation here and in your messages.`
            : 'Your request is live. Creators who offer this near you can now send quotations. We will email you when one arrives.'}
        </Alert>
      )}
      <div className="page-heading">
        <h1>{current.title}</h1>
        <span className={`tag ${status.tone}`}>{status.label}</span>
      </div>
      <p className="muted">
        Posted {formatDate(current.created_at)}
        {current.status === 'OPEN' && ` · ${daysLeft(current.expires_at)}`}
        {current.is_direct && current.creator && ` · sent only to ${current.creator.display_name}`}
      </p>
      <p className="request-description">{current.description}</p>
      <Details request={current} />

      <section aria-labelledby="quotations" className="section-block">
        <h2 id="quotations">Quotations ({current.quotation_count})</h2>
        {current.quotations.length === 0 ? (
          <EmptyState title="No quotations yet">
            <p>
              {current.status === 'OPEN'
                ? 'Creators will reply here. We will also email you.'
                : 'This request is no longer open.'}
            </p>
          </EmptyState>
        ) : (
          <div className="quotation-list">
            {current.quotations.map((quotation) => (
              <div key={quotation.id}>
                <QuotationCard
                  quotation={quotation}
                  onAccept={current.status === 'OPEN' ? accept : undefined}
                  onDecline={current.status === 'OPEN' ? decline : undefined}
                  canOrder
                />
                <button type="button" className="button button-small button-ghost" onClick={() => messageCreator(quotation)}>
                  Message {quotation.creator.display_name}
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {current.status === 'OPEN' && (
        <div className="card submit-card">
          <div>
            <h2>Don't need it any more?</h2>
            <p className="muted">Closing the request stops new quotations and closes the ones waiting.</p>
            {close.error && <p className="field-error">{close.error.message}</p>}
          </div>
          <button
            type="button"
            className="button button-secondary"
            disabled={close.submitting}
            onClick={async () => {
              if (!window.confirm('Close this request?')) return
              const closed = await close.run(() => closeRequest(current.id))
              if (closed) setRequest(closed)
            }}
          >
            Close request
          </button>
        </div>
      )}
    </section>
  )
}
