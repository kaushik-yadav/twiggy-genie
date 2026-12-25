import { useCallback, useEffect, useState } from 'react'
import { ApiError, callApi } from '../api'
import { stopSpeaking } from '../speech'
import type { Cart, Message, Order, Profile, UsualOrder } from '../types'
import { useChat } from '../useChat'
import { useOrder } from '../useOrder'
import { Account, type Tab } from './Account'
import { Chat } from './Chat'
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

export function Home({ profile, onProfile, onLogOut, onLoggedOut }: Props) {
  const [cart, setCart] = useState<Cart | null>(null)
  const [usual, setUsual] = useState<UsualOrder | null>(null)
  const [accountTab, setAccountTab] = useState<Tab | null>(null)
  const [isCartLost, setIsCartLost] = useState(false)

  const loadCart = useCallback(() => {
    callApi<Cart>('GET', '/api/cart')
      .then((latest) => {
        setCart(latest)
        setIsCartLost(false)
      })
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) onLoggedOut()
        else setIsCartLost(true)
      })
  }, [onLoggedOut])
  const chat = useChat(setCart, loadCart, onLoggedOut)
  const order = useOrder(findLatestOrder(chat.messages))

  useEffect(() => {
    loadCart()
    // Another tab or an assistant may have changed the cart meanwhile.
    window.addEventListener('focus', loadCart)
    return () => window.removeEventListener('focus', loadCart)
  }, [loadCart])

  /** A diet or price limit was for the last chat only. Dishes and allergies stay. */
  function startNewChat(): void {
    stopSpeaking()
    chat.startNew()
    callApi<Cart>('DELETE', '/api/cart/limits').then(setCart).catch(loadCart)
  }

  // Asked again for each new chat, because the last one may have changed the usual order.
  const isNewChat = chat.messages.length === 0
  useEffect(() => {
    if (!isNewChat) return
    callApi<UsualOrder | null>('GET', '/api/orders/usual')
      .then(setUsual)
      .catch(() => undefined)
  }, [isNewChat])

  return (
    <div className="home">
      <header className="bar">
        <p className="brand">Twiggy</p>
        <button onClick={startNewChat} disabled={chat.isBusy || chat.messages.length === 0}>
          New chat
        </button>
        <button onClick={() => setAccountTab('profile')}>Account</button>
        <button onClick={onLogOut}>Log out</button>
      </header>
      <Chat
        profile={profile}
        usual={usual}
        chat={chat}
        cart={cart}
        onConnect={() => setAccountTab('connect')}
      />
      <Ticket
        cart={cart}
        order={order}
        profile={profile}
        isNewChat={isNewChat}
        isBusy={chat.isBusy}
        isLost={isCartLost}
        onRetry={loadCart}
        onCart={setCart}
        onFailed={loadCart}
        onReview={() => {
          stopSpeaking()
          chat.send('Review my order')
        }}
      />
      {accountTab && (
        <Account
          profile={profile}
          firstTab={accountTab}
          onClose={() => setAccountTab(null)}
          onProfile={(changed) => {
            onProfile(changed)
            loadCart()
          }}
        />
      )}
    </div>
  )
}
