/**
 * The only module that knows where auth tokens live.
 *
 * - Access token: memory only (never persisted).
 * - Refresh token: localStorage for the MVP. When EBSE moves the refresh token into an
 *   HttpOnly cookie, getRefresh/setRefresh become no-ops here and nothing else changes.
 */

const REFRESH_KEY = 'ebse.refresh'

let accessToken: string | null = null

function readStorage(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

export const tokenStorage = {
  getAccess(): string | null {
    return accessToken
  },

  setAccess(token: string | null) {
    accessToken = token
  },

  getRefresh(): string | null {
    return readStorage()
  },

  setRefresh(token: string) {
    try {
      localStorage.setItem(REFRESH_KEY, token)
    } catch {
      // Storage unavailable (private mode): the session lasts until the page is closed.
    }
  },

  setTokens(tokens: { access: string; refresh: string }) {
    tokenStorage.setAccess(tokens.access)
    tokenStorage.setRefresh(tokens.refresh)
  },

  clear() {
    accessToken = null
    try {
      localStorage.removeItem(REFRESH_KEY)
    } catch {
      // ignore
    }
  },

  /** Calls `onLogout` when another tab removes the refresh token. Returns an unsubscribe fn. */
  onOtherTabLogout(onLogout: () => void): () => void {
    const listener = (event: StorageEvent) => {
      if (event.key === REFRESH_KEY && event.newValue === null) {
        accessToken = null
        onLogout()
      }
    }
    window.addEventListener('storage', listener)
    return () => window.removeEventListener('storage', listener)
  },
}
