import { beforeEach, describe, expect, it, vi } from 'vitest'

import { tokenStorage } from './tokenStorage'

describe('tokenStorage', () => {
  beforeEach(() => tokenStorage.clear())

  it('keeps the access token in memory only', () => {
    tokenStorage.setTokens({ access: 'A1', refresh: 'R1' })
    expect(tokenStorage.getAccess()).toBe('A1')
    expect(JSON.stringify({ ...localStorage })).not.toContain('A1')
  })

  it('persists the refresh token and clears both', () => {
    tokenStorage.setTokens({ access: 'A1', refresh: 'R1' })
    expect(tokenStorage.getRefresh()).toBe('R1')
    tokenStorage.clear()
    expect(tokenStorage.getRefresh()).toBeNull()
    expect(tokenStorage.getAccess()).toBeNull()
  })

  it('survives unavailable storage', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(() => tokenStorage.setRefresh('R1')).not.toThrow()
    expect(tokenStorage.getRefresh()).toBeNull()
  })

  it('notices a logout in another tab', () => {
    const onLogout = vi.fn()
    const unsubscribe = tokenStorage.onOtherTabLogout(onLogout)
    tokenStorage.setAccess('A1')

    window.dispatchEvent(new StorageEvent('storage', { key: 'ebse.refresh', newValue: 'R2' }))
    expect(onLogout).not.toHaveBeenCalled()

    window.dispatchEvent(new StorageEvent('storage', { key: 'ebse.refresh', newValue: null }))
    expect(onLogout).toHaveBeenCalledTimes(1)
    expect(tokenStorage.getAccess()).toBeNull()

    unsubscribe()
  })
})
