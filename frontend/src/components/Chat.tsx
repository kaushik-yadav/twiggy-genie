import { useEffect, useRef, useState, type FormEvent } from 'react'
import { listStarters, nameMealTime } from '../starters'
import type { Profile, UsualOrder } from '../types'
import type { useChat } from '../useChat'
import { speakAnswer, stopSpeaking } from '../speech'
import { useVoice } from '../useVoice'
import { ChatMessage } from './ChatMessage'
import { VoiceBar } from './VoiceBar'

interface Props {
  profile: Profile
  usual: UsualOrder | null
  chat: ReturnType<typeof useChat>
}

export function Chat({ profile, usual, chat }: Props) {
  const [draft, setDraft] = useState('')
  const listEnd = useRef<HTMLDivElement>(null)
  const askIdAtStart = useRef<string | null>(null)
  const isBusyNow = useRef(false)
  const { messages, isBusy, send } = chat
  isBusyNow.current = isBusy

  async function sendSpoken(text: string): Promise<void> {
    if (isBusyNow.current) {
      // Something else was sent meanwhile, so the user decides what to do with these words.
      setDraft(text)
      return
    }
    const answer = await send(text, askIdAtStart.current)
    if (!answer || answer.error || !chat.chatId.current) return
    const questions = answer.cards.map((card) => ('question' in card ? card.question : ''))
    await speakAnswer(chat.chatId.current, [answer.text, ...questions].join(' '))
  }
  const voice = useVoice(sendSpoken)

  function startSpeaking(): void {
    // A spoken yes answers the card shown now, even if a newer one comes before it is heard.
    askIdAtStart.current = chat.currentAskId()
    void voice.start()
  }

  useEffect(() => {
    listEnd.current?.scrollIntoView({ block: 'end' })
  }, [messages])

  function submit(event: FormEvent): void {
    event.preventDefault()
    const text = draft.trim()
    if (!text || isBusy) return
    setDraft('')
    stopSpeaking()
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
            canReply={voice.stage === 'idle'}
            onReply={(text) => send(text)}
          />
        ))}
        <div ref={listEnd} />
      </div>
      <form className="composer" onSubmit={submit}>
        {voice.problem && <p role="alert">{voice.problem}</p>}
        {voice.stage === 'idle' ? (
          <>
            <input
              aria-label="Message to Genie"
              placeholder="Message Genie"
              value={draft}
              maxLength={500}
              autoComplete="off"
              autoFocus
              onChange={(event) => setDraft(event.target.value)}
            />
            {voice.isSupported && (
              <button type="button" disabled={isBusy} onClick={startSpeaking}>
                Speak
              </button>
            )}
            <button className="primary" disabled={isBusy || !draft.trim()}>
              Send
            </button>
          </>
        ) : (
          <VoiceBar voice={voice} />
        )}
      </form>
    </main>
  )
}
