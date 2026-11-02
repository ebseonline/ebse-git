import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'

import { useAuth } from '../hooks/useAuth'
import { getUnreadCount } from '../services/marketplace'
import { UnreadContext } from './unreadContext'

const POLL_MS = 30_000

/** Keeps the header's unread badge current: polls while logged in and the tab is visible. */
export function UnreadProvider({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  const [unread, setUnread] = useState(0)
  const [tick, setTick] = useState(0)
  const loggedIn = status === 'authenticated'

  const refresh = useCallback(() => setTick((n) => n + 1), [])

  useEffect(() => {
    if (!loggedIn) return
    let active = true
    const check = () => {
      if (document.visibilityState !== 'visible') return
      getUnreadCount()
        .then((count) => active && setUnread(count))
        .catch(() => {})
    }
    check()
    const timer = window.setInterval(check, POLL_MS)
    document.addEventListener('visibilitychange', check)
    return () => {
      active = false
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
    }
  }, [loggedIn, tick])

  const value = useMemo(() => ({ unread: loggedIn ? unread : 0, refresh }), [loggedIn, unread, refresh])
  return <UnreadContext.Provider value={value}>{children}</UnreadContext.Provider>
}
