import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, callApi } from '../api'
import { rupees, STATUS_NAMES } from '../format'
import type { AccessToken, Order, Profile } from '../types'
import { ProfileFields, readProfileForm } from './ProfileFields'

type Tab = 'profile' | 'orders' | 'connect'
const TABS: { id: Tab; name: string }[] = [
  { id: 'profile', name: 'Profile' },
  { id: 'orders', name: 'Past orders' },
  { id: 'connect', name: 'Use in Claude or Cursor' },
]

function errorText(problem: unknown): string {
  return problem instanceof ApiError ? problem.message : 'Something went wrong. Try again.'
}

function ProfileTab({ profile, onProfile }: { profile: Profile; onProfile: (profile: Profile) => void }) {
  const [error, setError] = useState('')
  const [isSaved, setIsSaved] = useState(false)

  async function save(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    const changes = readProfileForm(new FormData(event.currentTarget))
    setError('')
    setIsSaved(false)
    try {
      onProfile(await callApi<Profile>('PATCH', '/api/me', changes))
      setIsSaved(true)
    } catch (problem) {
      setError(errorText(problem))
    }
  }

  return (
    <form onSubmit={save} onChange={() => setIsSaved(false)}>
      <ProfileFields profile={profile} />
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <button className="primary">Save profile</button>
      {isSaved && <p role="status">Profile saved. Genie uses it from your next message.</p>}
    </form>
  )
}

function OrdersTab() {
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    callApi<Order[]>('GET', '/api/orders')
      .then(setOrders)
      .catch((problem) => setError(errorText(problem)))
  }, [])

  if (error) return <p className="form-error">{error}</p>
  if (!orders) return <p>Loading your orders</p>
  if (orders.length === 0) return <p>No orders yet. Ask Genie for something to eat.</p>
  return (
    <ul className="past-orders">
      {orders.map((order) => (
        <li key={order.order_id}>
          <strong>{order.restaurant_name}</strong>
          <span>{order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}</span>
          <span>
            {rupees(order.total)}, {STATUS_NAMES[order.status].toLowerCase()},{' '}
            {new Date(order.placed_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}
          </span>
        </li>
      ))}
    </ul>
  )
}

function ConnectTab() {
  const [tokens, setTokens] = useState<AccessToken[]>([])
  const [newToken, setNewToken] = useState('')
  const [error, setError] = useState('')
  const [isCopied, setIsCopied] = useState(false)
  const url = `${window.location.origin}/mcp`
  const config = JSON.stringify(
    { mcpServers: { twiggy: { url, headers: { Authorization: `Bearer ${newToken}` } } } },
    null,
    2,
  )

  async function run(action: () => Promise<void>): Promise<void> {
    setError('')
    try {
      await action()
      setTokens(await callApi<AccessToken[]>('GET', '/api/tokens'))
    } catch (problem) {
      setError(errorText(problem))
    }
  }

  useEffect(() => {
    run(async () => undefined)
  }, [])

  async function create(): Promise<void> {
    const created = await callApi<AccessToken>('POST', '/api/tokens', { label: 'AI assistant' })
    setNewToken(created.token ?? '')
    setIsCopied(false)
  }

  return (
    <div className="connect">
      <p>Order from Claude, Cursor or any assistant that supports MCP. Your diet and allergies apply there too.</p>
      <button className="primary" onClick={() => run(create)}>
        Create an access token
      </button>
      {newToken && (
        <>
          <p>Paste this into your assistant's MCP settings. The token is shown only once.</p>
          <pre>{config}</pre>
          <button
            onClick={() => navigator.clipboard.writeText(config).then(() => setIsCopied(true))}
          >
            {isCopied ? 'Copied' : 'Copy settings'}
          </button>
        </>
      )}
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <ul className="tokens">
        {tokens.map((token) => (
          <li key={token.id}>
            <span>
              {token.label}, created {new Date(token.created_at).toLocaleDateString('en-IN')}
            </span>
            <button onClick={() => run(() => callApi('DELETE', `/api/tokens/${token.id}`))}>Revoke</button>
          </li>
        ))}
      </ul>
    </div>
  )
}

interface Props {
  profile: Profile
  onProfile: (profile: Profile) => void
  onClose: () => void
}

export function Account({ profile, onProfile, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [tab, setTab] = useState<Tab>('profile')

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  return (
    <dialog ref={dialog} className="account" aria-label="Account" onClose={onClose}>
      <header>
        <h2>Account</h2>
        <button onClick={() => dialog.current?.close()}>Close</button>
      </header>
      <nav>
        {TABS.map((item) => (
          <button key={item.id} aria-current={tab === item.id} onClick={() => setTab(item.id)}>
            {item.name}
          </button>
        ))}
      </nav>
      {tab === 'profile' && <ProfileTab profile={profile} onProfile={onProfile} />}
      {tab === 'orders' && <OrdersTab />}
      {tab === 'connect' && <ConnectTab />}
    </dialog>
  )
}
