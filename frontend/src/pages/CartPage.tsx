import { motion } from 'motion/react'
import { BagBack, BagFront } from '../art/scenes'
import { Paper, CartTicket, type CartProps } from '../components/Ticket'
import { Button } from '../components/ui'

interface Props extends CartProps {
  onFindFood: () => void
}

function EmptyCart({ onFindFood }: { onFindFood: () => void }) {
  return (
    <div className="grid justify-items-center gap-4 text-center">
      <motion.svg
        viewBox="0 0 120 112"
        className="w-44"
        aria-hidden="true"
        initial={{ rotate: -10, y: -40, opacity: 0 }}
        animate={{ rotate: 0, y: 0, opacity: 1 }}
        transition={{ type: 'spring', stiffness: 220, damping: 9 }}
      >
        <BagBack />
        <BagFront />
      </motion.svg>
      <h1 className="text-3xl font-bold tracking-tight">Your cart is empty</h1>
      <Button look="solid" className="!rounded-full !px-6" onClick={onFindFood}>
        Find food
      </Button>
    </div>
  )
}

export function CartPage({ onFindFood, ...ticket }: Props) {
  const isEmpty = !ticket.isLost && (ticket.cart?.items.length ?? 0) === 0
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto grid min-h-full max-w-md content-start gap-5 px-5 pt-5 pb-28">
        {isEmpty ? (
          <div className="pt-[14vh]">
            <EmptyCart onFindFood={onFindFood} />
          </div>
        ) : (
          <>
            <h1 className="text-3xl font-bold tracking-tight">Your cart</h1>
            <Paper>
              <CartTicket {...ticket} />
            </Paper>
          </>
        )}
      </div>
    </div>
  )
}
