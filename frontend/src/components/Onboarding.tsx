import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { DISHES } from '../art/dishes'
import { MapPin } from '../art/scenes'
import { ALL_DISHES } from '../swarm'
import { Count } from './Count'
import { FACE_TILES, UserFace, type Avatar } from './Face'
import { FoodArt } from './FoodArt'

/** What the new user has answered so far. The drawing beside the form acts it out. */
export type Progress =
  | { step: 'you'; avatar: Avatar }
  | { step: 'address'; place: string }
  | { step: 'food'; fitting: number; dishes: string[] }

function describe(progress: Progress): { title: string; text: string } {
  if (progress.step === 'you') return { title: 'This is you', text: 'Pick a face. Genie remembers the rest.' }
  if (progress.step === 'address') {
    return {
      title: progress.place || 'Where are you?',
      text: 'With your real address, delivery times are real too.',
    }
  }
  return { title: 'dishes fit you', text: 'Genie never shows you the others.' }
}

interface Props {
  progress: Progress
  onMatching: (matching: number) => void
}

const TILE_LOOK = 'grid aspect-square h-[clamp(8rem,42vh,22rem)] place-items-center overflow-hidden rounded-[18%] max-lg:h-28'

/** The chosen face, or a map while the address is typed. */
function Picture({ progress }: { progress: Exclude<Progress, { step: 'food' }> }) {
  const isFace = progress.step === 'you'
  return (
    <motion.div
      key={isFace ? progress.avatar : 'map'}
      className={TILE_LOOK}
      style={{ background: isFace ? FACE_TILES[progress.avatar] : undefined }}
      initial={{ scale: 0.7, rotate: -8, opacity: 0 }}
      animate={{ scale: 1, rotate: 0, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 280, damping: 18 }}
    >
      {isFace ? (
        <UserFace avatar={progress.avatar} className="size-[82%]" />
      ) : (
        <svg viewBox="0 0 120 100" preserveAspectRatio="xMidYMid slice" className="size-full" aria-hidden="true">
          <MapPin />
        </svg>
      )}
    </motion.div>
  )
}

/** Every different dish on Twiggy. The ones that do not fit shrink away. */
function Menu({ fitting }: { fitting: string[] }) {
  // Empty until the first answer arrives.
  const isKnown = fitting.length > 0
  return (
    <div aria-hidden="true" className="grid w-full max-w-[52rem] grid-cols-12 gap-2 max-lg:hidden">
      {Object.keys(DISHES).map((dish, position) => {
        const isOut = isKnown && !fitting.includes(dish)
        return (
          <motion.div
            key={dish}
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: isOut ? 0.16 : 1, opacity: isOut ? 0.3 : 1 }}
            transition={{ type: 'spring', stiffness: 260, damping: 20, delay: (position % 12) * 0.02 }}
          >
            <FoodArt dish={dish} className="aspect-square w-full rounded-[24%]" />
          </motion.div>
        )
      })}
    </div>
  )
}

/** The left side while someone signs up. */
export function Onboarding({ progress, onMatching }: Props) {
  const fitting = progress.step === 'food' ? progress.fitting : null
  const latestOnMatching = useRef(onMatching)
  latestOnMatching.current = onMatching
  useEffect(() => latestOnMatching.current(fitting ?? 0), [fitting])

  const { title, text } = describe(progress)
  return (
    <div className="grid content-center justify-items-center gap-4 text-center max-lg:gap-1">
      {progress.step !== 'food' && <Picture progress={progress} />}
      <AnimatePresence mode="wait">
        <motion.div
          key={progress.step}
          className={`grid gap-1 rounded-3xl px-6 py-3 ${fitting === null ? '' : 'bg-page/85'}`}
          initial={{ opacity: 0, y: 18, filter: 'blur(8px)' }}
          animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
          exit={{ opacity: 0, y: -12, filter: 'blur(8px)' }}
          transition={{ duration: 0.35 }}
        >
          <p className="text-[clamp(1.8rem,4vw,3.4rem)] leading-tight font-semibold tracking-tight">
            {fitting !== null && (
              <span className="block text-[1.7em] leading-none">
                <Count value={fitting} />
              </span>
            )}
            {title}
          </p>
          <p className="text-lg text-soft max-lg:hidden">
            {fitting !== null && `Out of ${ALL_DISHES.toLocaleString('en-IN')}. `}
            {text}
          </p>
        </motion.div>
      </AnimatePresence>
      {progress.step === 'food' && <Menu fitting={progress.dishes} />}
    </div>
  )
}
