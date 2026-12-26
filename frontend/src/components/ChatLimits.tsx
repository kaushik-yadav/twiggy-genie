import { X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { callApi } from '../api'
import { allergenName, describeLimits, rupees } from '../format'
import type { Cart, Profile } from '../types'

interface Props {
  profile: Profile
  cart: Cart | null
  isBusy: boolean
  onCart: (cart: Cart) => void
}

interface Limit {
  name: string
  /** What the server must save to take it back. */
  without: object
}

/** Only what was said in this chat. What the account keeps is on the account page. */
function listLimits(profile: Profile, cart: Cart | null): Limit[] {
  if (!cart) return []
  const limits: Limit[] = []
  const diets = cart.applied_diets.filter((diet) => diet !== profile.diet && diet !== 'nonveg')
  if (diets.length > 0) limits.push({ name: `Only ${describeLimits(diets, [])}`, without: { diet: null } })
  const allergens = cart.applied_allergens.filter((name) => !profile.allergens.includes(name))
  for (const allergen of allergens) {
    limits.push({ name: `No ${allergenName(allergen)}`, without: { allergens: allergens.filter((name) => name !== allergen) } })
  }
  if (cart.max_total) limits.push({ name: `Up to ${rupees(cart.max_total)}`, without: { max_total: null } })
  return limits
}

/** Shown only while a limit is on, so nobody forgets it, and gone with one tap. */
export function ChatLimits({ profile, cart, isBusy, onCart }: Props) {
  const [isSaving, setIsSaving] = useState(false)

  function remove(limit: Limit): void {
    setIsSaving(true)
    callApi<Cart>('PUT', '/api/cart/limits', limit.without)
      .then(onCart)
      .catch(() => undefined)
      .finally(() => setIsSaving(false))
  }

  return (
    <ul className="flex flex-wrap gap-2 empty:hidden" aria-label="Limits in this chat">
      <AnimatePresence>
        {listLimits(profile, cart).map((limit) => (
          <motion.li key={limit.name} initial={{ opacity: 0, scale: 0.7 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.7 }}>
            <button
              type="button"
              className="flex min-h-9 items-center gap-1.5 rounded-full bg-raised pr-2.5 pl-3.5 text-[0.95rem] transition hover:bg-line disabled:opacity-50"
              aria-label={`Remove the limit: ${limit.name}`}
              disabled={isBusy || isSaving}
              onClick={() => remove(limit)}
            >
              {limit.name} <X size={15} />
            </button>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  )
}
