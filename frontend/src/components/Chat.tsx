import { useEffect, useRef, useState, type FormEvent } from 'react'
import { listStarters, nameMealTime } from '../starters'
import type { Profile, UsualOrder } from '../types'
import type { useChat } from '../useChat'
import { speak, useVoice } from '../useVoice'
import { ChatMessage } from './ChatMessage'

interface Props {
  profile: Profile
  usual: UsualOrder | null
  chat: ReturnType<typeof useChat>
}

export function Chat({ profile, usual, chat }: Props) {
  const [draft, setDraft] = useState('')
  const listEnd = useRef<HTMLDivElement>(null)
  const { messages, isBusy, send } = chat

  async function sendSpoken(text: string): Promise<void> {
    setDraft('')
    if (text) speak(await send(text))
  }
  const voice = useVoice(setDraft, sendSpoken)

  useEffect(() => {
    listEnd.current?.scrollIntoView({ block: 'end' })
  }, [messages])

  function submit(event: FormEvent): void {
    event.preventDefault()
    const text = draft.trim()
    if (!text || isBusy) return
    setDraft('')
    send(text)
  }

  return (
    <main className="chat">
      <div className="messages">
        {messages.length === 0 && (
          <div className="opening">
            <h1>What do you feel like, {profile.name.split(' ')[0]}?</h1>
            <p>Say it your way: a dish, a price, a time. Or start with an idea for {nameMealTime()}.</p>
            <div className="chips">
              {listStarters(profile, usual).map((starter) => (
                <button key={starter} disabled={isBusy} onClick={() => send(starter)}>
                  {starter}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((message, position) => (
          <ChatMessage
            key={position}
            message={message}
            isLatest={position === messages.length - 1}
            isBusy={isBusy}
            onReply={send}
          />
        ))}
        <div ref={listEnd} />
      </div>
      <form className="composer" onSubmit={submit}>
        {voice.problem && <p role="alert">{voice.problem}</p>}
        <input
          aria-label="Message to Genie"
          placeholder={voice.isListening ? 'Listening' : 'Message Genie'}
          value={draft}
          maxLength={500}
          autoComplete="off"
          autoFocus
          onChange={(event) => setDraft(event.target.value)}
        />
        {voice.isSupported && (
          <button
            type="button"
            className={voice.isListening ? 'mic listening' : 'mic'}
            aria-pressed={voice.isListening}
            disabled={isBusy}
            onClick={voice.toggle}
          >
            {voice.isListening ? 'Stop' : 'Speak'}
          </button>
        )}
        <button className="primary" disabled={isBusy || !draft.trim()}>
          Send
        </button>
      </form>
    </main>
  )
}
