import { Minus, Plus, X } from 'lucide-react'
import { AnimatePresence, motion, useIsPresent } from 'motion/react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { rupees, withRupeeSign } from '../format'
import type { Cart, CartLine, Order, Profile } from '../types'
import type { useQuickCart } from '../useQuickCart'
import { Count } from './Count'
import { OrderTicket } from './OrderTicket'
import { Button } from './ui'

const MOST_OF_ONE_DISH = 50
const SMOOTH = [0.2, 0.8, 0.2, 1] as const

interface Props {
  cart: Cart | null
  quick: ReturnType<typeof useQuickCart>
  order: Order | null
  profile: Profile
  isBusy: boolean
  isLost: boolean
  isOpen: boolean
  /** The big order slip shrinks into this ticket when it closes. */
  isLanding: boolean
  onClose: () => void
  onRetry: () => void
  onReview: () => void
}

/** White in both themes, because it is paper. */
function Paper({ children, isLanding }: { children: ReactNode; isLanding: boolean }) {
  return (
    <motion.div
      className="drop-shadow-xl"
      style={isLanding ? { viewTransitionName: 'order-slip' } : undefined}
      initial={{ clipPath: 'inset(0 0 100% 0)', y: -24 }}
      animate={{ clipPath: 'inset(0 0 -10% 0)', y: 0 }}
      transition={{ duration: 0.5, ease: SMOOTH }}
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

function Stepper({ item, isLocked, onQuantity }: {
  item: CartLine
  isLocked: boolean
  onQuantity: (quantity: number) => void
}) {
  const buttonLook =
    'grid size-9 place-items-center rounded-full transition hover:bg-ink hover:text-white active:scale-90 disabled:pointer-events-none disabled:opacity-40'
  return (
    <span className="inline-flex w-fit items-center gap-1 rounded-full border border-[#b5b5b5] p-0.5">
      <button
        className={buttonLook}
        aria-label={`One less ${item.name}`}
        disabled={isLocked}
        onClick={() => onQuantity(item.quantity - 1)}
      >
        <Minus size={16} />
      </button>
      <motion.span
        key={item.quantity}
        className="min-w-8 text-center font-semibold tabular-nums"
        initial={{ scale: 1.5 }}
        animate={{ scale: 1 }}
        transition={{ type: 'spring', stiffness: 500, damping: 22 }}
      >
        {item.quantity}
      </motion.span>
      <button
        className={buttonLook}
        aria-label={`One more ${item.name}`}
        disabled={isLocked || item.quantity >= MOST_OF_ONE_DISH}
        onClick={() => onQuantity(item.quantity + 1)}
      >
        <Plus size={16} />
      </button>
    </span>
  )
}

function CartItemLine(props: { item: CartLine; isLocked: boolean; onQuantity: (quantity: number) => void }) {
  const { item } = props
  return (
    <motion.li
      className="overflow-hidden"
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      exit={{ opacity: 0, height: 0 }}
      transition={{ duration: 0.25, ease: SMOOTH }}
    >
      <div className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 py-2">
        <span className="leading-snug font-medium">{item.name}</span>
        <span className="self-start text-right font-medium">
          <Count value={item.line_total} format={rupees} />
        </span>
        <Stepper {...props} />
        <span className="text-right text-[0.95rem] text-ink-soft">{rupees(item.unit_price)} each</span>
      </div>
    </motion.li>
  )
}

/** The live cart, drawn as a restaurant order ticket. */
function CartTicket({ cart, quick, profile, isBusy, isLost, onClose, onRetry, onReview }: Props) {
  const heading = useRef<HTMLHeadingElement>(null)

  function setQuantity(dishId: string, quantity: number): void {
    quick.setQuantity(dishId, quantity)
    // Its buttons are gone now.
    if (quantity === 0) heading.current?.focus()
  }

  async function review(): Promise<void> {
    onClose()
    if (await quick.settle()) onReview()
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
  const distance = cart?.distance_km ? `, from ${cart.distance_km} km away` : ''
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
      <ul className="border-y border-dashed border-[#b5b5b5] py-1.5">
        <AnimatePresence initial={false}>
          {cart?.items.map((item) => (
            <CartItemLine
              key={item.dish_id}
              item={item}
              isLocked={isBusy}
              onQuantity={(quantity) => setQuantity(item.dish_id, quantity)}
            />
          ))}
        </AnimatePresence>
      </ul>
      {quick.error && (
        <p className="text-[#b3261e]" role="alert">
          {withRupeeSign(quick.error)}
        </p>
      )}
      <div>
        <p className="flex justify-between text-2xl font-bold">
          <span>Total</span>
          <Count value={cart?.total ?? 0} format={rupees} />
        </p>
        {cart?.eta_minutes && (
          <p className="text-ink-soft">
            Arrives in about {cart.eta_minutes} minutes{distance}
          </p>
        )}
      </div>
      {[...(cart?.warnings ?? []), ...(cart?.problems ?? [])].map((text) => (
        <p
          key={text}
          className={`border-l-2 pl-3 ${cart?.problems.includes(text) ? 'border-[#b3261e] text-[#b3261e]' : 'border-[#7a5200] text-[#7a5200]'}`}
        >
          {withRupeeSign(text)}
        </p>
      ))}
      <Button look="inkSolid" className="!rounded-full" disabled={isBusy} onClick={review}>
        Review order
      </Button>
      <EmptyCartButton isLocked={isBusy} onEmpty={quick.empty} />
    </>
  )
}

/** Beside the chat on a laptop. On a phone it opens from the button at the top. */
export function Ticket(props: Props) {
  const { order, isOpen, isLanding, onClose } = props
  const isPresent = useIsPresent()
  const sheet = useRef<HTMLDialogElement>(null)
  const name = order ? 'Your order' : 'Your cart'
  const showContent = (canLand: boolean) => (
    <Paper key={order?.order_id ?? 'cart'} isLanding={canLand}>
      {order ? <OrderTicket order={order} /> : <CartTicket {...props} />}
    </Paper>
  )

  useEffect(() => {
    if (isOpen && isPresent) sheet.current?.showModal()
    else sheet.current?.close()
  }, [isOpen, isPresent])

  return (
    <>
      <motion.aside
        aria-label={name}
        className="hidden min-h-0 overflow-hidden border-l border-line bg-page lg:block"
        initial={{ width: 0, opacity: 0 }}
        animate={{ width: '22rem', opacity: 1 }}
        exit={{ width: 0, opacity: 0 }}
        transition={{ duration: 0.32, ease: SMOOTH }}
      >
        <div className="relative h-full w-[21.9rem] overflow-y-auto p-5">{showContent(isLanding)}</div>
      </motion.aside>
      <dialog
        ref={sheet}
        aria-label={name}
        className="sheet mx-auto mt-auto mb-0 max-h-[92dvh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-raised p-4 text-text lg:hidden"
        onClose={onClose}
        onClick={(event) => event.target === sheet.current && onClose()}
      >
        <Button look="quiet" className="mb-2 w-full" onClick={onClose}>
          <X size={18} /> Close
        </Button>
        {showContent(false)}
      </dialog>
    </>
  )
}
