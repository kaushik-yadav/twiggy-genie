import { Check, Star } from 'lucide-react'
import { motion } from 'motion/react'
import { allergenName, rupees } from '../format'
import type { OfferedDish } from '../types'
import { FoodArt } from './FoodArt'
import { FoodMark } from './FoodMark'

interface Props {
  dish: OfferedDish
  number: number
  portions: number
  isInCart: boolean
  canReply: boolean
  onReply: (text: string) => void
}

function describeSpice(level: number): string {
  if (level >= 4) return 'Spicy'
  return level >= 2 ? 'Medium spicy' : 'Mild'
}

/** Cooking and riding drawn to scale, so a far kitchen shows at a glance. */
function TimeBar({ dish }: { dish: OfferedDish }) {
  if (dish.prep_minutes === undefined) return <p className="text-soft">Arrives in {dish.eta_minutes} min</p>
  const ride = dish.eta_minutes - dish.prep_minutes
  return (
    <div>
      <div className="flex h-1.5 gap-0.5" aria-hidden="true">
        {[dish.prep_minutes, ride].map((minutes, position) => (
          <motion.span
            key={position}
            className={`origin-left rounded-full ${position === 0 ? 'bg-text' : 'bg-control'}`}
            style={{ flexGrow: Math.max(1, minutes) }}
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{ delay: 0.3 + position * 0.25, duration: 0.35 }}
          />
        ))}
      </div>
      <p className="mt-1 text-[0.95rem] leading-snug">
        <strong className="font-semibold">{dish.eta_minutes} min</strong>
        <span className="text-soft">
          : {dish.prep_minutes} cooking, {ride} riding{dish.distance_km ? `, ${dish.distance_km} km away` : ''}
        </span>
      </p>
    </div>
  )
}

/** One offered dish. The whole card is the button. */
export function DishCard({ dish, number, portions, isInCart, canReply, onReply }: Props) {
  const allergens = dish.allergens.map(allergenName).join(', ')
  const price = rupees(dish.price * portions)
  const action = portions > 1 ? `Add ${portions} for ${price}` : `Add for ${price}`
  return (
    <motion.li
      className={`group relative grid gap-3 sm:grid-rows-[auto_1fr_auto] rounded-3xl border bg-panel p-4 transition-[border-color,translate] max-sm:grid-cols-[5rem_minmax(0,1fr)] ${isInCart ? 'border-text' : 'border-line'} ${canReply ? 'hover:-translate-y-1 hover:border-text' : ''}`}
      initial={{ opacity: 0, y: 26, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ delay: number * 0.09, type: 'spring', stiffness: 260, damping: 24 }}
    >
      <div className="relative">
        <FoodArt dish={dish.name} className="size-20 rounded-2xl sm:h-32 sm:w-full" />
        <span
          className="absolute top-2 right-2 flex items-center gap-1 rounded-full bg-ink px-2 text-[0.95rem] font-semibold text-white max-sm:hidden"
          aria-hidden="true"
        >
          <Star size={13} className="fill-current" /> {dish.rating}
        </span>
      </div>
      <div className="grid content-start gap-2.5">
        {dish.best_at && dish.best_at.length > 0 && (
          <p className="flex flex-wrap gap-1">
            {dish.best_at.map((strength) => (
              <span key={strength} className="rounded-full bg-text px-2.5 text-[0.9rem] font-medium text-page">
                {strength}
              </span>
            ))}
          </p>
        )}
        <div className="leading-snug">
          <h4 className="flex items-start gap-2 font-semibold">
            <FoodMark type={dish.veg_type} />
            {dish.name}
          </h4>
          <p>{dish.restaurant_name}</p>
          <p className="text-[0.95rem] text-soft">
            <span className="sm:sr-only">Rated {dish.rating}. </span>
            {describeSpice(dish.spice_level)}
            {allergens && `. Contains ${allergens}`}
          </p>
        </div>
        <TimeBar dish={dish} />
      </div>
      <button
        type="button"
        className={`flex min-h-11 items-center justify-center gap-2 self-end rounded-full font-semibold transition after:absolute after:inset-0 after:rounded-3xl disabled:opacity-45 max-sm:col-span-2 ${isInCart ? 'border border-control' : 'bg-text text-page'}`}
        aria-label={`${isInCart ? 'In your cart, order' : action}, ${dish.name}, ${dish.restaurant_name}`}
        disabled={!canReply}
        onClick={() => onReply(`Number ${number}, ${dish.name}`)}
      >
        {isInCart && <Check size={17} />}
        {isInCart ? 'In your cart' : action}
      </button>
    </motion.li>
  )
}
