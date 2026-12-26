import { ShieldCheck } from 'lucide-react'
import { describeLimits } from '../format'
import type { Safety } from '../types'

/** Names the limits that were checked. Nothing is shown when the user has none. */
export function SafetyNote({ safety }: { safety?: Safety }) {
  const checked = safety && describeLimits(safety.diets, safety.allergens)
  if (!checked) return null
  return (
    <p className="flex gap-2 text-[0.95rem] leading-snug font-medium">
      <ShieldCheck size={18} className="shrink-0 text-veg" />
      Checked for: {checked}
    </p>
  )
}
