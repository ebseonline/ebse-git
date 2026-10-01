import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { Route } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import { makeAuth, makeUser, renderAt } from '../test/renderWithAuth'
import { LoginPage } from './LoginPage'

function apiError(status: number, data: unknown) {
  const config = { headers: {} } as InternalAxiosRequestConfig
  return new AxiosError('fail', 'ERR', config, null, { status, data, statusText: '', headers: {}, config } as AxiosResponse)
}

const routes = <Route path="/login" element={<LoginPage />} />

async function fillAndSubmit(identifier: string, password: string) {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Username or email'), identifier)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Log in' }))
}

describe('LoginPage', () => {
  it('logs in with a username or email and returns to the requested page', async () => {
    const login = vi.fn().mockResolvedValue(makeUser())
    renderAt('/login?next=%2Fcreator', routes, makeAuth({ login }))

    await fillAndSubmit('asha@example.com', 'secret-pass')

    expect(login).toHaveBeenCalledWith('asha@example.com', 'secret-pass')
    expect(await screen.findByTestId('location')).toHaveTextContent('/creator')
  })

  it('shows the generic error for bad credentials', async () => {
    const login = vi.fn().mockRejectedValue(
      apiError(401, { code: 'invalid_credentials', detail: 'Invalid username/email or password.' }),
    )
    renderAt('/login', routes, makeAuth({ login }))

    await fillAndSubmit('asha', 'wrong')

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username/email or password.')
  })

  it('shows field errors next to the inputs', async () => {
    const login = vi.fn().mockRejectedValue(
      apiError(400, { code: 'validation_error', detail: 'x', errors: { identifier: ['This field may not be blank.'] } }),
    )
    renderAt('/login', routes, makeAuth({ login }))

    await fillAndSubmit(' ', 'pw')

    expect(await screen.findByText('This field may not be blank.')).toBeInTheDocument()
    expect(screen.getByLabelText('Username or email')).toHaveAttribute('aria-invalid', 'true')
  })

  it('ignores off-site "next" values', async () => {
    const login = vi.fn().mockResolvedValue(makeUser())
    renderAt('/login?next=%2F%2Fevil.example.com', routes, makeAuth({ login }))
    await fillAndSubmit('asha', 'pw')
    expect(await screen.findByTestId('location')).toHaveTextContent(/^\/$/)
  })

  it('tells the user when their session expired', () => {
    renderAt('/login', routes, makeAuth({ sessionExpired: true }))
    expect(screen.getByRole('status')).toHaveTextContent('Your session expired')
  })
})
