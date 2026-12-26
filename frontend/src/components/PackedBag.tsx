import { motion } from 'motion/react'
import { useMemo } from 'react'
import { DISHES, findArt } from '../art/dishes'
import { BagBack, BagFront } from '../art/scenes'
import { isMotionReduced } from '../motion'

const MOST_DISHES = 3
const DROP_SECONDS = 0.45
const CONFETTI = 44

/** Paper in the colours of the menu, thrown out once the bag is full. */
function Confetti({ delay }: { delay: number }) {
  const pieces = useMemo(() => {
    const colors = Object.values(DISHES).map((dish) => dish.tile)
    return Array.from({ length: CONFETTI }, (_, index) => {
      const angle = Math.PI * (1.05 + Math.random() * 0.9)
      const force = 130 + Math.random() * 260
      return {
        color: colors[index % colors.length],
        x: Math.cos(angle) * force,
        top: Math.sin(angle) * force,
        turn: Math.random() * 900 - 450,
        size: 7 + Math.random() * 8,
      }
    })
  }, [])
  if (isMotionReduced()) return null
  return (
    <div aria-hidden="true" className="pointer-events-none absolute top-1/3 left-1/2">
      {pieces.map((piece, index) => (
        <motion.span
          key={index}
          className="absolute rounded-xs"
          style={{ background: piece.color, width: piece.size, height: piece.size * 0.6 }}
          initial={{ opacity: 0 }}
          animate={{
            x: [0, piece.x, piece.x * 1.25],
            y: [0, piece.top, piece.top + 520],
            rotate: [0, piece.turn, piece.turn * 2],
            opacity: [1, 1, 0],
          }}
          transition={{ delay, duration: 2.6, times: [0, 0.3, 1], ease: ['easeOut', 'easeIn'] }}
        />
      ))}
    </div>
  )
}

/** The ordered dishes drop into the bag, one after the other. */
export function PackedBag({ dishes, className }: { dishes: string[]; className: string }) {
  const packed = dishes.slice(0, MOST_DISHES)
  const fullAt = 0.35 + packed.length * DROP_SECONDS
  return (
    <div className={`relative ${className}`}>
      <motion.svg
        viewBox="0 0 120 112"
        className="size-full overflow-visible"
        style={{ originY: 1 }}
        aria-hidden="true"
        initial={{ scale: 0.6, opacity: 0 }}
        animate={{ scale: [0.6, 1, 1.09, 1], opacity: 1 }}
        transition={{ duration: fullAt + 0.35, times: [0, 0.2, 0.86, 1], opacity: { duration: 0.2 } }}
      >
        <BagBack />
        {packed.map((dish, position) => {
          const { Art } = findArt(dish)
          return (
            <motion.g
              key={position}
              initial={{ y: -130, opacity: 0, rotate: -14 }}
              animate={{ y: 34, opacity: [0, 1, 1, 0], rotate: 6 }}
              transition={{ delay: 0.3 + position * DROP_SECONDS, duration: 0.6, times: [0, 0.15, 0.9, 1], ease: 'easeIn' }}
            >
              <g transform="translate(24 10) scale(.6)">
                <Art />
              </g>
            </motion.g>
          )
        })}
        <BagFront />
      </motion.svg>
      <Confetti delay={fullAt} />
    </div>
  )
}
