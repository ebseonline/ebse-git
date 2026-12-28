import { Link, useSearchParams } from 'react-router-dom'

import { CreatorCard } from '../components/CreatorCard'
import { ListingGrid } from '../components/ListingCard'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState } from '../components/States'
import { placeLabel, placeParams } from '../context/placeContext'
import { useAsync } from '../hooks/useAsync'
import { usePlace } from '../hooks/usePlace'
import { getCategories, getCreators, getListings } from '../services/catalog'
import type { CreatorQuery, ListingOrdering, ListingQuery } from '../types/catalog'

const PAGE_SIZE = 24
const TABS = [
  { value: '', label: 'All' },
  { value: 'product', label: 'Products' },
  { value: 'service', label: 'Services' },
  { value: 'creator', label: 'Creators' },
] as const
const RADII = [5, 10, 25, 50, 100]
const DEFAULT_RADIUS = 25
const CREATOR_PREVIEW = 4
// Filters that only make sense for listings; dropped when switching to the Creators tab.
const LISTING_FILTERS = ['category', 'min', 'max', 'customisable', 'sort']

type Update = (changes: Record<string, string | null>) => void

/** Filters live in the URL, so results can be shared, bookmarked and navigated with Back. */
export function ExplorePage() {
  const [params, setParams] = useSearchParams()
  const { place } = usePlace()
  const type = TABS.find((tab) => tab.value === params.get('type'))?.value ?? ''

  const update: Update = (changes) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (!('page' in changes)) next.delete('page')
    setParams(next)
  }

  const selectTab = (value: string) => {
    const dropped = value === 'creator' ? LISTING_FILTERS : value === 'service' ? ['customisable'] : []
    update({ ...Object.fromEntries(dropped.map((key) => [key, null])), type: value || null })
  }

  return (
    <section className="page">
      <div className="page-heading">
        <h1>Explore</h1>
        <p className="muted">
          {place.mode === 'anywhere' ? 'Showing all locations' : `Showing: ${placeLabel(place)}`}
        </p>
      </div>

      <div className="tabs" role="tablist" aria-label="Listing type">
        {TABS.map((tab) => (
          <button
            key={tab.label}
            type="button"
            role="tab"
            aria-selected={type === tab.value}
            className={`tab${type === tab.value ? ' is-active' : ''}`}
            onClick={() => selectTab(tab.value)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {type === 'creator' ? <CreatorResults update={update} /> : <ListingResults type={type} update={update} />}
    </section>
  )
}

function RadiusFilter({ radius, update }: { radius: number; update: Update }) {
  return (
    <label className="filter filter-small">
      <span>Within</span>
      <select value={radius} onChange={(event) => update({ radius: event.target.value })}>
        {RADII.map((km) => (
          <option key={km} value={km}>
            {km} km
          </option>
        ))}
      </select>
    </label>
  )
}

function CreatorResults({ update }: { update: Update }) {
  const [params] = useSearchParams()
  const { place } = usePlace()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const radius = Number(params.get('radius')) || DEFAULT_RADIUS
  const q = params.get('q') ?? undefined
  const query: CreatorQuery = { q, page, page_size: PAGE_SIZE, ...placeParams(place, radius) }
  const creators = useAsync(JSON.stringify(query), () => getCreators(query))
  const count = creators.data?.count ?? 0

  if (creators.error) return <ErrorState message={creators.error.message} onRetry={creators.reload} />
  return (
    <>
      {place.mode === 'near' && (
        <form className="filters" onSubmit={(event) => event.preventDefault()} aria-label="Filters">
          <RadiusFilter radius={radius} update={update} />
        </form>
      )}
      {!creators.data ? (
        <p className="muted">Loading creators…</p>
      ) : count === 0 ? (
        <EmptyState title="No creators found">
          <p>
            {q || place.mode !== 'anywhere'
              ? 'Try a different search or location.'
              : 'Creators are just getting started. Check back soon.'}
          </p>
          {q && <Link to="/explore?type=creator">Clear search</Link>}
        </EmptyState>
      ) : (
        <>
          <p className="muted results-count" aria-live="polite">
            {count === 1 ? '1 verified creator' : `${count} verified creators`}
            {q ? ` for “${q}”` : ''}
          </p>
          <div className="creator-grid">
            {creators.data.results.map((creator) => (
              <CreatorCard key={creator.slug} creator={creator} />
            ))}
          </div>
          <Pagination page={page} pageSize={PAGE_SIZE} count={count} onChange={(next) => update({ page: next > 1 ? String(next) : null })} />
        </>
      )}
    </>
  )
}

/** A few matching creators above the listings on the All tab; hidden if there are none. */
function CreatorPreview({ radius }: { radius: number }) {
  const [params] = useSearchParams()
  const { place } = usePlace()
  const query: CreatorQuery = {
    q: params.get('q') ?? undefined,
    page_size: CREATOR_PREVIEW,
    ...placeParams(place, radius),
  }
  const creators = useAsync(JSON.stringify(query), () => getCreators(query))
  if (!creators.data?.results.length) return null

  const all = new URLSearchParams({ type: 'creator' })
  for (const key of ['q', 'radius']) {
    const value = params.get(key)
    if (value) all.set(key, value)
  }
  return (
    <section className="explore-creators" aria-labelledby="explore-creators">
      <div className="section-heading">
        <h2 id="explore-creators">Verified creators</h2>
        <Link to={`/explore?${all}`}>All creators</Link>
      </div>
      <div className="creator-grid">
        {creators.data.results.map((creator) => (
          <CreatorCard key={creator.slug} creator={creator} />
        ))}
      </div>
    </section>
  )
}

function ListingResults({ type, update }: { type: string; update: Update }) {
  const [params] = useSearchParams()
  const { place } = usePlace()
  const categories = useAsync('categories', getCategories)

  const page = Math.max(1, Number(params.get('page')) || 1)
  const radius = Number(params.get('radius')) || DEFAULT_RADIUS
  const ordering = (params.get('sort') ?? 'newest') as ListingOrdering

  const query: ListingQuery = {
    type: (type || undefined) as ListingQuery['type'],
    q: params.get('q') ?? undefined,
    category: params.get('category') ?? undefined,
    min_price: params.get('min') ?? undefined,
    max_price: params.get('max') ?? undefined,
    customisable: params.get('customisable') === '1',
    ordering: ordering === 'distance' && place.mode !== 'near' ? 'newest' : ordering,
    page,
    page_size: PAGE_SIZE,
    ...placeParams(place, radius),
  }
  const listings = useAsync(JSON.stringify(query), () => getListings(query))

  const hasFilters = ['q', 'category', 'min', 'max', 'customisable'].some((key) => params.has(key))
  const visibleCategories = (categories.data ?? []).filter(
    (category) => !type || category.kind === 'BOTH' || category.kind.toLowerCase() === type,
  )
  const results = listings.data?.results
  const count = listings.data?.count ?? 0

  return (
    <>
      <form className="filters" onSubmit={(event) => event.preventDefault()} aria-label="Filters">
        <label className="filter">
          <span>Category</span>
          <select value={params.get('category') ?? ''} onChange={(event) => update({ category: event.target.value || null })}>
            <option value="">All categories</option>
            {visibleCategories.map((category) =>
              category.children.length === 0 ? (
                <option key={category.slug} value={category.slug}>
                  {category.name}
                </option>
              ) : (
                <optgroup key={category.slug} label={category.name}>
                  <option value={category.slug}>All {category.name}</option>
                  {category.children.map((child) => (
                    <option key={child.slug} value={child.slug}>
                      {child.name}
                    </option>
                  ))}
                </optgroup>
              ),
            )}
          </select>
        </label>

        <label className="filter filter-small">
          <span>Min price (₹)</span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            defaultValue={params.get('min') ?? ''}
            key={`min-${params.get('min') ?? ''}`}
            onBlur={(event) => update({ min: event.target.value || null })}
          />
        </label>
        <label className="filter filter-small">
          <span>Max price (₹)</span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            defaultValue={params.get('max') ?? ''}
            key={`max-${params.get('max') ?? ''}`}
            onBlur={(event) => update({ max: event.target.value || null })}
          />
        </label>

        {place.mode === 'near' && <RadiusFilter radius={radius} update={update} />}

        <label className="filter">
          <span>Sort by</span>
          <select value={query.ordering} onChange={(event) => update({ sort: event.target.value === 'newest' ? null : event.target.value })}>
            <option value="newest">Newest</option>
            <option value="price">Price: low to high</option>
            <option value="-price">Price: high to low</option>
            {place.mode === 'near' && <option value="distance">Nearest</option>}
          </select>
        </label>

        {type !== 'service' && (
          <label className="filter-check">
            <input
              type="checkbox"
              checked={params.get('customisable') === '1'}
              onChange={(event) => update({ customisable: event.target.checked ? '1' : null })}
            />
            Customisable products
          </label>
        )}
      </form>

      {!type && page === 1 && !LISTING_FILTERS.some((key) => params.has(key)) && <CreatorPreview radius={radius} />}

      {listings.error ? (
        <ErrorState message={listings.error.message} onRetry={listings.reload} />
      ) : results && results.length === 0 ? (
        <EmptyState title="Nothing matches yet">
          <p>
            {hasFilters || place.mode !== 'anywhere'
              ? 'Try removing a filter or choosing a different location.'
              : 'Creators are just getting started. Check back soon.'}
          </p>
          {hasFilters && <Link to={type ? `/explore?type=${type}` : '/explore'}>Clear filters</Link>}
        </EmptyState>
      ) : (
        <>
          {results && (
            <p className="muted results-count" aria-live="polite">
              {count === 1 ? '1 result' : `${count} results`}
              {params.get('q') ? ` for “${params.get('q')}”` : ''}
            </p>
          )}
          <ListingGrid listings={results} loading={listings.loading} />
          <Pagination page={page} pageSize={PAGE_SIZE} count={count} onChange={(next) => update({ page: next > 1 ? String(next) : null })} />
        </>
      )}
    </>
  )
}
