import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { vi } from 'vitest'

import { AuthContext, type AuthContextValue } from '../context/authContext'
import { PlaceContext, type Place, type PlaceContextValue } from '../context/placeContext'
import type { User } from '../types/auth'

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: 'u1',
    username: 'asha',
    email: 'asha@example.com',
    first_name: 'Asha',
    last_name: 'Nair',
    phone: null,
    is_email_verified: true,
    is_phone_verified: false,
    date_joined: '2026-10-01T00:00:00Z',
    is_creator: false,
    creator_status: null,
    creator_slug: null,
    is_verified_creator: false,
    ...overrides,
  }
}

export function makeAuth(overrides: Partial<AuthContextValue> = {}): AuthContextValue {
  return {
    user: null,
    status: 'anonymous',
    sessionExpired: false,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
    acceptTokens: vi.fn(),
    setUser: vi.fn(),
    ...overrides,
  }
}

export function makePlace(place: Place = { mode: 'anywhere' }): PlaceContextValue {
  return { place, setCity: vi.fn(), locateMe: vi.fn(), clear: vi.fn() }
}

/** Shows the current location so tests can assert redirects. */
export function LocationProbe() {
  const location = useLocation()
  return <div data-testid="location">{`${location.pathname}${location.search}`}</div>
}

export function renderAt(
  path: string,
  routes: ReactElement,
  auth: AuthContextValue = makeAuth(),
  place: PlaceContextValue = makePlace(),
) {
  return render(
    <AuthContext.Provider value={auth}>
      <PlaceContext.Provider value={place}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            {routes}
            <Route path="*" element={<LocationProbe />} />
          </Routes>
        </MemoryRouter>
      </PlaceContext.Provider>
    </AuthContext.Provider>,
  )
}
