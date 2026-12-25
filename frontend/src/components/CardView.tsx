import { allergenName, rupees, STATUS_NAMES, withRupeeSign } from '../format'
import type { Card, CartLine, OfferedDish, Order } from '../types'
import { useOrder } from '../useOrder'
import { FoodMark } from './FoodMark'

interface Props {
  card: Card
  canReply: boolean
  onReply: (text: string) => void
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

function describeSpice(level: number): string {
  if (level >= 4) return 'spicy'
  return level >= 2 ? 'medium' : 'mild'
}

function DishOption({ dish, number, canReply, onReply }: { dish: OfferedDish; number: number } & Omit<Props, 'card'>) {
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
      <button disabled={!canReply} onClick={() => onReply(`Number ${number}, ${dish.name}`)}>
        Add {rupees(dish.price)}
      </button>
    </li>
  )
}

function YesNo({ yes, canReply, onReply }: { yes: string } & Omit<Props, 'card'>) {
  if (!canReply) return null
  return (
    <div className="yes-no">
      <button className="primary" onClick={() => onReply('yes')}>
        {yes}
      </button>
      <button onClick={() => onReply('no')}>Not now</button>
    </div>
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

export function CardView({ card, canReply, onReply }: Props) {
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
        <ol className="offer">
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
      )
    case 'order':
      return <OrderCard order={card.order} />
    case 'action':
      return (
        <section className="card">
          <p>{withRupeeSign(card.question)}</p>
          <YesNo
            yes={ACTION_NAMES[card.action] ?? 'Yes'}
            canReply={canReply}
            onReply={onReply}
          />
        </section>
      )
    case 'preview':
      return (
        <section className={card.is_second_check ? 'card preview second' : 'card preview'}>
          <h3>{card.cart.restaurant_name}</h3>
          <ItemList items={card.cart.items} />
          <p>
            To {card.delivery_address}, in about {card.cart.eta_minutes} minutes
          </p>
          {card.removed && card.removed.length > 0 && (
            <p className="warning">Removed from your cart: {card.removed.join(', ')}</p>
          )}
          {card.warnings.map((warning) => (
            <p key={warning} className="warning">
              {withRupeeSign(warning)}
            </p>
          ))}
          <p className="question">{withRupeeSign(card.question)}</p>
          <YesNo
            yes={`Yes, order for ${rupees(card.cart.total)}`}
            canReply={canReply}
            onReply={onReply}
          />
        </section>
      )
  }
}
