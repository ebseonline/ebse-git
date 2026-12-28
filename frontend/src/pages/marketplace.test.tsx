import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { RequireApprovedCreator, RequireAuth, RequireVerifiedEmail } from '../components/guards'
import * as auth from '../services/auth'
import * as catalog from '../services/catalog'
import { categories, page, productCard, productDetail, serviceCard } from '../test/catalogFixtures'
import { makeAuth, makePlace, makeUser, renderAt } from '../test/renderWithAuth'
import type { CreatorStatus } from '../types/creator'
import { ExplorePage } from './ExplorePage'
import { HomePage } from './HomePage'
import { ListingDetailPage } from './ListingDetailPage'
import { NeedsPage } from './NeedsPage'
import { OfferPage } from './OfferPage'

vi.mock('../services/catalog')
vi.mock('../services/auth', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/auth')>()),
  resendVerificationEmail: vi.fn(),
}))
const api = vi.mocked(catalog)
const resendVerificationEmail = vi.mocked(auth.resendVerificationEmail)

function httpError(status: number, data: unknown = {}) {
  const config = { headers: {} } as InternalAxiosRequestConfig
  return new AxiosError('fail', 'ERR', config, null, { status, data, statusText: '', headers: {}, config } as AxiosResponse)
}

beforeEach(() => {
  api.getCategories.mockResolvedValue(categories)
  api.getListings.mockResolvedValue(page([productCard(), serviceCard()]))
  api.getCreators.mockResolvedValue(page([]))
  api.getListingCities.mockResolvedValue(['Kochi'])
})

const lastQuery = () => api.getListings.mock.lastCall?.[0] ?? {}

describe('ExplorePage', () => {
  const routes = <Route path="/explore" element={<ExplorePage />} />

  it('lists products and services with type-appropriate prices', async () => {
    renderAt('/explore', routes)

    const teddy = (await screen.findByRole('heading', { name: 'Crochet Teddy' })).closest('article')!
    expect(within(teddy).getByText('₹450')).toBeInTheDocument()
    expect(within(teddy).getByText('Customisable')).toBeInTheDocument()
    expect(within(teddy).getByRole('link')).toHaveAttribute('href', '/l/crochet-teddy-1a2b3c4d')
    expect(within(teddy).getByText('Kakkanad, Kochi')).toBeInTheDocument()

    const mehndi = screen.getByRole('heading', { name: 'Bridal Mehndi' }).closest('article')!
    expect(within(mehndi).getByText('From ₹2,000 / hour')).toBeInTheDocument()
    expect(screen.getByText('2 results')).toBeInTheDocument()
  })

  it('turns the URL into API filters', async () => {
    renderAt('/explore?type=service&q=bridal&category=mehndi&min=500&max=3000&sort=-price&page=2', routes)
    await screen.findByText(/results/)
    expect(lastQuery()).toMatchObject({
      type: 'service',
      q: 'bridal',
      category: 'mehndi',
      min_price: '500',
      max_price: '3000',
      ordering: '-price',
      page: 2,
      page_size: 24,
    })
    expect(screen.getByRole('tab', { name: 'Services' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.queryByLabelText('Customisable products')).not.toBeInTheDocument()
  })

  it('updates the query when filters change and resets the page', async () => {
    const user = userEvent.setup()
    renderAt('/explore?page=3', routes)
    await screen.findByText('2 results')

    await user.click(screen.getByRole('tab', { name: 'Products' }))
    await waitFor(() => expect(lastQuery()).toMatchObject({ type: 'product', page: 1 }))

    await user.selectOptions(screen.getByLabelText('Category'), 'crochet')
    await waitFor(() => expect(lastQuery()).toMatchObject({ type: 'product', category: 'crochet' }))

    await user.click(screen.getByLabelText('Customisable products'))
    await waitFor(() => expect(lastQuery()).toMatchObject({ customisable: true }))

    await user.selectOptions(screen.getByLabelText('Sort by'), 'price')
    await waitFor(() => expect(lastQuery()).toMatchObject({ ordering: 'price' }))
  })

  it('applies the chosen city', async () => {
    renderAt('/explore', routes, makeAuth(), makePlace({ mode: 'city', city: 'Kochi' }))
    await screen.findByText('2 results')
    expect(lastQuery()).toMatchObject({ city: 'Kochi' })
    expect(screen.getByText('Showing: Kochi')).toBeInTheDocument()
    expect(screen.queryByLabelText('Within')).not.toBeInTheDocument()
  })

  it('applies "near me" with a radius and offers distance sorting', async () => {
    api.getListings.mockResolvedValue(page([productCard({ distance_km: 4 })]))
    renderAt('/explore?sort=distance', routes, makeAuth(), makePlace({ mode: 'near', lat: 9.98, lng: 76.3 }))
    expect(await screen.findByText(/about 4 km away/)).toBeInTheDocument()
    expect(lastQuery()).toMatchObject({ lat: 9.98, lng: 76.3, radius_km: 25, ordering: 'distance' })
    expect(screen.getByLabelText('Within')).toHaveValue('25')
  })

  it('falls back from distance sorting when no position is set', async () => {
    renderAt('/explore?sort=distance', routes)
    await screen.findByText('2 results')
    expect(lastQuery().ordering).toBe('newest')
  })

  it('shows an empty state with a way out', async () => {
    api.getListings.mockResolvedValue(page([]))
    renderAt('/explore?q=zzz', routes)
    expect(await screen.findByRole('heading', { name: 'Nothing matches yet' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Clear filters' })).toHaveAttribute('href', '/explore')
  })

  it('shows an error with retry', async () => {
    api.getListings.mockRejectedValueOnce(new AxiosError('Network Error', 'ERR_NETWORK'))
    renderAt('/explore', routes)
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach EBSE")
    await userEvent.setup().click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('2 results')).toBeInTheDocument()
  })

  const creator = {
    slug: 'sketchworld',
    display_name: 'Sketchworld',
    photo_thumbnail: null,
    bio: 'Posters',
    area: 'Kannur',
    city: 'Kannur',
    is_accepting_orders: true,
    is_verified: true,
    listing_count: 0,
  }

  it('shows verified creators on the All tab even when there are no listings', async () => {
    api.getListings.mockResolvedValue(page([]))
    api.getCreators.mockResolvedValue(page([creator]))
    renderAt('/explore?q=poster', routes)
    expect(await screen.findByRole('link', { name: /Sketchworld/ })).toHaveAttribute('href', '/c/sketchworld')
    expect(screen.getByRole('link', { name: 'All creators' })).toHaveAttribute('href', '/explore?type=creator&q=poster')
  })

  it('has a Creators tab that searches creators and drops listing filters', async () => {
    const user = userEvent.setup()
    api.getCreators.mockResolvedValue(page([creator]))
    renderAt('/explore?q=poster&min=100', routes, makeAuth(), makePlace({ mode: 'city', city: 'Kannur' }))
    await screen.findByText(/2 results/)
    expect(api.getCreators).not.toHaveBeenCalled() // a price filter is about listings only

    await user.click(screen.getByRole('tab', { name: 'Creators' }))
    expect(await screen.findByText(/1 verified creator/)).toBeInTheDocument()
    expect(api.getCreators.mock.lastCall?.[0]).toMatchObject({ q: 'poster', city: 'Kannur', page: 1 })
    expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: 'All' }))
    await screen.findByText(/2 results/)
    expect(lastQuery().min_price).toBeUndefined()
  })

  it('says so when no creators match', async () => {
    renderAt('/explore?type=creator&q=zzz', routes)
    expect(await screen.findByText('No creators found')).toBeInTheDocument()
  })

  it('paginates', async () => {
    api.getListings.mockResolvedValue(page([productCard()], 60))
    renderAt('/explore', routes)
    expect(await screen.findByText('Page 1 of 3')).toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(lastQuery().page).toBe(2))
  })
})

describe('ListingDetailPage', () => {
  const routes = <Route path="/l/:slug" element={<ListingDetailPage />} />

  it('shows a product with its details, creator and real ordering actions', async () => {
    api.getListing.mockResolvedValue(productDetail())
    renderAt('/l/crochet-teddy-1a2b3c4d', routes)

    expect(await screen.findByRole('heading', { level: 1, name: 'Crochet Teddy' })).toBeInTheDocument()
    expect(screen.getByText('₹450')).toBeInTheDocument()
    expect(screen.getByText('5 available')).toBeInTheDocument()
    expect(screen.getByText('3 days')).toBeInTheDocument()
    expect(screen.getByText('Any colour.')).toBeInTheDocument()
    expect(screen.getByText('Pickup · Courier')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Asha Studio' })).toHaveAttribute('href', '/c/asha-studio')
    expect(screen.getAllByText('Verified Creator').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: 'Handmade' })).toHaveAttribute('href', '/explore?category=handmade')

    // Gallery controls plus the ordering actions that now work; no price negotiation.
    const buttons = screen.getAllByRole('button').map((button) => button.getAttribute('aria-label') ?? button.textContent)
    expect(buttons).toEqual(['Photo 1 of 2', 'Photo 2 of 2', 'Add to cart'])
    expect(screen.getByRole('link', { name: 'Buy now' })).toBeInTheDocument()
    expect(screen.queryByText(/negotiat|counter-offer|make an offer/i)).not.toBeInTheDocument()
  })

  it('switches the main photo', async () => {
    api.getListing.mockResolvedValue(productDetail())
    renderAt('/l/crochet-teddy-1a2b3c4d', routes)
    const main = await screen.findByRole('img', { name: 'Crochet Teddy' })
    expect(main).toHaveAttribute('src', 'http://api.test/media/a.jpg')
    await userEvent.setup().click(screen.getByRole('button', { name: 'Photo 2 of 2' }))
    expect(screen.getByRole('img', { name: 'Crochet Teddy' })).toHaveAttribute('src', 'http://api.test/media/b.jpg')
  })

  it('shows service-specific details', async () => {
    api.getListing.mockResolvedValue(
      productDetail({
        listing_type: 'SERVICE',
        title: 'Bridal Mehndi',
        price: '2000.00',
        pricing_unit: 'PER_DAY',
        is_customisable: false,
        images: [],
        fulfilment: ['creator_travel', 'pickup', 'online'],
        product: null,
        service: { pricing_unit: 'PER_DAY', travel_charge: '300.00', expected_duration: '3 hours', experience_years: 6 },
        distance_km: 7,
      }),
    )
    renderAt('/l/bridal-mehndi', routes, makeAuth(), makePlace({ mode: 'near', lat: 9.98, lng: 76.3 }))

    expect(await screen.findByText('From ₹2,000 / day')).toBeInTheDocument()
    expect(api.getListing).toHaveBeenCalledWith('bridal-mehndi', { lat: 9.98, lng: 76.3 })
    expect(screen.getByText('6 years')).toBeInTheDocument()
    expect(screen.getByText('3 hours')).toBeInTheDocument()
    expect(screen.getByText('₹300')).toBeInTheDocument()
    expect(screen.getByText('Within 15 km of Kakkanad, Kochi')).toBeInTheDocument()
    expect(screen.getByText("Creator comes to you · At the creator's place · Online / remote")).toBeInTheDocument()
    expect(screen.getByText(/about 7 km away/)).toBeInTheDocument()
    expect(screen.queryByText(/available$/)).not.toBeInTheDocument()
  })

  it('shows not-found for hidden or missing listings', async () => {
    api.getListing.mockRejectedValue(httpError(404, { code: 'not_found', detail: 'Not found.' }))
    renderAt('/l/gone', routes)
    expect(await screen.findByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
  })
})

describe('HomePage', () => {
  const routes = <Route path="/" element={<HomePage />} />

  it('shows real sections and the first featured categories', async () => {
    api.getCreators.mockResolvedValue(
      page([{ slug: 'asha-studio', display_name: 'Asha Studio', photo_thumbnail: null, bio: '', area: 'Kakkanad', city: 'Kochi', is_accepting_orders: true, is_verified: true, listing_count: 2 }]),
    )
    renderAt('/', routes)

    expect(await screen.findByRole('link', { name: /Handmade/ })).toHaveAttribute('href', '/explore?category=handmade')
    expect(screen.getByRole('link', { name: /Explore more/ })).toHaveAttribute('href', '/categories')
    expect(await screen.findByRole('heading', { name: 'Newly added' })).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Verified creators' })).toBeInTheDocument()
    expect(screen.getByText('2 listings')).toBeInTheDocument()
    expect(lastQuery()).toMatchObject({ ordering: 'featured' })
    expect(screen.getByRole('link', { name: 'Post an “I Need…” request' })).toHaveAttribute('href', '/needs/new')
    expect(screen.queryByText(/top sellers|notifications/i)).not.toBeInTheDocument()
  })

  it('hides sections that have no data instead of showing placeholders', async () => {
    api.getCategories.mockResolvedValue([])
    api.getListings.mockResolvedValue(page([]))
    renderAt('/', routes)

    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Newly added' })).not.toBeInTheDocument())
    expect(screen.queryByRole('heading', { name: 'Categories' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Verified creators' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'How EBSE Works' })).toBeInTheDocument()
  })
})

describe('OfferPage', () => {
  const routes = <Route path="/offer" element={<OfferPage />} />
  const creator = (creator_status: CreatorStatus) =>
    makeAuth({
      status: 'authenticated',
      user: makeUser({ is_creator: true, creator_status, is_verified_creator: creator_status === 'APPROVED' }),
    })

  it('lets approved creators start a product or service', () => {
    renderAt('/offer', routes, creator('APPROVED'))
    expect(screen.getByRole('link', { name: 'List a product' })).toHaveAttribute('href', '/creator/listings/new/product')
    expect(screen.getByRole('link', { name: 'List a service' })).toHaveAttribute('href', '/creator/listings/new/service')
    expect(screen.getByRole('link', { name: 'View customer requests' })).toHaveAttribute('href', '/creator/requests')
    expect(screen.queryByRole('heading', { name: 'Your steps to start selling' })).not.toBeInTheDocument()
  })

  it.each([
    ['a guest', makeAuth(), 'Create your EBSE account', 'Sign up', '/register?next=%2Foffer'],
    ['a customer', makeAuth({ status: 'authenticated', user: makeUser() }), 'Create your creator profile', 'Become a Creator', '/become-creator'],
    ['a draft creator', creator('DRAFT'), 'Get approved by EBSE', 'Finish and submit my profile', '/creator'],
    ['a pending creator', creator('PENDING_REVIEW'), 'Get approved by EBSE', 'View status', '/creator'],
    ['a rejected creator', creator('REJECTED'), 'Get approved by EBSE', 'Update my profile', '/creator'],
    ['a suspended creator', creator('SUSPENDED'), 'Get approved by EBSE', 'View details', '/creator'],
  ])('shows %s the next step to start selling', (_who, auth, step, action, href) => {
    renderAt('/offer', routes, auth)
    const current = screen.getByText(step).closest('li')!
    expect(current).toHaveClass('checklist-current')
    expect(within(current).getByRole('link', { name: action })).toHaveAttribute('href', href)
    // The listing buttons stay clickable; the listing pages send people to the step they still need.
    expect(screen.getByRole('link', { name: 'List a product' })).toHaveAttribute('href', '/creator/listings/new/product')
    expect(screen.getByRole('link', { name: 'List a service' })).toHaveAttribute('href', '/creator/listings/new/service')
  })

  it('lets an unverified user resend the verification email from the checklist', async () => {
    resendVerificationEmail.mockResolvedValue(undefined)
    renderAt('/offer', routes, makeAuth({ status: 'authenticated', user: makeUser({ is_email_verified: false }) }))
    const current = screen.getByText('Verify your email address').closest('li')!
    expect(current).toHaveClass('checklist-current')
    expect(within(current).getByText(/asha@example.com/)).toBeInTheDocument()
    await userEvent.click(within(current).getByRole('button', { name: 'Resend verification email' }))
    expect(await within(current).findByText(/Email sent/)).toBeInTheDocument()
    expect(resendVerificationEmail).toHaveBeenCalledTimes(1)
  })

  it('explains customer requests on the same page', () => {
    renderAt('/offer', routes, makeAuth())
    expect(screen.getByRole('link', { name: 'How requests work' })).toHaveAttribute('href', '#how-requests-work')
    expect(screen.getByRole('heading', { name: 'How customer requests work' }).closest('section')).toHaveAttribute(
      'id',
      'how-requests-work',
    )
  })
})

describe('NeedsPage', () => {
  it('explains how it works and invites guests to log in', () => {
    renderAt('/needs', <Route path="/needs" element={<NeedsPage />} />)
    expect(screen.getByRole('link', { name: 'Post a request' })).toHaveAttribute('href', '/needs/new')
    expect(screen.getByRole('heading', { name: 'Creators reply' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Log in' })).toHaveAttribute('href', '/login?next=%2Fneeds')
  })
})

describe('approved-creator guard', () => {
  const routes = (
    <Route
      path="/creator/listings"
      element={
        <RequireAuth>
          <RequireVerifiedEmail action="offer products or services">
            <RequireApprovedCreator>
              <p>My listings</p>
            </RequireApprovedCreator>
          </RequireVerifiedEmail>
        </RequireAuth>
      }
    />
  )
  const as = (overrides: Parameters<typeof makeUser>[0]) =>
    makeAuth({ status: 'authenticated', user: makeUser(overrides) })

  it('sends each kind of user to the step they still need', () => {
    const { unmount } = renderAt('/creator/listings', routes, makeAuth())
    expect(screen.getByTestId('location')).toHaveTextContent('/login?next=%2Fcreator%2Flistings')
    unmount()

    const customer = renderAt('/creator/listings', routes, as({}))
    expect(screen.getByTestId('location')).toHaveTextContent('/become-creator')
    customer.unmount()

    const pending = renderAt('/creator/listings', routes, as({ is_creator: true, creator_status: 'PENDING_REVIEW' }))
    expect(screen.getByTestId('location')).toHaveTextContent('/creator')
    expect(screen.queryByText('My listings')).not.toBeInTheDocument()
    pending.unmount()

    const suspended = renderAt('/creator/listings', routes, as({ is_creator: true, creator_status: 'SUSPENDED' }))
    expect(screen.queryByText('My listings')).not.toBeInTheDocument()
    suspended.unmount()

    renderAt('/creator/listings', routes, as({ is_creator: true, creator_status: 'APPROVED', is_verified_creator: true }))
    expect(screen.getByText('My listings')).toBeInTheDocument()
  })
})
