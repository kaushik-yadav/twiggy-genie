import { ChevronRight } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { rupees } from '../format'
import { useShop } from '../shop'
import { Count } from './Count'

/** Slides in as soon as there is something in the cart. */
export function CartBar({ className = '', onOpen }: { className?: string; onOpen: () => void }) {
  const { cart } = useShop()
  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0
  return (
    <AnimatePresence>
      {cart && count > 0 && (
        <motion.button
          type="button"
          data-cart-target
          className={`z-20 flex min-h-14 items-center gap-3 rounded-2xl bg-text px-5 text-left text-page shadow-[0_10px_30px_#0006] ${className}`}
          initial={{ y: 90, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: 90, opacity: 0 }}
          whileTap={{ scale: 0.98 }}
          transition={{ type: 'spring', stiffness: 380, damping: 30 }}
          onClick={onOpen}
        >
          <span className="min-w-0 flex-1 leading-tight">
            <span className="block font-bold">
              {count === 1 ? '1 dish' : `${count} dishes`}, <Count value={cart.total} format={rupees} />
            </span>
            <span className="block truncate text-[0.95rem] opacity-75">{cart.restaurant_name}</span>
          </span>
          <span className="flex items-center gap-1 font-semibold">
            View cart <ChevronRight size={18} />
          </span>
        </motion.button>
      )}
    </AnimatePresence>
  )
}
