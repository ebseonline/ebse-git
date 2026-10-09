import { Link, useSearchParams } from 'react-router-dom'

import { ListingGrid } from '../components/ListingCard'
import { Pagination } from '../components/Pagination'
import { EmptyState, ErrorState } from '../components/States'
import { placeLabel, placeParams } from '../context/placeContext'
import { useAsync } from '../hooks/useAsync'
import { usePlace } from '../hooks/usePlace'
import { getCategories, getListings } from '../services/catalog'
import type { ListingOrdering, ListingQuery } from '../types/catalog'

const PAGE_SIZE = 24
const TABS = [
  { value: '', label: 'All' },
  { value: 'product', label: 'Products' },
  { value: 'service', label: 'Services' },
] as const
const RADII = [5, 10, 25, 50, 100]
const DEFAULT_RADIUS = 25

/** Filters live in the URL, so results can be shared, bookmarked and navigated with Back. */
export function ExplorePage() {
  const [params, setParams] = useSearchParams()
  const { place } = usePlace()
  const categories = useAsync('categories', getCategories)

  const type = params.get('type') === 'product' || params.get('type') === 'service' ? params.get('type')! : ''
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

  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (!('page' in changes)) next.delete('page')
    setParams(next)
  }

  const hasFilters = ['q', 'category', 'min', 'max', 'customisable'].some((key) => params.has(key))
  const visibleCategories = (categories.data ?? []).filter(
    (category) => !type || category.kind === 'BOTH' || category.kind.toLowerCase() === type,
  )
  const results = listings.data?.results
  const count = listings.data?.count ?? 0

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
            onClick={() => update({ type: tab.value || null, customisable: tab.value === 'service' ? null : params.get('customisable') })}
          >
            {tab.label}
          </button>
        ))}
      </div>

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

        {place.mode === 'near' && (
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
        )}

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
    </section>
  )
}
