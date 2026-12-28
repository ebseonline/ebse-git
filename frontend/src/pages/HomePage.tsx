import { Link } from 'react-router-dom'

import { CategoryTile } from '../components/CategoryTile'
import { CreatorCard } from '../components/CreatorCard'
import { ListingGrid } from '../components/ListingCard'
import { SearchBar } from '../components/SearchBar'
import { useAsync } from '../hooks/useAsync'
import { usePlace } from '../hooks/usePlace'
import { getCategories, getCreators, getListings } from '../services/catalog'

const STEPS = [
  { title: 'Discover', text: 'Find products, services and creators near you.' },
  { title: 'Connect', text: 'Talk to creators about exactly what you need.' },
  { title: 'Buy / Customise', text: 'Buy ready-made, or ask for changes and get a quotation.' },
  { title: 'Receive', text: 'Pick up, get it delivered, or have the creator come to you.' },
]

const FEATURED_TILES = 4
const NEW_LISTINGS = 8

export function HomePage() {
  const { place } = usePlace()
  // A location only adds approximate distances here; it doesn't hide anything on the home page.
  const point = place.mode === 'near' ? { lat: place.lat, lng: place.lng } : {}

  const categories = useAsync('categories', getCategories)
  const listings = useAsync(`home-listings:${JSON.stringify(point)}`, () =>
    getListings({ ordering: 'featured', page_size: NEW_LISTINGS, ...point }),
  )
  const creators = useAsync('home-creators', () => getCreators({ page_size: 4 }))

  const featured = (categories.data ?? []).filter((category) => category.is_featured).slice(0, FEATURED_TILES)
  const newListings = listings.data?.results
  const verifiedCreators = creators.data?.results ?? []

  return (
    <>
      <section className="hero">
        <div className="container hero-inner">
          <h1>
            Everyone Buys. <span className="accent-text">Everyone Sells.</span>
          </h1>
          <p className="hero-lead">Find products, creators &amp; services near you.</p>
          <SearchBar large />
          <p className="hero-sub">
            Handmade products and trusted local services, from creators verified by EBSE.
          </p>
        </div>
      </section>

      {/* Sections appear only when there is real data to show. */}
      {featured.length > 0 && (
        <section className="section" aria-labelledby="home-categories">
          <div className="container">
            <div className="section-heading">
              <h2 id="home-categories">Categories</h2>
              <Link to="/categories">All categories</Link>
            </div>
            <div className="category-grid">
              {featured.map((category) => (
                <CategoryTile key={category.slug} category={category} />
              ))}
              <Link to="/categories" className="category-tile category-tile-more">
                <span className="category-tile-name">Explore more</span>
                <span className="category-tile-kind">All product and service categories</span>
              </Link>
            </div>
          </div>
        </section>
      )}

      {(newListings === undefined || newListings.length > 0) && !listings.error && (
        <section className="section" aria-labelledby="home-new">
          <div className="container">
            <div className="section-heading">
              <h2 id="home-new">Newly added</h2>
              <Link to="/explore">Explore all</Link>
            </div>
            <ListingGrid listings={newListings} loading={listings.loading} skeletons={4} />
          </div>
        </section>
      )}

      {verifiedCreators.length > 0 && (
        <section className="section" aria-labelledby="home-creators">
          <div className="container">
            <div className="section-heading">
              <h2 id="home-creators">Verified creators</h2>
              <Link to="/explore?type=creator">All creators</Link>
            </div>
            <div className="creator-grid">
              {verifiedCreators.map((creator) => (
                <CreatorCard key={creator.slug} creator={creator} />
              ))}
            </div>
          </div>
        </section>
      )}

      <section className="section">
        <div className="container cta-grid">
          <div className="cta-card cta-card-brand">
            <h2>Sell a product or offer a service</h2>
            <p>Turn your skills into opportunities. List what you make or do, and reach customers near you.</p>
            <Link to="/offer" className="button button-accent">
              Start offering
            </Link>
          </div>
          <div className="cta-card">
            <h2>Can't find what you're looking for?</h2>
            <p>Tell creators what you need. Verified creators near you send quotations, and you choose.</p>
            <Link to="/needs/new" className="button button-secondary">
              Post an “I Need…” request
            </Link>
          </div>
        </div>
      </section>

      <section className="section" aria-labelledby="how-it-works">
        <div className="container">
          <h2 id="how-it-works" className="centered">
            How EBSE Works
          </h2>
          <ol className="steps">
            {STEPS.map((step, index) => (
              <li key={step.title} className="step">
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
    </>
  )
}
