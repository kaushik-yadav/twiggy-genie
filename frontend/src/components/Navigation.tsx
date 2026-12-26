import { House, Receipt, ShoppingBag } from 'lucide-react'
import { motion } from 'motion/react'
import type { ReactNode } from 'react'
import type { Profile } from '../types'
import type { Tab } from '../useRoute'
import { Genie, UserFace, type Mood } from './Face'

interface Props {
  tab: Tab
  count: number
  profile: Profile
  genieMood: Mood
  /** Genie has answered while another page was open. */
  hasNews: boolean
  onTab: (tab: Tab) => void
}

const SPRING = { type: 'spring', stiffness: 460, damping: 32 } as const
const NAMES: Record<Tab, string> = { home: 'Home', orders: 'Orders', genie: 'Genie', cart: 'Cart', account: 'Account' }

function CartIcon({ count }: { count: number }) {
  return (
    <motion.span
      key={count}
      className={`relative block ${count > 0 ? 'lg:mr-2' : ''}`}
      initial={count > 0 ? { scale: 1.45, rotate: -10 } : false}
      animate={{ scale: 1, rotate: 0 }}
      transition={{ type: 'spring', stiffness: 420, damping: 11 }}
    >
      <ShoppingBag size={23} />
      {count > 0 && (
        <span className="absolute -top-2 -right-2.5 grid h-5 min-w-5 place-items-center rounded-full bg-text px-1 text-[0.8rem] leading-none font-bold text-page tabular-nums">
          {count}
        </span>
      )}
    </motion.span>
  )
}

function iconOf(tab: Tab, { count, profile }: Props): ReactNode {
  if (tab === 'home') return <House size={23} />
  if (tab === 'orders') return <Receipt size={23} />
  if (tab === 'cart') return <CartIcon count={count} />
  return <UserFace avatar={profile.avatar} className="size-6.5" />
}

function News() {
  return (
    <motion.span
      className="absolute top-0 right-0 size-3.5 rounded-full border-2 border-page bg-veg"
      initial={{ scale: 0 }}
      animate={{ scale: 1 }}
      transition={SPRING}
    >
      <span className="sr-only">New answer</span>
    </motion.span>
  )
}

/** On a phone: five sections within reach of a thumb, with Genie in the middle. */
export function TabBar(props: Props) {
  const { tab, genieMood, hasNews, onTab } = props
  const tabs: Tab[] = ['home', 'orders', 'genie', 'cart', 'account']
  return (
    <nav
      aria-label="Sections"
      className="tab-bar relative z-30 grid grid-cols-5 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      {tabs.map((name) => {
        const isOpen = tab === name
        return (
          <button
            key={name}
            type="button"
            aria-current={isOpen ? 'page' : undefined}
            data-cart-target={name === 'cart' || undefined}
            className={`relative grid min-h-16 content-end justify-items-center gap-1 pb-2 text-[0.85rem] leading-none font-medium transition-colors ${isOpen ? 'text-text' : 'text-soft'}`}
            onClick={() => onTab(name)}
          >
            {isOpen && name !== 'genie' && (
              <motion.span layoutId="open-tab" className="absolute top-0 h-1 w-10 rounded-b-full bg-text" transition={SPRING} />
            )}
            {name === 'genie' ? (
              <motion.span
                className="absolute -top-6 grid size-15 place-items-center rounded-full border border-line bg-panel shadow-[0_6px_20px_#0005]"
                animate={{ y: isOpen ? -5 : 0, scale: isOpen ? 1.08 : 1 }}
                whileTap={{ scale: 0.88 }}
                transition={{ type: 'spring', stiffness: 380, damping: 14 }}
              >
                <Genie mood={genieMood} className="size-10" />
                {hasNews && <News />}
              </motion.span>
            ) : (
              <motion.span whileTap={{ scale: 0.8 }} transition={SPRING}>
                {iconOf(name, props)}
              </motion.span>
            )}
            {NAMES[name]}
          </button>
        )
      })}
    </nav>
  )
}

/** On a laptop: the same sections in one line at the top. */
export function TopTabs(props: Props) {
  const { tab, genieMood, hasNews, onTab } = props
  const tabs: Tab[] = ['home', 'genie', 'orders', 'cart', 'account']
  return (
    <nav aria-label="Sections" className="flex gap-1 max-lg:hidden">
      {tabs.map((name) => {
        const isOpen = tab === name
        return (
          <button
            key={name}
            type="button"
            aria-current={isOpen ? 'page' : undefined}
            data-cart-target={name === 'cart' || undefined}
            className={`relative flex min-h-11 items-center gap-2.5 rounded-full px-4 font-medium transition-colors ${isOpen ? '' : 'text-soft hover:text-text'}`}
            onClick={() => onTab(name)}
          >
            {isOpen && <motion.span layoutId="open-top-tab" className="absolute inset-0 rounded-full bg-raised" transition={SPRING} />}
            <span className="relative">
              {name === 'genie' ? <Genie mood={genieMood} className="size-7" /> : iconOf(name, props)}
              {name === 'genie' && hasNews && <News />}
            </span>
            <span className="relative">{NAMES[name]}</span>
          </button>
        )
      })}
    </nav>
  )
}
