import { isAxiosError } from 'axios'

export interface ApiError {
  /** Message for a banner/alert. */
  message: string
  /** Field name → first error message, for showing under inputs. */
  fieldErrors: Record<string, string>
  /** Machine-readable code from the API (e.g. "invalid_credentials"), if any. */
  code: string | null
  status: number | null
}

type ErrorValue = string | string[] | { [field: string]: ErrorValue }

interface ApiErrorBody {
  code?: string
  detail?: string
  errors?: Record<string, ErrorValue>
}

/** Nested errors (e.g. {"product": {"quantity": [...]}}) become "product.quantity". */
function collect(errors: Record<string, ErrorValue>, prefix: string, into: Record<string, string>) {
  for (const [field, value] of Object.entries(errors)) {
    const name = prefix ? `${prefix}.${field}` : field
    if (typeof value === 'string') {
      into[name] = value
    } else if (Array.isArray(value)) {
      if (typeof value[0] === 'string') into[name] = value[0]
    } else if (value && typeof value === 'object') {
      collect(value, name, into)
    }
  }
}

const NETWORK_MESSAGE = "Can't reach EBSE. The server may be waking up, so wait a minute and try again. If it still fails, check your connection."
const GENERIC_MESSAGE = 'Something went wrong. Please try again.'

export function parseApiError(error: unknown): ApiError {
  if (!isAxiosError<ApiErrorBody>(error)) {
    return { message: GENERIC_MESSAGE, fieldErrors: {}, code: null, status: null }
  }
  if (!error.response) {
    return { message: NETWORK_MESSAGE, fieldErrors: {}, code: 'network_error', status: null }
  }

  const { status, data } = error.response
  const body: ApiErrorBody = data && typeof data === 'object' ? data : {}
  const fieldErrors: Record<string, string> = {}
  let message = body.detail || GENERIC_MESSAGE

  collect(body.errors ?? {}, '', fieldErrors)
  if (fieldErrors.non_field_errors) {
    message = fieldErrors.non_field_errors
    delete fieldErrors.non_field_errors
  }

  if (status === 429) {
    message = 'Too many attempts. Please wait a moment and try again.'
  }

  return { message, fieldErrors, code: body.code ?? null, status }
}
