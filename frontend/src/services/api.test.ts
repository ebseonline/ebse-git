import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import api, { authClient, refreshAccessToken, setSessionExpiredHandler } from './api'
import { tokenStorage } from './tokenStorage'

type Handler = (config: InternalAxiosRequestConfig) => [number, unknown]

function respond(config: InternalAxiosRequestConfig, status: number, data: unknown) {
  const response = { data, status, statusText: '', headers: {}, config } as AxiosResponse
  if (status >= 400) {
    return Promise.reject(new AxiosError('Request failed', AxiosError.ERR_BAD_REQUEST, config, null, response))
  }
  return Promise.resolve(response)
}

/** Fake server: `apiHandler` answers the main client, `refreshHandler` answers /auth/token/refresh/. */
function fakeServer(apiHandler: Handler, refreshHandler: Handler) {
  const refreshCalls: unknown[] = []
  api.defaults.adapter = (config) => respond(config, ...apiHandler(config))
  authClient.defaults.adapter = (config) => {
    refreshCalls.push(JSON.parse(config.data as string))
    return respond(config, ...refreshHandler(config))
  }
  return refreshCalls
}

const EXPIRED: [number, unknown] = [401, { code: 'token_not_valid', detail: 'Token is invalid or expired' }]

/** API that accepts only the given access token. */
const acceptOnly =
  (token: string): Handler =>
  (config) =>
    config.headers.Authorization === `Bearer ${token}` ? [200, { ok: true, url: config.url }] : EXPIRED

describe('api client', () => {
  const onExpired = vi.fn()

  beforeEach(() => {
    tokenStorage.clear()
    onExpired.mockReset()
    setSessionExpiredHandler(onExpired)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends the access token', async () => {
    tokenStorage.setTokens({ access: 'A1', refresh: 'R1' })
    fakeServer(acceptOnly('A1'), () => [500, {}])
    await expect(api.get('/users/me/')).resolves.toMatchObject({ status: 200 })
  })

  it('refreshes once on an expired token, stores the rotated tokens and retries', async () => {
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    const calls = fakeServer(acceptOnly('NEW'), () => [200, { access: 'NEW', refresh: 'R2' }])

    const response = await api.get('/users/me/')

    expect(response.status).toBe(200)
    expect(calls).toEqual([{ refresh: 'R1' }])
    expect(tokenStorage.getAccess()).toBe('NEW')
    expect(tokenStorage.getRefresh()).toBe('R2')
  })

  it('shares one refresh between concurrent requests', async () => {
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    const calls = fakeServer(acceptOnly('NEW'), () => [200, { access: 'NEW', refresh: 'R2' }])

    const results = await Promise.all([api.get('/a/'), api.get('/b/'), api.get('/c/')])

    expect(results.map((r) => r.status)).toEqual([200, 200, 200])
    expect(calls).toHaveLength(1)
  })

  it('ends the session when the refresh token is rejected', async () => {
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    fakeServer(() => EXPIRED, () => EXPIRED)

    await expect(api.get('/users/me/')).rejects.toBeInstanceOf(AxiosError)
    expect(onExpired).toHaveBeenCalledTimes(1)
    expect(tokenStorage.getRefresh()).toBeNull()
    expect(tokenStorage.getAccess()).toBeNull()
  })

  it('keeps the session when the refresh fails because the network is down', async () => {
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    api.defaults.adapter = (config) => respond(config, ...EXPIRED)
    authClient.defaults.adapter = (config) =>
      Promise.reject(new AxiosError('Network Error', AxiosError.ERR_NETWORK, config, null, undefined))

    await expect(api.get('/users/me/')).rejects.toBeInstanceOf(AxiosError)
    expect(onExpired).not.toHaveBeenCalled()
    expect(tokenStorage.getRefresh()).toBe('R1')
  })

  it('does not retry a request twice', async () => {
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    const calls = fakeServer(() => EXPIRED, () => [200, { access: 'STILL-BAD', refresh: 'R2' }])

    await expect(api.get('/users/me/')).rejects.toBeInstanceOf(AxiosError)
    expect(calls).toHaveLength(1)
  })

  it('leaves other errors alone', async () => {
    tokenStorage.setTokens({ access: 'A1', refresh: 'R1' })
    const calls = fakeServer(() => [403, { code: 'email_not_verified', detail: 'Verify first' }], () => [500, {}])

    await expect(api.get('/creators/me/')).rejects.toMatchObject({ response: { status: 403 } })
    expect(calls).toHaveLength(0)
    expect(tokenStorage.getRefresh()).toBe('R1')
  })

  it('does not try to refresh without a refresh token', async () => {
    const calls = fakeServer(() => [401, { code: 'not_authenticated' }], () => [500, {}])
    await expect(api.get('/users/me/')).rejects.toBeInstanceOf(AxiosError)
    expect(calls).toHaveLength(0)
    expect(onExpired).not.toHaveBeenCalled()
  })

  it('serialises refreshes across tabs with the Web Locks API and reads the newest token', async () => {
    const lockNames: string[] = []
    vi.stubGlobal('navigator', {
      ...navigator,
      locks: {
        request: (name: string, task: () => Promise<unknown>) => {
          lockNames.push(name)
          // Another tab rotated the token while we waited for the lock.
          tokenStorage.setRefresh('R-FROM-OTHER-TAB')
          return task()
        },
      },
    })
    tokenStorage.setTokens({ access: 'OLD', refresh: 'R1' })
    const calls = fakeServer(acceptOnly('NEW'), () => [200, { access: 'NEW', refresh: 'R3' }])

    await refreshAccessToken()

    expect(lockNames).toEqual(['ebse-token-refresh'])
    expect(calls).toEqual([{ refresh: 'R-FROM-OTHER-TAB' }])
  })
})
