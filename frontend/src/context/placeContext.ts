import { createContext } from 'react'

/**
 * Where the customer is browsing from. Chosen by them, kept only in this browser.
 * "near" holds coordinates rounded to ~1 km; they are sent to the API only to filter and to
 * show approximate distances.
 */
export type Place =
  | { mode: 'anywhere' }
  | { mode: 'city'; city: string }
  | { mode: 'near'; lat: number; lng: number }

export interface PlaceContextValue {
  place: Place
  setCity: (city: string) => void
  /** Asks the browser for the current position (needs the user's permission). */
  locateMe: () => Promise<void>
  clear: () => void
}

export const PlaceContext = createContext<PlaceContextValue | null>(null)

export function placeLabel(place: Place): string {
  if (place.mode === 'city') return place.city
  if (place.mode === 'near') return 'Near me'
  return 'All locations'
}

/** Query parameters for listing requests. `radiusKm` only applies to "near me". */
export function placeParams(place: Place, radiusKm?: number) {
  if (place.mode === 'city') return { city: place.city }
  if (place.mode === 'near') return { lat: place.lat, lng: place.lng, radius_km: radiusKm }
  return {}
}
