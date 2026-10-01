import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { describe, expect, it } from 'vitest'

import { safeNext } from '../utils/navigation'
import { parseApiError } from './errors'

function httpError(status: number, data: unknown) {
  const config = { headers: {} } as InternalAxiosRequestConfig
  const response = { status, data, statusText: '', headers: {}, config } as AxiosResponse
  return new AxiosError('fail', 'ERR', config, null, response)
}

describe('parseApiError', () => {
  it('maps field errors and keeps the code', () => {
    const result = parseApiError(
      httpError(400, {
        code: 'validation_error',
        detail: 'Please correct the errors below.',
        errors: { email: ['Taken.', 'Other'], password: ['Too short.'] },
      }),
    )
    expect(result).toEqual({
      message: 'Please correct the errors below.',
      fieldErrors: { email: 'Taken.', password: 'Too short.' },
      code: 'validation_error',
      status: 400,
    })
  })

  it('uses non-field errors as the message', () => {
    const result = parseApiError(httpError(400, { code: 'validation_error', errors: { non_field_errors: ['Nope.'] } }))
    expect(result.message).toBe('Nope.')
    expect(result.fieldErrors).toEqual({})
  })

  it('uses the detail for non-validation errors', () => {
    const result = parseApiError(httpError(401, { code: 'invalid_credentials', detail: 'Invalid username/email or password.' }))
    expect(result.message).toBe('Invalid username/email or password.')
    expect(result.code).toBe('invalid_credentials')
  })

  it('explains rate limiting', () => {
    expect(parseApiError(httpError(429, { code: 'throttled', detail: 'x' })).message).toMatch(/Too many attempts/)
  })

  it('handles network failures and unknown errors', () => {
    const network = new AxiosError('Network Error', 'ERR_NETWORK')
    expect(parseApiError(network)).toMatchObject({ code: 'network_error', status: null })
    expect(parseApiError(new Error('boom')).message).toMatch(/Something went wrong/)
    expect(parseApiError(httpError(500, '<html>')).message).toMatch(/Something went wrong/)
  })
})

describe('safeNext', () => {
  it('only allows same-site paths', () => {
    expect(safeNext('/creator')).toBe('/creator')
    expect(safeNext('/account?tab=1')).toBe('/account?tab=1')
    expect(safeNext('//evil.example.com')).toBe('/')
    expect(safeNext('https://evil.example.com')).toBe('/')
    expect(safeNext(null)).toBe('/')
  })
})
