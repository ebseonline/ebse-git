import { useCallback, useState } from 'react'

import { parseApiError, type ApiError } from '../services/errors'

/** Runs an async action for a form, tracking "submitting" and the parsed API error. */
export function useSubmit() {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const run = useCallback(async <T,>(action: () => Promise<T>): Promise<T | undefined> => {
    setSubmitting(true)
    setError(null)
    try {
      return await action()
    } catch (err) {
      setError(parseApiError(err))
      return undefined
    } finally {
      setSubmitting(false)
    }
  }, [])

  return { submitting, error, setError, run }
}
