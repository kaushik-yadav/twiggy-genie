import { Star } from 'lucide-react'
import { motion } from 'motion/react'
import { findArt } from '../art/dishes'
import { rupees } from '../format'
import { useShop } from '../shop'
import type { RestaurantMatch } from '../types'
import { DishDrawing } from './FoodArt'

const SPRING = { type: 'spring', stiffness: 260, damping: 18 } as const

/** Three of its dishes on one table. They come closer under the pointer. */
function Table({ dishes }: { dishes: string[] }) {
  const [main, left, right] = dishes
  return (
    <div
      aria-hidden="true"
      className="relative h-40 overflow-hidden rounded-3xl"
      style={{ background: findArt(main).tile }}
    >
      {left && (
        <motion.div
          className="absolute bottom-[-6%] left-[-7%] w-[46%]"
          variants={{ rest: { rotate: -10, x: 0, y: 0 }, near: { rotate: -4, x: 14, y: -8 } }}
          transition={SPRING}
        >
          <DishDrawing dish={left} />
        </motion.div>
      )}
      {right && (
        <motion.div
          className="absolute top-[2%] right-[-9%] w-[46%]"
          variants={{ rest: { rotate: 12, x: 0, y: 0 }, near: { rotate: 5, x: -14, y: 6 } }}
          transition={SPRING}
        >
          <DishDrawing dish={right} />
        </motion.div>
      )}
      <motion.div
        className="absolute inset-x-0 top-[6%] mx-auto w-[52%]"
        variants={{ rest: { scale: 1, y: 0 }, near: { scale: 1.1, y: -3 } }}
        transition={SPRING}
      >
        <DishDrawing dish={main} />
      </motion.div>
    </div>
  )
}

/** Different dishes first, so three sizes of one dish are not drawn three times. */
function pickDishes(restaurant: RestaurantMatch): string[] {
  const names = restaurant.top_dishes.map((dish) => dish.name.split(' (')[0])
  return [...new Set(names)].slice(0, 3)
}

export function RestaurantCard({ restaurant, position }: { restaurant: RestaurantMatch; position: number }) {
  const { openRestaurant } = useShop()
  const cheapest = Math.min(...restaurant.top_dishes.map((dish) => dish.price))
  const dishes = pickDishes(restaurant)
  return (
    <motion.li
      initial={{ opacity: 0, y: 34 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '0px 0px 80px' }}
      transition={{ delay: (position % 3) * 0.06, duration: 0.45, ease: [0.2, 0.8, 0.2, 1] }}
    >
      <motion.button
        type="button"
        className="grid w-full gap-2.5 text-left"
        initial="rest"
        animate="rest"
        whileHover="near"
        whileFocus="near"
        whileTap={{ scale: 0.97 }}
        onClick={() => openRestaurant(restaurant.restaurant_id)}
      >
        <Table dishes={dishes} />
        <span className="grid px-1 leading-snug">
          <span className="flex items-baseline justify-between gap-3">
            <span className="truncate text-lg font-semibold">{restaurant.name}</span>
            <span className="flex shrink-0 items-center gap-1 font-semibold">
              <Star size={15} className="fill-current" aria-hidden="true" />
              <span className="sr-only">Rated</span> {restaurant.rating}
            </span>
          </span>
          <span className="truncate text-soft">
            {restaurant.cuisine}, from {rupees(cheapest)}
          </span>
          <span>
            {restaurant.fastest_eta_minutes} min <span className="text-soft">from {restaurant.distance_km} km away</span>
          </span>
        </span>
      </motion.button>
    </motion.li>
  )
}
