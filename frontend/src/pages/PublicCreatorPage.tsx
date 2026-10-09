import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'

import { ListingGrid } from '../components/ListingCard'
import { PageLoader } from '../components/PageLoader'
import { VerifiedBadge } from '../components/VerifiedBadge'
import { parseApiError } from '../services/errors'
import { useAsync } from '../hooks/useAsync'
import { getListings } from '../services/catalog'
import { getPublicCreator } from '../services/creators'
import type { PublicCreatorProfile } from '../types/creator'
import { NotFoundPage } from './NotFoundPage'

const FULFILMENT_LABELS: [keyof PublicCreatorProfile, string][] = [
  ['offers_pickup', 'Pickup'],
  ['offers_creator_delivery', 'Delivery by creator'],
  ['offers_creator_travel', 'Creator travels to you'],
  ['offers_courier', 'Courier'],
]

type State =
  | { kind: 'loading'; slug: string | undefined }
  | { kind: 'loaded'; slug: string | undefined; profile: PublicCreatorProfile }
  | { kind: 'missing'; slug: string | undefined }
  | { kind: 'error'; slug: string | undefined; message: string }

function CreatorListings({ slug }: { slug: string }) {
  const { data, loading, error } = useAsync(`creator-listings:${slug}`, () => getListings({ creator: slug, page_size: 48 }))
  if (error || (data && data.results.length === 0)) return null
  return (
    <section className="creator-listings" aria-labelledby="creator-listings">
      <h2 id="creator-listings">Products and services</h2>
      <ListingGrid listings={data?.results} loading={loading} skeletons={3} />
    </section>
  )
}

export function PublicCreatorPage() {
  const { slug } = useParams()
  const [state, setState] = useState<State>({ kind: 'loading', slug })

  useEffect(() => {
    if (!slug) return
    let active = true
    getPublicCreator(slug)
      .then((profile) => active && setState({ kind: 'loaded', slug, profile }))
      .catch((error) => {
        if (!active) return
        const parsed = parseApiError(error)
        setState(parsed.status === 404 ? { kind: 'missing', slug } : { kind: 'error', slug, message: parsed.message })
      })
    return () => {
      active = false
    }
  }, [slug])

  if (!slug || state.kind === 'missing') return <NotFoundPage />
  if (state.slug !== slug || state.kind === 'loading') return <PageLoader />
  if (state.kind === 'error') return <p className="page">{state.message}</p>

  const { profile } = state
  const fulfilment = FULFILMENT_LABELS.filter(([key]) => profile[key]).map(([, label]) => label)
  const location = [profile.area, profile.city].filter(Boolean).join(', ')

  return (
    <section className="page">
      <div className="creator-header">
        <div className="avatar" aria-hidden="true">
          {profile.display_name.charAt(0).toUpperCase()}
        </div>
        <div>
          <h1>{profile.display_name}</h1>
          {profile.is_verified && <VerifiedBadge />}
          {location && <p className="muted">{location}</p>}
        </div>
      </div>

      {!profile.is_accepting_orders && (
        <p className="tag tag-warning">Currently not accepting orders</p>
      )}

      {profile.bio && <p className="creator-bio">{profile.bio}</p>}

      <dl className="details">
        {profile.service_radius_km && (
          <div>
            <dt>Serves</dt>
            <dd>Within {profile.service_radius_km} km</dd>
          </div>
        )}
        {fulfilment.length > 0 && (
          <div>
            <dt>Fulfilment</dt>
            <dd>{fulfilment.join(' · ')}</dd>
          </div>
        )}
      </dl>

      <CreatorListings slug={profile.slug} />
    </section>
  )
}
