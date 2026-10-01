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

interface ApiErrorBody {
  code?: string
  detail?: string
  errors?: Record<string, string[] | string>
}

const NETWORK_MESSAGE = "Can't reach EBSE. Check your connection and try again."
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

  for (const [field, messages] of Object.entries(body.errors ?? {})) {
    const first = Array.isArray(messages) ? messages[0] : messages
    if (!first) continue
    if (field === 'non_field_errors') {
      message = first
    } else {
      fieldErrors[field] = first
    }
  }

  if (status === 429) {
    message = 'Too many attempts. Please wait a moment and try again.'
  }

  return { message, fieldErrors, code: body.code ?? null, status }
}
