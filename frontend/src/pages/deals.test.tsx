import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { QuotationCard } from '../components/QuotationCard'
import { QuotationForm } from '../components/QuotationForm'
import { UnreadContext } from '../context/unreadContext'
import { MainLayout } from '../layouts/MainLayout'
import * as catalog from '../services/catalog'
import * as creators from '../services/creators'
import * as marketplace from '../services/marketplace'
import { categories, productDetail } from '../test/catalogFixtures'
import { makeAuth, makeUser, renderAt } from '../test/renderWithAuth'
import type { Conversation, CreatorRequest, CustomerRequest, Message, Quotation } from '../types/marketplace'
import { CreatorRequestsPage } from './CreatorRequestsPage'
import { ListingDetailPage } from './ListingDetailPage'
import { MessagesPage } from './MessagesPage'
import { NewRequestPage } from './NewRequestPage'
import { RequestDetailPage } from './RequestDetailPage'

vi.mock('../services/catalog')
vi.mock('../services/marketplace')
vi.mock('../services/creators')
const catalogApi = vi.mocked(catalog)
const api = vi.mocked(marketplace)
const creatorApi = vi.mocked(creators)

const creatorBrief = { slug: 'asha-studio', display_name: 'Asha Studio', photo: null, is_verified: true }

function quotation(overrides: Partial<Quotation> = {}): Quotation {
  return {
    id: 'q1',
    status: 'SENT',
    total: '4950.00',
    message: 'Happy to help!',
    valid_until: new Date(Date.now() + 5 * 86_400_000).toISOString(),
    lines: [
      { kind: 'BASE', description: 'Both hands', amount: '4000.00' },
      { kind: 'TRAVEL', description: '', amount: '950.00' },
    ],
    creator: creatorBrief,
    requirement: { id: 'r1', title: 'Bridal mehndi' },
    created_at: '2026-11-01T10:00:00Z',
    responded_at: null,
    ...overrides,
  }
}

const baseRequest = {
  id: 'r1',
  title: 'Bridal mehndi',
  description: 'Both hands and feet.',
  status: 'OPEN' as const,
  category: { name: 'Mehndi', slug: 'mehndi', parent: null },
  listing: null,
  is_direct: false,
  area: 'Kakkanad',
  city: 'Kochi',
  is_remote_ok: false,
  needed_by: '2026-11-20',
  duration: '4 hours',
  budget: '5000.00',
  expires_at: new Date(Date.now() + 10 * 86_400_000).toISOString(),
  created_at: '2026-11-01T09:00:00Z',
}

function customerRequest(overrides: Partial<CustomerRequest> = {}): CustomerRequest {
  return { ...baseRequest, pincode: '', creator: null, quotation_count: 1, quotations: [quotation()], ...overrides }
}

function creatorRequest(overrides: Partial<CreatorRequest> = {}): CreatorRequest {
  return { ...baseRequest, customer_name: 'Ravi K.', distance_km: 6, my_quotation: null, ...overrides }
}

beforeEach(() => {
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  catalogApi.getCategories.mockResolvedValue(categories)
  catalogApi.getListingCities.mockResolvedValue([])
})

describe('QuotationForm', () => {
  it('sends only filled lines, shows the live total, and needs a total above zero', async () => {
    const user = userEvent.setup()
    const onSend = vi.fn().mockResolvedValue(quotation())
    render(<QuotationForm onSend={onSend} />)

    const send = screen.getByRole('button', { name: /Send quotation/ })
    expect(send).toBeDisabled()

    await user.type(screen.getByRole('spinbutton', { name: /Base price/ }), '4000')
    await user.type(screen.getByLabelText('Base price details'), 'Both hands')
    await user.type(screen.getByRole('spinbutton', { name: /^Travel/ }), '300')
    expect(screen.getByText('₹4,300', { selector: 'strong' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Add another line' }))
    await user.selectOptions(screen.getByLabelText('Valid for'), '14')
    await user.click(screen.getByRole('button', { name: 'Send quotation (₹4,300)' }))

    expect(onSend).toHaveBeenCalledWith({
      lines: [
        { kind: 'BASE', description: 'Both hands', amount: '4000' },
        { kind: 'TRAVEL', description: '', amount: '300' },
      ],
      message: '',
      valid_days: 14,
    })
  })
})

describe('QuotationCard', () => {
  it('shows lines and total, and lets the customer accept after confirming', async () => {
    const onAccept = vi.fn().mockResolvedValue(undefined)
    render(
      <MemoryRouter>
        <QuotationCard quotation={quotation()} onAccept={onAccept} onDecline={vi.fn()} />
      </MemoryRouter>,
    )
    const card = screen.getByRole('article', { name: 'Quotation' })
    expect(within(card).getByText('Base price')).toBeInTheDocument()
    expect(within(card).getByText('₹4,950')).toBeInTheDocument()
    expect(within(card).getByText(/5 days left|4 days left/)).toBeInTheDocument()

    await userEvent.setup().click(screen.getByRole('button', { name: 'Accept quotation' }))
    expect(window.confirm).toHaveBeenCalled()
    expect(onAccept).toHaveBeenCalledWith(expect.objectContaining({ id: 'q1' }))
  })

  it('has no actions once answered, and explains what happens after acceptance', () => {
    render(
      <MemoryRouter>
        <QuotationCard quotation={quotation({ status: 'ACCEPTED' })} onAccept={vi.fn()} onDecline={vi.fn()} />
      </MemoryRouter>,
    )
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.getByText(/The customer can now order and pay on EBSE/)).toBeInTheDocument()
  })
})

describe('ListingDetailPage actions', () => {
  const routes = <Route path="/l/:slug" element={<ListingDetailPage />} />

  it('offers "Customise this" on customisable products and messaging', async () => {
    catalogApi.getListing.mockResolvedValue(productDetail())
    renderAt('/l/teddy', routes)
    expect(await screen.findByRole('link', { name: 'Customise this' })).toHaveAttribute('href', '/needs/new?listing=crochet-teddy-1a2b3c4d')
    expect(screen.getByRole('link', { name: 'Message creator' })).toHaveAttribute(
      'href',
      '/messages/new?creator=asha-studio&listing=crochet-teddy-1a2b3c4d',
    )
  })

  it('offers "Request a custom quote" on services, nothing extra on plain products', async () => {
    catalogApi.getListing.mockResolvedValue(productDetail({ listing_type: 'SERVICE', is_customisable: false, product: null }))
    const { unmount } = renderAt('/l/mehndi', routes)
    expect(await screen.findByRole('link', { name: 'Request a custom quote' })).toBeInTheDocument()
    unmount()

    catalogApi.getListing.mockResolvedValue(productDetail({ is_customisable: false }))
    renderAt('/l/plain', routes)
    expect(await screen.findByRole('link', { name: 'Message creator' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Customise this' })).not.toBeInTheDocument()
  })

  it('shows no actions on your own listing', async () => {
    catalogApi.getListing.mockResolvedValue(productDetail())
    const me = makeUser({ is_creator: true, creator_status: 'APPROVED', creator_slug: 'asha-studio', is_verified_creator: true })
    renderAt('/l/teddy', routes, makeAuth({ status: 'authenticated', user: me }))
    expect(await screen.findByText('This is your listing.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Message creator' })).not.toBeInTheDocument()
  })
})

describe('NewRequestPage', () => {
  const routes = (
    <>
      <Route path="/needs/new" element={<NewRequestPage />} />
    </>
  )

  it('posts a general request with a category', async () => {
    const user = userEvent.setup()
    api.createRequest.mockResolvedValue(customerRequest({ id: 'new-1' }))
    renderAt('/needs/new', routes, makeAuth({ status: 'authenticated', user: makeUser() }))

    await user.selectOptions(await screen.findByLabelText('Category'), 'mehndi')
    await user.type(screen.getByLabelText('Short title'), 'Bridal mehndi')
    await user.type(screen.getByLabelText('Details'), 'Both hands')
    await user.type(screen.getByLabelText('City'), 'Kochi')
    await user.type(screen.getByLabelText('Budget in ₹ (optional)'), '5000')
    await user.click(screen.getByRole('button', { name: 'Post request' }))

    expect(api.createRequest).toHaveBeenCalledWith(
      expect.objectContaining({ category: 'mehndi', title: 'Bridal mehndi', city: 'Kochi', budget: '5000', needed_by: null }),
    )
    expect(await screen.findByTestId('location')).toHaveTextContent('/needs/new-1')
  })

  it('sends a private request about a listing', async () => {
    const user = userEvent.setup()
    catalogApi.getListing.mockResolvedValue(productDetail())
    api.createRequest.mockResolvedValue(customerRequest({ id: 'direct-1', is_direct: true }))
    renderAt('/needs/new?listing=crochet-teddy-1a2b3c4d', routes, makeAuth({ status: 'authenticated', user: makeUser() }))

    expect(await screen.findByRole('heading', { name: 'Ask for a customised version' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Short title')).toHaveValue('Customise: Crochet Teddy')
    await user.type(screen.getByLabelText('Details'), 'Blue, with a name tag')
    await user.click(screen.getByLabelText(/It can be done online or shipped/))
    await user.click(screen.getByRole('button', { name: 'Send request' }))

    const sent = api.createRequest.mock.lastCall![0]
    expect(sent).toMatchObject({ listing: 'crochet-teddy-1a2b3c4d', is_remote_ok: true })
    expect(sent).not.toHaveProperty('category')
  })
})

describe('RequestDetailPage', () => {
  it('lists quotations and accepts one', async () => {
    const user = userEvent.setup()
    api.getMyRequest
      .mockResolvedValueOnce(customerRequest())
      .mockResolvedValueOnce(customerRequest({ status: 'ACCEPTED', quotations: [quotation({ status: 'ACCEPTED' })] }))
    api.acceptQuotation.mockResolvedValue(quotation({ status: 'ACCEPTED' }))
    renderAt('/needs/r1', <Route path="/needs/:id" element={<RequestDetailPage />} />, makeAuth({ status: 'authenticated', user: makeUser() }))

    expect(await screen.findByRole('heading', { name: 'Quotations (1)' })).toBeInTheDocument()
    expect(screen.getByText('₹5,000')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Accept quotation' }))
    expect(api.acceptQuotation).toHaveBeenCalledWith('q1')
    expect(await screen.findByText('Quotation accepted')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Close request' })).not.toBeInTheDocument()
  })
})

describe('CreatorRequestsPage', () => {
  it('shows matching requests with distance, budget and direct ones highlighted', async () => {
    api.getRequestsForMe.mockResolvedValue([
      creatorRequest(),
      creatorRequest({ id: 'r2', title: 'Custom teddy', is_direct: true, my_quotation: quotation({ status: 'SENT' }) }),
    ])
    renderAt('/creator/requests', <Route path="/creator/requests" element={<CreatorRequestsPage />} />)

    const first = (await screen.findByText('Bridal mehndi')).closest('a')!
    expect(first).toHaveAttribute('href', '/creator/requests/r1')
    expect(within(first).getByText(/about 6 km away/)).toBeInTheDocument()
    expect(within(first).getByText('Budget ₹5,000')).toBeInTheDocument()
    const second = screen.getByText('Custom teddy').closest('a')!
    expect(within(second).getByText('Sent to you')).toBeInTheDocument()
    expect(within(second).getByText(/Your quote: Waiting for answer/)).toBeInTheDocument()
  })

  it('explains an empty feed', async () => {
    api.getRequestsForMe.mockResolvedValue([])
    renderAt('/creator/requests', <Route path="/creator/requests" element={<CreatorRequestsPage />} />)
    expect(await screen.findByText('No open requests for you right now')).toBeInTheDocument()
  })
})

describe('MessagesPage', () => {
  const conversation: Conversation = {
    id: 'c1',
    my_role: 'customer',
    other: { name: 'Asha Studio', creator_slug: 'asha-studio', photo: null, is_verified_creator: true },
    last_message: { body: 'Hi', is_mine: true },
    last_message_at: '2026-11-01T10:00:00Z',
    unread_count: 0,
  }
  const message = (overrides: Partial<Message>): Message => ({
    id: 'm1',
    kind: 'TEXT',
    body: 'Hi',
    is_mine: true,
    hidden_contact_info: false,
    listing: null,
    requirement: null,
    quotation: null,
    order: null,
    created_at: '2026-11-01T10:00:00Z',
    ...overrides,
  })
  const routes = <Route path="/messages/:id" element={<MessagesPage />} />
  const refresh = vi.fn()

  function renderThread() {
    return renderAt(
      '/messages/c1',
      <Route path="/messages/:id" element={<UnreadContext.Provider value={{ unread: 0, refresh }}><MessagesPage /></UnreadContext.Provider>} />,
      makeAuth({ status: 'authenticated', user: makeUser() }),
    )
  }

  beforeEach(() => {
    api.getConversations.mockResolvedValue([conversation])
    api.getConversation.mockResolvedValue(conversation)
    api.markConversationRead.mockResolvedValue()
  })

  it('shows the thread with a quotation card the customer can act on, and marks it read', async () => {
    api.getMessages.mockResolvedValue([
      message({ id: 'm1', body: 'Hi, free on 12 March?', listing: { slug: 'mehndi', title: 'Bridal Mehndi', listing_type: 'SERVICE' } }),
      message({ id: 'm2', kind: 'QUOTATION', is_mine: false, quotation: quotation(), requirement: { id: 'r1', title: 'Bridal mehndi' } }),
      message({ id: 'm3', kind: 'QUOTATION_DECLINED', body: 'Quotation declined for “Old”' }),
    ])
    void routes
    renderThread()

    expect(await screen.findByText('Hi, free on 12 March?')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'About: Bridal Mehndi' })).toHaveAttribute('href', '/l/mehndi')
    expect(screen.getByText(/Quotation received/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Accept quotation' })).toBeInTheDocument()
    expect(screen.getByText('Quotation declined for “Old”')).toBeInTheDocument()
    await waitFor(() => expect(api.markConversationRead).toHaveBeenCalledWith('c1'))
    await waitFor(() => expect(refresh).toHaveBeenCalled())
  })

  it('sends with Enter and shows when contact details were hidden', async () => {
    const user = userEvent.setup()
    api.getMessages.mockResolvedValue([message({ id: 'm1' })])
    api.sendMessage.mockResolvedValue(
      message({ id: 'm9', body: 'Call [contact details hidden]', hidden_contact_info: true, created_at: '2026-11-01T10:05:00Z' }),
    )
    renderThread()

    const box = await screen.findByLabelText('Message')
    await user.type(box, 'Call 98765 43210{Enter}')
    expect(api.sendMessage).toHaveBeenCalledWith('c1', 'Call 98765 43210')
    expect(await screen.findByText('Call [contact details hidden]')).toBeInTheDocument()
    expect(screen.getByText(/Contact details were hidden/)).toBeInTheDocument()
    expect(box).toHaveValue('')
  })

  it('starts a new conversation from a listing', async () => {
    const user = userEvent.setup()
    creatorApi.getPublicCreator.mockResolvedValue({
      slug: 'asha-studio', display_name: 'Asha Studio', photo: null, photo_thumbnail: null, portfolio: [], bio: '',
      area: '', city: '', service_radius_km: null, offers_pickup: true, offers_creator_delivery: false,
      offers_creator_travel: false, offers_courier: false, is_accepting_orders: true, is_verified: true,
    })
    catalogApi.getListing.mockResolvedValue(productDetail())
    api.startConversation.mockResolvedValue(conversation)
    renderAt(
      '/messages/new?creator=asha-studio&listing=crochet-teddy-1a2b3c4d',
      <Route path="/messages/new" element={<MessagesPage newConversation />} />,
      makeAuth({ status: 'authenticated', user: makeUser() }),
    )
    expect(await screen.findByText('About: Crochet Teddy')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Message'), 'Is blue available?{Enter}')
    expect(api.startConversation).toHaveBeenCalledWith({ creator: 'asha-studio', listing: 'crochet-teddy-1a2b3c4d', body: 'Is blue available?' })
    expect(await screen.findByTestId('location')).toHaveTextContent('/messages/c1')
  })
})

describe('header', () => {
  it('shows Messages with the unread count, and Requests for approved creators', () => {
    const user = makeUser({ is_creator: true, creator_status: 'APPROVED', is_verified_creator: true })
    renderAt(
      '/',
      <Route element={<UnreadContext.Provider value={{ unread: 3, refresh: vi.fn() }}><MainLayout /></UnreadContext.Provider>}>
        <Route path="/" element={<p>home</p>} />
      </Route>,
      makeAuth({ status: 'authenticated', user }),
    )
    expect(screen.getByRole('link', { name: /Messages/ })).toHaveTextContent('3')
    expect(screen.getByLabelText('3 unread')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Requests' })).toHaveAttribute('href', '/creator/requests')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'I Need…' })).toHaveAttribute('href', '/needs')
  })
})
