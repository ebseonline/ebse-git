import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Alert } from '../components/Alert'
import { ImageUploader } from '../components/ImageUploader'
import { ListingForm } from '../components/ListingForm'
import { PageLoader } from '../components/PageLoader'
import { ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { useSubmit } from '../hooks/useSubmit'
import {
  createListing,
  getMyListing,
  pauseListing,
  publishListing,
  updateListing,
} from '../services/catalog'
import type { ListingInput, ListingType, MyListing } from '../types/catalog'
import { ListingStatusTag } from './MyListingsPage'
import { NotFoundPage } from './NotFoundPage'

const TYPES: Record<string, ListingType> = { product: 'PRODUCT', service: 'SERVICE' }

/** Step 1: the details. The draft is created on save; photos and publishing follow on the edit page. */
export function NewListingPage() {
  const { type = '' } = useParams()
  const navigate = useNavigate()
  const listingType = TYPES[type]
  if (!listingType) return <NotFoundPage />
  const isProduct = listingType === 'PRODUCT'

  const handleSave = async (input: ListingInput) => {
    const listing = await createListing({ ...input, listing_type: listingType })
    navigate(`/creator/listings/${listing.id}/edit`, { replace: true, state: { created: true } })
    return listing
  }

  return (
    <section className="page narrow-page">
      <p>
        <Link to="/creator/listings">← My listings</Link>
      </p>
      <h1>{isProduct ? 'Sell a product' : 'Provide a service'}</h1>
      <p className="muted">
        Saved as a draft first. Next you can add photos and publish
        {isProduct ? ' (a product needs at least one photo).' : '.'}
      </p>
      <ListingForm key={listingType} type={listingType} submitLabel="Save draft and continue" onSave={handleSave} />
    </section>
  )
}

function Editor({ initial }: { initial: MyListing }) {
  const [listing, setListing] = useState(initial)
  const status = useSubmit()
  const locked = listing.status === 'REMOVED'
  const isProduct = listing.listing_type === 'PRODUCT'
  const isPublished = listing.status === 'PUBLISHED'

  const handleSave = async (input: ListingInput) => {
    const updated = await updateListing(listing.id, input)
    setListing(updated)
    return updated
  }

  const changeStatus = async (action: (id: string) => Promise<MyListing>) => {
    const updated = await status.run(() => action(listing.id))
    if (updated) setListing(updated)
  }

  return (
    <section className="page narrow-page">
      <p>
        <Link to="/creator/listings">← My listings</Link>
      </p>
      <div className="page-heading">
        <h1>
          {listing.title} <ListingStatusTag status={listing.status} />
        </h1>
        {isPublished && (
          <Link to={`/l/${listing.slug}`} className="button button-secondary">
            View public page
          </Link>
        )}
      </div>

      {locked ? (
        <Alert tone="error">
          <strong>Removed by EBSE.</strong> {listing.moderation_note} This listing is hidden and can't be changed.
        </Alert>
      ) : (
        <div className="card submit-card">
          <div>
            <h2>{isPublished ? 'This listing is live' : 'Not visible to customers yet'}</h2>
            <p className="muted">
              {isPublished
                ? 'Pause it to hide it without deleting.'
                : isProduct
                  ? 'Add at least one photo, then publish.'
                  : 'Publish when you are ready. Photos are optional for services.'}
            </p>
            {status.error && (
              <p className="field-error" role="alert">
                {status.error.fieldErrors.images ?? status.error.fieldErrors.fulfilment ?? status.error.message}
              </p>
            )}
          </div>
          <button
            type="button"
            className={`button${isPublished ? ' button-secondary' : ''}`}
            disabled={status.submitting}
            onClick={() => changeStatus(isPublished ? pauseListing : publishListing)}
          >
            {isPublished ? 'Pause' : 'Publish'}
          </button>
        </div>
      )}

      <div className="card">
        <h2>Photos</h2>
        <ImageUploader listing={listing} onChange={setListing} disabled={locked} />
      </div>

      {!locked && (
        <div className="card">
          <h2>Details</h2>
          <ListingForm type={listing.listing_type} listing={listing} submitLabel="Save changes" onSave={handleSave} />
        </div>
      )}
    </section>
  )
}

export function EditListingPage() {
  const { id = '' } = useParams()
  const { data, error, loading, reload } = useAsync(`my-listing:${id}`, () => getMyListing(id))

  if (error?.status === 404) return <NotFoundPage />
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data || loading) return <PageLoader />
  return <Editor key={data.id} initial={data} />
}
