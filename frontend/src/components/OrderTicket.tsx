import { motion } from 'motion/react'
import { rupees, STATUS_NAMES } from '../format'
import type { Order } from '../types'

function clockTime(moment: string): string {
  return new Date(moment).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

/** The ticket after ordering: what was ordered, and a stamp with its live status. */
export function OrderTicket({ order }: { order: Order }) {
  const isCancelled = order.status === 'CANCELLED'
  return (
    <>
      <h2 className="text-xl font-semibold">{order.restaurant_name}</h2>
      <motion.p
        key={order.status}
        className={`mx-auto rounded-lg border-[3px] px-4 py-1 text-2xl font-bold ${isCancelled ? 'border-[#b3261e] text-[#b3261e]' : 'border-ink'}`}
        initial={{ scale: 2.2, opacity: 0, rotate: -14 }}
        animate={{ scale: 1, opacity: 1, rotate: -4 }}
        transition={{ type: 'spring', stiffness: 320, damping: 19 }}
      >
        {STATUS_NAMES[order.status]}
      </motion.p>
      <p className="text-[0.95rem] text-ink-soft">
        Order {order.order_id}, to {order.delivery_address}
      </p>
      <ul className="grid gap-1.5 border-y border-dashed border-[#b5b5b5] py-3">
        {order.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-3">
            <span>
              {item.quantity} × {item.name}
            </span>
            <span>{rupees(item.line_total)}</span>
          </li>
        ))}
      </ul>
      <p className="flex justify-between text-xl font-bold">
        <span>Total</span>
        <span>{rupees(order.total)}</span>
      </p>
      {!isCancelled && (
        <ol className="grid gap-1">
          {order.timeline.map((stage) => (
            <li
              key={stage.stage}
              className={`flex items-center gap-2.5 transition-colors ${stage.reached ? 'font-medium' : 'text-ink-soft'}`}
            >
              <span
                className={`size-2.5 rounded-full border-2 border-ink-soft transition-colors ${stage.reached ? '!border-ink bg-ink' : ''}`}
              />
              <span className="flex-1">
                {STATUS_NAMES[stage.stage]}
                <span className="sr-only">{stage.reached ? ', done' : ', expected'}</span>
              </span>
              <span>{clockTime(stage.at)}</span>
            </li>
          ))}
        </ol>
      )}
    </>
  )
}
