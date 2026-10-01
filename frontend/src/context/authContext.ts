import { createContext } from 'react'

import type { RegisterInput, TokenPair, User } from '../types/auth'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

export interface AuthContextValue {
  user: User | null
  status: AuthStatus
  /** True after a session ended because it could no longer be refreshed. */
  sessionExpired: boolean
  login: (identifier: string, password: string) => Promise<User>
  register: (input: RegisterInput) => Promise<User>
  logout: () => Promise<void>
  /** Re-reads the user from the API (e.g. after email verification or creator changes). */
  refreshUser: () => Promise<User | null>
  /** Stores tokens issued outside login (e.g. after a password change). */
  acceptTokens: (tokens: TokenPair) => void
  setUser: (user: User) => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
