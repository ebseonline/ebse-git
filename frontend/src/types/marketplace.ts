import type { ListingCategory, ListingType } from './catalog'

export type RequestStatus = 'OPEN' | 'ACCEPTED' | 'CLOSED' | 'EXPIRED'
export type QuotationStatus = 'SENT' | 'ACCEPTED' | 'DECLINED' | 'WITHDRAWN' | 'CLOSED' | 'EXPIRED'
export type QuotationLineKind = 'BASE' | 'CUSTOMISATION' | 'TRAVEL' | 'DELIVERY' | 'OTHER'

export interface CreatorBrief {
  slug: string
  display_name: string
  photo: string | null
  is_verified: boolean
}

export interface ListingBrief {
  slug: string
  title: string
  listing_type: ListingType
}

export interface QuotationLine {
  kind: QuotationLineKind
  description: string
  amount: string
}

export interface Quotation {
  id: string
  status: QuotationStatus
  total: string
  message: string
  valid_until: string
  lines: QuotationLine[]
  creator: CreatorBrief
  requirement: { id: string; title: string }
  created_at: string
  responded_at: string | null
}

interface RequestBase {
  id: string
  title: string
  description: string
  status: RequestStatus
  category: ListingCategory
  listing: ListingBrief | null
  is_direct: boolean
  area: string
  city: string
  is_remote_ok: boolean
  needed_by: string | null
  duration: string
  budget: string | null
  expires_at: string
  created_at: string
}

/** The customer's own request, with every quotation received. */
export interface CustomerRequest extends RequestBase {
  pincode: string
  creator: CreatorBrief | null
  quotation_count: number
  quotations: Quotation[]
}

/** A request as a creator sees it. */
export interface CreatorRequest extends RequestBase {
  customer_name: string
  distance_km: number | null
  my_quotation: Quotation | null
}

export interface RequestInput {
  category?: string | null
  listing?: string
  title: string
  description: string
  area?: string
  city?: string
  pincode?: string
  latitude?: number | null
  longitude?: number | null
  is_remote_ok?: boolean
  needed_by?: string | null
  duration?: string
  budget?: string | null
}

export interface QuotationInput {
  lines: { kind: QuotationLineKind; description: string; amount: string }[]
  message: string
  valid_days: number
}

export type MessageKind =
  | 'TEXT'
  | 'REQUEST'
  | 'QUOTATION'
  | 'QUOTATION_ACCEPTED'
  | 'QUOTATION_DECLINED'
  | 'QUOTATION_WITHDRAWN'
  | 'ORDER'

export interface Message {
  id: string
  kind: MessageKind
  /** Contact details already hidden by the API. */
  body: string
  is_mine: boolean
  hidden_contact_info: boolean
  listing: ListingBrief | null
  requirement: { id: string; title: string } | null
  quotation: Quotation | null
  order: { id: string; number: string; status: string } | null
  created_at: string
}

export interface Conversation {
  id: string
  my_role: 'customer' | 'creator'
  other: { name: string; creator_slug: string | null; photo: string | null; is_verified_creator: boolean }
  last_message: { body: string; is_mine: boolean } | null
  last_message_at: string | null
  unread_count: number
}
