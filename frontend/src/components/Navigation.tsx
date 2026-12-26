import { Receipt, ShoppingBag } from 'lucide-react'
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
const NAMES: Record<Tab, string> = { genie: 'Genie', orders: 'Orders', cart: 'Cart', account: 'Account' }

function CartIcon({ count }: { count: number }) {
  return (
    <motion.span
      key={count}
      className="relative block"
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

function GenieIcon({ genieMood, hasNews }: Props) {
  return (
    <span className="relative block">
      <Genie mood={genieMood} className="size-7" />
      {hasNews && (
        <span className="absolute -top-0.5 -right-1 size-3.5 rounded-full border-2 border-page bg-veg">
          <span className="sr-only">New answer</span>
        </span>
      )}
    </span>
  )
}

function iconOf(tab: Tab, props: Props): ReactNode {
  if (tab === 'genie') return <GenieIcon {...props} />
  if (tab === 'orders') return <Receipt size={23} />
  if (tab === 'cart') return <CartIcon count={props.count} />
  return <UserFace avatar={props.profile.avatar} className="size-6.5" />
}

/** On a phone, within reach of a thumb. */
export function TabBar(props: Props) {
  const tabs: Tab[] = ['genie', 'cart', 'orders', 'account']
  return (
    <nav
      aria-label="Sections"
      className="tab-bar relative z-30 grid grid-cols-4 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      {tabs.map((name) => {
        const isOpen = props.tab === name
        return (
          <button
            key={name}
            type="button"
            aria-current={isOpen ? 'page' : undefined}
            className={`relative grid min-h-16 content-end justify-items-center gap-1 pb-2 text-[0.85rem] leading-none font-medium transition-colors ${isOpen ? 'text-text' : 'text-soft'}`}
            onClick={() => props.onTab(name)}
          >
            {isOpen && (
              <motion.span layoutId="open-tab" className="absolute top-0 h-1 w-10 rounded-b-full bg-text" transition={SPRING} />
            )}
            {iconOf(name, props)}
            {NAMES[name]}
          </button>
        )
      })}
    </nav>
  )
}

/** On a laptop, where the cart is always beside the chat. */
export function TopTabs(props: Props) {
  const tabs: Tab[] = ['genie', 'orders', 'account']
  return (
    <nav aria-label="Sections" className="flex gap-1 max-lg:hidden">
      {tabs.map((name) => {
        const isOpen = props.tab === name
        return (
          <button
            key={name}
            type="button"
            aria-current={isOpen ? 'page' : undefined}
            className={`relative flex min-h-11 items-center gap-2.5 rounded-full px-4 font-medium transition-colors ${isOpen ? '' : 'text-soft hover:text-text'}`}
            onClick={() => props.onTab(name)}
          >
            {isOpen && <motion.span layoutId="open-top-tab" className="absolute inset-0 rounded-full bg-raised" transition={SPRING} />}
            <span className="relative">{iconOf(name, props)}</span>
            <span className="relative">{NAMES[name]}</span>
          </button>
        )
      })}
    </nav>
  )
}
