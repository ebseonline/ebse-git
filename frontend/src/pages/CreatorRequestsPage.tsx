import { Link, useSearchParams } from 'react-router-dom'

import { PageLoader } from '../components/PageLoader'
import { QuotationCard } from '../components/QuotationCard'
import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { getRequestsForMe, getSentQuotations, withdrawQuotation } from '../services/marketplace'
import type { CreatorRequest } from '../types/marketplace'
import { formatPrice } from '../utils/format'
import { daysLeft, formatDate, QUOTATION_STATUS } from '../utils/marketplace'

function RequestCard({ request }: { request: CreatorRequest }) {
  const where = [request.area, request.city].filter(Boolean).join(', ')
  const facts = [
    request.distance_km !== null ? `about ${request.distance_km} km away` : where,
    request.is_remote_ok ? 'online or shipped is fine' : null,
    request.needed_by ? `needed by ${formatDate(request.needed_by)}` : null,
  ].filter(Boolean)
  return (
    <li>
      <Link to={`/creator/requests/${request.id}`} className="request-row">
        <span className="request-row-main">
          <strong>
            {request.is_direct && <span className="tag tag-brand">Sent to you</span>} {request.title}
          </strong>
          <span className="muted">
            {request.customer_name} · {request.category.name}
            {request.listing ? ` · about “${request.listing.title}”` : ''}
          </span>
          {facts.length > 0 && <span className="muted">{facts.join(' · ')}</span>}
        </span>
        <span className="request-row-side">
          {request.budget && <strong>Budget {formatPrice(request.budget)}</strong>}
          {request.my_quotation ? (
            <span className={`tag ${QUOTATION_STATUS[request.my_quotation.status].tone}`}>
              Your quote: {QUOTATION_STATUS[request.my_quotation.status].label}
            </span>
          ) : (
            <span className="muted">{daysLeft(request.expires_at)}</span>
          )}
        </span>
      </Link>
    </li>
  )
}

function Feed() {
  const { data, error, reload } = useAsync('requests-for-me', getRequestsForMe)
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <PageLoader />
  if (data.length === 0) {
    return (
      <EmptyState title="No open requests for you right now">
        <p>
          You see requests in the categories you have published listings in, near where you work. Requests sent to you
          directly appear here too. <Link to="/creator/listings">Add listings</Link> to reach more customers.
        </p>
      </EmptyState>
    )
  }
  return (
    <ul className="request-list">
      {data.map((request) => (
        <RequestCard key={request.id} request={request} />
      ))}
    </ul>
  )
}

function Sent() {
  const { data, error, reload } = useAsync('quotations-sent', getSentQuotations)
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <PageLoader />
  if (data.length === 0) return <EmptyState title="You haven't sent any quotations yet" />
  return (
    <div className="quotation-list">
      {data.map((quotation) => (
        <div key={quotation.id}>
          <p className="quotation-for">
            For <Link to={`/creator/requests/${quotation.requirement.id}`}>{quotation.requirement.title}</Link>
          </p>
          <QuotationCard
            quotation={quotation}
            showCreator={false}
            onWithdraw={async (q) => {
              await withdrawQuotation(q.id)
              reload()
            }}
          />
        </div>
      ))}
    </div>
  )
}

export function CreatorRequestsPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'sent' ? 'sent' : 'feed'

  return (
    <section className="page">
      <div className="page-heading">
        <h1>Customer requests</h1>
      </div>
      <div className="tabs" role="tablist" aria-label="Requests">
        <button type="button" role="tab" aria-selected={tab === 'feed'} className={`tab${tab === 'feed' ? ' is-active' : ''}`} onClick={() => setParams({})}>
          Requests for you
        </button>
        <button type="button" role="tab" aria-selected={tab === 'sent'} className={`tab${tab === 'sent' ? ' is-active' : ''}`} onClick={() => setParams({ tab: 'sent' })}>
          Quotations sent
        </button>
      </div>
      {tab === 'feed' ? <Feed /> : <Sent />}
    </section>
  )
}
