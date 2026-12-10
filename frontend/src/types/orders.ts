import type { Fulfilment } from './catalog'
import type { CreatorBrief, ListingBrief } from './marketplace'

export type OrderStatus =
  'AWAITING_PAYMENT' | 'PAID' | 'IN_PROGRESS' | 'DELIVERED' | 'COMPLETED' | 'CANCELLED' | 'PROBLEM_REPORTED'

export type OrderLineKind = 'ITEM' | 'BASE' | 'CUSTOMISATION' | 'TRAVEL' | 'DELIVERY' | 'OTHER'
export type OrderAction = 'pay' | 'start' | 'deliver' | 'complete' | 'cancel' | 'report_problem'

export interface OrderLine {
  kind: OrderLineKind
  description: string
  unit_price: string
  quantity: number
  /** "hour" / "day" for hourly or daily services. */
  unit_label: string
  amount: string
  listing: ListingBrief | null
}

/** Exactly one source: a listing (Buy/Book now), a creator's products in the cart, or a quotation. */
export interface CheckoutSource {
  listing?: string
  quantity?: number
  creator?: string
  quotation?: string
}

export interface CheckoutSummary {
  creator: CreatorBrief
  creator_area: string
  lines: OrderLine[]
  fulfilment_options: Fulfilment[]
  fulfilment: Fulfilment | null
  needs_address: boolean
  subtotal: string
  platform_fee: string
  total: string
  quotation: { id: string; title: string; requirement_id: string } | null
}

export interface DeliveryAddress {
  contact_name: string
  contact_phone: string
  address_line: string
  area: string
  city: string
  pincode: string
}

export interface PlaceOrderInput extends CheckoutSource, Partial<DeliveryAddress> {
  fulfilment: Fulfilment
  note?: string
}

export interface Order {
  id: string
  number: string
  status: OrderStatus
  status_label: string
  my_role: 'customer' | 'creator'
  creator: CreatorBrief
  creator_area: string
  customer_name: string
  fulfilment: Fulfilment
  lines: OrderLine[]
  subtotal: string
  platform_fee: string
  total: string
  note: string
  /** To the customer always; to the creator once paid. Null when not needed. */
  address: DeliveryAddress | null
  /** The other side's contact details, shared once the order is paid. */
  contact: { name: string; email: string; phone: string } | null
  quotation: { id: string; title: string; requirement_id: string } | null
  payment: {
    status: 'CREATED' | 'SUCCEEDED' | 'FAILED' | 'REFUNDED'
    is_test: boolean
    failure_reason: string
    reference: string
  } | null
  cancel_reason: string
  problem_note: string
  events: {
    to_status: OrderStatus
    by: 'customer' | 'creator' | 'ebse'
    note: string
    created_at: string
  }[]
  /** What I can do next (decided by the API). */
  actions: OrderAction[]
  auto_complete_at: string | null
  created_at: string
  paid_at: string | null
  delivered_at: string | null
  completed_at: string | null
  cancelled_at: string | null
}

export interface CartItem {
  id: string
  listing: {
    slug: string
    title: string
    price: string
    image: string | null
    stock: number
    is_available: boolean
  }
  quantity: number
  amount: string
}

export interface Cart {
  groups: {
    creator: { slug: string; display_name: string }
    items: CartItem[]
    subtotal: string
  }[]
  item_count: number
}
