import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { CardView } from '../src/components/CardView'
import type { Card, Cart, CartLine } from '../src/types'

const DOSA: CartLine = { dish_id: 'D0001', name: 'Masala Dosa', quantity: 2, unit_price: 150, line_total: 300 }
const CART: Cart = {
  restaurant_name: 'Dosa Cafe 1',
  items: [DOSA],
  total: 300,
  eta_minutes: 30,
  applied_diets: ['veg'],
  applied_allergens: ['peanut'],
  max_total: null,
  warnings: [],
  problems: [],
}
const PREVIEW: Card = {
  type: 'preview',
  cart: CART,
  delivery_address: '1 Test Street, Pune',
  warnings: [],
  safety: { diets: ['veg'], allergens: ['peanut'] },
  question: 'The total is Rs 300. Reply yes to place this order.',
}

function show(card: Card, options: { isOpen?: boolean; cart?: Cart } = {}) {
  const onReply = vi.fn()
  const { isOpen = true, cart = CART } = options
  render(<CardView card={card} cart={cart} isOpen={isOpen} canReply onReply={onReply} />)
  return onReply
}

describe('The order before a yes', () => {
  afterEach(cleanup)

  it('shows the dishes, the total and the address, and sends the answer', async () => {
    const onReply = show(PREVIEW)
    expect(screen.getByText('2 × Masala Dosa')).toBeTruthy()
    expect(screen.getByText(/1 Test Street, Pune/)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: 'Yes, order for ₹300' }))
    expect(onReply).toHaveBeenCalledWith('yes')
  })

  it('has no yes button once it was answered', () => {
    show(PREVIEW, { isOpen: false })
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('asks for a new look when the cart has changed since', async () => {
    const onReply = show(PREVIEW, { cart: { ...CART, items: [{ ...DOSA, quantity: 3 }] } })
    expect(screen.queryByRole('button', { name: /Yes, order/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Review it again' }))
    expect(onReply).toHaveBeenCalledWith('Review my order')
  })

  it('warns about an order above Rs 2,000 a second time', () => {
    show({ ...PREVIEW, cart: { ...CART, total: 3000 }, is_second_check: true })
    expect(screen.getByText('One more check: ₹3,000')).toBeTruthy()
  })
})

it('sends the choice that was tapped', async () => {
  const onReply = show({ type: 'question', choices: ['Spice Kitchen 79', 'Dosa Junction 7'] })
  await userEvent.click(screen.getByRole('button', { name: 'Dosa Junction 7' }))
  expect(onReply).toHaveBeenCalledWith('Dosa Junction 7')
  cleanup()
})
