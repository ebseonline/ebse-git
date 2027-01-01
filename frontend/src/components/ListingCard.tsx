import { Link } from 'react-router-dom'

import type { ListingCard as ListingCardData } from '../types/catalog'
import { creatorPlace, formatListingPrice } from '../utils/format'
import { Photo } from './Photo'
import { VerifiedBadge } from './VerifiedBadge'

export function ListingCard({ listing }: { listing: ListingCardData }) {
  const place = creatorPlace(listing.creator)
  const isService = listing.listing_type === 'SERVICE'

  return (
    <article className="listing-card">
      <Link to={`/l/${listing.slug}`} className="listing-card-link" aria-label={listing.title}>
        <div className="listing-card-media">
          <Photo
            src={listing.cover}
            loading="lazy"
            fallback={
              <span className="listing-card-placeholder" aria-hidden="true">
                {listing.title.charAt(0).toUpperCase()}
              </span>
            }
          />
          <span className="chip chip-overlay">{isService ? 'Service' : 'Product'}</span>
        </div>
        <div className="listing-card-body">
          <h3 className="listing-card-title">{listing.title}</h3>
          <p className="listing-card-price">{formatListingPrice(listing.price, listing.pricing_unit)}</p>
          <p className="listing-card-meta">
            <span>{listing.creator.display_name}</span>
            {listing.creator.is_verified && <VerifiedBadge compact />}
          </p>
          <p className="listing-card-meta muted">
            {[place, listing.distance_km !== null ? `about ${listing.distance_km} km away` : null]
              .filter(Boolean)
              .join(' · ')}
          </p>
          {listing.is_customisable && <span className="chip">Customisable</span>}
        </div>
      </Link>
    </article>
  )
}

export function ListingCardSkeleton() {
  return (
    <div className="listing-card listing-card-skeleton" aria-hidden="true">
      <div className="listing-card-media skeleton" />
      <div className="listing-card-body">
        <div className="skeleton skeleton-line" />
        <div className="skeleton skeleton-line short" />
        <div className="skeleton skeleton-line shorter" />
      </div>
    </div>
  )
}

interface GridProps {
  listings: ListingCardData[] | undefined
  loading: boolean
  skeletons?: number
}

/** Shows skeletons for the first load and dims the previous results while refreshing. */
export function ListingGrid({ listings, loading, skeletons = 8 }: GridProps) {
  if (!listings) {
    return (
      <div className="listing-grid" role="status" aria-label="Loading listings">
        {Array.from({ length: skeletons }, (_, i) => (
          <ListingCardSkeleton key={i} />
        ))}
      </div>
    )
  }
  return (
    <div className={`listing-grid${loading ? ' is-refreshing' : ''}`} aria-busy={loading}>
      {listings.map((listing) => (
        <ListingCard key={listing.slug} listing={listing} />
      ))}
    </div>
  )
}
