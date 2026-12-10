import type { Cart, CheckoutSource, CheckoutSummary, Order, PlaceOrderInput } from '../types/orders'
import type { Fulfilment } from '../types/catalog'
import api from './api'

// Cart ------------------------------------------------------------------------------------------

export async function getCart(): Promise<Cart> {
  const { data } = await api.get<Cart>('/cart/')
  return data
}

export async function addToCart(listing: string, quantity: number): Promise<Cart> {
  const { data } = await api.post<Cart>('/cart/items/', { listing, quantity })
  return data
}

export async function updateCartItem(id: string, quantity: number): Promise<Cart> {
  const { data } = await api.patch<Cart>(`/cart/items/${id}/`, { quantity })
  return data
}

export async function removeCartItem(id: string): Promise<Cart> {
  const { data } = await api.delete<Cart>(`/cart/items/${id}/`)
  return data
}

// Checkout and orders ---------------------------------------------------------------------------

/** What the order would cost (nothing is saved). */
export async function getCheckoutSummary(
  source: CheckoutSource,
  fulfilment?: Fulfilment | null,
): Promise<CheckoutSummary> {
  const { data } = await api.post<CheckoutSummary>('/checkout/', {
    ...source,
    fulfilment: fulfilment ?? null,
  })
  return data
}

export async function placeOrder(input: PlaceOrderInput): Promise<Order> {
  const { data } = await api.post<Order>('/orders/', input)
  return data
}

export async function getMyOrders(): Promise<Order[]> {
  const { data } = await api.get<Order[]>('/orders/')
  return data
}

export async function getReceivedOrders(): Promise<Order[]> {
  const { data } = await api.get<Order[]>('/orders/received/')
  return data
}

export async function getOrder(id: string): Promise<Order> {
  const { data } = await api.get<Order>(`/orders/${id}/`)
  return data
}

/** Test mode: no money moves; the customer chooses the outcome. */
export async function payInTestMode(id: string, outcome: 'success' | 'failure'): Promise<Order> {
  const { data } = await api.post<Order>(`/orders/${id}/pay/`, { outcome })
  return data
}

const ACTION_PATHS = {
  start: 'start',
  deliver: 'deliver',
  complete: 'complete',
  cancel: 'cancel',
  report_problem: 'report-problem',
} as const

export async function orderAction(
  id: string,
  action: keyof typeof ACTION_PATHS,
  payload?: { reason?: string; note?: string },
): Promise<Order> {
  const { data } = await api.post<Order>(`/orders/${id}/${ACTION_PATHS[action]}/`, payload ?? {})
  return data
}
