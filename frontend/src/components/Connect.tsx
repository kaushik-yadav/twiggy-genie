import { Check, Copy } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { callApi, describeError } from '../api'
import type { AccessToken } from '../types'
import { Button, Notice } from './ui'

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

/** Tokens for assistants, and the settings to paste into them. */
export function Connect() {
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
      setError(describeError(problem))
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
    <div className="grid gap-3">
      <p className="text-soft">Order from any assistant that supports MCP. Your diet and allergies apply there too.</p>
      <Button ref={createButton} look="solid" className="justify-self-start" disabled={isWorking} onClick={() => run(create)}>
        Create an access token
      </Button>
      {newToken && (
        <>
          <div className="flex flex-wrap gap-2">
            {ASSISTANTS.map((option) => (
              <Button
                key={option.name}
                look={option === assistant ? 'solid' : 'outline'}
                aria-pressed={option === assistant}
                onClick={() => {
                  setAssistant(option)
                  setIsCopied(false)
                }}
              >
                {option.name}
              </Button>
            ))}
          </div>
          <p>{assistant.place} The token is shown only once.</p>
          <pre className="max-h-44 overflow-auto rounded-xl border border-line bg-page p-3 text-[0.9rem] leading-snug whitespace-pre">{settings}</pre>
          <Button
            className="justify-self-start"
            onClick={() => navigator.clipboard.writeText(settings).then(() => setIsCopied(true))}
          >
            {isCopied ? <Check size={17} /> : <Copy size={17} />}
            {isCopied ? 'Copied' : 'Copy settings'}
          </Button>
          <p>Then ask it to order something spicy under ₹300 that arrives in 30 minutes.</p>
        </>
      )}
      {error && <Notice isBad>{error}</Notice>}
      <ul className="grid gap-1">
        {tokens.map((token) => (
          <li key={token.id} className="flex items-center justify-between gap-3">
            <span>
              {token.label}, created {new Date(token.created_at).toLocaleDateString('en-IN', { dateStyle: 'medium' })}
            </span>
            <Button look="quiet" className="!min-h-9" disabled={isWorking} onClick={() => revoke(token)}>
              Revoke
            </Button>
          </li>
        ))}
      </ul>
    </div>
  )
}
