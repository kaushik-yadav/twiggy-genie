import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { findArt } from '../art/dishes'
import { rupees } from '../format'
import type { Wave } from './DotStage'
import { FoodArt } from './FoodArt'
import { FoodMark } from './FoodMark'

export interface Pick {
  name: string
  type: 'veg' | 'nonveg'
  price: number
  restaurant: string
  facts: string
}

/** Places are in percent of the stage. */
interface Place {
  x: number
  y: number
}

/** The same nine are always on the stage, at these places while Genie listens. */
const CAST: [string, Place][] = [
  ['Gulab Jamun', { x: 17, y: 17 }],
  ['Mutton Biryani', { x: 50, y: 14 }],
  ['Veg Thali', { x: 83, y: 18 }],
  ['Mysore Masala Dosa', { x: 15, y: 50 }],
  ['Butter Chicken', { x: 50, y: 48 }],
  ['Peanut Chikki', { x: 85, y: 51 }],
  ['Paneer Tikka Salad', { x: 18, y: 83 }],
  ['Fruit Custard', { x: 51, y: 82 }],
  ['Pani Puri', { x: 82, y: 84 }],
]
const SPOTLIGHT: Place = { x: 50, y: 38 }
/** Around the spotlight, for the eight that were not picked. */
const RIM: Place[] = [
  { x: 9, y: 24 },
  { x: 28, y: 9 },
  { x: 72, y: 9 },
  { x: 91, y: 24 },
  { x: 8, y: 55 },
  { x: 92, y: 55 },
  { x: 10, y: 86 },
  { x: 90, y: 86 },
]
const GLIDE = { type: 'spring', stiffness: 70, damping: 15, mass: 0.9 } as const

function findPlace(position: number, picked: number): Place {
  if (picked < 0) return CAST[position][1]
  if (position === picked) return SPOTLIGHT
  return RIM[position > picked ? position - 1 : position]
}

function findScale(position: number, picked: number): number {
  if (picked < 0) return 0.62
  return position === picked ? 1 : 0.44
}

/** A light from above in the colour of the picked dish. */
function Beam({ color }: { color: string }) {
  return (
    <motion.div
      className="spotlight absolute inset-x-[14%] -top-[12%] h-[74%]"
      style={{ color }}
      initial={{ opacity: 0 }}
      animate={{ opacity: 0.34, transition: { duration: 0.9, delay: 0.25 } }}
      exit={{ opacity: 0, transition: { duration: 0.4 } }}
    />
  )
}

/** The order slip below the picked dish. It is a real dish. A narrow stage has room for its name and price only. */
function Slip({ pick }: { pick: Pick }) {
  return (
    <motion.div
      className="absolute inset-x-0 top-[61%] z-20 mx-auto w-[min(17rem,62cqw)] drop-shadow-2xl"
      initial={{ clipPath: 'inset(0 0 100% 0)', y: -24 }}
      animate={{ clipPath: 'inset(0 0 -10% 0)', y: 0, transition: { duration: 0.7, delay: 0.7, ease: [0.2, 0.8, 0.2, 1] } }}
      exit={{ opacity: 0, y: 16, transition: { duration: 0.25 } }}
    >
      <div className="torn grid gap-1 rounded-t-xl bg-paper px-4 pt-3 pb-6 leading-snug text-ink @max-[26rem]:px-3 @max-[26rem]:text-[0.88rem]">
        <p className="flex items-start gap-2 font-semibold @max-[26rem]:flex-wrap @max-[26rem]:gap-y-0.5">
          <FoodMark type={pick.type} />
          <span className="flex-1 @max-[26rem]:whitespace-nowrap">{pick.name}</span>
          <span className="@max-[26rem]:w-full">{rupees(pick.price)}</span>
        </p>
        <p className="text-[0.9rem] text-ink-soft @max-[26rem]:hidden">
          {pick.restaurant}
          <br />
          {pick.facts}
        </p>
      </div>
    </motion.div>
  )
}

interface Props {
  /** Empty while Genie still listens. */
  pick: Pick | null
  onSpotlight: (wave: Wave) => void
}

/** Nine dishes that never leave. The picked one glides into the light, and the others make room. */
export function FoodStage({ pick, onSpotlight }: Props) {
  const stage = useRef<HTMLDivElement>(null)
  const latestOnSpotlight = useRef(onSpotlight)
  latestOnSpotlight.current = onSpotlight
  const picked = CAST.findIndex(([dish]) => dish === pick?.name)
  // On a touch screen a finger on a dish has to scroll the page.
  const canDrag = window.matchMedia('(pointer: fine)').matches

  useEffect(() => {
    if (!pick) return
    const box = stage.current!.getBoundingClientRect()
    latestOnSpotlight.current({
      x: box.left + (box.width * SPOTLIGHT.x) / 100,
      y: box.top + (box.height * SPOTLIGHT.y) / 100,
      color: findArt(pick.name).tile,
    })
  }, [pick])

  return (
    <div ref={stage} aria-hidden="true" className="food-stage relative size-full">
      <AnimatePresence>{pick && <Beam key={pick.name} color={findArt(pick.name).tile} />}</AnimatePresence>
      {CAST.map(([dish], position) => {
        const { x, y } = findPlace(position, picked)
        return (
          <motion.div
            key={dish}
            className={`pointer-events-none absolute inset-0 has-active:z-30 ${position === picked ? 'z-10' : ''}`}
            initial={false}
            animate={{ x: `${x}%`, y: `${y}%` }}
            transition={{ ...GLIDE, delay: position === picked ? 0 : (position % 4) * 0.04 }}
          >
            <motion.div
              className="food-tile pointer-events-auto absolute top-0 left-0 -translate-1/2 cursor-grab active:cursor-grabbing"
              drag={canDrag}
              dragSnapToOrigin
              dragElastic={0.6}
              initial={{ scale: 0 }}
              animate={{ scale: findScale(position, picked) }}
              whileHover={{ rotate: -5 }}
              whileDrag={{ rotate: 8 }}
              transition={GLIDE}
            >
              <div className="bob size-full" style={{ animationDelay: `${position * -0.7}s` }}>
                <FoodArt dish={dish} className="size-full rounded-[22%] shadow-[0_18px_40px_#0005]" />
              </div>
            </motion.div>
          </motion.div>
        )
      })}
      <AnimatePresence>{pick && <Slip key={pick.name} pick={pick} />}</AnimatePresence>
    </div>
  )
}
