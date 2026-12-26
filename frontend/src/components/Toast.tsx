import { X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect } from 'react'
import { withRupeeSign } from '../format'
import { useShop } from '../shop'

const SHOWN_MS = 6000

/** Why the cart did not change. It goes away by itself. */
export function Toast({ className = '' }: { className?: string }) {
  const { error, forgetError } = useShop().quick

  useEffect(() => {
    if (!error) return
    const timer = setTimeout(forgetError, SHOWN_MS)
    return () => clearTimeout(timer)
  }, [error, forgetError])

  return (
    <AnimatePresence>
      {error && (
        <motion.div
          role="alert"
          className={`z-40 mx-auto flex w-[min(28rem,92vw)] items-center gap-2 rounded-2xl border border-bad bg-panel py-2 pr-2 pl-5 shadow-[0_10px_30px_#0006] ${className}`}
          initial={{ opacity: 0, y: 40, scale: 0.92 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 24 }}
          transition={{ type: 'spring', stiffness: 380, damping: 26 }}
        >
          <p className="flex-1 leading-snug">{withRupeeSign(error)}</p>
          <button type="button" aria-label="Close" className="grid size-10 shrink-0 place-items-center rounded-full hover:bg-raised" onClick={forgetError}>
            <X size={18} />
          </button>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
