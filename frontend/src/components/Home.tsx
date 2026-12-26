import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ApiError, callApi, describeError } from '../api'
import { AccountPage } from '../pages/AccountPage'
import { CartPage } from '../pages/CartPage'
import { OrdersPage } from '../pages/OrdersPage'
import { readSavedScript, saveScript, ScriptContext, type Script } from '../script'
import type { Cart, Message, Order, Profile, UsualOrder } from '../types'
import { useChat } from '../useChat'
import { useOrder } from '../useOrder'
import { useQuickCart } from '../useQuickCart'
import { positionOf, useRoute, type Tab } from '../useRoute'
import { Chat } from './Chat'
import { AddressDialog, DeliverTo } from './DeliverTo'
import { Genie } from './Face'
import { TabBar, TopTabs } from './Navigation'
import { Ticket } from './Ticket'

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

/** A page slides in from the side its tab is on. A hidden page keeps its place in a long list. */
function Page({ name, open, before, children }: { name: Tab; open: Tab; before: Tab; children: ReactNode }) {
  const side = positionOf(open) >= positionOf(before) ? 'page-from-right' : 'page-from-left'
  return (
    <div hidden={name !== open} className={`h-full min-h-0 ${side}`}>
      {children}
    </div>
  )
}

/** The page that was open before this one. */
function usePrevious(tab: Tab): Tab {
  const [pair, setPair] = useState({ now: tab, before: tab })
  if (pair.now !== tab) setPair({ now: tab, before: pair.now })
  return pair.now === tab ? pair.before : pair.now
}

/** Every order of this account, read again each time the page opens. */
function useOrders(isOpen: boolean, onLoggedOut: () => void) {
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!isOpen) return
    callApi<Order[]>('GET', '/api/orders')
      .then((latest) => {
        setOrders(latest)
        setError('')
      })
      .catch((problem) => {
        if (problem instanceof ApiError && problem.status === 401) onLoggedOut()
        else setError(describeError(problem))
      })
  }, [isOpen, onLoggedOut])
  return { orders, error }
}

/** True once Genie has finished an answer that nobody has seen yet. */
function useNews(isChatOpen: boolean, isBusy: boolean): boolean {
  const [hasNews, setHasNews] = useState(false)
  const isWaiting = useRef(false)
  useEffect(() => {
    if (isChatOpen) {
      isWaiting.current = isBusy
      setHasNews(false)
    } else if (!isBusy && isWaiting.current) {
      isWaiting.current = false
      setHasNews(true)
    }
  }, [isChatOpen, isBusy])
  return hasNews
}

export function Home({ profile, onProfile, onLogOut, onLoggedOut }: Props) {
  const [savedCart, setCart] = useState<Cart | null>(null)
  const [usual, setUsual] = useState<UsualOrder | null>(null)
  const [script, setScript] = useState<Script>(readSavedScript)
  const [isCartLost, setIsCartLost] = useState(false)
  const [isMoving, setIsMoving] = useState(false)
  const { tab, openTab } = useRoute()
  const before = usePrevious(tab)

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
  const { chatId, isBusy } = chat
  const isChatOpen = tab === 'genie'
  const hasNews = useNews(isChatOpen, isBusy)
  const { orders, error: ordersError } = useOrders(tab === 'orders', onLoggedOut)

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

  function ask(text: string): void {
    openTab('genie')
    void chat.send(text)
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
  const ticket = {
    cart,
    quick,
    profile,
    isBusy,
    isLost: isCartLost,
    onRetry: loadCart,
    onReview: () => ask('Review my order'),
  }
  const navigation = {
    tab,
    count,
    profile,
    genieMood: isBusy ? ('thinking' as const) : ('calm' as const),
    hasNews,
    onTab: openTab,
  }

  return (
    <>
      <div className="flex h-dvh flex-col overflow-hidden">
        <header
          className={`flex items-center gap-2 px-3 py-2 lg:border-b lg:border-line lg:px-6 ${isChatOpen && isNewChat ? '' : 'max-lg:hidden'}`}
        >
          <p className="mr-2 flex items-center gap-2.5 text-2xl font-bold tracking-tight max-lg:hidden">
            <Genie className="size-7" /> Twiggy
          </p>
          <DeliverTo profile={profile} onOpen={() => setIsMoving(true)} />
          <TopTabs {...navigation} />
        </header>
        <main className="relative min-h-0 flex-1 overflow-hidden">
          <Page name="genie" open={tab} before={before}>
            <div className="flex h-full">
              <ScriptContext value={script}>
                <Chat
                  profile={profile}
                  usual={usual}
                  chat={chat}
                  cart={cart}
                  onCart={setCart}
                  onNewChat={startNewChat}
                  onFollow={() => openTab('orders')}
                  onScript={(chosen) => {
                    setScript(chosen)
                    saveScript(chosen)
                  }}
                />
              </ScriptContext>
              <Ticket {...ticket} order={placedOrder} isLanding={isChatOpen && order !== null && !chat.placedOrder} />
            </div>
          </Page>
          <Page name="orders" open={tab} before={before}>
            {tab === 'orders' && <OrdersPage orders={orders} error={ordersError} isBusy={isBusy} onAsk={ask} />}
          </Page>
          <Page name="cart" open={tab} before={before}>
            {tab === 'cart' && <CartPage {...ticket} onAskGenie={() => openTab('genie')} />}
          </Page>
          <Page name="account" open={tab} before={before}>
            {tab === 'account' && (
              <AccountPage
                profile={profile}
                cart={cart}
                isBusy={isBusy}
                onProfile={changeProfile}
                onCart={setCart}
                onAddress={() => setIsMoving(true)}
                onLogOut={onLogOut}
              />
            )}
          </Page>
        </main>
        <TabBar {...navigation} />
      </div>
      {isMoving && <AddressDialog profile={profile} onProfile={changeProfile} onClose={() => setIsMoving(false)} />}
    </>
  )
}
