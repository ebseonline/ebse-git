import { useState, type ReactNode } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { Avatar } from '../components/Avatar'
import { ImageGallery } from '../components/ImageGallery'
import { PageLoader } from '../components/PageLoader'
import { ErrorState } from '../components/States'
import { VerifiedBadge } from '../components/VerifiedBadge'
import { useAsync } from '../hooks/useAsync'
import { useAuth } from '../hooks/useAuth'
import { usePlace } from '../hooks/usePlace'
import { getListing } from '../services/catalog'
import { parseApiError } from '../services/errors'
import { addToCart } from '../services/orders'
import type { ListingDetail } from '../types/catalog'
import { creatorPlace, formatListingPrice, formatPrice, fulfilmentLabel } from '../utils/format'
import { NotFoundPage } from './NotFoundPage'

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function ProductFacts({ listing }: { listing: ListingDetail }) {
  const product = listing.product
  if (!product) return null
  return (
    <>
      <Fact label="Availability">
        {product.quantity > 0 ? (
          `${product.quantity} available`
        ) : (
          <span className="tag tag-warning">Out of stock</span>
        )}
      </Fact>
      {product.preparation_days !== null && (
        <Fact label="Ready in">
          {product.preparation_days === 0
            ? 'Ready now'
            : `${product.preparation_days} day${product.preparation_days === 1 ? '' : 's'}`}
        </Fact>
      )}
      {product.delivery_charge !== null && (
        <Fact label="Delivery charge">
          {Number(product.delivery_charge) === 0 ? 'Free' : formatPrice(product.delivery_charge)}
        </Fact>
      )}
      {product.is_customisable && (
        <Fact label="Customisation">
          {product.customisation_details || 'The creator can customise this product.'}
        </Fact>
      )}
    </>
  )
}

function ServiceFacts({ listing }: { listing: ListingDetail }) {
  const service = listing.service
  if (!service) return null
  const place = creatorPlace(listing.creator)
  return (
    <>
      {service.expected_duration && <Fact label="Typical duration">{service.expected_duration}</Fact>}
      {service.experience_years !== null && (
        <Fact label="Experience">
          {service.experience_years} year{service.experience_years === 1 ? '' : 's'}
        </Fact>
      )}
      {service.travel_charge !== null && (
        <Fact label="Travel charge">
          {Number(service.travel_charge) === 0 ? 'None' : formatPrice(service.travel_charge)}
        </Fact>
      )}
      {listing.fulfilment.includes('creator_travel') && listing.service_radius_km !== null && (
        <Fact label="Service area">
          Within {listing.service_radius_km} km{place ? ` of ${place}` : ''}
        </Fact>
      )}
    </>
  )
}

const MAX_PICK = 20

/** Buy now / Add to cart (products) or Book now (services). The API checks every rule again. */
function OrderActions({ listing }: { listing: ListingDetail }) {
  const { status } = useAuth()
  const navigate = useNavigate()
  const here = useLocation().pathname
  const [quantity, setQuantity] = useState(1)
  const [cart, setCart] = useState<{ busy: boolean; message: string | null; error: string | null }>({
    busy: false,
    message: null,
    error: null,
  })
  const isService = listing.listing_type === 'SERVICE'
  const unit = listing.pricing_unit === 'PER_HOUR' ? 'Hours' : listing.pricing_unit === 'PER_DAY' ? 'Days' : null
  const stock = listing.product?.quantity ?? 0
  if (!listing.creator.is_accepting_orders) return null
  if (!isService && stock === 0) return null

  const max = isService ? MAX_PICK : Math.min(stock, MAX_PICK)
  const pickQuantity = !isService || unit !== null
  const checkout = `/checkout?listing=${listing.slug}&qty=${quantity}`

  const add = async () => {
    if (status !== 'authenticated') {
      navigate(`/login?next=${encodeURIComponent(here)}`)
      return
    }
    setCart({ busy: true, message: null, error: null })
    try {
      await addToCart(listing.slug, quantity)
      setCart({ busy: false, message: 'Added to your cart.', error: null })
    } catch (error) {
      setCart({ busy: false, message: null, error: parseApiError(error).message })
    }
  }

  return (
    <div className="order-actions">
      {pickQuantity && (
        <label className="order-qty">
          {isService ? unit : 'Quantity'}
          <select value={quantity} onChange={(event) => setQuantity(Number(event.target.value))}>
            {Array.from({ length: max }, (_, i) => i + 1).map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="listing-actions">
        <Link
          to={status === 'authenticated' ? checkout : `/login?next=${encodeURIComponent(checkout)}`}
          className="button button-large button-accent"
        >
          {isService ? 'Book now' : 'Buy now'}
        </Link>
        {!isService && (
          <button type="button" className="button button-large button-secondary" onClick={add} disabled={cart.busy}>
            Add to cart
          </button>
        )}
      </div>
      {cart.message && (
        <p className="muted" role="status">
          {cart.message} <Link to="/cart">View cart</Link>
        </p>
      )}
      {cart.error && <p className="field-error">{cart.error}</p>}
    </div>
  )
}

/** Message the creator, and ask for a customised version / a quotation. Hidden on your own listing. */
function ListingActions({ listing }: { listing: ListingDetail }) {
  const { user } = useAuth()
  const ownListing = Boolean(user?.creator_slug && user.creator_slug === listing.creator.slug)
  if (ownListing) {
    return <p className="muted">This is your listing.</p>
  }
  const isService = listing.listing_type === 'SERVICE'
  const canRequest = isService || listing.is_customisable
  const messageLink = `/messages/new?creator=${listing.creator.slug}&listing=${listing.slug}`
  return (
    <>
      <OrderActions listing={listing} />
      <div className="listing-actions">
        {canRequest && listing.creator.is_accepting_orders && (
          <Link to={`/needs/new?listing=${listing.slug}`} className="button button-large button-secondary">
            {isService ? 'Request a custom quote' : 'Customise this'}
          </Link>
        )}
        <Link to={messageLink} className="button button-large button-ghost">
          Message creator
        </Link>
      </div>
    </>
  )
}

export function ListingDetailPage() {
  const { slug = '' } = useParams()
  const { place } = usePlace()
  const point = place.mode === 'near' ? { lat: place.lat, lng: place.lng } : undefined
  const { data: listing, error, loading, reload } = useAsync(`listing:${slug}:${JSON.stringify(point)}`, () =>
    getListing(slug, point),
  )

  if (error?.status === 404) return <NotFoundPage />
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!listing || (loading && listing.slug !== slug)) return <PageLoader />

  const { creator, category } = listing
  const isService = listing.listing_type === 'SERVICE'
  const creatorLocation = creatorPlace(creator)

  return (
    <article className="page listing-detail">
      <nav className="breadcrumbs" aria-label="Breadcrumb">
        <Link to="/explore">Explore</Link>
        {category.parent && (
          <>
            <span aria-hidden="true">›</span>
            <Link to={`/explore?category=${category.parent.slug}`}>{category.parent.name}</Link>
          </>
        )}
        <span aria-hidden="true">›</span>
        <Link to={`/explore?category=${category.slug}`}>{category.name}</Link>
      </nav>

      <div className="listing-detail-grid">
        <ImageGallery key={listing.slug} images={listing.images} title={listing.title} />

        <div className="listing-detail-info">
          <p className="listing-detail-chips">
            <span className="chip">{isService ? 'Service' : 'Product'}</span>
            {listing.is_customisable && <span className="chip">Customisable</span>}
          </p>
          <h1>{listing.title}</h1>
          <p className="listing-detail-price">{formatListingPrice(listing.price, listing.pricing_unit)}</p>

          {!creator.is_accepting_orders && (
            <p className="tag tag-warning">This creator is currently not accepting orders</p>
          )}

          <dl className="details">
            {isService ? <ServiceFacts listing={listing} /> : <ProductFacts listing={listing} />}
            {listing.fulfilment.length > 0 && (
              <Fact label={isService ? 'How it is provided' : 'How you get it'}>
                {listing.fulfilment.map((option) => fulfilmentLabel(option, listing.listing_type)).join(' · ')}
              </Fact>
            )}
          </dl>

          <ListingActions listing={listing} />

          <aside className="card creator-summary" aria-label="Creator">
            <Avatar name={creator.display_name} photo={creator.photo} />
            <div>
              <p className="creator-summary-name">
                <Link to={`/c/${creator.slug}`}>{creator.display_name}</Link>
                {creator.is_verified && <VerifiedBadge />}
              </p>
              <p className="muted">
                {[creatorLocation, listing.distance_km !== null ? `about ${listing.distance_km} km away` : null]
                  .filter(Boolean)
                  .join(' · ')}
              </p>
              <Link to={`/c/${creator.slug}`}>View creator profile</Link>
            </div>
          </aside>
        </div>
      </div>

      <section className="listing-description" aria-labelledby="listing-about">
        <h2 id="listing-about">{isService ? 'About this service' : 'About this product'}</h2>
        <p>{listing.description}</p>
      </section>
    </article>
  )
}
