import type { OrderStatus, Safety } from './types'

export function rupees(amount: number): string {
  return `₹${amount.toLocaleString('en-IN')}`
}

/** The server writes "Rs 300" for assistants. The web app shows ₹300. */
export function withRupeeSign(text: string): string {
  return text.replace(/\bRs ?([\d,]*\d)/g, (_, amount) => rupees(Number(amount.replaceAll(',', ''))))
}

/** Lets a screen reader use its Hindi voice. */
export function languageOf(text: string): string | undefined {
  return /[\u0900-\u097F]/.test(text) ? 'hi' : undefined
}

export function allergenName(allergen: string): string {
  return allergen.replace('_', ' ')
}

const DIET_NAMES: Record<string, string> = {
  veg: 'vegetarian',
  jain: 'Jain',
  eggetarian: 'vegetarian and eggs',
  vegan: 'vegan',
}

/** For example "vegetarian, no peanut, up to ₹300". Empty when nothing is limited. */
export function describeLimits(diets: string[], allergens: string[], maxTotal?: number | null): string {
  const parts = diets.filter((diet) => diet !== 'nonveg').map((diet) => DIET_NAMES[diet] ?? diet)
  parts.push(...allergens.map((allergen) => `no ${allergenName(allergen)}`))
  if (maxTotal) parts.push(`up to ${rupees(maxTotal)}`)
  return parts.join(', ')
}

/** For example "12 dishes with something you avoid, 40 outside your diet". */
export function describeLeftOut(safety: Safety): string {
  const { left_out_for_allergy: unsafe, left_out_for_diet: otherDiet } = safety
  const count = (number: number) => `${number} ${number === 1 ? 'dish' : 'dishes'}`
  const parts = []
  if (unsafe) parts.push(`${count(unsafe)} with something you avoid`)
  if (otherDiet) parts.push(`${unsafe ? otherDiet : count(otherDiet)} outside your diet`)
  return parts.join(', ')
}

export const STATUS_NAMES: Record<OrderStatus, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Cooking',
  OUT_FOR_DELIVERY: 'On the way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}
