import { createContext } from 'react'

export interface UnreadContextValue {
  /** Unread messages across all conversations (as customer and as creator). */
  unread: number
  /** Re-check now, e.g. after reading a conversation. */
  refresh: () => void
}

export const UnreadContext = createContext<UnreadContextValue>({ unread: 0, refresh: () => {} })
