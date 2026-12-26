import { useState, type FormEvent } from 'react'
import { callApi, describeError } from '../api'
import { Button, Field, INPUT_LOOK, Notice } from './ui'

/** Closed until it is needed. The server checks the old password and logs out other browsers. */
export function PasswordForm({ email }: { email: string }) {
  const [isOpen, setIsOpen] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [isSaved, setIsSaved] = useState(false)
  const [error, setError] = useState('')

  function open(): void {
    setIsSaved(false)
    setError('')
    setIsOpen(true)
  }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const passwords = { old_password: form.get('old'), new_password: form.get('new') }
    setError('')
    setIsSaving(true)
    try {
      await callApi('PUT', '/api/auth/password', passwords)
      setIsSaved(true)
      setIsOpen(false)
    } catch (problem) {
      setError(describeError(problem))
    } finally {
      setIsSaving(false)
    }
  }

  if (!isOpen) {
    return (
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-4">
        <button type="button" className="min-h-11 font-medium underline underline-offset-4" onClick={open}>
          Change password
        </button>
        <p role="status" className="text-soft">
          {isSaved && 'Password changed. Other devices are logged out.'}
        </p>
      </div>
    )
  }
  return (
    <form className="grid gap-3 border-t border-line pt-4" onSubmit={submit}>
      {/* Tells a password manager which account this is. */}
      <input type="email" name="email" autoComplete="username" value={email} readOnly hidden />
      <Field label="Old password" isRequired>
        <input name="old" type="password" className={INPUT_LOOK} autoComplete="current-password" maxLength={128} autoFocus required />
      </Field>
      <Field label="New password, 8 letters or more" isRequired>
        <input name="new" type="password" className={INPUT_LOOK} autoComplete="new-password" minLength={8} maxLength={128} required />
      </Field>
      <p className="text-soft">This logs out your other devices. Claude and Cursor stay connected.</p>
      {error && <Notice isBad>{error}</Notice>}
      <div className="flex gap-3">
        <Button type="submit" look="solid" className="!rounded-full !px-6" disabled={isSaving}>
          {isSaving ? 'Saving' : 'Change password'}
        </Button>
        <Button className="!rounded-full" disabled={isSaving} onClick={() => setIsOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
