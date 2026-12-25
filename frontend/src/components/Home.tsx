import { useCallback, useEffect, useState } from 'react'
import { ApiError, callApi } from '../api'
import type { Cart, Profile, UsualOrder } from '../types'
import { useChat } from '../useChat'
import { Account } from './Account'
import { Chat } from './Chat'
import { Ticket } from './Ticket'

interface Props {
  profile: Profile
  onProfile: (profile: Profile) => void
  onLogOut: () => void
  onLoggedOut: () => void
}

export function Home({ profile, onProfile, onLogOut, onLoggedOut }: Props) {
  const [cart, setCart] = useState<Cart | null>(null)
  const [usual, setUsual] = useState<UsualOrder | null>(null)
  const [isAccountOpen, setIsAccountOpen] = useState(false)

  const loadCart = useCallback(() => {
    callApi<Cart>('GET', '/api/cart')
      .then(setCart)
      .catch((error) => {
        if (error instanceof ApiError && error.status === 401) onLoggedOut()
      })
  }, [onLoggedOut])
  const chat = useChat(setCart, loadCart, onLoggedOut)

  useEffect(loadCart, [loadCart])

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
        <button onClick={chat.startNew} disabled={chat.isBusy || chat.messages.length === 0}>
          New chat
        </button>
        <button onClick={() => setIsAccountOpen(true)}>Account</button>
        <button onClick={onLogOut}>Log out</button>
      </header>
      <Chat profile={profile} usual={usual} chat={chat} />
      <Ticket
        cart={cart}
        profile={profile}
        isBusy={chat.isBusy}
        onCart={setCart}
        onFailed={loadCart}
        onReview={() => chat.send('Review my order')}
      />
      {isAccountOpen && (
        <Account
          profile={profile}
          onClose={() => setIsAccountOpen(false)}
          onProfile={(changed) => {
            onProfile(changed)
            loadCart()
          }}
        />
      )}
    </div>
  )
}
