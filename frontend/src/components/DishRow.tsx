import { Star } from 'lucide-react'
import { motion } from 'motion/react'
import { describeDish, rupees } from '../format'
import { useShop } from '../shop'
import type { MenuDish } from '../types'
import { AddButton } from './AddButton'
import { FoodArt } from './FoodArt'
import { FoodMark } from './FoodMark'

interface Props {
  dish: MenuDish
  restaurant: { restaurant_id: string; name: string }
  /** In a search the kitchen is not clear yet, so it is named and can be opened. */
  isKitchenNamed?: boolean
  position?: number
}

/** One dish in a menu: the words on the left, the picture with its button on the right. */
export function DishRow({ dish, restaurant, isKitchenNamed = false, position = 0 }: Props) {
  const { openRestaurant } = useShop()
  return (
    <motion.li
      data-dish
      className="group flex gap-4 border-b border-dashed border-line py-5 last:border-0"
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(position, 8) * 0.04, duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
    >
      <div className="grid min-w-0 flex-1 content-start gap-0.5 leading-snug">
        <FoodMark type={dish.veg_type} />
        <h4 className="text-lg leading-tight font-semibold">{dish.name}</h4>
        <p className="font-semibold">{rupees(dish.price)}</p>
        {isKitchenNamed && (
          <button
            type="button"
            className="w-fit text-left underline decoration-line underline-offset-4 transition-colors hover:decoration-text"
            onClick={() => openRestaurant(restaurant.restaurant_id)}
          >
            {restaurant.name}
          </button>
        )}
        <p className="flex items-center gap-1.5 text-[0.95rem] text-soft">
          <Star size={14} className="fill-current" aria-hidden="true" />
          <span>
            <span className="sr-only">Rated </span>
            {dish.rating}, in {dish.eta_minutes} min
          </span>
        </p>
        <p className="text-[0.95rem] text-soft">{describeDish(dish)}</p>
        {!dish.can_order && <p className="text-[0.95rem] text-warn">{dish.blocked_reasons[0] ?? 'Not available for you.'}</p>}
      </div>
      <div className="relative w-32 shrink-0 self-start pb-5 sm:w-36">
        <div data-picture className={dish.can_order ? '' : 'opacity-45 grayscale'}>
          <FoodArt dish={dish.name} className="h-28 w-full rounded-2xl sm:h-30" />
        </div>
        {dish.can_order && (
          <AddButton dish={dish} restaurant={restaurant.name} className="!absolute bottom-0 left-1/2 -translate-x-1/2" />
        )}
      </div>
    </motion.li>
  )
}

/** Holds the place of dishes that are still loading. */
export function LoadingRows({ count = 4 }: { count?: number }) {
  return (
    <div role="status">
      <span className="sr-only">Loading dishes</span>
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="flex gap-4 py-5" aria-hidden="true">
          <div className="grid flex-1 content-start gap-2.5">
            <span className="skeleton h-5 w-3/5 rounded-lg" />
            <span className="skeleton h-4 w-1/4 rounded-lg" />
            <span className="skeleton h-4 w-2/5 rounded-lg" />
          </div>
          <span className="skeleton h-28 w-32 rounded-2xl" />
        </div>
      ))}
    </div>
  )
}
