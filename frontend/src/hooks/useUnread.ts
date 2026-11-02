import { useContext } from 'react'

import { UnreadContext } from '../context/unreadContext'

export function useUnread() {
  return useContext(UnreadContext)
}
