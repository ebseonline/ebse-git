import { useCallback, useEffect, useState } from 'react'

import { parseApiError, type ApiError } from '../services/errors'

/** Runs an async action for a form, tracking "submitting" and the parsed API error. */
export function useSubmit() {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  // The button is often far below the fields: take the user to the first one that needs fixing.
  useEffect(() => {
    if (error && Object.keys(error.fieldErrors).length > 0) {
      document.querySelector<HTMLElement>('form [aria-invalid="true"]')?.focus()
    }
  }, [error])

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
