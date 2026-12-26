import { motion } from 'motion/react'
import { findArt } from '../art/dishes'

interface Props {
  dish: string
  className?: string
}

/** The drawing alone, for a place that has its own background. */
export function DishDrawing({ dish, className }: Props) {
  const { Art } = findArt(dish)
  return (
    <svg viewBox="0 0 120 100" className={className} aria-hidden="true">
      <Art />
    </svg>
  )
}

/** A dish on a tile in its own colour, because the menu has no photos. */
export function FoodArt({ dish, className = 'size-20 rounded-2xl' }: Props) {
  return (
    <div
      aria-hidden="true"
      className={`${className} grid shrink-0 place-items-center overflow-hidden`}
      style={{ background: findArt(dish).tile }}
    >
      <motion.div
        className="h-[88%] w-[88%]"
        initial={{ scale: 0.5, y: 14, opacity: 0 }}
        animate={{ scale: 1, y: 0, opacity: 1 }}
        transition={{ type: 'spring', stiffness: 320, damping: 17, delay: 0.12 }}
      >
        <DishDrawing
          dish={dish}
          className="size-full transition-transform duration-300 group-hover:-rotate-4 group-hover:scale-110"
        />
      </motion.div>
    </div>
  )
}
