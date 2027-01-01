import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { PageLoader } from '../components/PageLoader'
import { Photo } from '../components/Photo'
import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { archiveListing, getMyListings, pauseListing, publishListing } from '../services/catalog'
import { parseApiError } from '../services/errors'
import type { ListingStatus, MyListing } from '../types/catalog'
import { formatPrice } from '../utils/format'

const STATUS: Record<ListingStatus, { label: string; tone: string }> = {
  DRAFT: { label: 'Draft', tone: 'tag-neutral' },
  PUBLISHED: { label: 'Published', tone: 'tag-success' },
  PAUSED: { label: 'Paused', tone: 'tag-warning' },
  ARCHIVED: { label: 'Deleted', tone: 'tag-neutral' },
  REMOVED: { label: 'Removed by EBSE', tone: 'tag-error' },
}

export function ListingStatusTag({ status }: { status: ListingStatus }) {
  return <span className={`tag ${STATUS[status].tone}`}>{STATUS[status].label}</span>
}

function Row({ listing, onChanged }: { listing: MyListing; onChanged: () => void }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const locked = listing.status === 'REMOVED'

  const act = async (action: () => Promise<unknown>) => {
    setBusy(true)
    setProblem(null)
    try {
      await action()
      onChanged()
    } catch (error) {
      const parsed = parseApiError(error)
      setProblem(parsed.fieldErrors.images ?? parsed.message)
    } finally {
      setBusy(false)
    }
  }

  const remove = () => {
    if (window.confirm(`Delete “${listing.title}”? Customers will no longer see it.`)) {
      act(() => archiveListing(listing.id))
    }
  }

  return (
    <li className="my-listing">
      <div className="my-listing-thumb">
        <Photo src={listing.images[0]?.thumbnail} fallback={<span aria-hidden="true">{listing.title.charAt(0)}</span>} />
      </div>
      <div className="my-listing-main">
        <p className="my-listing-title">
          <strong>{listing.title}</strong> <ListingStatusTag status={listing.status} />
        </p>
        <p className="muted">
          {listing.listing_type === 'PRODUCT' ? 'Product' : 'Service'} · {listing.category.name} ·{' '}
          {formatPrice(listing.price)}
        </p>
        {locked && listing.moderation_note && <p className="field-error">Reason: {listing.moderation_note}</p>}
        {problem && (
          <p className="field-error" role="alert">
            {problem}
          </p>
        )}
      </div>
      {!locked && (
        <div className="my-listing-actions">
          {listing.status === 'PUBLISHED' && (
            <Link to={`/l/${listing.slug}`} className="button button-small button-ghost">
              View
            </Link>
          )}
          <Link to={`/creator/listings/${listing.id}/edit`} className="button button-small button-secondary">
            Edit
          </Link>
          {listing.status === 'PUBLISHED' ? (
            <button type="button" className="button button-small button-secondary" disabled={busy} onClick={() => act(() => pauseListing(listing.id))}>
              Pause
            </button>
          ) : (
            <button type="button" className="button button-small" disabled={busy} onClick={() => act(() => publishListing(listing.id))}>
              Publish
            </button>
          )}
          <button type="button" className="button button-small button-ghost" disabled={busy} onClick={remove}>
            Delete
          </button>
        </div>
      )}
    </li>
  )
}

export function MyListingsPage() {
  const { data, error, reload } = useAsync('my-listings', getMyListings)

  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <PageLoader />

  return (
    <section className="page">
      <div className="page-heading">
        <h1>My listings</h1>
        <div className="heading-actions">
          <Link to="/creator/listings/new/product" className="button">
            Add a product
          </Link>
          <Link to="/creator/listings/new/service" className="button button-secondary">
            Add a service
          </Link>
        </div>
      </div>

      {data.length === 0 ? (
        <EmptyState title="You haven't listed anything yet">
          <p>Add your first product or service. It stays a draft until you publish it.</p>
        </EmptyState>
      ) : (
        <>
          <Alert tone="info">Published listings are visible to everyone. Drafts and paused listings are only visible to you.</Alert>
          <ul className="my-listings">
            {data.map((listing) => (
              <Row key={listing.id} listing={listing} onChanged={reload} />
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
