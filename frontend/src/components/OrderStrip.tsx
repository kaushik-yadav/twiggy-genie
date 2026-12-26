import { Bike, ChevronRight } from 'lucide-react'
import { motion } from 'motion/react'
import { STATUS_NAMES } from '../format'
import type { Order } from '../types'

/** The order that is on its way, always one tap from the home page. */
export function OrderStrip({ order, onOpen }: { order: Order; onOpen: () => void }) {
  const reached = order.timeline.filter((stage) => stage.reached).length
  const share = (reached - 1) / (order.timeline.length - 1)
  return (
    <motion.button
      type="button"
      className="grid w-full gap-3 rounded-3xl border border-line bg-panel px-5 py-4 text-left transition-colors hover:border-text"
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      whileTap={{ scale: 0.99 }}
      onClick={onOpen}
    >
      <span className="flex items-center gap-3">
        <span className="min-w-0 flex-1 leading-snug">
          <span className="block font-semibold" aria-live="polite">
            {STATUS_NAMES[order.status]}
            , about {order.eta_minutes} min in all
          </span>
          <span className="block truncate text-soft">{order.restaurant_name}</span>
        </span>
        <ChevronRight size={20} className="shrink-0" />
      </span>
      <span aria-hidden="true" className="relative block h-1.5 rounded-full bg-line">
        <motion.span
          className="absolute inset-y-0 left-0 rounded-full bg-text"
          animate={{ width: `${share * 100}%` }}
          transition={{ duration: 0.9, ease: [0.2, 0.8, 0.2, 1] }}
        />
        <motion.span
          className="absolute top-1/2 -mt-3.5 -ml-3.5 grid size-7 place-items-center rounded-full bg-text text-page"
          animate={{ left: `${share * 100}%` }}
          transition={{ duration: 0.9, ease: [0.2, 0.8, 0.2, 1] }}
        >
          <Bike size={16} />
        </motion.span>
      </span>
    </motion.button>
  )
}
