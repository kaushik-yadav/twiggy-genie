import { AnimatePresence } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, callApi, describeError } from '../api'
import { AccountPage } from '../pages/AccountPage'
import { CartPage } from '../pages/CartPage'
import { FeedPage } from '../pages/FeedPage'
import { OrdersPage } from '../pages/OrdersPage'
import { readSavedScript, saveScript, ScriptContext, type Script } from '../script'
import { ShopContext } from '../shop'
import type { Cart, Message, Order, Profile, UsualOrder } from '../types'
import { useChat } from '../useChat'
import { describeLimitsKey } from '../useFood'
import { isFinished, useOrder } from '../useOrder'
import { useQuickCart } from '../useQuickCart'
import { positionOf, useRoute, type Tab } from '../useRoute'
import { CartBar } from './CartBar'
import { Chat, type Wish } from './Chat'
import { AddressDialog, DeliverTo } from './DeliverTo'
import { Genie } from './Face'
import { Flights } from './Flights'
import { MenuSheet } from './MenuSheet'
import { TabBar, TopTabs } from './Navigation'
import { ReplaceCart } from './ReplaceCart'
import { Ticket } from './Ticket'
import { Toast } from './Toast'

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
  const [isFoodFirst, setIsFoodFirst] = useState(false)
  const [wish, setWish] = useState<Wish | null>(null)
  const { tab, restaurantId, openTab, openRestaurant, closeRestaurant } = useRoute()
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

  function openChatFor(next: Wish): void {
    openTab('genie')
    setWish(next)
  }

  function showTab(next: Tab): void {
    setIsFoodFirst(false)
    openTab(next)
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
  // Empty until the cart is there, because the cart knows the limits of this chat.
  const limits = cart ? describeLimitsKey(profile, cart) : ''
  const shop = useMemo(() => ({ cart, quick, isBusy, openRestaurant }), [cart, quick, isBusy, openRestaurant])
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
    onTab: showTab,
  }

  return (
    <ShopContext value={shop}>
      <div className="flex h-dvh flex-col overflow-hidden">
        <header
          className={`flex items-center gap-2 px-3 py-2 lg:border-b lg:border-line lg:px-6 ${tab === 'home' ? '' : 'max-lg:hidden'}`}
        >
          <p className="mr-2 flex items-center gap-2.5 text-2xl font-bold tracking-tight max-lg:hidden">
            <Genie className="size-7" /> Twiggy
          </p>
          <DeliverTo profile={profile} onOpen={() => setIsMoving(true)} />
          <TopTabs {...navigation} />
        </header>
        <main className="relative min-h-0 flex-1 overflow-hidden">
          <Page name="home" open={tab} before={before}>
            <FeedPage
              profile={profile}
              cart={cart}
              isCartLost={isCartLost}
              usual={usual}
              order={order && !isFinished(order) ? order : null}
              limits={limits}
              onRetry={loadCart}
              onAsk={ask}
              onSpeak={() => openChatFor('speak')}
              onCall={() => openChatFor('call')}
              onOpenOrders={() => showTab('orders')}
              onOpenFood={() => {
                setIsFoodFirst(true)
                openTab('account')
              }}
            />
          </Page>
          <Page name="genie" open={tab} before={before}>
            <div className="flex h-full">
              <ScriptContext value={script}>
                <Chat
                  profile={profile}
                  usual={usual}
                  chat={chat}
                  cart={cart}
                  wish={wish}
                  onWishTaken={() => setWish(null)}
                  onCart={setCart}
                  onNewChat={startNewChat}
                  onFollow={() => showTab('orders')}
                  onScript={(chosen) => {
                    setScript(chosen)
                    saveScript(chosen)
                  }}
                />
              </ScriptContext>
              <AnimatePresence>
                {hasTicket && (
                  <Ticket {...ticket} order={placedOrder} isLanding={isChatOpen && order !== null && !chat.placedOrder} />
                )}
              </AnimatePresence>
            </div>
          </Page>
          <Page name="orders" open={tab} before={before}>
            {tab === 'orders' && <OrdersPage orders={orders} error={ordersError} onFindFood={() => showTab('home')} />}
          </Page>
          <Page name="cart" open={tab} before={before}>
            {tab === 'cart' && <CartPage {...ticket} onFindFood={() => showTab('home')} />}
          </Page>
          <Page name="account" open={tab} before={before}>
            {tab === 'account' && (
              <AccountPage
                profile={profile}
                cart={cart}
                isBusy={isBusy}
                isFoodFirst={isFoodFirst}
                onProfile={changeProfile}
                onCart={setCart}
                onAddress={() => setIsMoving(true)}
                onLogOut={onLogOut}
              />
            )}
          </Page>
          {tab === 'home' && (
            <CartBar
              className="absolute inset-x-4 bottom-4 max-lg:bottom-8 lg:mx-auto lg:max-w-md"
              onOpen={() => showTab('cart')}
            />
          )}
          {!restaurantId && <Toast className="absolute inset-x-0 bottom-28" />}
        </main>
        <TabBar {...navigation} />
      </div>
      <MenuSheet restaurantId={restaurantId} limits={limits} onClose={closeRestaurant} onCart={() => showTab('cart')} />
      <ReplaceCart />
      {isMoving && <AddressDialog profile={profile} onProfile={changeProfile} onClose={() => setIsMoving(false)} />}
      {!restaurantId && <Flights />}
    </ShopContext>
  )
}
