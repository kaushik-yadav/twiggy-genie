import { Lock } from 'lucide-react'
import { useState } from 'react'
import { ApiError, callApi } from '../api'
import { isDemo } from '../demos'
import { ALLERGENS, DIETS } from '../food'
import { allergenName } from '../format'
import type { Cart, Profile } from '../types'
import { INPUT_LOOK, Notice } from './ui'

interface Props {
  profile: Profile
  cart: Cart
  isBusy: boolean
  onProfile: (profile: Profile) => void
  onCart: (cart: Cart) => void
}

/** Only what the user just changed, so nothing else in the account can change with it. */
interface Change {
  account?: { diet?: string; allergens?: string[] }
  chat?: { diet?: string | null; allergens?: string[]; max_total?: number | null }
}

const CHAT_DIETS = [...DIETS.slice(0, 3), { value: 'vegan', name: 'Vegan' }, DIETS[3]]

function Chip({ name, isOn, isLocked, isBusy, onClick }: {
  name: string
  isOn: boolean
  isLocked: boolean
  isBusy: boolean
  onClick: () => void
}) {
  const look = isOn ? 'border-text bg-text text-page' : 'border-control hover:border-text'
  return (
    <button
      type="button"
      aria-pressed={isOn}
      disabled={isBusy || isLocked}
      className={`inline-flex min-h-8 items-center gap-1.5 rounded-full border px-2.5 text-[0.95rem] transition first-letter:uppercase active:scale-95 disabled:cursor-default ${look} ${isLocked && !isOn ? 'opacity-40' : ''}`}
      onClick={onClick}
    >
      <span className="first-letter:uppercase">{name}</span>
      {isLocked && isOn && <Lock size={12} aria-label="Saved in the account" />}
    </button>
  )
}

/** What Genie keeps to. A change is checked by the server from the very next message. */
export function Preferences({ profile, cart, isBusy, onProfile, onCart }: Props) {
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const isShared = isDemo(profile)
  const isLocked = isBusy || isSaving
  const allergensOfChat = cart.applied_allergens.filter((name) => !profile.allergens.includes(name))
  const otherAllergens = cart.applied_allergens.filter((allergen) => !ALLERGENS.includes(allergen))

  async function save({ account, chat }: Change): Promise<void> {
    setError('')
    setIsSaving(true)
    try {
      if (account) onProfile(await callApi<Profile>('PATCH', '/api/me', account))
      onCart(await callApi<Cart>('PUT', '/api/cart/limits', chat ?? {}))
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : 'That was not saved. Try again.')
    } finally {
      setIsSaving(false)
    }
  }

  function chooseDiet(diet: string): void {
    // An account cannot keep vegan, so it lasts for this chat.
    if (isShared || diet === 'vegan') void save({ chat: { diet } })
    else void save({ account: { diet }, chat: { diet: null } })
  }

  function switchAllergen(allergen: string): void {
    const isOn = cart.applied_allergens.includes(allergen)
    const inChat = allergensOfChat.filter((name) => name !== allergen)
    const inAccount = profile.allergens.filter((name) => name !== allergen)
    if (isOn && !isShared) void save({ account: { allergens: inAccount }, chat: { allergens: inChat } })
    else if (isOn) void save({ chat: { allergens: inChat } })
    else if (isShared) void save({ chat: { allergens: [...inChat, allergen] } })
    else void save({ account: { allergens: [...inAccount, allergen] } })
  }

  function savePrice(text: string): void {
    const maxTotal = text ? Number(text) : null
    if (maxTotal !== cart.max_total) void save({ chat: { max_total: maxTotal } })
  }

  /** The shared accounts keep their own diet, so only a stricter one can be added. */
  function isDietLocked(diet: string): boolean {
    return isShared && profile.diet !== 'nonveg' && ['eggetarian', 'nonveg'].includes(diet)
  }

  return (
    <section aria-label="What Genie keeps to" className="grid gap-3.5" aria-busy={isSaving}>
      <div className="grid gap-1.5">
        <h3 className="font-medium">Diet</h3>
        <div className="flex flex-wrap gap-1.5">
          {CHAT_DIETS.map((diet) => (
            <Chip
              key={diet.value}
              name={diet.name}
              isOn={cart.applied_diets.includes(diet.value)}
              isLocked={isDietLocked(diet.value)}
              isBusy={isLocked}
              onClick={() => chooseDiet(diet.value)}
            />
          ))}
        </div>
      </div>
      <div className="grid gap-1.5">
        <h3 className="font-medium">Allergies</h3>
        <div className="flex flex-wrap gap-1.5">
          {[...ALLERGENS, ...otherAllergens].map((allergen) => (
            <Chip
              key={allergen}
              name={allergenName(allergen)}
              isOn={cart.applied_allergens.includes(allergen)}
              isLocked={isShared && profile.allergens.includes(allergen)}
              isBusy={isLocked}
              onClick={() => switchAllergen(allergen)}
            />
          ))}
        </div>
      </div>
      <form
        className="grid gap-1.5"
        onSubmit={(event) => {
          event.preventDefault()
          savePrice(event.currentTarget.querySelector('input')!.value)
        }}
      >
        <label htmlFor="most-to-spend" className="font-medium">
          Most to spend in this chat
        </label>
        <input
          key={cart.max_total}
          id="most-to-spend"
          type="number"
          min={1}
          max={1000000}
          placeholder="₹, no limit"
          className={INPUT_LOOK}
          disabled={isLocked}
          defaultValue={cart.max_total ?? ''}
          onBlur={(event) => event.target.validity.valid && savePrice(event.target.value)}
        />
      </form>
      {error && <Notice isBad>{error}</Notice>}
      <p className="text-[0.95rem] leading-snug text-soft" role="status">
        {isSaving
          ? 'Saving'
          : isShared
            ? 'Changes apply from your next message and last for this chat. What the demo account saved is locked.'
            : 'Changes apply from your next message. Diet and allergies are saved to your account.'}
      </p>
    </section>
  )
}
