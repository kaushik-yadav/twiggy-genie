import { motion } from 'motion/react'
import type { ReactNode } from 'react'
import { rupees, STATUS_NAMES, withRupeeSign } from '../format'
import { useWriter } from '../script'
import type { Card, Cart, CartLine, Order } from '../types'
import { useOrder } from '../useOrder'
import { DishCard } from './DishCard'
import { SafetyNote } from './SafetyNote'
import { Route } from './Route'
import { Button, Notice } from './ui'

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

/** By the number of dishes, so that one or two never stretch over the whole chat. */
const GRIDS: Record<number, string> = {
  1: 'max-w-xl',
  2: 'max-w-xl @md:grid-cols-2',
  3: '@md:grid-cols-2 @2xl:grid-cols-3',
}

function Panel({ children, isUrgent = false }: { children: ReactNode; isUrgent?: boolean }) {
  return (
    <motion.section
      className={`grid gap-3 rounded-3xl border bg-panel p-5 ${isUrgent ? 'border-warn' : 'border-line'}`}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
    >
      {children}
    </motion.section>
  )
}

function ItemList({ items }: { items: CartLine[] }) {
  return (
    <ul className="grid gap-1">
      {items.map((item) => (
        <li key={item.dish_id} className="flex justify-between gap-4">
          <span>
            {item.quantity} × {item.name}
          </span>
          <span>{rupees(item.line_total)}</span>
        </li>
      ))}
    </ul>
  )
}

function YesNo({ yes, isOpen, canReply, onReply }: { yes: string; isOpen: boolean } & Replies) {
  if (!isOpen) return null
  return (
    <div className="flex flex-wrap gap-2">
      <Button look="solid" className="!rounded-full max-sm:w-full" disabled={!canReply} onClick={() => onReply('yes')}>
        {yes}
      </Button>
      <Button className="!rounded-full max-sm:w-full" disabled={!canReply} onClick={() => onReply('no')}>
        Not now
      </Button>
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
  const write = useWriter()
  return (
    <Panel isUrgent={card.is_second_check}>
      {card.is_second_check && <h3 className="text-2xl font-bold text-warn">One more check: {total}</h3>}
      <h3 className="text-lg font-semibold">{card.cart.restaurant_name}</h3>
      <ItemList items={card.cart.items} />
      <p className="text-soft">
        To {card.delivery_address}, in about {card.cart.eta_minutes} minutes
        {card.cart.distance_km ? `, from ${card.cart.distance_km} km away` : ''}
      </p>
      {card.removed && card.removed.length > 0 && (
        <Notice>Removed from your cart: {card.removed.join(', ')}</Notice>
      )}
      <SafetyNote safety={card.safety} />
      {card.warnings.map((warning) => (
        <Notice key={warning}>{withRupeeSign(warning)}</Notice>
      ))}
      {isOutdated ? (
        <>
          <p className="font-medium">
            {cart.items.length === 0 ? 'Your cart is empty now.' : 'Your cart has changed since this.'}
          </p>
          {cart.items.length > 0 && (
            <Button look="solid" disabled={!canReply} onClick={() => onReply('Review my order')}>
              Review it again
            </Button>
          )}
        </>
      ) : (
        <>
          <p className="font-medium">{withRupeeSign(write(card.question))}</p>
          <YesNo
            yes={card.is_second_check ? `Yes, I'm sure: order for ${total}` : `Yes, order for ${total}`}
            isOpen={isOpen}
            canReply={canReply}
            onReply={onReply}
          />
        </>
      )}
    </Panel>
  )
}

function OrderCard({ order: first }: { order: Order }) {
  const order = useOrder(first)
  const isCancelled = order.status === 'CANCELLED'
  const isDelivered = order.status === 'DELIVERED'
  const reached = order.timeline.filter((stage) => stage.reached).length
  const distance = order.distance_km ? `, ${order.distance_km} km away` : ''
  return (
    <Panel>
      <h3 className="text-xl font-semibold" aria-live="polite">
        {STATUS_NAMES[order.status]}
      </h3>
      {!isCancelled && (
        <>
          <Route
            progress={(reached - 1) / (order.timeline.length - 1)}
            from={`${order.restaurant_name}${distance}`}
            to={isDelivered ? 'Your door' : `Your door, about ${order.eta_minutes} min`}
          />
          <ol className="flex flex-wrap gap-1.5 text-[0.95rem]">
            {order.timeline.map((stage) => (
              <li
                key={stage.stage}
                className={`rounded-full border px-2.5 transition-colors duration-500 ${stage.reached ? 'border-text bg-text text-page' : 'border-line text-soft'}`}
              >
                {STATUS_NAMES[stage.stage]}
                <span className="sr-only">{stage.reached ? ', done' : ', not yet'}</span>
              </li>
            ))}
          </ol>
        </>
      )}
      <ItemList items={order.items} />
      <p className="text-soft">
        Order {order.order_id}, {rupees(order.total)}, to {order.delivery_address}
      </p>
      {!isCancelled && <p className="text-[0.95rem] text-soft">Demo clock: delivery takes 5 minutes.</p>}
    </Panel>
  )
}

export function CardView({ card, cart, isOpen, canReply, onReply }: Props) {
  const write = useWriter()
  switch (card.type) {
    case 'question':
      return (
        <div className="flex flex-wrap gap-2">
          {card.choices.map((choice) => (
            <Button key={choice} className="!rounded-full" disabled={!canReply} onClick={() => onReply(choice)}>
              {choice}
            </Button>
          ))}
        </div>
      )
    case 'offer':
      return (
        <section className="@container grid gap-3">
          <ol className={`grid gap-3 ${GRIDS[Math.min(card.dishes.length, 3)]}`}>
            {card.dishes.map((dish, position) => (
              <DishCard
                key={dish.dish_id}
                dish={dish}
                number={position + 1}
                portions={card.portions ?? 1}
                isAlone={card.dishes.length === 1}
                isInCart={isOpen && Boolean(cart?.items.some((item) => item.dish_id === dish.dish_id))}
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
        <Panel>
          <p className="font-medium">{withRupeeSign(write(card.question))}</p>
          <YesNo
            yes={ACTION_NAMES[card.action] ?? 'Yes'}
            isOpen={isOpen}
            canReply={canReply}
            onReply={onReply}
          />
        </Panel>
      )
    case 'preview':
      return (
        <PreviewCard card={card} cart={cart} isOpen={isOpen} canReply={canReply} onReply={onReply} />
      )
  }
}
