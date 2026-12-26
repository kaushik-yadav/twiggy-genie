import { Menu, Receipt } from 'lucide-react'
import { AnimatePresence } from 'motion/react'
import { useCallback, useEffect, useState } from 'react'
import { ApiError, callApi } from '../api'
import { rupees } from '../format'
import { readSavedScript, saveScript, ScriptContext, type Script } from '../script'
import type { Cart, Message, Order, Profile, UsualOrder } from '../types'
import { useChat } from '../useChat'
import { useOrder } from '../useOrder'
import { useQuickCart } from '../useQuickCart'
import { Account, type Section } from './Account'
import { Chat } from './Chat'
import { Sidebar } from './Sidebar'
import { Ticket } from './Ticket'
import { Button, IconButton } from './ui'

interface Props {
  profile: Profile
  onProfile: (profile: Profile) => void
  onLogOut: () => void
  onLoggedOut: () => void
}

/** Only from this chat, because visitors share the demo accounts. */
function findLatestOrder(messages: Message[]): Order | null {
  const cards = messages.flatMap((message) => message.cards)
  const latest = cards.filter((card) => card.type === 'order').at(-1)
  return latest?.order ?? null
}

export function Home({ profile, onProfile, onLogOut, onLoggedOut }: Props) {
  const [savedCart, setCart] = useState<Cart | null>(null)
  const [usual, setUsual] = useState<UsualOrder | null>(null)
  const [section, setSection] = useState<Section | null>(null)
  const [script, setScript] = useState<Script>(readSavedScript)
  const [isCartLost, setIsCartLost] = useState(false)
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [isTicketOpen, setIsTicketOpen] = useState(false)

  const readCart = useCallback(
    (method: string, path: string) => {
      callApi<Cart>(method, path)
        .then((latest) => {
          setCart(latest)
          setIsCartLost(false)
        })
        .catch((error) => {
          if (error instanceof ApiError && error.status === 401) onLoggedOut()
          else setIsCartLost(true)
        })
    },
    [onLoggedOut],
  )
  const loadCart = useCallback(() => readCart('GET', '/api/cart'), [readCart])
  /** A diet or price limit was for the last chat only. Dishes and allergies stay. */
  const dropOldLimits = useCallback(() => readCart('DELETE', '/api/cart/limits'), [readCart])

  const quick = useQuickCart(savedCart, setCart, loadCart)
  const cart = quick.shown
  const chat = useChat(setCart, loadCart, onLoggedOut, script)
  const order = useOrder(findLatestOrder(chat.messages))
  const { chatId } = chat

  useEffect(() => {
    if (chatId.current) loadCart()
    else dropOldLimits()
    // Another tab or an assistant may have changed the cart meanwhile.
    window.addEventListener('focus', loadCart)
    return () => window.removeEventListener('focus', loadCart)
  }, [chatId, loadCart, dropOldLimits])

  function changeProfile(changed: Profile): void {
    onProfile(changed)
    // A new address changes the delivery time.
    loadCart()
  }

  function startNewChat(): void {
    chat.startNew()
    dropOldLimits()
  }

  // Asked again for each new chat, because the last one may have changed the usual order.
  const isNewChat = chat.messages.length === 0
  useEffect(() => {
    if (!isNewChat) return
    callApi<UsualOrder | null>('GET', '/api/orders/usual')
      .then(setUsual)
      .catch(() => undefined)
  }, [isNewChat])

  const count = cart?.items.reduce((sum, item) => sum + item.quantity, 0) ?? 0
  const placedOrder = count === 0 && !isCartLost ? order : null
  const hasTicket = count > 0 || placedOrder !== null || isCartLost

  return (
    <div className="relative grid h-dvh overflow-hidden grid-rows-[auto_minmax(0,1fr)] lg:grid-cols-[18.5rem_minmax(0,1fr)_auto] lg:grid-rows-1">
      <header className="flex items-center gap-1 border-b border-line px-2 py-1 lg:hidden">
        <IconButton label="Preferences and account" onClick={() => setIsSidebarOpen(true)}>
          <Menu size={20} />
        </IconButton>
        <p className="flex-1 text-lg font-bold tracking-tight">Twiggy</p>
        {hasTicket && (
          <Button className="!min-h-10 !rounded-full" onClick={() => setIsTicketOpen(true)}>
            <Receipt size={16} />
            {placedOrder ? 'Your order' : `${count} in cart, ${rupees(cart?.total ?? 0)}`}
          </Button>
        )}
      </header>
      <Sidebar
        profile={profile}
        cart={cart}
        isBusy={chat.isBusy}
        isNewChat={isNewChat}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
        onNewChat={startNewChat}
        onAccount={setSection}
        onLogOut={onLogOut}
        onProfile={onProfile}
        onCart={setCart}
      />
      <ScriptContext value={script}>
        <Chat
          profile={profile}
          usual={usual}
          chat={chat}
          cart={cart}
          onProfile={changeProfile}
          onScript={(chosen) => {
            setScript(chosen)
            saveScript(chosen)
          }}
        />
      </ScriptContext>
      <AnimatePresence>
      {hasTicket && (
        <Ticket
          cart={cart}
          quick={quick}
          isLanding={order !== null && !chat.placedOrder}
          order={placedOrder}
          profile={profile}
          isBusy={chat.isBusy}
          isLost={isCartLost}
          isOpen={isTicketOpen}
          onClose={() => setIsTicketOpen(false)}
          onRetry={loadCart}
          onReview={() => chat.send('Review my order')}
        />
      )}
      </AnimatePresence>
      {section && (
        <Account
          profile={profile}
          section={section}
          onClose={() => setSection(null)}
          onProfile={changeProfile}
        />
      )}
    </div>
  )
}
