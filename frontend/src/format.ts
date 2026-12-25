import type { OrderStatus } from './types'

export function rupees(amount: number): string {
  return `₹${amount.toLocaleString('en-IN')}`
}

/** The server writes "Rs 300" for assistants. The web app shows ₹300. */
export function withRupeeSign(text: string): string {
  return text.replace(/\bRs ?([\d,]*\d)/g, (_, amount) => rupees(Number(amount.replaceAll(',', ''))))
}

export function allergenName(allergen: string): string {
  return allergen.replace('_', ' ')
}

export const STATUS_NAMES: Record<OrderStatus, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Cooking',
  OUT_FOR_DELIVERY: 'On the way',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}
