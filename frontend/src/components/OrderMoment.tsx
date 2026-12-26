import { motion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { rupees } from '../format'
import type { Order } from '../types'
import { PackedBag } from './PackedBag'
import { Route } from './Route'
import { Button } from './ui'

const CLOSES_AFTER_SECONDS = 9
const LINE_SECONDS = 0.16
const PRINTING_STARTS = 0.7

interface Props {
  order: Order
  name: string
  onDone: () => void
  onFollow: () => void
}

/** Each line comes out of the printer after the one above it. */
function Slip({ order }: { order: Order }) {
  const lines = order.items.length + 3
  const printed = { duration: lines * LINE_SECONDS + 0.5, delay: PRINTING_STARTS, ease: 'linear' as const }
  const stampedAt = PRINTING_STARTS + printed.duration + 0.15
  return (
    <div className="w-full max-w-[21rem] justify-self-center">
      <div className="relative z-10 h-3 rounded-full bg-raised shadow-lg ring-1 ring-line" />
      <div className="-mt-1.5 overflow-hidden px-2 pb-6">
        <motion.div
          className="drop-shadow-2xl"
          style={{ viewTransitionName: 'order-slip' }}
          initial={{ y: '-101%' }}
          animate={{ y: 0 }}
          transition={printed}
        >
          <div className="torn relative grid gap-3 bg-paper px-5 pt-6 pb-8 text-ink">
            <div className="leading-snug">
              <p className="text-xl font-semibold">{order.restaurant_name}</p>
              <p className="text-[0.95rem] text-ink-soft">Order {order.order_id}</p>
            </div>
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
            <p className="flex justify-between text-2xl font-bold">
              <span>Total</span>
              <span>{rupees(order.total)}</span>
            </p>
            <motion.p
              className="mx-auto rounded-lg border-[3px] border-ink px-5 py-1 text-2xl font-bold"
              initial={{ scale: 3, opacity: 0, rotate: -18 }}
              animate={{ scale: 1, opacity: 1, rotate: -4 }}
              transition={{ delay: stampedAt, type: 'spring', stiffness: 380, damping: 18 }}
            >
              Placed
            </motion.p>
          </div>
        </motion.div>
      </div>
    </div>
  )
}

/** The moment after "yes": the slip prints, the food sets off, and Genie says thank you. */
export function OrderMoment({ order, name, onDone, onFollow }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const done = useRef(onDone)
  done.current = onDone

  useEffect(() => {
    dialog.current?.showModal()
    const closing = window.setTimeout(() => done.current(), CLOSES_AFTER_SECONDS * 1000)
    return () => window.clearTimeout(closing)
  }, [])

  const distance = order.distance_km === undefined ? '' : `, ${order.distance_km} km away`
  return (
    <dialog
      ref={dialog}
      aria-label="Your order is placed"
      className="m-0 h-dvh max-h-none w-screen max-w-none overflow-x-hidden overflow-y-auto bg-page text-text"
      onCancel={(event) => {
        event.preventDefault()
        onDone()
      }}
    >
      <div className="relative mx-auto grid min-h-full max-w-6xl content-center items-center gap-x-12 gap-y-5 px-5 py-6 md:grid-cols-2">
        <div className="grid justify-items-center gap-4 text-center">
          <PackedBag dishes={order.items.map((item) => item.name)} className="h-[clamp(8rem,34vh,19rem)] w-full max-md:h-[24vh]" />
          <motion.div
            initial={{ opacity: 0, y: 24, filter: 'blur(10px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            transition={{ delay: 0.5, duration: 0.6 }}
          >
            <h2 className="text-[clamp(2rem,5vw,3.6rem)] leading-none font-semibold tracking-tight">
              Thank you, {name.split(' ')[0]}
            </h2>
            <p className="mt-2 text-lg text-soft">{order.restaurant_name} has your order.</p>
          </motion.div>
          <motion.div
            className="w-full max-w-md"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.9 }}
          >
            <Route
              progress={1}
              seconds={4.5}
              from={`Kitchen${distance}`}
              to={`Your door in ${order.eta_minutes} min`}
            />
          </motion.div>
        </div>
        <div className="grid gap-2">
          <Slip order={order} />
          <Button look="solid" className="relative justify-self-center overflow-hidden !rounded-full !px-8" autoFocus onClick={onFollow}>
            <motion.span
              aria-hidden="true"
              className="absolute inset-0 origin-left bg-page/25"
              initial={{ scaleX: 0 }}
              animate={{ scaleX: 1 }}
              transition={{ duration: CLOSES_AFTER_SECONDS, ease: 'linear' }}
            />
            Follow my order
          </Button>
        </div>
      </div>
    </dialog>
  )
}
