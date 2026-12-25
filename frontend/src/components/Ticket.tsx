import { useState } from 'react'
import { ApiError, callApi } from '../api'
import { allergenName, rupees, withRupeeSign } from '../format'
import type { Cart, Profile } from '../types'

interface Props {
  cart: Cart | null
  profile: Profile
  isBusy: boolean
  onCart: (cart: Cart) => void
  onFailed: () => void
  onReview: () => void
}

const DIET_NAMES: Record<string, string> = {
  veg: 'vegetarian',
  jain: 'Jain',
  eggetarian: 'vegetarian and eggs',
  vegan: 'vegan',
}

function describeLimits(cart: Cart): string {
  const diets = cart.applied_diets.filter((diet) => diet !== 'nonveg')
  const parts = diets.map((diet) => DIET_NAMES[diet] ?? diet)
  parts.push(...cart.applied_allergens.map((allergen) => `no ${allergenName(allergen)}`))
  if (cart.max_total) parts.push(`up to ${rupees(cart.max_total)}`)
  return parts.join(', ')
}

/** The live cart, drawn as a restaurant order ticket. */
export function Ticket({ cart, profile, isBusy, onCart, onFailed, onReview }: Props) {
  const [isOpen, setIsOpen] = useState(false)
  const [error, setError] = useState('')
  const items = cart?.items ?? []
  const count = items.reduce((sum, item) => sum + item.quantity, 0)
  const limits = cart ? describeLimits(cart) : ''

  async function setQuantity(dishId: string, quantity: number): Promise<void> {
    setError('')
    try {
      onCart(await callApi<Cart>('PUT', `/api/cart/items/${dishId}`, { quantity }))
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : 'The cart did not change. Try again.')
      onFailed()
    }
  }

  return (
    <aside className={isOpen ? 'counter open' : 'counter'} aria-label="Your cart">
      <button className="counter-toggle" aria-expanded={isOpen} onClick={() => setIsOpen(!isOpen)}>
        <span>{count === 0 ? 'Cart is empty' : `${count} in cart`}</span>
        <span>{rupees(cart?.total ?? 0)}</span>
      </button>
      <div className="ticket">
        <h2>{cart?.restaurant_name ?? 'Your order'}</h2>
        <p className="ticket-address">
          For {profile.name}, {profile.address.line}, {profile.address.city}
        </p>
        {items.length === 0 && <p className="ticket-empty">Dishes appear here as Genie adds them.</p>}
        <ul className="ticket-lines">
          {items.map((item) => (
            <li key={item.dish_id}>
              <span className="ticket-name">{item.name}</span>
              <span className="stepper">
                <button
                  aria-label={`One less ${item.name}`}
                  disabled={isBusy}
                  onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                >
                  −
                </button>
                <span>{item.quantity}</span>
                <button
                  aria-label={`One more ${item.name}`}
                  disabled={isBusy || item.quantity >= 50}
                  onClick={() => setQuantity(item.dish_id, item.quantity + 1)}
                >
                  +
                </button>
              </span>
              <span className="ticket-price">{rupees(item.line_total)}</span>
            </li>
          ))}
        </ul>
        {items.length > 0 && (
          <p className="ticket-total">
            <span>Total</span>
            <span key={cart?.total}>{rupees(cart?.total ?? 0)}</span>
          </p>
        )}
        {cart?.eta_minutes && <p>Arrives in about {cart.eta_minutes} minutes</p>}
        {(cart?.items.length ? [...cart.warnings, ...cart.problems] : []).map((text) => (
          <p key={text} className="warning">
            {withRupeeSign(text)}
          </p>
        ))}
        {error && (
          <p className="form-error" role="alert">
            {withRupeeSign(error)}
          </p>
        )}
        {items.length > 0 && (
          <button
            className="primary"
            disabled={isBusy}
            onClick={() => {
              setIsOpen(false)
              onReview()
            }}
          >
            Review order
          </button>
        )}
      </div>
      {limits && <p className="limits">Genie keeps to: {limits}</p>}
    </aside>
  )
}
