import { useCallback, useMemo, useState, type ReactNode } from 'react'

import { PlaceContext, type Place, type PlaceContextValue } from './placeContext'

const STORAGE_KEY = 'ebse.place'

function readStored(): Place {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as Place | null
    if (value?.mode === 'city' && typeof value.city === 'string') return value
    if (value?.mode === 'near' && typeof value.lat === 'number' && typeof value.lng === 'number') return value
  } catch {
    // Unavailable or corrupted storage: start without a location.
  }
  return { mode: 'anywhere' }
}

function store(place: Place) {
  try {
    if (place.mode === 'anywhere') localStorage.removeItem(STORAGE_KEY)
    else localStorage.setItem(STORAGE_KEY, JSON.stringify(place))
  } catch {
    // The choice simply won't be remembered.
  }
}

/** ~1 km: precise enough for "near me", too coarse to pinpoint someone. */
const round = (value: number) => Math.round(value * 100) / 100

export function PlaceProvider({ children }: { children: ReactNode }) {
  const [place, setPlaceState] = useState<Place>(readStored)

  const setPlace = useCallback((next: Place) => {
    store(next)
    setPlaceState(next)
  }, [])

  const setCity = useCallback((city: string) => setPlace({ mode: 'city', city }), [setPlace])
  const clear = useCallback(() => setPlace({ mode: 'anywhere' }), [setPlace])

  const locateMe = useCallback(
    () =>
      new Promise<void>((resolve, reject) => {
        if (!navigator.geolocation) {
          reject(new Error('Your browser cannot share its location.'))
          return
        }
        navigator.geolocation.getCurrentPosition(
          (position) => {
            setPlace({ mode: 'near', lat: round(position.coords.latitude), lng: round(position.coords.longitude) })
            resolve()
          },
          () => reject(new Error('Could not get your location. Allow location access, or pick a city.')),
          { enableHighAccuracy: false, timeout: 10000 },
        )
      }),
    [setPlace],
  )

  const value = useMemo<PlaceContextValue>(
    () => ({ place, setCity, locateMe, clear }),
    [place, setCity, locateMe, clear],
  )

  return <PlaceContext.Provider value={value}>{children}</PlaceContext.Provider>
}
