import {
  allergenName,
  describeLeftOut,
  describeLimits,
  rupees,
  STATUS_NAMES,
  withRupeeSign,
} from '../format'
import type { Card, Cart, CartLine, OfferedDish, Order, Safety } from '../types'
import { useOrder } from '../useOrder'
import { FoodMark } from './FoodMark'

interface Replies {
  canReply: boolean
  onReply: (text: string) => void
}

interface Props extends Replies {
  card: Card
  cart: Cart | null
  isOpen: boolean
}

const ACTION_NAMES: Record<string, string> = {
  cancel_order: 'Yes, cancel the order',
  clear_cart: 'Yes, clear the cart',
  add_to_cart: 'Yes, replace my cart',
  remove_allergy: 'Yes, allow it',
}

function ItemList({ items }: { items: CartLine[] }) {
  return (
    <ul className="lines">
      {items.map((item) => (
        <li key={item.dish_id}>
          <span>
            {item.quantity} × {item.name}
          </span>
          <span>{rupees(item.line_total)}</span>
        </li>
      ))}
    </ul>
  )
}

/** Shows the safety rules at work. Nothing is shown when the user has no limits. */
function SafetyNote({ safety }: { safety?: Safety }) {
  if (!safety) return null
  const checked = describeLimits(safety.diets, safety.allergens)
  const leftOut = describeLeftOut(safety)
  if (!checked) return null
  return (
    <p className="safety">
      <strong>Checked for: {checked}</strong>
      {leftOut && <span>Left out of this search: {leftOut}</span>}
    </p>
  )
}

function describeSpice(level: number): string {
  if (level >= 4) return 'spicy'
  return level >= 2 ? 'medium' : 'mild'
}

function DishOption({ dish, number, canReply, onReply }: { dish: OfferedDish; number: number } & Replies) {
  const allergens = dish.allergens.map(allergenName).join(', ')
  return (
    <li>
      <FoodMark type={dish.veg_type} />
      <div>
        <strong>{dish.name}</strong>
        <span>{dish.restaurant_name}</span>
        <span>
          {describeSpice(dish.spice_level)}, {dish.eta_minutes} min, rated {dish.rating}
        </span>
        {allergens && <span>Contains {allergens}</span>}
      </div>
      <button
        aria-label={`Add ${rupees(dish.price)}, ${dish.name}, ${dish.restaurant_name}`}
        disabled={!canReply}
        onClick={() => onReply(`Number ${number}, ${dish.name}`)}
      >
        Add {rupees(dish.price)}
      </button>
    </li>
  )
}

function YesNo({ yes, isOpen, canReply, onReply }: { yes: string; isOpen: boolean } & Replies) {
  if (!isOpen) return null
  return (
    <div className="yes-no">
      <button className="primary" disabled={!canReply} onClick={() => onReply('yes')}>
        {yes}
      </button>
      <button disabled={!canReply} onClick={() => onReply('no')}>
        Not now
      </button>
    </div>
  )
}

function isSameCart(shown: CartLine[], now: CartLine[]): boolean {
  const list = (items: CartLine[]) => items.map((item) => `${item.dish_id} ${item.quantity}`).sort()
  return list(shown).join() === list(now).join()
}

function PreviewCard({ card, cart, isOpen, canReply, onReply }: Props & { card: Extract<Card, { type: 'preview' }> }) {
  const isOutdated = isOpen && cart !== null && !isSameCart(card.cart.items, cart.items)
  const total = rupees(card.cart.total)
  return (
    <section className={card.is_second_check ? 'card preview second' : 'card preview'}>
      {card.is_second_check && <h3>One more check: {total}</h3>}
      <h3>{card.cart.restaurant_name}</h3>
      <ItemList items={card.cart.items} />
      <p>
        To {card.delivery_address}, in about {card.cart.eta_minutes} minutes
      </p>
      {card.removed && card.removed.length > 0 && (
        <p className="warning">Removed from your cart: {card.removed.join(', ')}</p>
      )}
      <SafetyNote safety={card.safety} />
      {card.warnings.map((warning) => (
        <p key={warning} className="warning">
          {withRupeeSign(warning)}
        </p>
      ))}
      {isOutdated ? (
        <>
          <p className="question">
            {cart.items.length === 0 ? 'Your cart is empty now.' : 'Your cart has changed since this.'}
          </p>
          {cart.items.length > 0 && (
            <div className="yes-no">
              <button className="primary" disabled={!canReply} onClick={() => onReply('Review my order')}>
                Review it again
              </button>
            </div>
          )}
        </>
      ) : (
        <>
          <p className="question">{withRupeeSign(card.question)}</p>
          <YesNo
            yes={card.is_second_check ? `Yes, I'm sure: order for ${total}` : `Yes, order for ${total}`}
            isOpen={isOpen}
            canReply={canReply}
            onReply={onReply}
          />
        </>
      )}
    </section>
  )
}

function OrderCard({ order: first }: { order: Order }) {
  const order = useOrder(first)
  const isCancelled = order.status === 'CANCELLED'
  return (
    <section className="card order">
      <h3 aria-live="polite">
        {STATUS_NAMES[order.status]}: {order.restaurant_name}
      </h3>
      {!isCancelled && (
        <ol className="stages">
          {order.timeline.map((stage) => (
            <li key={stage.stage} className={stage.reached ? 'reached' : ''}>
              {STATUS_NAMES[stage.stage]}
              <span className="sr-only">{stage.reached ? ', done' : ', not yet'}</span>
            </li>
          ))}
        </ol>
      )}
      <ItemList items={order.items} />
      <p>
        Order {order.order_id}, {rupees(order.total)}, to {order.delivery_address}
      </p>
      {!isCancelled && <p className="fine-print">Demo clock: delivery takes 5 minutes.</p>}
    </section>
  )
}

export function CardView({ card, cart, isOpen, canReply, onReply }: Props) {
  switch (card.type) {
    case 'question':
      return (
        <div className="chips">
          {card.choices.map((choice) => (
            <button key={choice} disabled={!canReply} onClick={() => onReply(choice)}>
              {choice}
            </button>
          ))}
        </div>
      )
    case 'offer':
      return (
        <section className="offer">
          <ol>
            {card.dishes.map((dish, position) => (
              <DishOption
                key={dish.dish_id}
                dish={dish}
                number={position + 1}
                canReply={canReply}
                onReply={onReply}
              />
            ))}
          </ol>
          <SafetyNote safety={card.safety} />
        </section>
      )
    case 'order':
      return <OrderCard order={card.order} />
    case 'action':
      return (
        <section className="card">
          <p>{withRupeeSign(card.question)}</p>
          <YesNo
            yes={ACTION_NAMES[card.action] ?? 'Yes'}
            isOpen={isOpen}
            canReply={canReply}
            onReply={onReply}
          />
        </section>
      )
    case 'preview':
      return (
        <PreviewCard card={card} cart={cart} isOpen={isOpen} canReply={canReply} onReply={onReply} />
      )
  }
}
