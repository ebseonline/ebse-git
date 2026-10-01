import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

import { isSessionRejected, refreshAccessToken, setSessionExpiredHandler } from '../services/api'
import * as authService from '../services/auth'
import { tokenStorage } from '../services/tokenStorage'
import type { RegisterInput, TokenPair, User } from '../types/auth'
import { AuthContext, type AuthContextValue, type AuthStatus } from './authContext'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  // With a stored refresh token the session is restored on load; otherwise we're anonymous right away.
  const [status, setStatus] = useState<AuthStatus>(() => (tokenStorage.getRefresh() ? 'loading' : 'anonymous'))
  const [sessionExpired, setSessionExpired] = useState(false)
  const booted = useRef(false)

  const signOutLocally = useCallback(() => {
    tokenStorage.clear()
    setUser(null)
    setStatus('anonymous')
  }, [])

  // Restore the session on page load: refresh token → access token → current user.
  useEffect(() => {
    if (booted.current || !tokenStorage.getRefresh()) return
    booted.current = true

    refreshAccessToken()
      .then(() => authService.getMe())
      .then((me) => {
        setUser(me)
        setStatus('authenticated')
      })
      .catch((error) => {
        if (isSessionRejected(error)) {
          signOutLocally()
        } else {
          // API unreachable: show the site logged out for now, but keep the stored session for the next load.
          tokenStorage.setAccess(null)
          setStatus('anonymous')
        }
      })
  }, [signOutLocally])

  useEffect(() => {
    setSessionExpiredHandler(() => {
      signOutLocally()
      setSessionExpired(true)
    })
    const unsubscribe = tokenStorage.onOtherTabLogout(signOutLocally)
    return () => {
      setSessionExpiredHandler(() => {})
      unsubscribe()
    }
  }, [signOutLocally])

  const startSession = useCallback((data: TokenPair & { user: User }) => {
    tokenStorage.setTokens(data)
    setUser(data.user)
    setStatus('authenticated')
    setSessionExpired(false)
    return data.user
  }, [])

  const login = useCallback(
    async (identifier: string, password: string) =>
      startSession(await authService.login(identifier, password)),
    [startSession],
  )

  const register = useCallback(
    async (input: RegisterInput) => startSession(await authService.register(input)),
    [startSession],
  )

  const logout = useCallback(async () => {
    const refresh = tokenStorage.getRefresh()
    signOutLocally()
    if (refresh) {
      try {
        await authService.logout(refresh)
      } catch {
        // Offline or already invalid: the local session is gone either way.
      }
    }
  }, [signOutLocally])

  const refreshUser = useCallback(async () => {
    if (!tokenStorage.getRefresh()) return null
    const me = await authService.getMe()
    setUser(me)
    return me
  }, [])

  const acceptTokens = useCallback((tokens: TokenPair) => tokenStorage.setTokens(tokens), [])

  const value = useMemo<AuthContextValue>(
    () => ({ user, status, sessionExpired, login, register, logout, refreshUser, acceptTokens, setUser }),
    [user, status, sessionExpired, login, register, logout, refreshUser, acceptTokens],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
