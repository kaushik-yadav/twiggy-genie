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
}

function AddressDialog({ profile, onProfile, onClose }: Props & { onClose: () => void }) {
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

/** Where the food goes, always in view. The shared demo accounts keep their address. */
export function DeliverTo({ profile, onProfile }: Props) {
  const [isOpen, setIsOpen] = useState(false)
  const isLocked = isDemo(profile)
  return (
    <div className="flex min-w-0 px-3 pt-2">
      <button
        type="button"
        className="flex min-h-10 max-w-full min-w-0 items-center gap-2 rounded-full px-3 transition enabled:hover:bg-raised"
        disabled={isLocked}
        title={isLocked ? 'Visitors share this demo account, so its address stays.' : undefined}
        onClick={() => setIsOpen(true)}
      >
        <MapPin size={17} className="shrink-0" />
        <span className="truncate">
          <span className="text-soft">Delivering to </span>
          <span className="font-medium">
            {profile.address.line}, {profile.address.city}
          </span>
        </span>
        {isLocked ? <Lock size={14} className="shrink-0 text-soft" /> : <ChevronDown size={16} className="shrink-0" />}
      </button>
      {isOpen && <AddressDialog profile={profile} onProfile={onProfile} onClose={() => setIsOpen(false)} />}
    </div>
  )
}
