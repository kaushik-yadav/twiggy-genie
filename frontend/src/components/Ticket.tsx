import { useRef, useState, type KeyboardEvent } from 'react'
import { ApiError, callApi } from '../api'
import { describeLimits, rupees, STATUS_NAMES, withRupeeSign } from '../format'
import type { Cart, Order, Profile } from '../types'
import { OrderTicket } from './OrderTicket'

interface Props {
  cart: Cart | null
  order: Order | null
  profile: Profile
  isNewChat: boolean
  isBusy: boolean
  isLost: boolean
  onRetry: () => void
  onCart: (cart: Cart) => void
  onFailed: () => void
  onReview: () => void
}

function EmptyCartButton({ isLocked, onEmpty }: { isLocked: boolean; onEmpty: () => void }) {
  const [isAsking, setIsAsking] = useState(false)
  if (!isAsking) {
    return (
      <button className="link" disabled={isLocked} onClick={() => setIsAsking(true)}>
        Empty cart
      </button>
    )
  }
  return (
    <div className="yes-no">
      <button autoFocus disabled={isLocked} onClick={onEmpty}>
        Yes, empty it
      </button>
      <button onClick={() => setIsAsking(false)}>Keep it</button>
    </div>
  )
}

/** The live cart, drawn as a restaurant order ticket. After ordering it follows the order. */
export function Ticket({
  cart,
  order,
  profile,
  isNewChat,
  isBusy,
  isLost,
  onRetry,
  onCart,
  onFailed,
  onReview,
}: Props) {
  const [isOpen, setIsOpen] = useState(false)
  const [error, setError] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const isLocked = isBusy || isSaving
  const heading = useRef<HTMLHeadingElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const items = cart?.items ?? []
  const count = items.reduce((sum, item) => sum + item.quantity, 0)
  const limits = cart ? describeLimits(cart.applied_diets, cart.applied_allergens, cart.max_total) : ''
  const placedOrder = count === 0 && !isLost ? order : null

  async function changeCart(method: string, path: string, body?: object): Promise<void> {
    if (isLocked) return
    setError('')
    setIsSaving(true)
    try {
      onCart(await callApi<Cart>(method, path, body))
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : 'The cart did not change. Try again.')
      onFailed()
    } finally {
      setIsSaving(false)
    }
  }

  async function setQuantity(dishId: string, quantity: number): Promise<void> {
    await changeCart('PUT', `/api/cart/items/${dishId}`, { quantity })
    // Its buttons are gone now.
    if (quantity === 0) heading.current?.focus()
  }

  async function emptyCart(): Promise<void> {
    await changeCart('DELETE', '/api/cart/items')
    heading.current?.focus()
  }

  function closeOnEscape(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || !isOpen) return
    setIsOpen(false)
    toggle.current?.focus()
  }

  return (
    <aside
      className={isOpen ? 'counter open' : 'counter'}
      aria-label={placedOrder ? 'Your order' : 'Your cart'}
      onKeyDown={closeOnEscape}
    >
      <button
        ref={toggle}
        className="counter-toggle"
        aria-expanded={isOpen}
        onClick={() => setIsOpen(!isOpen)}
      >
        {placedOrder ? (
          <span>
            {STATUS_NAMES[placedOrder.status]}: {placedOrder.restaurant_name}
          </span>
        ) : (
          <span>{count === 0 ? 'Cart is empty' : `${count} in cart`}</span>
        )}
        <span>{rupees(placedOrder?.total ?? cart?.total ?? 0)}</span>
      </button>
      {placedOrder && <OrderTicket order={placedOrder} />}
      <div className="ticket" hidden={placedOrder !== null}>
        <h2 ref={heading} tabIndex={-1}>
          {cart?.restaurant_name ?? 'Your order'}
        </h2>
        <p className="ticket-address">
          For {profile.name}, {profile.address.line}, {profile.address.city}
        </p>
        {isLost && (
          <p className="form-error" role="alert">
            Your cart did not load. <button onClick={onRetry}>Try again</button>
          </p>
        )}
        {!isLost && items.length === 0 && (
          <p className="ticket-empty">
            {cart ? 'Dishes appear here as Genie adds them.' : 'Loading your cart'}
          </p>
        )}
        <ul className="ticket-lines">
          {items.map((item) => (
            <li key={item.dish_id}>
              <span className="ticket-name">{item.name}</span>
              <span className="stepper">
                <button
                  aria-label={`One less ${item.name}`}
                  disabled={isBusy}
                  aria-disabled={isLocked}
                  onClick={() => setQuantity(item.dish_id, item.quantity - 1)}
                >
                  −
                </button>
                <span>{item.quantity}</span>
                <button
                  aria-label={`One more ${item.name}`}
                  disabled={isBusy || item.quantity >= 50}
                  aria-disabled={isLocked}
                  onClick={() => setQuantity(item.dish_id, item.quantity + 1)}
                >
                  +
                </button>
              </span>
              <span className="ticket-price">{rupees(item.line_total)}</span>
            </li>
          ))}
        </ul>
        {error && (
          <p className="form-error" role="alert">
            {withRupeeSign(error)}
          </p>
        )}
        {items.length > 0 && (
          <p className="ticket-total">
            <span>Total</span>
            <span key={cart?.total}>{rupees(cart?.total ?? 0)}</span>
          </p>
        )}
        {cart?.eta_minutes && <p>Arrives in about {cart.eta_minutes} minutes</p>}
        {(cart?.items.length ? [...cart.warnings, ...cart.problems] : []).map((text) => (
          <p key={text} className={cart?.problems.includes(text) ? 'form-error' : 'warning'}>
            {withRupeeSign(text)}
          </p>
        ))}
        {items.length > 0 && (
          <button
            className="primary"
            disabled={isLocked}
            onClick={() => {
              setIsOpen(false)
              onReview()
            }}
          >
            Review order
          </button>
        )}
        {items.length > 0 && <EmptyCartButton isLocked={isLocked} onEmpty={emptyCart} />}
      </div>
      {limits && !isNewChat && <p className="limits">Genie keeps to: {limits}</p>}
    </aside>
  )
}
