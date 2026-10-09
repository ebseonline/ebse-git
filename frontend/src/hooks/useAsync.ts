import { useCallback, useEffect, useEffectEvent, useState } from 'react'

import { parseApiError, type ApiError } from '../services/errors'

interface Settled<T> {
  key: string
  data?: T
  error?: ApiError
}

/**
 * Loads data whenever `key` changes (e.g. the serialised filters) and on `reload()`.
 * While a new request is in flight the previous data stays available, so lists don't flash.
 * Responses that arrive after the key changed are ignored.
 */
export function useAsync<T>(key: string, load: () => Promise<T>) {
  const [settled, setSettled] = useState<Settled<T>>({ key: '' })
  const [attempt, setAttempt] = useState(0)
  const requestKey = `${key}#${attempt}`
  const run = useEffectEvent(load)

  useEffect(() => {
    let active = true
    run()
      .then((data) => active && setSettled({ key: requestKey, data }))
      .catch((error) => active && setSettled({ key: requestKey, error: parseApiError(error) }))
    return () => {
      active = false
    }
  }, [requestKey])

  const loading = settled.key !== requestKey
  const reload = useCallback(() => setAttempt((n) => n + 1), [])

  return {
    data: settled.data,
    error: loading ? undefined : settled.error,
    loading,
    reload,
  }
}
