import { screen } from '@testing-library/react'
import { Route } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { makeAuth, makeUser, renderAt } from '../test/renderWithAuth'
import { RequireAuth, RequireCreator, RequireVerifiedEmail } from './guards'

const protectedRoute = (
  <Route
    path="/creator"
    element={
      <RequireAuth>
        <RequireVerifiedEmail action="become a creator">
          <RequireCreator>
            <p>Creator area</p>
          </RequireCreator>
        </RequireVerifiedEmail>
      </RequireAuth>
    }
  />
)

describe('route guards', () => {
  it('waits while the session is being restored', () => {
    renderAt('/creator', protectedRoute, makeAuth({ status: 'loading' }))
    expect(screen.getByRole('status')).toHaveTextContent('Loading')
  })

  it('sends anonymous users to login and remembers where they were going', () => {
    renderAt('/creator?tab=1', protectedRoute, makeAuth({ status: 'anonymous' }))
    expect(screen.getByTestId('location')).toHaveTextContent(`/login?next=${encodeURIComponent('/creator?tab=1')}`)
  })

  it('asks unverified users to verify their email', () => {
    const user = makeUser({ is_email_verified: false })
    renderAt('/creator', protectedRoute, makeAuth({ status: 'authenticated', user }))
    expect(screen.getByRole('heading', { name: 'Verify your email first' })).toBeInTheDocument()
    expect(screen.queryByText('Creator area')).not.toBeInTheDocument()
  })

  it('sends non-creators to Become a Creator', () => {
    renderAt('/creator', protectedRoute, makeAuth({ status: 'authenticated', user: makeUser() }))
    expect(screen.getByTestId('location')).toHaveTextContent('/become-creator')
  })

  it('lets creators in', () => {
    const user = makeUser({ is_creator: true, creator_status: 'DRAFT' })
    renderAt('/creator', protectedRoute, makeAuth({ status: 'authenticated', user }))
    expect(screen.getByText('Creator area')).toBeInTheDocument()
  })
})
