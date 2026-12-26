import { RotateCcw } from 'lucide-react'
import { motion } from 'motion/react'
import { FoodArt } from '../components/FoodArt'
import { Route } from '../components/Route'
import { Button, Notice } from '../components/ui'
import { rupees, STATUS_NAMES } from '../format'
import type { Order } from '../types'
import { isFinished, useOrder } from '../useOrder'

function describeItems(order: Order): string {
  return order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')
}

/** Genie checks the dishes and shows the order again before anything is placed. */
function askAgain(order: Order): string {
  const dishes = order.items.map((item) => `${item.quantity} ${item.name}`).join(' and ')
  return `Order ${dishes} from ${order.restaurant_name} again`
}

function describeDay(moment: string): string {
  return new Date(moment).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

/** The order that is on its way, followed live. */
function LiveOrder({ order: first }: { order: Order }) {
  const order = useOrder(first)
  const reached = order.timeline.filter((stage) => stage.reached).length
  const distance = order.distance_km ? `, ${order.distance_km} km away` : ''
  return (
    <li className="grid gap-5 rounded-[2rem] border border-line bg-panel p-6">
      <motion.h3
        key={order.status}
        className="text-3xl font-bold tracking-tight"
        aria-live="polite"
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
      >
        {STATUS_NAMES[order.status]}
      </motion.h3>
      {order.status !== 'CANCELLED' && (
        <Route
          progress={(reached - 1) / (order.timeline.length - 1)}
          from={`${order.restaurant_name}${distance}`}
          to={order.status === 'DELIVERED' ? 'Your door' : `Your door, about ${order.eta_minutes} min`}
        />
      )}
      <div className="flex items-center gap-4">
        <FoodArt dish={order.items[0]?.name ?? ''} className="size-16 rounded-2xl" />
        <p className="min-w-0 flex-1 leading-snug">
          {describeItems(order)}
          <span className="block text-soft">
            {rupees(order.total)}, order {order.order_id}
          </span>
        </p>
      </div>
      <p className="text-[0.95rem] text-soft">Demo clock: delivery takes 5 minutes.</p>
    </li>
  )
}

interface PastProps {
  order: Order
  position: number
  isBusy: boolean
  onAgain: () => void
}

function PastOrder({ order, position, isBusy, onAgain }: PastProps) {
  return (
    <motion.li
      className="flex gap-4 border-b border-dashed border-line py-5 last:border-0"
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(position, 8) * 0.05 }}
    >
      <FoodArt dish={order.items[0]?.name ?? ''} className="size-20 rounded-2xl" />
      <div className="min-w-0 flex-1 leading-snug">
        <h3 className="flex justify-between gap-4 text-lg font-semibold">
          <span>{order.restaurant_name}</span>
          <span>{rupees(order.total)}</span>
        </h3>
        <p className="text-soft">{describeItems(order)}</p>
        <div className="mt-2 flex items-center justify-between gap-3">
          <p className="text-[0.95rem]">
            {STATUS_NAMES[order.status]}, {describeDay(order.placed_at)}
          </p>
          <Button
            className="!min-h-10 !rounded-full"
            disabled={isBusy}
            onClick={onAgain}
          >
            <RotateCcw size={16} /> Order again
          </Button>
        </div>
      </div>
    </motion.li>
  )
}

interface Props {
  orders: Order[] | null
  error: string
  isBusy: boolean
  /** Send Genie a message. */
  onAsk: (text: string) => void
}

export function OrdersPage({ orders, error, isBusy, onAsk }: Props) {
  const live = orders?.filter((order) => !isFinished(order)) ?? []
  const past = orders?.filter(isFinished) ?? []
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto grid max-w-2xl gap-5 px-5 pt-5 pb-28">
        <h1 className="text-3xl font-bold tracking-tight">Your orders</h1>
        {error && <Notice isBad>{error}</Notice>}
        {!orders && !error && <p className="shimmer w-fit">Loading your orders</p>}
        {orders?.length === 0 && (
          <p className="text-soft">Nothing here yet. Tell Genie what you want, and your order shows up here with its rider.</p>
        )}
        {live.length > 0 && <ul className="grid gap-4">{live.map((order) => <LiveOrder key={order.order_id} order={order} />)}</ul>}
        {past.length > 0 && (
          <ul>
            {past.map((order, position) => (
              <PastOrder
                key={order.order_id}
                order={order}
                position={position}
                isBusy={isBusy}
                onAgain={() => onAsk(askAgain(order))}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
