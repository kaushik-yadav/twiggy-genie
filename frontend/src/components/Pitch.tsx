import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { isMotionReduced } from '../motion'
import { ALL_DISHES } from '../swarm'
import { Count } from './Count'
import type { Wave } from './DotStage'
import { Genie } from './Face'
import { FoodStage, type Pick } from './FoodStage'

interface Story {
  steps: { words: string; left: number; says: string }[]
  dish: Pick
}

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
  },
]
const PICK_SAYS = 'dish left. Genie waits for your yes.'
const STEP_SAYS = STORIES.flatMap((story) => story.steps.map((step) => step.says))
const ALL_SAYS = [...new Set([PICK_SAYS, ...STEP_SAYS])]
const TAGLINE = ['You say it.', 'Genie gets it.']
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

/** Every wish lies in the same place, so the space always fits the longest one and nothing around it moves. */
function Wishes({ story, step }: { story: number; step: number }) {
  return (
    <div className="grid max-w-[24ch] text-[clamp(1.25rem,min(1.9vw,3.4vh),1.8rem)] leading-snug">
      {STORIES.map(({ steps }, position) => (
        <p
          key={position}
          className={`col-start-1 row-start-1 flex flex-wrap content-start gap-x-[0.28em] ${position === story ? '' : 'invisible'}`}
        >
          {steps.map(({ words }, order) => {
            const isSaid = position === story && order <= step
            return (
              <motion.span
                key={words}
                initial={false}
                animate={isSaid ? { opacity: 1, filter: 'blur(0px)' } : { opacity: 0, filter: 'blur(6px)' }}
                transition={{ duration: isSaid ? 0.4 : 0 }}
              >
                {words}
              </motion.span>
            )
          })}
        </p>
      ))}
    </div>
  )
}

/** The number has its own line, so the words below it stay in place while it counts. */
function Matches({ matching, says }: { matching: number; says: string }) {
  return (
    <div className="max-w-[34ch] text-[1.15rem] leading-snug" aria-hidden="true">
      <strong className="block text-[1.6rem] leading-tight font-bold tabular-nums">
        <Count value={matching} />
      </strong>
      <span className="grid">
        {ALL_SAYS.map((text) => (
          <span key={text} className={`col-start-1 row-start-1 ${text === says ? '' : 'invisible'}`}>
            {text}
          </span>
        ))}
      </span>
    </div>
  )
}

interface Props {
  onSpotlight: (wave: Wave) => void
}

/** The left side of the first page: a wish is said, and Genie brings one dish into the light. */
export function Pitch({ onSpotlight }: Props) {
  const { steps, dish, story, step, isOver } = useStories()
  const current = steps[Math.min(step, steps.length - 1)]
  return (
    <div className="grid h-full items-center gap-x-6 gap-y-5 md:grid-cols-[auto_minmax(0,1fr)]">
      <div className="grid gap-[clamp(0.6rem,2.8vh,2rem)]">
        <motion.h1
          className="text-[clamp(2.6rem,min(4.7vw,10vh),6rem)] leading-[1.02] tracking-tight"
          initial={{ fontVariationSettings: "'wght' 200, 'wdth' 75", opacity: 0 }}
          animate={{ fontVariationSettings: "'wght' 680, 'wdth' 100", opacity: 1 }}
          transition={{ duration: 1.1, ease: [0.2, 0.8, 0.2, 1] }}
        >
          {TAGLINE.map((line) => (
            <span key={line} className="block whitespace-nowrap">
              {`${line} `}
            </span>
          ))}
        </motion.h1>
        <Wishes story={story} step={step} />
        <div className="flex items-center gap-3">
          <Genie mood={isOver ? 'talking' : 'thinking'} className="size-12" isTravelling />
          <Matches matching={isOver ? 1 : current.left} says={isOver ? PICK_SAYS : current.says} />
        </div>
      </div>
      <div className="h-full max-h-[38rem] min-h-0 self-center max-md:h-[18rem]">
        <FoodStage pick={isOver ? dish : null} onSpotlight={onSpotlight} />
      </div>
    </div>
  )
}
