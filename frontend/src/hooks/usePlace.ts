import { useContext } from 'react'

import { PlaceContext } from '../context/placeContext'

export function usePlace() {
  const context = useContext(PlaceContext)
  if (!context) {
    throw new Error('usePlace must be used inside <PlaceProvider>')
  }
  return context
}
