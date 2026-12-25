import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, callApi } from '../api'
import { rupees, STATUS_NAMES } from '../format'
import type { AccessToken, Order, Profile } from '../types'
import { ProfileFields, readProfileForm } from './ProfileFields'

export type Tab = 'profile' | 'orders' | 'connect'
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
  const [isSaving, setIsSaving] = useState(false)

  async function save(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault()
    const changes = readProfileForm(new FormData(event.currentTarget))
    setError('')
    setIsSaved(false)
    setIsSaving(true)
    try {
      onProfile(await callApi<Profile>('PATCH', '/api/me', changes))
      setIsSaved(true)
    } catch (problem) {
      setError(errorText(problem))
    } finally {
      setIsSaving(false)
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
      <button className="primary" disabled={isSaving}>
        {isSaving ? 'Saving' : 'Save profile'}
      </button>
      <p role="status">{isSaved && 'Profile saved. Genie uses it from your next message.'}</p>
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

const ASSISTANTS = [
  { name: 'Claude Desktop', place: 'Paste this under Settings, Developer, Edit Config. It needs Node.js.' },
  { name: 'Cursor', place: 'Paste this into the file .cursor/mcp.json in your project.' },
]

/** Claude Desktop only starts local programs, so it goes through mcp-remote. */
function writeSettings(assistant: string, token: string): string {
  const url = `${window.location.origin}/mcp`
  const throughRemote = {
    command: 'npx',
    args: ['-y', 'mcp-remote', url, '--header', 'Authorization:${AUTH_HEADER}'],
    env: { AUTH_HEADER: `Bearer ${token}` },
  }
  const direct = { url, headers: { Authorization: `Bearer ${token}` } }
  const twiggy = assistant === 'Cursor' ? direct : throughRemote
  return JSON.stringify({ mcpServers: { twiggy } }, null, 2)
}

function ConnectTab() {
  const [tokens, setTokens] = useState<AccessToken[]>([])
  const [newToken, setNewToken] = useState('')
  const [error, setError] = useState('')
  const [isCopied, setIsCopied] = useState(false)
  const [isWorking, setIsWorking] = useState(false)
  const [newId, setNewId] = useState('')
  const [assistant, setAssistant] = useState(ASSISTANTS[0])
  const createButton = useRef<HTMLButtonElement>(null)
  const settings = writeSettings(assistant.name, newToken)

  async function run(action: () => Promise<void>): Promise<void> {
    setError('')
    setIsWorking(true)
    try {
      await action()
      setTokens(await callApi<AccessToken[]>('GET', '/api/tokens'))
    } catch (problem) {
      setError(errorText(problem))
    } finally {
      setIsWorking(false)
    }
  }

  useEffect(() => {
    run(async () => undefined)
  }, [])

  async function create(): Promise<void> {
    const created = await callApi<AccessToken>('POST', '/api/tokens', { label: 'AI assistant' })
    setNewToken(created.token ?? '')
    setNewId(created.id)
    setIsCopied(false)
  }

  async function revoke(token: AccessToken): Promise<void> {
    if (!window.confirm('Revoke this token? An assistant that uses it will stop working.')) return
    await run(() => callApi('DELETE', `/api/tokens/${token.id}`))
    if (token.id === newId) setNewToken('')
    createButton.current?.focus()
  }

  return (
    <div className="connect">
      <p>Order from Claude, Cursor or any assistant that supports MCP. Your diet and allergies apply there too.</p>
      <button ref={createButton} className="primary" disabled={isWorking} onClick={() => run(create)}>
        Create an access token
      </button>
      {newToken && (
        <>
          <div className="assistants">
            {ASSISTANTS.map((option) => (
              <button
                key={option.name}
                aria-pressed={option === assistant}
                onClick={() => {
                  setAssistant(option)
                  setIsCopied(false)
                }}
              >
                {option.name}
              </button>
            ))}
          </div>
          <p>{assistant.place} The token is shown only once.</p>
          <pre>{settings}</pre>
          <button onClick={() => navigator.clipboard.writeText(settings).then(() => setIsCopied(true))}>
            {isCopied ? 'Copied' : 'Copy settings'}
          </button>
          <p>Then ask it to order something spicy under ₹300 that arrives in 30 minutes.</p>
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
              {token.label}, created {new Date(token.created_at).toLocaleDateString('en-IN', { dateStyle: 'medium' })}
            </span>
            <button disabled={isWorking} onClick={() => revoke(token)}>
              Revoke
            </button>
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
  firstTab: Tab
}

export function Account({ profile, onProfile, onClose, firstTab }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [tab, setTab] = useState<Tab>(firstTab)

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
      {/* Only hidden, so changes that are not saved yet survive a look at another tab. */}
      <div hidden={tab !== 'profile'}>
        <ProfileTab profile={profile} onProfile={onProfile} />
      </div>
      {tab === 'orders' && <OrdersTab />}
      {tab === 'connect' && <ConnectTab />}
    </dialog>
  )
}
