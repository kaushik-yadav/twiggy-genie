import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { watchFlights, type Flight } from '../flight'
import { DishDrawing } from './FoodArt'

const SIZE = 88

/** Dishes on their way to the cart. */
export function Flights() {
  const [flights, setFlights] = useState<Flight[]>([])

  useEffect(() => {
    watchFlights((flight) => setFlights((current) => [...current, flight]))
    return () => watchFlights(null)
  }, [])

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-50 overflow-hidden">
      {flights.map(({ id, dish, from, to }) => {
        const start = { x: from.x + from.width / 2 - SIZE / 2, y: from.y + from.height / 2 - SIZE / 2 }
        const end = { x: to.x + to.width / 2 - SIZE / 2, y: to.y + to.height / 2 - SIZE / 2 }
        const top = Math.min(start.y, end.y) - 90
        return (
          <motion.div
            key={id}
            className="absolute top-0 left-0"
            style={{ width: SIZE, height: SIZE }}
            initial={{ ...start, scale: 1 }}
            animate={{ x: [start.x, (start.x + end.x) / 2, end.x], y: [start.y, top, end.y], scale: [1, 1.15, 0.22], rotate: [0, 40, 220] }}
            transition={{ duration: 0.75, times: [0, 0.42, 1], ease: ['easeOut', 'easeIn'] }}
            onAnimationComplete={() => setFlights((current) => current.filter((flight) => flight.id !== id))}
          >
            <DishDrawing dish={dish} className="size-full drop-shadow-xl" />
          </motion.div>
        )
      })}
    </div>
  )
}
