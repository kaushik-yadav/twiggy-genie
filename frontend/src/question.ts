import type { Card, Message } from './types'

/** Everything a yes would agree to. The id is left out, because it is new each time. */
function describeQuestion(card: Card): string {
  if (card.type !== 'preview') return ''
  const { cart, delivery_address, warnings, question } = card
  const dishes = cart.items.map((item) => [item.dish_id, item.quantity, item.line_total])
  return JSON.stringify([cart.restaurant_name, dishes, cart.total, delivery_address, warnings, question])
}

function findOrderQuestion(answer: Message | null): string {
  return (answer?.cards ?? []).map(describeQuestion).filter(Boolean).at(-1) ?? ''
}

/** True when Genie asks about exactly the same order again. */
export function isAskedAgain(before: Message | null, now: Message | null): boolean {
  const question = findOrderQuestion(now)
  return question !== '' && question === findOrderQuestion(before)
}
