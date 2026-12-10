import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as catalog from '../services/catalog'
import * as orders from '../services/orders'
import { productDetail } from '../test/catalogFixtures'
import { LocationProbe, makeAuth, makeUser, renderAt } from '../test/renderWithAuth'
import type { Cart, CheckoutSummary, Order } from '../types/orders'
import { CartPage } from './CartPage'
import { CheckoutPage } from './CheckoutPage'
import { ListingDetailPage } from './ListingDetailPage'
import { OrderDetailPage } from './OrderDetailPage'

vi.mock('../services/catalog')
vi.mock('../services/orders')
const catalogApi = vi.mocked(catalog)
const api = vi.mocked(orders)

const creator = { slug: 'asha-studio', display_name: 'Asha Studio', photo: null, is_verified: true }
const teddyLine = {
  kind: 'ITEM' as const,
  description: 'Crochet Teddy',
  unit_price: '450.00',
  quantity: 2,
  unit_label: '',
  amount: '900.00',
  listing: { slug: 'crochet-teddy-1a2b3c4d', title: 'Crochet Teddy', listing_type: 'PRODUCT' as const },
}

function summary(overrides: Partial<CheckoutSummary> = {}): CheckoutSummary {
  return {
    creator,
    creator_area: 'Kakkanad, Kochi',
    lines: [teddyLine],
    fulfilment_options: ['pickup', 'courier'],
    fulfilment: null,
    needs_address: false,
    subtotal: '900.00',
    platform_fee: '10.00',
    total: '910.00',
    quotation: null,
    ...overrides,
  }
}

function order(overrides: Partial<Order> = {}): Order {
  return {
    id: 'o1',
    number: 'EBK7M2Q9XA',
    status: 'AWAITING_PAYMENT',
    status_label: 'Awaiting payment',
    my_role: 'customer',
    creator,
    creator_area: 'Kakkanad, Kochi',
    customer_name: 'Ravi K.',
    fulfilment: 'pickup',
    lines: [teddyLine],
    subtotal: '900.00',
    platform_fee: '10.00',
    total: '910.00',
    note: '',
    address: null,
    contact: null,
    quotation: null,
    payment: null,
    cancel_reason: '',
    problem_note: '',
    events: [{ to_status: 'AWAITING_PAYMENT', by: 'customer', note: '', created_at: '2026-12-10T10:00:00Z' }],
    actions: ['pay', 'cancel'],
    auto_complete_at: null,
    created_at: '2026-12-10T10:00:00Z',
    paid_at: null,
    delivered_at: null,
    completed_at: null,
    cancelled_at: null,
    ...overrides,
  }
}

const signedIn = () => makeAuth({ status: 'authenticated', user: makeUser({ first_name: 'Ravi', last_name: 'Kumar' }) })

beforeEach(() => {
  vi.resetAllMocks()
})

describe('ListingDetailPage ordering', () => {
  const routes = (
    <>
      <Route path="/l/:slug" element={<ListingDetailPage />} />
      <Route path="*" element={<LocationProbe />} />
    </>
  )

  it('offers Buy now with a quantity and Add to cart', async () => {
    const user = userEvent.setup()
    catalogApi.getListing.mockResolvedValue(productDetail())
    api.addToCart.mockResolvedValue({ groups: [], item_count: 2 })
    renderAt('/l/teddy', routes, signedIn())

    await user.selectOptions(await screen.findByLabelText('Quantity'), '2')
    expect(screen.getByRole('link', { name: 'Buy now' })).toHaveAttribute(
      'href',
      '/checkout?listing=crochet-teddy-1a2b3c4d&qty=2',
    )
    await user.click(screen.getByRole('button', { name: 'Add to cart' }))
    expect(api.addToCart).toHaveBeenCalledWith('crochet-teddy-1a2b3c4d', 2)
    expect(await screen.findByText(/Added to your cart/)).toBeInTheDocument()
  })

  it('hides buying when out of stock, and offers Book now on services', async () => {
    catalogApi.getListing.mockResolvedValue(
      productDetail({ product: { quantity: 0, delivery_charge: null, is_customisable: false, customisation_details: '', preparation_days: null } }),
    )
    const { unmount } = renderAt('/l/teddy', routes, signedIn())
    expect(await screen.findByText('Out of stock')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Buy now' })).not.toBeInTheDocument()
    unmount()

    catalogApi.getListing.mockResolvedValue(
      productDetail({
        listing_type: 'SERVICE',
        pricing_unit: 'PER_HOUR',
        product: null,
        service: { pricing_unit: 'PER_HOUR', travel_charge: null, expected_duration: '', experience_years: null },
      }),
    )
    renderAt('/l/mehndi', routes, signedIn())
    expect(await screen.findByLabelText('Hours')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Book now' })).toHaveAttribute('href', expect.stringContaining('/checkout?listing='))
    expect(screen.queryByRole('button', { name: 'Add to cart' })).not.toBeInTheDocument()
  })

  it('sends visitors to log in first', async () => {
    catalogApi.getListing.mockResolvedValue(productDetail())
    renderAt('/l/teddy', routes)
    expect(await screen.findByRole('link', { name: 'Buy now' })).toHaveAttribute(
      'href',
      `/login?next=${encodeURIComponent('/checkout?listing=crochet-teddy-1a2b3c4d&qty=1')}`,
    )
  })
})

describe('CheckoutPage', () => {
  const routes = (
    <>
      <Route path="/checkout" element={<CheckoutPage />} />
      <Route path="/orders/:id" element={<LocationProbe />} />
    </>
  )

  it('asks for the address for courier and places the order', async () => {
    const user = userEvent.setup()
    api.getCheckoutSummary.mockImplementation(async (_source, fulfilment) =>
      fulfilment === 'courier'
        ? summary({
            fulfilment: 'courier',
            needs_address: true,
            lines: [teddyLine, { ...teddyLine, kind: 'DELIVERY', description: 'Delivery', quantity: 1, amount: '60.00', listing: null }],
            total: '970.00',
          })
        : summary(),
    )
    api.placeOrder.mockResolvedValue(order())
    renderAt('/checkout?listing=crochet-teddy-1a2b3c4d&qty=2', routes, signedIn())

    expect(await screen.findByText('₹910')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Place order' })).toBeDisabled()
    expect(screen.getByText(/Payments are in test mode/)).toBeInTheDocument()

    await user.click(screen.getByLabelText('Courier'))
    expect(await screen.findByText('₹970')).toBeInTheDocument()
    expect(api.getCheckoutSummary).toHaveBeenLastCalledWith({ listing: 'crochet-teddy-1a2b3c4d', quantity: 2 }, 'courier')
    expect(screen.getByLabelText('Name')).toHaveValue('Ravi Kumar')
    await user.type(screen.getByLabelText('Phone number'), '9847012345')
    await user.type(screen.getByLabelText('House / flat, street'), '12 Rose Street')
    await user.type(screen.getByLabelText('City'), 'Kochi')
    await user.type(screen.getByLabelText('Pincode'), '682024')
    await user.click(screen.getByRole('button', { name: 'Place order' }))

    expect(api.placeOrder).toHaveBeenCalledWith(
      expect.objectContaining({
        listing: 'crochet-teddy-1a2b3c4d',
        quantity: 2,
        fulfilment: 'courier',
        contact_phone: '9847012345',
        pincode: '682024',
      }),
    )
    expect(await screen.findByTestId('location')).toHaveTextContent('/orders/o1')
  })

  it('shows why an order cannot be placed', async () => {
    api.getCheckoutSummary.mockRejectedValue(
      Object.assign(new Error('x'), {
        isAxiosError: true,
        response: { status: 409, data: { code: 'already_ordered', detail: 'You have already placed an order for this quotation.' } },
      }),
    )
    renderAt('/checkout?quotation=q1', routes, signedIn())
    expect(await screen.findByText('You have already placed an order for this quotation.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'My orders' })).toBeInTheDocument()
  })
})

describe('OrderDetailPage', () => {
  const routes = <Route path="/orders/:id" element={<OrderDetailPage />} />

  it('pays in test mode and shows the creator contact afterwards', async () => {
    const user = userEvent.setup()
    api.getOrder.mockResolvedValue(order())
    api.payInTestMode.mockResolvedValue(
      order({
        status: 'PAID',
        actions: ['cancel'],
        payment: { status: 'SUCCEEDED', is_test: true, failure_reason: '', reference: 'test_1' },
        contact: { name: 'Asha Studio', email: 'asha@example.com', phone: '9876543210' },
      }),
    )
    renderAt('/orders/o1', routes, signedIn())

    expect(await screen.findByText(/no real money is taken/)).toBeInTheDocument()
    expect(screen.getByText('Contact details are shared once the order is paid.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pay ₹910 (test)' }))
    expect(api.payInTestMode).toHaveBeenCalledWith('o1', 'success')
    expect(await screen.findByRole('link', { name: 'asha@example.com' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Pay/ })).not.toBeInTheDocument()
  })

  it('shows only the actions the API allows, and reports a problem', async () => {
    const user = userEvent.setup()
    api.getOrder.mockResolvedValue(order({ status: 'DELIVERED', actions: ['complete', 'report_problem'], auto_complete_at: '2026-12-15T10:00:00Z' }))
    api.orderAction.mockResolvedValue(order({ status: 'PROBLEM_REPORTED', actions: [] }))
    renderAt('/orders/o1', routes, signedIn())

    expect(await screen.findByRole('button', { name: "Confirm it's complete" })).toBeInTheDocument()
    expect(screen.getByText(/completes automatically on/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel order' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Report a problem' }))
    await user.type(screen.getByLabelText('What went wrong?'), 'Wrong colour')
    await user.click(screen.getByRole('button', { name: 'Report problem' }))
    expect(api.orderAction).toHaveBeenCalledWith('o1', 'report_problem', { note: 'Wrong colour' })
    expect(await screen.findByText('Problem reported · EBSE is looking into it')).toBeInTheDocument()
  })
})

describe('CartPage', () => {
  it('groups items by creator, each checked out separately', async () => {
    const user = userEvent.setup()
    const item = (id: string, title: string, available = true) => ({
      id,
      listing: { slug: `${id}-slug`, title, price: '450.00', image: null, stock: 5, is_available: available },
      quantity: 1,
      amount: '450.00',
    })
    const cart: Cart = {
      item_count: 2,
      groups: [
        { creator: { slug: 'asha-studio', display_name: 'Asha Studio' }, items: [item('a', 'Crochet Teddy')], subtotal: '450.00' },
        { creator: { slug: 'meera', display_name: 'Meera Crafts' }, items: [item('b', 'Vase', false)], subtotal: '450.00' },
      ],
    }
    api.getCart.mockResolvedValue(cart)
    api.removeCartItem.mockResolvedValue({ item_count: 1, groups: [cart.groups[0]] })
    renderAt('/cart', <Route path="/cart" element={<CartPage />} />, signedIn())

    expect(await screen.findByText(/Each creator is checked out and paid separately/)).toBeInTheDocument()
    const asha = screen.getByRole('region', { name: 'From Asha Studio' })
    expect(within(asha).getByRole('link', { name: 'Check out' })).toHaveAttribute('href', '/checkout?creator=asha-studio')
    const meera = screen.getByRole('region', { name: 'From Meera Crafts' })
    expect(within(meera).queryByRole('link', { name: 'Check out' })).not.toBeInTheDocument()

    await user.click(within(meera).getByRole('button', { name: 'Remove' }))
    expect(api.removeCartItem).toHaveBeenCalledWith('b')
    await waitFor(() => expect(screen.queryByText('Meera Crafts')).not.toBeInTheDocument())
  })
})
