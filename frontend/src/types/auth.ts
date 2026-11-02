import type { CreatorStatus } from './creator'

export interface User {
  id: string
  username: string
  email: string
  first_name: string
  last_name: string
  phone: string | null
  is_email_verified: boolean
  is_phone_verified: boolean
  date_joined: string
  is_creator: boolean
  creator_status: CreatorStatus | null
  /** Public slug of the user's creator profile, if any (to recognise their own listings). */
  creator_slug: string | null
  is_verified_creator: boolean
}

export interface TokenPair {
  access: string
  refresh: string
}

export interface AuthResponse extends TokenPair {
  user: User
}

export interface RegisterInput {
  username: string
  email: string
  password: string
  first_name: string
  last_name: string
  phone?: string
}

export interface AccountUpdateInput {
  first_name?: string
  last_name?: string
  phone?: string | null
}
