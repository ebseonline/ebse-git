import axios, { isAxiosError, type AxiosError, type InternalAxiosRequestConfig } from 'axios'

import type { TokenPair } from '../types/auth'
import { tokenStorage } from './tokenStorage'

const baseConfig = {
  baseURL: import.meta.env.VITE_API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
}

/** Main API client: sends the access token and refreshes it once on expiry. */
const api = axios.create(baseConfig)

/** Bare client for auth endpoints (login, refresh, …): no token, no interceptors. */
export const authClient = axios.create(baseConfig)

// Session expiry ------------------------------------------------------------------------------

let onSessionExpired: () => void = () => {}

/** Registered by AuthProvider: called when the session can't be refreshed any more. */
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

// Refresh -------------------------------------------------------------------------------------

let refreshInFlight: Promise<string> | null = null

async function requestNewTokens(): Promise<string> {
  // Read inside the lock: another tab may have just rotated the refresh token.
  const refresh = tokenStorage.getRefresh()
  if (!refresh) {
    throw new Error('No refresh token')
  }
  const { data } = await authClient.post<TokenPair>('/auth/token/refresh/', { refresh })
  tokenStorage.setTokens(data)
  return data.access
}

function withCrossTabLock<T>(task: () => Promise<T>): Promise<T> {
  // Refresh tokens rotate, so two tabs must never refresh with the same token at once.
  if (typeof navigator !== 'undefined' && navigator.locks?.request) {
    return navigator.locks.request('ebse-token-refresh', task)
  }
  return task()
}

/**
 * True when the server rejected the refresh (expired/blacklisted/missing token), as opposed to a
 * network problem. Only a rejection ends the session; a dropped connection must not log users out.
 */
export function isSessionRejected(error: unknown): boolean {
  return !isAxiosError(error) || error.response !== undefined
}

/** Gets a new access token. Concurrent callers share one request. */
export function refreshAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    refreshInFlight = withCrossTabLock(requestNewTokens).finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

// Interceptors --------------------------------------------------------------------------------

api.interceptors.request.use((config) => {
  const access = tokenStorage.getAccess()
  if (access) {
    config.headers.Authorization = `Bearer ${access}`
  }
  return config
})

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

const REFRESHABLE_CODES = ['token_not_valid', 'not_authenticated']

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<{ code?: string }>) => {
    const original = error.config as RetriableConfig | undefined
    const code = error.response?.data?.code

    const shouldRefresh =
      error.response?.status === 401 &&
      original !== undefined &&
      !original._retried &&
      code !== undefined &&
      REFRESHABLE_CODES.includes(code) &&
      tokenStorage.getRefresh() !== null

    if (!shouldRefresh) {
      throw error
    }

    original._retried = true
    let access: string
    try {
      access = await refreshAccessToken()
    } catch (refreshError) {
      if (isSessionRejected(refreshError)) {
        tokenStorage.clear()
        onSessionExpired()
      }
      throw error
    }
    original.headers.Authorization = `Bearer ${access}`
    return api(original)
  },
)

export default api
