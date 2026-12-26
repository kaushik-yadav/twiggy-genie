import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { rupees } from '../format'
import { isMotionReduced } from '../motion'
import { ALL_DISHES } from '../swarm'
import { Count } from './Count'
import { Genie } from './Face'
import { FoodArt } from './FoodArt'
import { FoodMark } from './FoodMark'

interface Story {
  steps: { words: string; left: number; says: string }[]
  dish: { name: string; type: 'veg' | 'nonveg'; price: number; restaurant: string; facts: string }
  /** Nine dishes, and the step at which each one is out. The picked dish never is. */
  tiles: [string, number][]
}

const NEVER = 99

// Counted in the dataset, one rule after the other. The time is to the middle of the city.
const STORIES: Story[] = [
  {
    steps: [
      { words: 'Something', left: ALL_DISHES, says: 'dishes on Twiggy' },
      { words: 'spicy', left: 689, says: 'are spicy' },
      { words: 'under ₹300', left: 372, says: 'cost under ₹300' },
      { words: 'in 30 minutes.', left: 91, says: 'arrive in 30 minutes' },
      { words: 'No peanuts,', left: 80, says: 'have no peanuts' },
      { words: "I'm vegetarian.", left: 46, says: 'are vegetarian' },
    ],
    dish: {
      name: 'Mysore Masala Dosa',
      type: 'veg',
      price: 272,
      restaurant: 'Sweet Corner 85, Bengaluru',
      facts: 'Rated 4.7, arrives in 20 minutes',
    },
    tiles: [
      ['Kung Pao Chicken', 4],
      ['Rasmalai', 1],
      ['Crab Masala', 2],
      ['Quinoa Salad', 1],
      ['Mysore Masala Dosa', NEVER],
      ['Schezwan Fried Rice', 3],
      ['Chettinad Chicken', 5],
      ['Jeera Rice', 1],
      ['Chilli Paneer', 3],
    ],
  },
  {
    steps: [
      { words: 'Bhai,', left: ALL_DISHES, says: 'dishes on Twiggy' },
      { words: 'biryani khilao', left: 350, says: 'are biryani' },
      { words: 'Mumbai mein,', left: 100, says: 'are in Mumbai' },
      { words: '300 ke andar,', left: 65, says: 'cost under ₹300' },
      { words: 'rating achhi ho.', left: 34, says: 'are rated 4 or more' },
    ],
    dish: {
      name: 'Mutton Biryani',
      type: 'nonveg',
      price: 184,
      restaurant: 'Masala Cafe 68, Mumbai',
      facts: 'Rated 4.9, arrives in 40 minutes',
    },
    tiles: [
      ['Fruit Custard', 1],
      ['Paneer Biryani', 3],
      ['Veg Hakka Noodles', 1],
      ['Egg Biryani', 2],
      ['Pav Bhaji', 1],
      ['Mutton Biryani', NEVER],
      ['Dal Makhani', 1],
      ['Veg Dum Biryani', 4],
      ['Hyderabadi Chicken Biryani', 3],
    ],
  },
  {
    steps: [
      { words: 'Something', left: ALL_DISHES, says: 'dishes on Twiggy' },
      { words: 'sweet,', left: 325, says: 'are sweet' },
      { words: 'but no dairy.', left: 60, says: 'have no dairy' },
    ],
    dish: {
      name: 'Peanut Chikki',
      type: 'veg',
      price: 124,
      restaurant: 'Biryani Express 31, Bengaluru',
      facts: 'Rated 4.5, arrives in 32 minutes',
    },
    tiles: [
      ['Prawn Curry', 1],
      ['Gulab Jamun', 2],
      ['Pani Puri', 1],
      ['Peanut Chikki', NEVER],
      ['Butter Chicken', 1],
      ['Chocolate Brownie', 2],
      ['Rasmalai', 2],
      ['Vada Pav', 1],
      ['Fruit Custard', 2],
    ],
  },
]
const STEP_MS = 1150
const RESULT_MS = 6500

/** Plays one wish after another, from all dishes down to one. */
function useStories() {
  const [{ story, step }, setPosition] = useState({ story: 0, step: isMotionReduced() ? 99 : 0 })
  const isOver = step >= STORIES[story].steps.length

  useEffect(() => {
    if (isMotionReduced()) return
    const timer = window.setTimeout(
      () => setPosition(isOver ? { story: (story + 1) % STORIES.length, step: 0 } : { story, step: step + 1 }),
      isOver ? RESULT_MS : STEP_MS,
    )
    return () => window.clearTimeout(timer)
  }, [story, step, isOver])

  return { ...STORIES[story], story, step, isOver }
}

/** Nine dishes that shrink away as the wish gets longer. The last one flies to the ticket. */
function Shortlist({ tiles, step }: { tiles: Story['tiles']; step: number }) {
  return (
    <motion.div
      className="absolute inset-0 m-auto grid aspect-square max-h-full max-w-full grid-cols-3 gap-[4%]"
      exit={{ opacity: 0, transition: { duration: 0.2 } }}
    >
      {tiles.map(([dish, leavesAt], position) => (
        <motion.div
          key={dish}
          initial={{ scale: 0, rotate: -20 }}
          animate={step >= leavesAt ? { scale: 0.1, rotate: 0, opacity: 0.3 } : { scale: 1, rotate: 0, opacity: 1 }}
          transition={{ type: 'spring', stiffness: 260, damping: 20, delay: step === 0 ? position * 0.05 : (position % 3) * 0.05 }}
        >
          <motion.div layoutId={leavesAt === NEVER ? 'picked dish' : undefined} className="size-full">
            <FoodArt dish={dish} className="size-full rounded-[22%]" />
          </motion.div>
        </motion.div>
      ))}
    </motion.div>
  )
}

/** The ticket for the dish that is left, printed below its drawing. It is a real one. */
function FoundDish({ dish }: { dish: Story['dish'] }) {
  return (
    <motion.div
      className="w-full max-w-[19rem] drop-shadow-2xl"
      initial={{ clipPath: 'inset(0 0 100% 0)', y: -40 }}
      animate={{ clipPath: 'inset(0 0 -10% 0)', y: 0 }}
      exit={{ opacity: 0, y: 30, transition: { duration: 0.25 } }}
      transition={{ duration: 0.8, delay: 0.5, ease: [0.2, 0.8, 0.2, 1] }}
    >
      <div className="torn grid gap-2.5 rounded-t-xl bg-paper px-5 pt-4 pb-7 text-ink">
        <p className="flex items-start gap-2 text-lg leading-snug font-semibold">
          <FoodMark type={dish.type} />
          <span className="flex-1">{dish.name}</span>
          <span>{rupees(dish.price)}</span>
        </p>
        <p className="text-[0.95rem] leading-snug text-ink-soft">
          {dish.restaurant}
          <br />
          {dish.facts}
        </p>
        <p className="rounded-xl bg-ink py-2 text-center font-semibold text-white" aria-hidden="true">
          Yes, order it
        </p>
      </div>
    </motion.div>
  )
}

interface Props {
  onMatching: (matching: number) => void
}

/** The left side of the first page: what Genie does, played on all 3,000 dishes. */
export function Pitch({ onMatching }: Props) {
  const { steps, dish, tiles, story, step, isOver } = useStories()
  const current = steps[Math.min(step, steps.length - 1)]
  const matching = isOver ? 1 : current.left
  const latestOnMatching = useRef(onMatching)
  latestOnMatching.current = onMatching
  useEffect(() => latestOnMatching.current(matching), [matching])

  return (
    <div className="grid items-center gap-x-8 gap-y-5 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
      <div className="grid gap-[clamp(0.8rem,2.8vh,2rem)]">
        <motion.h1
          className="max-w-[11ch] text-[clamp(2.7rem,min(5.8vw,11vh),6rem)] leading-[0.96] tracking-tight"
          initial={{ fontVariationSettings: "'wght' 200, 'wdth' 75", opacity: 0 }}
          animate={{ fontVariationSettings: "'wght' 680, 'wdth' 100", opacity: 1 }}
          transition={{ duration: 1.1, ease: [0.2, 0.8, 0.2, 1] }}
        >
          Tell Genie what you feel like eating
        </motion.h1>
        <p className="flex min-h-[4.2em] md:min-h-[2.6em] max-w-[24ch] flex-wrap content-start gap-x-[0.28em] text-[clamp(1.25rem,min(1.9vw,3.4vh),1.8rem)] leading-snug">
          {steps.slice(0, step + 1).map((part, position) => (
            <motion.span
              key={`${story} ${position}`}
              initial={{ opacity: 0, y: 14, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              transition={{ duration: 0.4 }}
            >
              {part.words}
            </motion.span>
          ))}
        </p>
        <div className="flex min-h-16 items-center gap-3">
          <Genie mood={isOver ? 'talking' : 'thinking'} className="size-12" isTravelling />
          <p className="max-w-[34ch] text-[1.15rem] leading-snug" aria-hidden="true">
            <strong className="text-[1.6rem] font-bold">
              <Count value={matching} />
            </strong>{' '}
            {isOver ? 'pick. Genie shows the total and waits for your yes.' : current.says}
          </p>
        </div>
      </div>
      <div className="relative h-[calc(clamp(9rem,27vh,17rem)+13rem)] max-md:h-44">
        <AnimatePresence>
          {isOver ? (
            <motion.div
              key={`found ${story}`}
              className="absolute inset-0 grid justify-items-center gap-4 md:grid-rows-[1fr_12rem]"
              exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.25 } }}
            >
              <motion.div layoutId="picked dish" className="aspect-square h-full min-h-0">
                <FoodArt dish={dish.name} className="size-full rounded-[18%]" />
              </motion.div>
              <div className="flex w-full justify-center max-md:hidden">
                <FoundDish dish={dish} />
              </div>
            </motion.div>
          ) : (
            <Shortlist key={`list ${story}`} tiles={tiles} step={step} />
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
