import { Bike, House, Store } from 'lucide-react'
import { motion } from 'motion/react'

const DOTS = 24

interface Props {
  /** From 0, at the restaurant, to 1, at the door. */
  progress: number
  from: string
  to: string
  seconds?: number
}

/** The way from the kitchen to the door, with the rider on it. */
export function Route({ progress, from, to, seconds = 0.8 }: Props) {
  const shown = Math.min(1, Math.max(0, progress))
  return (
    <div className="grid gap-1.5">
      <div className="flex items-center gap-3" aria-hidden="true">
        <Store size={20} className="shrink-0" />
        <div className="relative h-8 flex-1">
          <div className="absolute inset-x-0 top-1/2 flex -translate-y-1/2 justify-between">
            {Array.from({ length: DOTS }, (_, index) => (
              <motion.span
                key={index}
                className="size-1.5 rounded-full bg-current"
                initial={{ opacity: 0.22, scale: 0.7 }}
                animate={
                  index / (DOTS - 1) <= shown ? { opacity: 1, scale: 1 } : { opacity: 0.22, scale: 0.7 }
                }
                transition={{ delay: (index / DOTS) * seconds, duration: 0.2 }}
              />
            ))}
          </div>
          <motion.span
            className="route-rider absolute top-1/2 -mt-4 -ml-4 grid size-8 place-items-center rounded-full"
            initial={{ left: '0%' }}
            animate={{ left: `${shown * 100}%` }}
            transition={{ duration: seconds, ease: [0.4, 0, 0.2, 1] }}
          >
            <Bike size={19} />
          </motion.span>
        </div>
        <House size={20} className="shrink-0" />
      </div>
      <p className="flex justify-between gap-6 text-[0.95rem] leading-tight">
        <span>{from}</span>
        <span className="text-right">{to}</span>
      </p>
    </div>
  )
}
