import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'
import { PasswordForm } from '../src/components/PasswordForm'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

async function fillIn(answer: Response): Promise<ReturnType<typeof vi.fn>> {
  const fetch = vi.fn().mockResolvedValue(answer)
  vi.stubGlobal('fetch', fetch)
  render(<PasswordForm email="someone@example.com" />)
  await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
  await userEvent.type(screen.getByLabelText(/Old password/), 'the-old-one')
  await userEvent.type(screen.getByLabelText(/New password/), 'the-new-one')
  await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
  return fetch
}

it('sends both passwords and says that other devices are logged out', async () => {
  const fetch = await fillIn(new Response(null, { status: 204 }))
  expect(await screen.findByText(/Other devices are logged out/)).toBeTruthy()
  const [path, request] = fetch.mock.calls[0]
  expect([path, request.method]).toEqual(['/api/auth/password', 'PUT'])
  expect(JSON.parse(request.body)).toEqual({ old_password: 'the-old-one', new_password: 'the-new-one' })
})

it('shows why the server refused and keeps the form open', async () => {
  const error = { code: 'WRONG_PASSWORD', message: 'The old password is incorrect.', details: {} }
  await fillIn(Response.json({ error }, { status: 403 }))
  expect((await screen.findByRole('alert')).textContent).toBe(error.message)
  expect(screen.getByLabelText(/New password/)).toBeTruthy()
})
