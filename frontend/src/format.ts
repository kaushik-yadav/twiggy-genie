import type { Order, OrderStatus } from './types'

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

export function describeSpice(level: number): string {
  if (level >= 4) return 'Spicy'
  return level >= 2 ? 'Medium spicy' : 'Mild'
}

/** For example "Mild. Contains peanut, dairy". */
export function describeDish({ spice_level, allergens }: { spice_level: number; allergens: string[] }): string {
  const contains = allergens.map(allergenName).join(', ')
  return contains ? `${describeSpice(spice_level)}. Contains ${contains}` : describeSpice(spice_level)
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

/** For example "2:41 am". */
export function clockTime(moment: string): string {
  return new Date(moment).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

/** One time for the demo order, and what a real one would take. Empty when nothing is on its way. */
export function describeArrival(order: Pick<Order, 'status' | 'timeline' | 'eta_minutes'>): string {
  if (order.status === 'DELIVERED' || order.status === 'CANCELLED') return ''
  const last = order.timeline[order.timeline.length - 1]
  return `Arrives at ${clockTime(last.at)} on the demo clock. A real order would take about ${order.eta_minutes} min.`
}

export const STATUS_NAMES: Record<OrderStatus, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Cooking',
  OUT_FOR_DELIVERY: 'On the way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}
