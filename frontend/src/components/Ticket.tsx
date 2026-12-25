import { Minus, Plus, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError, callApi } from '../api'
import { rupees, withRupeeSign } from '../format'
import type { Cart, CartLine, Order, Profile } from '../types'
import { OrderTicket } from './OrderTicket'
import { Button } from './ui'

interface Props {
  cart: Cart | null
  order: Order | null
  profile: Profile
  isBusy: boolean
  isLost: boolean
  isOpen: boolean
  onClose: () => void
  onRetry: () => void
  onCart: (cart: Cart) => void
  onFailed: () => void
  onReview: () => void
}

/** White in both themes, because it is paper. */
function Paper({ children }: { children: ReactNode }) {
  return (
    <motion.div
      className="drop-shadow-xl"
      initial={{ clipPath: 'inset(0 0 100% 0)', y: -24 }}
      animate={{ clipPath: 'inset(0 0 -10% 0)', y: 0 }}
      transition={{ duration: 0.6, ease: [0.2, 0.7, 0.2, 1] }}
    >
      <div className="torn grid gap-4 rounded-t-lg bg-paper px-5 pt-5 pb-8 text-ink">{children}</div>
    </motion.div>
  )
}

function EmptyCartButton({ isLocked, onEmpty }: { isLocked: boolean; onEmpty: () => void }) {
  const [isAsking, setIsAsking] = useState(false)
  if (!isAsking) {
    return (
      <button
        className="min-h-9 justify-self-center px-3 text-ink-soft underline underline-offset-4 hover:text-ink"
        disabled={isLocked}
        onClick={() => setIsAsking(true)}
      >
        Empty cart
      </button>
    )
  }
  return (
    <div className="flex gap-2">
      <Button look="inkOutline" className="flex-1" autoFocus disabled={isLocked} onClick={onEmpty}>
        Yes, empty it
      </Button>
      <Button look="inkOutline" className="flex-1" onClick={() => setIsAsking(false)}>
        Keep it
      </Button>
    </div>
  )
}

function CartItemLine({ item, isBusy, isLocked, onQuantity }: {
  item: CartLine
  isBusy: boolean
  isLocked: boolean
  onQuantity: (quantity: number) => void
}) {
  const stepLook = 'grid size-9 place-items-center rounded-full hover:bg-black/8 disabled:opacity-40'
  return (
    <motion.li
      layout="position"
      className="grid grid-cols-[1fr_auto] items-center gap-x-3 overflow-hidden"
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      exit={{ opacity: 0, height: 0 }}
    >
      <span className="leading-snug">{item.name}</span>
      <span>{rupees(item.line_total)}</span>
      <span className="-ml-2 flex items-center">
        <button
          className={stepLook}
          aria-label={`One less ${item.name}`}
          disabled={isBusy}
          aria-disabled={isLocked}
          onClick={() => onQuantity(item.quantity - 1)}
        >
          <Minus size={15} />
        </button>
        <span className="min-w-5 text-center font-semibold tabular-nums">{item.quantity}</span>
        <button
          className={stepLook}
          aria-label={`One more ${item.name}`}
          disabled={isBusy || item.quantity >= 50}
          aria-disabled={isLocked}
          onClick={() => onQuantity(item.quantity + 1)}
        >
          <Plus size={15} />
        </button>
      </span>
    </motion.li>
  )
}

/** The live cart, drawn as a restaurant order ticket. */
function CartTicket({ cart, profile, isBusy, isLost, onClose, onRetry, onCart, onFailed, onReview }: Props) {
  const [error, setError] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const heading = useRef<HTMLHeadingElement>(null)
  const isLocked = isBusy || isSaving
  const items = cart?.items ?? []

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

  if (isLost) {
    return (
      <>
        <p role="alert">Your cart did not load.</p>
        <Button look="inkOutline" onClick={onRetry}>
          Try again
        </Button>
      </>
    )
  }
  return (
    <>
      <div>
        <h2 ref={heading} tabIndex={-1} className="text-xl font-semibold outline-none">
          {cart?.restaurant_name}
        </h2>
        <p className="text-[0.95rem] text-ink-soft">
          For {profile.name}, {profile.address.line}, {profile.address.city}
        </p>
      </div>
      <ul className="grid gap-2 border-y border-dashed border-[#b5b5b5] py-3">
        <AnimatePresence initial={false}>
          {items.map((item) => (
            <CartItemLine
              key={item.dish_id}
              item={item}
              isBusy={isBusy}
              isLocked={isLocked}
              onQuantity={(quantity) => setQuantity(item.dish_id, quantity)}
            />
          ))}
        </AnimatePresence>
      </ul>
      {error && (
        <p className="text-[#b3261e]" role="alert">
          {withRupeeSign(error)}
        </p>
      )}
      <div>
        <p className="flex justify-between text-2xl font-bold">
          <span>Total</span>
          <motion.span key={cart?.total} initial={{ y: -8, opacity: 0 }} animate={{ y: 0, opacity: 1 }}>
            {rupees(cart?.total ?? 0)}
          </motion.span>
        </p>
        {cart?.eta_minutes && <p className="text-ink-soft">Arrives in about {cart.eta_minutes} minutes</p>}
      </div>
      {[...(cart?.warnings ?? []), ...(cart?.problems ?? [])].map((text) => (
        <p
          key={text}
          className={`border-l-2 pl-3 ${cart?.problems.includes(text) ? 'border-[#b3261e] text-[#b3261e]' : 'border-[#7a5200] text-[#7a5200]'}`}
        >
          {withRupeeSign(text)}
        </p>
      ))}
      <Button
        look="inkSolid"
        disabled={isLocked}
        onClick={() => {
          onClose()
          onReview()
        }}
      >
        Review order
      </Button>
      <EmptyCartButton isLocked={isLocked} onEmpty={() => changeCart('DELETE', '/api/cart/items')} />
    </>
  )
}

/** Beside the chat on a laptop. On a phone it opens from the button at the top. */
export function Ticket(props: Props) {
  const { order, isOpen, onClose } = props
  const sheet = useRef<HTMLDialogElement>(null)
  const name = order ? 'Your order' : 'Your cart'
  const content = <Paper key={order?.order_id ?? 'cart'}>{order ? <OrderTicket order={order} /> : <CartTicket {...props} />}</Paper>

  useEffect(() => {
    if (isOpen) sheet.current?.showModal()
    else sheet.current?.close()
  }, [isOpen])

  return (
    <>
      <motion.aside
        aria-label={name}
        className="hidden min-h-0 overflow-x-hidden overflow-y-auto border-l border-line bg-panel lg:block"
        initial={{ width: 0 }}
        animate={{ width: '21.5rem' }}
        transition={{ duration: 0.35, ease: [0.2, 0.7, 0.2, 1] }}
      >
        <div className="w-[21.4rem] p-5">{content}</div>
      </motion.aside>
      <dialog
        ref={sheet}
        aria-label={name}
        className="mx-auto mt-auto mb-0 max-h-[92dvh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-panel p-4 text-text transition-transform duration-300 backdrop:bg-black/60 starting:open:translate-y-full lg:hidden"
        onClose={onClose}
        onClick={(event) => event.target === sheet.current && onClose()}
      >
        <Button look="quiet" className="mb-2 w-full" onClick={onClose}>
          <X size={18} /> Close
        </Button>
        {isOpen && content}
      </dialog>
    </>
  )
}
