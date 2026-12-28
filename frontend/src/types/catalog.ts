export type ListingType = 'PRODUCT' | 'SERVICE'
export type ListingStatus = 'DRAFT' | 'PUBLISHED' | 'PAUSED' | 'ARCHIVED' | 'REMOVED'
export type CategoryKind = 'PRODUCT' | 'SERVICE' | 'BOTH'
export type PricingUnit = 'FIXED' | 'PER_HOUR' | 'PER_DAY'
export type Fulfilment = 'pickup' | 'creator_delivery' | 'creator_travel' | 'courier' | 'online'

export interface Subcategory {
  name: string
  slug: string
  kind: CategoryKind
}

export interface Category extends Subcategory {
  is_featured: boolean
  children: Subcategory[]
}

export interface ListingCategory {
  name: string
  slug: string
  parent: Subcategory | null
}

/** Public creator summary on listings. Never contains coordinates or contact details. */
export interface ListingCreator {
  slug: string
  display_name: string
  /** Square thumbnail, if the creator added a photo. */
  photo: string | null
  is_verified: boolean
  area: string
  city: string
  is_accepting_orders: boolean
}

export interface ProductDetails {
  quantity: number
  delivery_charge: string | null
  is_customisable: boolean
  customisation_details: string
  preparation_days: number | null
}

export interface ServiceDetails {
  pricing_unit: PricingUnit
  travel_charge: string | null
  expected_duration: string
  experience_years: number | null
}

export interface ListingImage {
  id: string
  image: string
  thumbnail: string
}

interface PublicListingBase {
  slug: string
  listing_type: ListingType
  title: string
  price: string
  pricing_unit: PricingUnit | null
  is_customisable: boolean
  is_featured: boolean
  category: ListingCategory
  creator: ListingCreator
  fulfilment: Fulfilment[]
  /** Approximate, whole km; only when the request included a location. */
  distance_km: number | null
  published_at: string | null
}

export interface ListingCard extends PublicListingBase {
  cover: string | null
}

export interface ListingDetail extends PublicListingBase {
  description: string
  images: ListingImage[]
  service_radius_km: number | null
  product: ProductDetails | null
  service: ServiceDetails | null
}

export interface FulfilmentFlags {
  offers_pickup: boolean
  offers_creator_delivery: boolean
  offers_creator_travel: boolean
  offers_courier: boolean
  offers_online: boolean
}

/** A creator's own listing (GET /creators/me/listings/). */
export interface MyListing extends FulfilmentFlags {
  id: string
  slug: string
  listing_type: ListingType
  status: ListingStatus
  title: string
  description: string
  price: string
  category: ListingCategory
  images: ListingImage[]
  product: ProductDetails | null
  service: ServiceDetails | null
  is_featured: boolean
  moderation_note: string
  published_at: string | null
  created_at: string
  updated_at: string
}

/** Numbers are sent as text so the API can validate and report field errors. */
export interface ListingInput extends Partial<FulfilmentFlags> {
  listing_type?: ListingType
  category?: string
  title?: string
  description?: string
  price?: string
  product?: {
    quantity?: string | number
    delivery_charge?: string | null
    is_customisable?: boolean
    customisation_details?: string
    preparation_days?: string | number | null
  }
  service?: {
    pricing_unit?: PricingUnit
    travel_charge?: string | null
    expected_duration?: string
    experience_years?: string | number | null
  }
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export type ListingOrdering = 'newest' | 'price' | '-price' | 'distance' | 'featured'

export interface ListingQuery {
  type?: 'product' | 'service'
  category?: string
  creator?: string
  q?: string
  city?: string
  lat?: number
  lng?: number
  radius_km?: number
  min_price?: string
  max_price?: string
  customisable?: boolean
  fulfilment?: Fulfilment
  ordering?: ListingOrdering
  page?: number
  page_size?: number
}

export interface CreatorQuery {
  q?: string
  city?: string
  lat?: number
  lng?: number
  radius_km?: number
  page?: number
  page_size?: number
}

export interface CreatorCard {
  slug: string
  display_name: string
  photo_thumbnail: string | null
  bio: string
  area: string
  city: string
  is_accepting_orders: boolean
  is_verified: boolean
  listing_count: number
}
