import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { TextAreaField } from '../components/FormField'
import { PageLoader } from '../components/PageLoader'
import { QuotationCard } from '../components/QuotationCard'
import { QuotationForm } from '../components/QuotationForm'
import { ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useSubmit } from '../hooks/useSubmit'
import { getRequestAsCreator, sendQuotation, startConversation, withdrawQuotation } from '../services/marketplace'
import type { CreatorRequest, QuotationInput } from '../types/marketplace'
import { formatPrice } from '../utils/format'
import { daysLeft, formatDate, REQUEST_STATUS } from '../utils/marketplace'
import { NotFoundPage } from './NotFoundPage'

function AskQuestion({ request }: { request: CreatorRequest }) {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [body, setBody] = useState('')
  const { submitting, error, run } = useSubmit()

  if (!open) {
    return (
      <button type="button" className="button button-secondary" onClick={() => setOpen(true)}>
        Ask {request.customer_name} a question
      </button>
    )
  }
  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const conversation = await run(() => startConversation({ requirement: request.id, body }))
    if (conversation) navigate(`/messages/${conversation.id}`)
  }
  return (
    <form onSubmit={handleSubmit} className="card" noValidate>
      <TextAreaField
        label={`Message to ${request.customer_name}`}
        name="body"
        value={body}
        onChange={(e) => setBody(e.target.value)}
        error={error?.fieldErrors.body ?? (error && !error.fieldErrors.body ? error.message : undefined)}
        rows={3}
        maxLength={2000}
      />
      <button type="submit" className="button" disabled={submitting || !body.trim()}>
        {submitting ? 'Sending…' : 'Send message'}
      </button>
    </form>
  )
}

export function CreatorRequestDetailPage() {
  const { id = '' } = useParams()
  const { data, error, reload } = useAsync(`creator-request:${id}`, () => getRequestAsCreator(id))
  const [request, setRequest] = useState<CreatorRequest | null>(null)
  const current = request?.id === id ? request : data

  if (error?.status === 404) return <NotFoundPage />
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!current) return <PageLoader />

  const status = REQUEST_STATUS[current.status]
  const where = [current.area, current.city].filter(Boolean).join(', ')
  const refresh = async () => setRequest(await getRequestAsCreator(id))
  const send = async (input: QuotationInput) => {
    const quotation = await sendQuotation(current.id, input)
    await refresh()
    return quotation
  }

  return (
    <section className="page narrow-page">
      <p>
        <Link to="/creator/requests">← Customer requests</Link>
      </p>
      <div className="page-heading">
        <h1>{current.title}</h1>
        <span className={`tag ${status.tone}`}>{status.label}</span>
      </div>
      <p className="muted">
        From {current.customer_name} · posted {formatDate(current.created_at)}
        {current.status === 'OPEN' && ` · ${daysLeft(current.expires_at)}`}
        {current.is_direct && ' · sent only to you'}
      </p>
      <p className="request-description">{current.description}</p>

      <dl className="details details-grid">
        <div>
          <dt>Category</dt>
          <dd>{current.category.name}</dd>
        </div>
        {current.listing && (
          <div>
            <dt>About your listing</dt>
            <dd>
              <Link to={`/l/${current.listing.slug}`}>{current.listing.title}</Link>
            </dd>
          </div>
        )}
        <div>
          <dt>Where</dt>
          <dd>
            {[current.distance_km !== null ? `about ${current.distance_km} km from you` : null, where, current.is_remote_ok ? 'online or shipped is fine' : null]
              .filter(Boolean)
              .join(' · ') || '—'}
          </dd>
        </div>
        {current.needed_by && (
          <div>
            <dt>Needed by</dt>
            <dd>{formatDate(current.needed_by)}</dd>
          </div>
        )}
        {current.duration && (
          <div>
            <dt>Duration</dt>
            <dd>{current.duration}</dd>
          </div>
        )}
        {current.budget && (
          <div>
            <dt>Budget</dt>
            <dd>{formatPrice(current.budget)}</dd>
          </div>
        )}
      </dl>

      <section className="section-block" aria-labelledby="your-quote">
        <h2 id="your-quote">Your quotation</h2>
        {current.my_quotation ? (
          <QuotationCard
            quotation={current.my_quotation}
            showCreator={false}
            onWithdraw={async (q) => {
              await withdrawQuotation(q.id)
              await refresh()
            }}
          />
        ) : current.status === 'OPEN' ? (
          <QuotationForm onSend={send} />
        ) : (
          <Alert tone="info">This request is no longer open for quotations.</Alert>
        )}
      </section>

      {current.status === 'OPEN' && (
        <section className="section-block">
          <h2>Need more details?</h2>
          <AskQuestion request={current} />
        </section>
      )}
    </section>
  )
}
