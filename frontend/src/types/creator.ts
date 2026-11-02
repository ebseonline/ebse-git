export type CreatorStatus = 'DRAFT' | 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED' | 'SUSPENDED'

export interface PortfolioItem {
  id: string
  image: string
  thumbnail: string
  caption: string
}

/** Optional profile photo (square thumbnail) and portfolio of past work. */
export interface CreatorMedia {
  photo: string | null
  photo_thumbnail: string | null
  portfolio: PortfolioItem[]
}

export interface CreatorProfileFields {
  display_name: string
  bio: string
  area: string
  city: string
  pincode: string
  latitude: number | null
  longitude: number | null
  service_radius_km: number | null
  offers_pickup: boolean
  offers_creator_delivery: boolean
  offers_creator_travel: boolean
  offers_courier: boolean
}

/** The creator's own profile (GET/PATCH /creators/me/). */
export interface CreatorProfile extends CreatorProfileFields, CreatorMedia {
  id: string
  slug: string
  is_accepting_orders: boolean
  approval_status: CreatorStatus
  is_verified: boolean
  review_note: string
  submitted_at: string | null
  reviewed_at: string | null
  created_at: string
  updated_at: string
}

/** What anyone can see (GET /creators/:slug/). No coordinates or contact details. */
export interface PublicCreatorProfile extends CreatorMedia {
  slug: string
  display_name: string
  bio: string
  area: string
  city: string
  service_radius_km: number | null
  offers_pickup: boolean
  offers_creator_delivery: boolean
  offers_creator_travel: boolean
  offers_courier: boolean
  is_accepting_orders: boolean
  is_verified: boolean
}

/** Numbers may be sent as text; the API validates and reports field errors. */
export type CreatorProfileInput = Partial<
  Omit<CreatorProfileFields, 'latitude' | 'longitude' | 'service_radius_km'>
> & {
  latitude?: number | string | null
  longitude?: number | string | null
  service_radius_km?: number | string | null
  is_accepting_orders?: boolean
}
