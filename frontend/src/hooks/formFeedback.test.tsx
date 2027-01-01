import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import { Link, Route } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'

import { Alert } from '../components/Alert'
import { FormField } from '../components/FormField'
import { MainLayout } from '../layouts/MainLayout'
import { makeAuth, renderAt } from '../test/renderWithAuth'
import { useSubmit } from './useSubmit'

function httpError(data: unknown) {
  const config = { headers: {} } as InternalAxiosRequestConfig
  return new AxiosError('fail', 'ERR', config, null, { status: 400, data, statusText: '', headers: {}, config } as AxiosResponse)
}

function Form({ error }: { error: unknown }) {
  const { error: problem, run } = useSubmit()
  return (
    <form onSubmit={(event) => { event.preventDefault(); void run(() => Promise.reject(error)) }}>
      {problem && <Alert tone="error">{problem.message}</Alert>}
      <FormField label="Name" name="name" error={problem?.fieldErrors.name} />
      <FormField label="Pincode" name="pincode" error={problem?.fieldErrors.pincode} />
      <button type="submit">Save</button>
    </form>
  )
}

describe('form feedback far from the button', () => {
  it('moves to the first field that needs fixing', async () => {
    render(<Form error={httpError({ detail: 'x', errors: { pincode: ['Enter a valid pincode.'] } })} />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(screen.getByLabelText('Pincode')).toHaveFocus())
  })

  it('scrolls a general error into view', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    render(<Form error={httpError({ detail: 'Not allowed.' })} />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed.')
    expect(scroll.mock.contexts[0]).toBe(screen.getByRole('alert'))
    scroll.mockRestore()
  })
})

describe('page changes', () => {
  it('opens a new page at the top', async () => {
    const scroll = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt(
      '/one',
      <Route element={<MainLayout />}>
        <Route path="/one" element={<Link to="/two">Next page</Link>} />
        <Route path="/two" element={<p>Second page</p>} />
      </Route>,
      makeAuth(),
    )
    expect(scroll).not.toHaveBeenCalled()
    await userEvent.setup().click(screen.getByRole('link', { name: 'Next page' }))
    expect(await screen.findByText('Second page')).toBeInTheDocument()
    expect(scroll).toHaveBeenCalledWith(0, 0)
    scroll.mockRestore()
  })
})
