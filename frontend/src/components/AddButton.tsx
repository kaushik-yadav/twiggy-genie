import { Minus, Plus } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useRef } from 'react'
import { flyToCart } from '../flight'
import { useShop } from '../shop'

const MOST_OF_ONE_DISH = 50
const SPRING = { type: 'spring', stiffness: 480, damping: 30 } as const

interface Props {
  dish: { dish_id: string; name: string }
  restaurant: string
  className?: string
}

/** 'Add' on a picture, which opens into a counter. It stays white in both themes, like paper. */
export function AddButton({ dish, restaurant, className = '' }: Props) {
  const { cart, quick, isBusy } = useShop()
  const box = useRef<HTMLDivElement>(null)
  const quantity = cart?.items.find((item) => item.dish_id === dish.dish_id)?.quantity ?? 0
  const isAdding = quick.adding.includes(dish.dish_id)
  const isLocked = isBusy || quick.adding.length > 0
  const countLook = 'grid h-full w-9 place-items-center transition active:scale-75 disabled:opacity-40'

  async function add(): Promise<void> {
    const picture = box.current?.closest('[data-dish]')?.querySelector('[data-picture]') ?? null
    if (await quick.add([{ dish_id: dish.dish_id, quantity: 1 }], restaurant)) flyToCart(dish.name, picture)
  }

  return (
    <div
      ref={box}
      className={`relative z-10 h-10 w-27 overflow-hidden rounded-xl bg-white font-bold text-ink shadow-[0_4px_14px_#0004] ring-1 ring-black/10 ${className}`}
    >
      <AnimatePresence initial={false} mode="popLayout">
        {quantity === 0 ? (
          <motion.button
            key="add"
            type="button"
            className="absolute inset-0 transition-colors hover:bg-[#ececec] disabled:cursor-default"
            aria-label={`Add ${dish.name} from ${restaurant}`}
            disabled={isLocked}
            initial={{ y: -40 }}
            animate={{ y: 0 }}
            exit={{ y: -40 }}
            transition={SPRING}
            onClick={add}
          >
            <span className={isAdding ? 'animate-pulse' : ''}>{isAdding ? 'Adding' : 'Add'}</span>
          </motion.button>
        ) : (
          <motion.div
            key="count"
            className="absolute inset-0 flex items-center justify-between bg-ink text-white"
            initial={{ y: 40 }}
            animate={{ y: 0 }}
            exit={{ y: 40 }}
            transition={SPRING}
          >
            <button
              type="button"
              className={countLook}
              aria-label={`One less ${dish.name}`}
              disabled={isLocked}
              onClick={() => quick.setQuantity(dish.dish_id, quantity - 1)}
            >
              <Minus size={16} />
            </button>
            <motion.span key={quantity} initial={{ scale: 1.6 }} animate={{ scale: 1 }} transition={SPRING} className="tabular-nums">
              {quantity}
            </motion.span>
            <button
              type="button"
              className={countLook}
              aria-label={`One more ${dish.name}`}
              disabled={isLocked || quantity >= MOST_OF_ONE_DISH}
              onClick={() => quick.setQuantity(dish.dish_id, quantity + 1)}
            >
              <Plus size={16} />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
