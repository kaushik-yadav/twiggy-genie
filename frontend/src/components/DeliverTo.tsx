import { ChevronDown, Lock, MapPin, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { callApi, describeError } from '../api'
import { isDemo } from '../demos'
import type { Address, Profile } from '../types'
import { AddressPicker } from './AddressPicker'
import { Button, IconButton, Notice } from './ui'

interface Props {
  profile: Profile
  onProfile: (profile: Profile) => void
  onClose: () => void
}

/** Pick a new address on the map or by its name. */
export function AddressDialog({ profile, onProfile, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [address, setAddress] = useState<Address | null>(null)
  const [error, setError] = useState('')
  const [isSaving, setIsSaving] = useState(false)

  useEffect(() => dialog.current?.showModal(), [])

  async function save(): Promise<void> {
    setError('')
    setIsSaving(true)
    try {
      onProfile(await callApi<Profile>('PATCH', '/api/me', { address }))
      dialog.current?.close()
    } catch (problem) {
      setError(describeError(problem))
      setIsSaving(false)
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Delivery address"
      className="pop m-auto max-h-[92dvh] w-[min(30rem,94vw)] overflow-y-auto rounded-3xl border border-line bg-panel p-5 text-text"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
    >
      <form
        className="grid gap-4"
        onSubmit={(event) => {
          event.preventDefault()
          if (address) void save()
        }}
      >
        <header className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <h2 className="text-xl font-semibold">Where should we deliver?</h2>
            <p className="text-soft">
              Now: {profile.address.line}, {profile.address.city}
            </p>
          </div>
          <IconButton label="Close" className="-mt-1.5 -mr-2" onClick={() => dialog.current?.close()}>
            <X size={20} />
          </IconButton>
        </header>
        <AddressPicker address={profile.address} onChange={setAddress} />
        {error && <Notice isBad>{error}</Notice>}
        <Button type="submit" look="solid" disabled={!address || isSaving}>
          {isSaving ? 'Saving' : 'Deliver here'}
        </Button>
      </form>
    </dialog>
  )
}

/** Where the food goes, at the top of the page. The shared demo accounts keep their address. */
export function DeliverTo({ profile, onOpen }: { profile: Profile; onOpen: () => void }) {
  const isLocked = isDemo(profile)
  return (
    <button
      type="button"
      className="flex min-h-12 min-w-0 flex-1 items-center gap-3 rounded-2xl px-2 text-left transition enabled:hover:bg-raised lg:max-w-sm lg:mr-auto"
      disabled={isLocked}
      title={isLocked ? 'Visitors share this demo account, so its address stays.' : undefined}
      onClick={onOpen}
    >
      <MapPin size={24} className="shrink-0" />
      <span className="min-w-0 leading-tight">
        <span className="flex items-center gap-1 font-bold">
          <span className="sr-only">Delivering to </span>
          {profile.address.city}
          {isLocked ? <Lock size={14} className="text-soft" /> : <ChevronDown size={17} />}
        </span>
        <span className="block truncate text-[0.95rem] text-soft">{profile.address.line}</span>
      </span>
    </button>
  )
}
