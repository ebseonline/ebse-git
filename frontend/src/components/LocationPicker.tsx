import { useEffect, useRef, useState } from 'react'

import { placeLabel } from '../context/placeContext'
import { useAsync } from '../hooks/useAsync'
import { usePlace } from '../hooks/usePlace'
import { getListingCities } from '../services/catalog'

/** "Near me" (browser location, with permission) or a city that has listings. No maps service. */
export function LocationPicker() {
  const { place, setCity, locateMe, clear } = usePlace()
  const [open, setOpen] = useState(false)
  const [locating, setLocating] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const container = useRef<HTMLDivElement>(null)
  const cities = useAsync('cities', getListingCities)

  useEffect(() => {
    if (!open) return
    const onMouseDown = (event: MouseEvent) => {
      if (!container.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onMouseDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onMouseDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  const choose = (action: () => void) => {
    action()
    setProblem(null)
    setOpen(false)
  }

  const handleLocate = async () => {
    setLocating(true)
    setProblem(null)
    try {
      await locateMe()
      setOpen(false)
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'Could not get your location.')
    } finally {
      setLocating(false)
    }
  }

  return (
    <div className="location-picker" ref={container}>
      <button
        type="button"
        className="button button-ghost location-button"
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path
            fill="currentColor"
            d="M8 0a5.5 5.5 0 0 0-5.5 5.5C2.5 9.6 8 16 8 16s5.5-6.4 5.5-10.5A5.5 5.5 0 0 0 8 0zm0 7.5a2 2 0 1 1 0-4 2 2 0 0 1 0 4z"
          />
        </svg>
        <span className="visually-hidden">Location: </span>
        {placeLabel(place)}
      </button>
      {open && (
        <div className="location-menu" role="group" aria-label="Choose a location">
          <button type="button" className="location-option" onClick={handleLocate} disabled={locating}>
            {locating ? 'Finding you…' : 'Use my current location'}
          </button>
          {problem && <p className="field-error">{problem}</p>}
          <button
            type="button"
            className="location-option"
            aria-pressed={place.mode === 'anywhere'}
            onClick={() => choose(clear)}
          >
            All locations
          </button>
          {cities.data && cities.data.length > 0 && (
            <>
              <p className="location-heading">Cities</p>
              {cities.data.map((city) => (
                <button
                  type="button"
                  key={city}
                  className="location-option"
                  aria-pressed={place.mode === 'city' && place.city === city}
                  onClick={() => choose(() => setCity(city))}
                >
                  {city}
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  )
}
