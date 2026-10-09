import { Link } from 'react-router-dom'

import type { CreatorCard as CreatorCardData } from '../types/catalog'
import { creatorPlace } from '../utils/format'
import { VerifiedBadge } from './VerifiedBadge'

export function CreatorCard({ creator }: { creator: CreatorCardData }) {
  const place = creatorPlace(creator)
  return (
    <Link to={`/c/${creator.slug}`} className="creator-card">
      <span className="avatar" aria-hidden="true">
        {creator.display_name.charAt(0).toUpperCase()}
      </span>
      <span className="creator-card-body">
        <strong>{creator.display_name}</strong>
        {creator.is_verified && <VerifiedBadge />}
        {place && <span className="muted">{place}</span>}
        <span className="muted">
          {creator.listing_count === 1 ? '1 listing' : `${creator.listing_count} listings`}
        </span>
      </span>
    </Link>
  )
}
