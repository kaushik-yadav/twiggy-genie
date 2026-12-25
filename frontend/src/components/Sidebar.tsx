import { LogOut, Moon, Plug, Receipt, SquarePen, Sun, X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useTheme } from '../theme'
import type { Cart, Profile } from '../types'
import type { Section } from './Account'
import { Genie, UserFace } from './Face'
import { Preferences } from './Preferences'
import { IconButton } from './ui'

interface Props {
  profile: Profile
  cart: Cart | null
  isBusy: boolean
  isNewChat: boolean
  isOpen: boolean
  onClose: () => void
  onNewChat: () => void
  onAccount: (section: Section) => void
  onLogOut: () => void
  onProfile: (profile: Profile) => void
  onCart: (cart: Cart) => void
}

const LINK_LOOK =
  'flex min-h-9 w-full items-center gap-3 rounded-xl px-3 text-left text-soft transition hover:bg-raised hover:text-text'

function SidebarContent(props: Props) {
  const { profile, cart, isBusy, isNewChat, onNewChat, onAccount, onLogOut, onClose } = props
  const [theme, switchTheme] = useTheme()

  function go(action: () => void): void {
    action()
    onClose()
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center gap-2.5 px-5 pt-4 pb-3">
        <Genie className="size-7" />
        <p className="flex-1 text-xl font-bold tracking-tight">Twiggy</p>
        <IconButton
          label={theme === 'dark' ? 'Use the light theme' : 'Use the dark theme'}
          className="-mr-2"
          onClick={switchTheme}
        >
          {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
        </IconButton>
        <IconButton label="New chat" className="-mr-2" disabled={isBusy || isNewChat} onClick={() => go(onNewChat)}>
          <SquarePen size={18} />
        </IconButton>
        <IconButton label="Close" className="lg:hidden" onClick={onClose}>
          <X size={20} />
        </IconButton>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-4">
        <h2 className="mb-2.5 text-lg font-semibold">Genie keeps to</h2>
        {cart && <Preferences {...props} cart={cart} />}
      </div>
      <footer className="border-t border-line p-2">
        <button className={LINK_LOOK} onClick={() => go(() => onAccount('orders'))}>
          <Receipt size={17} /> Past orders
        </button>
        <button className={LINK_LOOK} onClick={() => go(() => onAccount('connect'))}>
          <Plug size={17} /> Use in Claude or Cursor
        </button>
        <div className="mt-1 flex items-center">
          <button
            aria-label={`Account of ${profile.name}`}
            className="flex min-w-0 flex-1 items-center gap-3 rounded-xl px-2 py-1.5 text-left leading-snug transition hover:bg-raised"
            onClick={() => go(() => onAccount('profile'))}
          >
            <UserFace avatar={profile.avatar} />
            <span className="min-w-0">
              <span className="block truncate font-medium">{profile.name}</span>
              <span className="block truncate text-[0.95rem] text-soft">{profile.address.city}</span>
            </span>
          </button>
          <IconButton label="Log out" onClick={onLogOut}>
            <LogOut size={17} />
          </IconButton>
        </div>
      </footer>
    </div>
  )
}

/** Always there on a laptop. On a phone it opens over the chat. */
export function Sidebar(props: Props) {
  const drawer = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    if (props.isOpen) drawer.current?.showModal()
    else drawer.current?.close()
  }, [props.isOpen])

  return (
    <>
      <aside aria-label="Preferences and account" className="hidden min-h-0 border-r border-line bg-panel lg:block">
        <SidebarContent {...props} />
      </aside>
      <dialog
        ref={drawer}
        aria-label="Preferences and account"
        className="m-0 h-dvh max-h-none w-[min(21rem,88vw)] max-w-none bg-panel text-text transition-transform duration-300 backdrop:bg-black/60 starting:open:-translate-x-full lg:hidden"
        onClose={props.onClose}
        onClick={(event) => event.target === drawer.current && props.onClose()}
      >
        {props.isOpen && <SidebarContent {...props} />}
      </dialog>
    </>
  )
}
