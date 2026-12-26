import { ArrowLeft, AudioLines, Mic, Search, Send, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useRef, useState, type CSSProperties, type FormEvent, type ReactNode } from 'react'
import { DISHES } from '../art/dishes'
import { DishBelt } from '../components/DishBelt'
import { DishDrawing } from '../components/FoodArt'
import { DishRow, LoadingRows } from '../components/DishRow'
import { Genie } from '../components/Face'
import { OrderStrip } from '../components/OrderStrip'
import { RestaurantCard } from '../components/RestaurantCard'
import { Button, IconButton, Notice } from '../components/ui'
import { canListen } from '../ear'
import { describeLimits } from '../format'
import { listStarters, nameDayPart } from '../starters'
import type { Cart, Order, Profile, UsualOrder } from '../types'
import { useFittingDishes, useRestaurants } from '../useFood'

const LIST = { limit: '18' }
const QUICKEST = { sort_by: 'eta', limit: '8' }
const TYPING_PAUSE_MS = 250
const SHORTEST_SEARCH = 3
const BELT_DISHES = 14

/** Words that find a group of dishes in the menu. */
const CRAVINGS = [
  'Biryani', 'Dosa', 'Paneer', 'Chicken', 'Noodles', 'Thali', 'Idli', 'Fried Rice', 'Pani Puri', 'Pav Bhaji', 'Salad',
  'Gulab Jamun', 'Brownie', 'Rasmalai', 'Fish', 'Egg', 'Chole Bhature', 'Manchurian', 'Vada Pav', 'Upma', 'Khichdi', 'Chikki',
]

interface Props {
  profile: Profile
  cart: Cart | null
  usual: UsualOrder | null
  order: Order | null
  isCartLost: boolean
  limits: string
  onRetry: () => void
  onAsk: (text: string) => void
  onSpeak: () => void
  onCall: () => void
  onOpenOrders: () => void
  onOpenFood: () => void
}

function findCravings(fitting: string[] | null): { name: string; dish: string }[] {
  const names = fitting ?? Object.keys(DISHES)
  const has = (dish: string, words: string) => words.toLowerCase().split(' ').every((word) => dish.toLowerCase().includes(word))
  return CRAVINGS.flatMap((name) => {
    const dish = names.find((candidate) => has(candidate, name))
    return dish ? [{ name, dish }] : []
  })
}

/** The banner has the colour of the hour, with the same drawing in both themes. */
const DAY_LOOKS = {
  morning: { background: '#f8cf73' },
  afternoon: { background: '#8fc1dc' },
  evening: { background: '#f3a27e' },
  night: { background: '#8d9fe0' },
}

/** Genie on the banner looks the same in both themes. */
const INK_ON_WHITE = { '--text': '#121212', '--page': '#ffffff' } as CSSProperties

export function FeedPage(props: Props) {
  const { profile, cart, usual, order, limits, onAsk } = props
  const [query, setQuery] = useState('')
  const page = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const wanted = query.trim()
  const isSearching = wanted.length > 0
  const all = useRestaurants(limits ? LIST : null, limits)
  const quickest = useRestaurants(limits ? QUICKEST : null, limits)
  const found = useRestaurants(limits && wanted.length >= SHORTEST_SEARCH ? { query: wanted, limit: '20' } : null, limits, TYPING_PAUSE_MS)
  const fitting = useFittingDishes(profile, limits)
  const day = nameDayPart()
  const checked = describeLimits(cart?.applied_diets ?? [profile.diet], cart?.applied_allergens ?? profile.allergens)
  const belt = (fitting ?? Object.keys(DISHES)).filter((_, index, names) => index % Math.max(1, Math.floor(names.length / BELT_DISHES)) === 0)

  function search(text: string): void {
    setQuery(text)
    page.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }

  function submit(event: FormEvent): void {
    event.preventDefault()
    if (wanted) onAsk(wanted)
  }

  return (
    <div ref={page} className="h-full overflow-y-auto">
      <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] gap-9 px-4 pt-1 pb-28 lg:px-8 lg:pt-5">
        <section
          aria-label="Ask Genie"
          className="relative overflow-hidden rounded-[2rem] text-ink"
          style={{ ...DAY_LOOKS[day], ...INK_ON_WHITE }}
        >
          <div className={`transition-[padding] duration-300 sm:px-9 ${isSearching ? 'max-sm:px-3 pt-3 sm:pt-5' : 'max-sm:px-5 pt-6 sm:pt-9'}`}>
            <Folding isOpen={!isSearching} className="flex items-end justify-between gap-4 pb-4">
              <motion.h1
                className="max-w-[15ch] text-[clamp(1.9rem,5vw,3.4rem)] leading-[1.02] font-bold tracking-tight"
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, ease: [0.2, 0.8, 0.2, 1] }}
              >
                Good {day === 'night' ? 'evening' : day}, {profile.name.split(' ')[0]}. Hungry?
              </motion.h1>
              <motion.div
                initial={{ y: 60, rotate: 14 }}
                animate={{ y: 0, rotate: 0 }}
                transition={{ delay: 0.15, type: 'spring', stiffness: 200, damping: 11 }}
              >
                <Genie className="size-20 sm:size-28" />
              </motion.div>
            </Folding>
            <form
              className="flex items-center gap-1 rounded-2xl bg-white p-1.5 pl-4 shadow-[0_8px_24px_#0002] ring-ink transition focus-within:ring-2"
              onSubmit={submit}
            >
              <Search size={20} className="shrink-0" aria-hidden="true" />
              <input
                ref={input}
                aria-label="What do you feel like eating?"
                className="min-h-11 min-w-0 flex-1 bg-transparent px-2 text-lg outline-none placeholder:text-ink-soft"
                placeholder="Dish, price or mood"
                value={query}
                maxLength={500}
                enterKeyHint="send"
                onChange={(event) => setQuery(event.target.value)}
              />
              {isSearching ? (
                <>
                  <IconButton label="Clear" className="!text-ink hover:!bg-black/5" onClick={() => { setQuery(''); input.current?.focus() }}>
                    <X size={20} />
                  </IconButton>
                  <IconButton label="Ask Genie" type="submit" look="inkSolid">
                    <Send size={18} className="-translate-x-px translate-y-px" />
                  </IconButton>
                </>
              ) : (
                canListen && (
                  <>
                    <IconButton label="Speak to Genie" className="!text-ink hover:!bg-black/5" onClick={props.onSpeak}>
                      <Mic size={21} />
                    </IconButton>
                    <IconButton label="Call Genie" look="inkSolid" onClick={props.onCall}>
                      <AudioLines size={20} />
                    </IconButton>
                  </>
                )
              )}
            </form>
          </div>
          <div className={`transition-[padding] duration-300 ${isSearching ? 'pt-3 sm:pt-5' : 'pt-5'}`}>
            <Folding isOpen={!isSearching}>
              <DishBelt dishes={belt} onPick={search} />
            </Folding>
          </div>
        </section>

        {isSearching ? (
          <Results query={wanted} found={found} onAsk={onAsk} onBack={() => setQuery('')} />
        ) : (
          <>
            {order && <OrderStrip order={order} onOpen={props.onOpenOrders} />}
            <section aria-label="Ask Genie for" className="-mx-4 -mt-4 flex gap-2.5 overflow-x-auto px-4 pb-1 [scrollbar-width:none] lg:-mx-8 lg:px-8">
              {listStarters(profile, usual).map(({ text, dish }, position) => (
                <motion.button
                  key={text}
                  type="button"
                  className="flex shrink-0 items-center gap-2 rounded-full border border-line bg-panel py-1.5 pr-5 pl-2 transition-colors hover:border-text"
                  initial={{ opacity: 0, x: 40 }}
                  animate={{ opacity: 1, x: 0 }}
                  whileTap={{ scale: 0.95 }}
                  transition={{ delay: 0.2 + position * 0.07, type: 'spring', stiffness: 260, damping: 24 }}
                  onClick={() => onAsk(text)}
                >
                  <DishDrawing dish={dish} className="size-10" />
                  {text}
                </motion.button>
              ))}
            </section>
            <Cravings cravings={findCravings(fitting)} onPick={search} />
            <Quickest answer={quickest} />
            <section className="grid gap-5">
              <div>
                <h2 className="text-2xl font-bold tracking-tight">Restaurants near you</h2>
                {checked && (
                  <p className="text-soft">
                    Only dishes that fit you: {checked}.{' '}
                    <button type="button" className="font-medium text-text underline underline-offset-4" onClick={props.onOpenFood}>
                      Change
                    </button>
                  </p>
                )}
              </div>
              {props.isCartLost && (
                <Notice isBad>
                  Twiggy did not answer.{' '}
                  <button type="button" className="font-medium underline underline-offset-4" onClick={props.onRetry}>
                    Try again
                  </button>
                </Notice>
              )}
              {all.error && <Notice isBad>{all.error}</Notice>}
              <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(100%,17rem),1fr))] gap-x-5 gap-y-8">
                {all.restaurants?.map((restaurant, position) => (
                  <RestaurantCard key={restaurant.restaurant_id} restaurant={restaurant} position={position} />
                ))}
                {!all.restaurants && !all.error && !props.isCartLost && Array.from({ length: 6 }, (_, index) => (
                  <li key={index} aria-hidden="true" className="grid gap-2.5">
                    <span className="skeleton h-40 rounded-3xl" />
                    <span className="skeleton h-5 w-3/5 rounded-lg" />
                    <span className="skeleton h-4 w-2/5 rounded-lg" />
                  </li>
                ))}
              </ul>
            </section>
          </>
        )}
      </div>
    </div>
  )
}

/** Folds away while someone searches, so that the dishes come up to the search box. */
function Folding({ isOpen, className = '', children }: { isOpen: boolean; className?: string; children: ReactNode }) {
  return (
    <motion.div
      inert={!isOpen}
      className="overflow-hidden"
      initial={false}
      animate={{ height: isOpen ? 'auto' : 0, opacity: isOpen ? 1 : 0 }}
      transition={{ duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
    >
      <div className={className}>{children}</div>
    </motion.div>
  )
}

function Cravings({ cravings, onPick }: { cravings: { name: string; dish: string }[]; onPick: (name: string) => void }) {
  return (
    <section className="grid gap-4">
      <h2 className="text-2xl font-bold tracking-tight">What's on your mind?</h2>
      <ul className="-mx-4 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pb-2 lg:scroll-px-8 [scrollbar-width:none] lg:-mx-8 lg:px-8">
        {cravings.map(({ name, dish }, position) => (
          <motion.li
            key={name}
            className="shrink-0 snap-start"
            initial={{ opacity: 0, scale: 0.6 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ delay: 0.1 + position * 0.035, type: 'spring', stiffness: 320, damping: 20 }}
          >
            <button type="button" className="group grid w-22 justify-items-center gap-1.5 sm:w-26" onClick={() => onPick(name)}>
              <span
                className="grid aspect-square w-full place-items-center rounded-full transition-transform duration-300 group-hover:scale-105 group-active:scale-90"
                style={{ background: DISHES[dish]?.tile }}
              >
                <DishDrawing dish={dish} className="w-[78%] transition-transform duration-300 group-hover:rotate-12" />
              </span>
              <span className="text-center leading-tight font-medium">{name}</span>
            </button>
          </motion.li>
        ))}
      </ul>
    </section>
  )
}

type Answer = ReturnType<typeof useRestaurants>

/** One dish of each of the nearest kitchens, ready to add. */
function Quickest({ answer }: { answer: Answer }) {
  const picks = answer.restaurants?.flatMap((restaurant) => restaurant.top_dishes.slice(0, 1).map((dish) => ({ restaurant, dish })))
  if (picks?.length === 0 || answer.error) return null
  return (
    <section className="grid gap-1">
      <h2 className="text-2xl font-bold tracking-tight">At your door the soonest</h2>
      {!picks && <LoadingRows count={2} />}
      <ul className="-mx-4 flex snap-x scroll-px-4 gap-6 overflow-x-auto px-4 [scrollbar-width:none] lg:-mx-8 lg:scroll-px-8 lg:px-8 *:w-[19rem] *:shrink-0 *:snap-start *:border-0">
        {picks?.map(({ restaurant, dish }, position) => (
          <DishRow key={dish.dish_id} dish={dish} restaurant={restaurant} isKitchenNamed position={position} />
        ))}
      </ul>
    </section>
  )
}

function Results({ query, found, onAsk, onBack }: { query: string; found: Answer; onAsk: (text: string) => void; onBack: () => void }) {
  const rows = found.restaurants?.flatMap((restaurant) => restaurant.top_dishes.map((dish) => ({ restaurant, dish })))
  const isEmpty = rows?.length === 0 && !found.isLoading
  return (
    <motion.section className="grid gap-4" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
      <button
        type="button"
        className="flex items-center gap-4 rounded-3xl border border-line bg-panel px-5 py-4 text-left transition-colors hover:border-text"
        onClick={() => onAsk(query)}
      >
        <Genie mood="listening" className="size-11" />
        <span className="min-w-0 flex-1 leading-snug">
          <span className="block font-semibold">Let Genie pick</span>
          <span className="block truncate text-soft">{query}</span>
        </span>
        <Send size={19} className="shrink-0" />
      </button>
      <div className="flex items-center gap-2">
        <IconButton label="Back to all food" className="-ml-2.5" onClick={onBack}>
          <ArrowLeft size={21} />
        </IconButton>
        <h2 className="text-2xl font-bold tracking-tight">{isEmpty ? 'No dish has that name' : 'Dishes for you'}</h2>
      </div>
      {found.error && <Notice isBad>{found.error}</Notice>}
      {isEmpty && (
        <p className="text-soft">
          Genie understands whole wishes, such as "something warm under ₹200".{' '}
          <Button className="mt-3 !flex !rounded-full" onClick={() => onAsk(query)}>
            Ask Genie
          </Button>
        </p>
      )}
      {!rows && found.isLoading && <LoadingRows />}
      <AnimatePresence mode="popLayout">
        <motion.ul
          key={rows ? 'rows' : 'none'}
          className={`grid gap-x-12 transition-opacity md:grid-cols-2 ${found.isLoading ? 'opacity-50' : ''}`}
        >
          {rows?.slice(0, 40).map(({ restaurant, dish }, position) => (
            <DishRow key={dish.dish_id} dish={dish} restaurant={restaurant} isKitchenNamed position={position} />
          ))}
        </motion.ul>
      </AnimatePresence>
    </motion.section>
  )
}
