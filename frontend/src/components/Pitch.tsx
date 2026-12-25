import { RotateCcw } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { DishField } from './DishField'
import { Genie } from './Face'
import { FoodMark } from './FoodMark'

// Counted in the dataset, one rule after the other. The time is to the middle of each city.
const STEPS = [
  { words: 'Something', left: 3000, says: 'dishes on Twiggy' },
  { words: 'spicy', left: 689, says: 'are spicy' },
  { words: 'under ₹300', left: 372, says: 'cost under ₹300' },
  { words: 'that arrives in 30 minutes.', left: 91, says: 'arrive in 30 minutes' },
  { words: 'No peanuts,', left: 80, says: 'have no peanuts' },
  { words: "I'm vegetarian.", left: 46, says: 'are vegetarian' },
]
const STEP_MS = 1500

/** Plays one wish from 3,000 dishes to one, then stays still. */
function useStory() {
  const isStill = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const [step, setStep] = useState(isStill ? STEPS.length : 0)

  useEffect(() => {
    if (step >= STEPS.length) return
    const timer = window.setTimeout(() => setStep(step + 1), STEP_MS)
    return () => window.clearTimeout(timer)
  }, [step])

  return { step, isOver: step >= STEPS.length, replay: () => setStep(0) }
}

/** The last dot opens into the ticket for the one dish that is left. It is a real one. */
function FoundDish() {
  return (
    <motion.div
      className="absolute top-1/2 right-[7%] hidden w-[17.5rem] drop-shadow-2xl xl:block"
      initial={{ scale: 0, y: '-50%', borderRadius: 200 }}
      animate={{ scale: 1, y: '-50%', borderRadius: 0 }}
      exit={{ scale: 0, opacity: 0 }}
      transition={{ type: 'spring', stiffness: 130, damping: 17, delay: 0.35 }}
    >
      <div className="torn grid gap-3 rounded-t-lg bg-paper px-6 pt-6 pb-8 text-ink">
        <p className="text-lg font-semibold">Sweet Corner 85, Bengaluru</p>
        <p className="flex items-start gap-2 border-y border-dashed border-[#b5b5b5] py-3">
          <FoodMark type="veg" />
          <span className="flex-1">1 × Mysore Masala Dosa (Regular)</span>
          <span>₹272</span>
        </p>
        <p className="flex justify-between text-2xl font-bold">
          <span>Total</span>
          <span>₹272</span>
        </p>
        <p className="text-ink-soft">Arrives in 20 minutes. Contains none of the 10 common allergens.</p>
        <p className="rounded-xl bg-ink py-2.5 text-center font-semibold text-white" aria-hidden="true">
          Yes, order for ₹272
        </p>
      </div>
    </motion.div>
  )
}

/** The left side of the first page: what Genie does, shown on all 3,000 dishes. */
export function Pitch() {
  const { step, isOver, replay } = useStory()
  const current = STEPS[Math.min(step, STEPS.length - 1)]
  return (
    <>
      <div className="relative grid gap-[clamp(0.9rem,3vh,2.25rem)]">
        <motion.h1
          className="max-w-[11ch] text-[clamp(2.6rem,min(6.4vw,11vh),6.4rem)] leading-[0.98] tracking-tight"
          initial={{ fontVariationSettings: "'wght' 200, 'wdth' 75", opacity: 0 }}
          animate={{ fontVariationSettings: "'wght' 650, 'wdth' 100", opacity: 1 }}
          transition={{ duration: 1.1, ease: [0.2, 0.8, 0.2, 1] }}
        >
          Tell Genie what you feel like eating
        </motion.h1>
        <p className="max-w-[24ch] text-[clamp(1.25rem,min(2vw,3.5vh),1.9rem)] leading-snug sm:max-w-[28ch]">
          {STEPS.map((part, position) => (
            <span
              key={part.words}
              className={`transition-colors duration-500 ${position <= step ? 'text-text' : 'text-soft/50'}`}
            >
              {part.words}{' '}
            </span>
          ))}
        </p>
        <div className="flex min-h-14 items-center gap-3">
          <Genie mood={isOver ? 'talking' : 'thinking'} className="size-12" />
          <AnimatePresence mode="wait">
            <motion.p
              key={isOver ? 'over' : current.left}
              className="max-w-[34ch] text-[1.15rem] leading-snug"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2 }}
            >
              {isOver ? (
                'Genie picks one, shows you the total and waits for your yes.'
              ) : (
                <>
                  <strong className="text-[1.6rem] font-bold tabular-nums">{current.left.toLocaleString('en-IN')}</strong>{' '}
                  {current.says}
                </>
              )}
            </motion.p>
          </AnimatePresence>
          {isOver && (
            <button
              type="button"
              aria-label="Play again"
              title="Play again"
              className="grid size-11 shrink-0 place-items-center rounded-full text-soft hover:bg-raised hover:text-text"
              onClick={replay}
            >
              <RotateCcw size={18} />
            </button>
          )}
        </div>
      </div>
      <div className="absolute inset-0 -z-10">
        <DishField matching={isOver ? 1 : current.left} />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_75%_70%_at_28%_48%,var(--page)_35%,transparent),radial-gradient(ellipse_70%_35%_at_22%_100%,var(--page)_40%,transparent)]" />
      </div>
      <AnimatePresence>{isOver && <FoundDish />}</AnimatePresence>
    </>
  )
}
