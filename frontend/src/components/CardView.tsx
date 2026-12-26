import { ShieldCheck } from 'lucide-react'
import { motion } from 'motion/react'
import type { ReactNode } from 'react'
import {
  allergenName,
  describeLeftOut,
  describeLimits,
  rupees,
  STATUS_NAMES,
  withRupeeSign,
} from '../format'
import { useWriter } from '../script'
import type { Card, Cart, CartLine, OfferedDish, Order, Safety } from '../types'
import { useOrder } from '../useOrder'
import { FoodMark } from './FoodMark'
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

function Panel({ children, isUrgent = false }: { children: ReactNode; isUrgent?: boolean }) {
  return (
    <motion.section
      className={`grid gap-3 rounded-2xl border bg-panel p-4 ${isUrgent ? 'border-warn' : 'border-line'}`}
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

/** Shows the safety rules at work. Nothing is shown when the user has no limits. */
function SafetyNote({ safety }: { safety?: Safety }) {
  if (!safety) return null
  const checked = describeLimits(safety.diets, safety.allergens)
  const leftOut = describeLeftOut(safety)
  if (!checked) return null
  return (
    <p className="flex gap-2.5 text-[0.95rem] leading-snug">
      <ShieldCheck size={18} className="mt-0.5 shrink-0 text-veg" />
      <span>
        <span className="block font-medium">Checked for: {checked}</span>
        {leftOut && <span className="block text-soft">Left out of this search: {leftOut}</span>}
      </span>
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
    <motion.li
      className="flex items-start gap-3 border-b border-line px-4 py-3.5 last:border-0 max-sm:flex-wrap"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: number * 0.07 }}
    >
      <FoodMark type={dish.veg_type} />
      <div className="min-w-0 flex-1 leading-snug">
        <strong className="block font-semibold">{dish.name}</strong>
        <span className="block">{dish.restaurant_name}</span>
        <span className="block text-soft">
          {describeSpice(dish.spice_level)}, {dish.eta_minutes} min, rated {dish.rating}
        </span>
        {allergens && <span className="block text-soft">Contains {allergens}</span>}
      </div>
      <Button
        className="max-sm:w-full"
        aria-label={`Add ${rupees(dish.price)}, ${dish.name}, ${dish.restaurant_name}`}
        disabled={!canReply}
        onClick={() => onReply(`Number ${number}, ${dish.name}`)}
      >
        Add {rupees(dish.price)}
      </Button>
    </motion.li>
  )
}

function YesNo({ yes, isOpen, canReply, onReply }: { yes: string; isOpen: boolean } & Replies) {
  if (!isOpen) return null
  return (
    <div className="flex flex-wrap gap-2">
      <Button look="solid" className="max-sm:w-full" disabled={!canReply} onClick={() => onReply('yes')}>
        {yes}
      </Button>
      <Button className="max-sm:w-full" disabled={!canReply} onClick={() => onReply('no')}>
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
  const reached = order.timeline.filter((stage) => stage.reached).length
  return (
    <Panel>
      <h3 className="text-lg font-semibold" aria-live="polite">
        {STATUS_NAMES[order.status]}: {order.restaurant_name}
      </h3>
      {!isCancelled && (
        <div>
          <div className="mx-[10%] h-1 rounded-full bg-line">
            <motion.div
              className="h-full origin-left rounded-full bg-text"
              initial={false}
              animate={{ scaleX: Math.max(0, reached - 1) / (order.timeline.length - 1) }}
              transition={{ duration: 0.8 }}
            />
          </div>
          <ol className="mt-1.5 grid grid-cols-5 text-center text-[0.95rem] leading-tight">
            {order.timeline.map((stage) => (
              <li key={stage.stage} className={stage.reached ? 'font-medium' : 'text-soft'}>
                {STATUS_NAMES[stage.stage]}
                <span className="sr-only">{stage.reached ? ', done' : ', not yet'}</span>
              </li>
            ))}
          </ol>
        </div>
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
        <section className="grid gap-3">
          <ol className="overflow-hidden rounded-2xl border border-line bg-panel">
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
