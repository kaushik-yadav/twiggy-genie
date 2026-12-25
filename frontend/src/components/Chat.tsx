import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { describeLimits, rupees, withRupeeSign } from '../format'
import { listStarters, nameMealTime } from '../starters'
import type { Card, Cart, Message, Profile, UsualOrder } from '../types'
import type { useChat } from '../useChat'
import { speakAnswer, stopSpeaking } from '../speech'
import { useVoice } from '../useVoice'
import { ChatMessage } from './ChatMessage'
import { VoiceBar } from './VoiceBar'

interface Props {
  profile: Profile
  usual: UsualOrder | null
  chat: ReturnType<typeof useChat>
  cart: Cart | null
  onConnect: () => void
}

function describeCard(card: Card): string {
  if (card.type === 'offer') {
    const dishes = card.dishes.map((dish, position) => `${position + 1}, ${dish.name}, ${rupees(dish.price)}`)
    return dishes.join('. ')
  }
  return 'question' in card ? card.question : ''
}

/** Said once by a screen reader when an answer is complete, not for every word and step. */
function announce(message: Message | undefined, isBusy: boolean): string {
  if (message?.role !== 'assistant') return ''
  if (isBusy) return 'Genie is working'
  const parts = [message.text, ...message.cards.map(describeCard)]
  return withRupeeSign(parts.filter(Boolean).join('. '))
}

export function Chat({ profile, usual, chat, cart, onConnect }: Props) {
  const [draft, setDraft] = useState('')
  const list = useRef<HTMLDivElement>(null)
  const isAtEnd = useRef(true)
  const input = useRef<HTMLInputElement>(null)
  const askIdAtStart = useRef<string | null>(null)
  const isBusyNow = useRef(false)
  const { messages, isBusy, unsentText, send } = chat
  const limits = cart ? describeLimits(cart.applied_diets, cart.applied_allergens, cart.max_total) : ''
  isBusyNow.current = isBusy

  // It is never sent again by itself, because that could add a dish twice.
  useEffect(() => setDraft((current) => current || unsentText), [unsentText])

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

  const scrollToEnd = useCallback(() => {
    const box = list.current
    if (box && isAtEnd.current) box.scrollTop = box.scrollHeight
  }, [])

  // A new message always comes into view. While it grows, someone reading above is left alone.
  const { clearProblem } = voice
  useEffect(() => {
    isAtEnd.current = true
    clearProblem()
  }, [messages.length, clearProblem])
  useEffect(scrollToEnd, [messages, scrollToEnd])

  // The voice bar and the phone keyboard make the list shorter, which would hide the last buttons.
  useEffect(() => {
    const observer = new ResizeObserver(scrollToEnd)
    observer.observe(list.current!)
    return () => observer.disconnect()
  }, [scrollToEnd])

  // A button that was just used is gone, so the keyboard would start again at the top of the page.
  useEffect(() => {
    if (document.activeElement !== document.body) return
    const isTouch = window.matchMedia('(pointer: coarse)').matches
    const target = isTouch ? list.current : input.current
    target?.focus({ preventScroll: true })
  }, [messages.length, isBusy, voice.stage])

  function noteScroll(): void {
    const box = list.current!
    isAtEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80
  }

  function reply(text: string): void {
    stopSpeaking()
    void send(text)
  }

  function submit(event: FormEvent): void {
    event.preventDefault()
    const text = draft.trim()
    if (!text || isBusy) return
    setDraft('')
    stopSpeaking()
    // A message that never reached Genie goes back into the box.
    void send(text).then((answer) => {
      if (answer?.error && answer.steps.length === 0) setDraft((current) => current || text)
    })
  }

  return (
    <main className="chat">
      {messages.length > 0 && <h1 className="sr-only">Chat with Genie</h1>}
      <p className="sr-only" role="status">
        {announce(messages.at(-1), isBusy)}
      </p>
      <div className="messages" ref={list} tabIndex={-1} onScroll={noteScroll}>
        {messages.length === 0 && isBusy && <p className="thinking">Loading your chat</p>}
        {messages.length === 0 && !isBusy && (
          <div className="opening">
            <h1>What do you feel like, {profile.name.split(' ')[0]}?</h1>
            <p>Say it your way: a dish, a price, a time. Or start with an idea for {nameMealTime()}.</p>
            <div className="chips">
              {listStarters(profile, usual).map((starter) => (
                <button key={starter} onClick={() => reply(starter)}>
                  {starter}
                </button>
              ))}
            </div>
            {limits && <p>Genie keeps to: {limits}</p>}
            <button className="link" onClick={onConnect}>
              Order from Claude or Cursor too
            </button>
          </div>
        )}
        {messages.map((message, position) => (
          <ChatMessage
            key={position}
            message={message}
            isLatest={position === messages.length - 1}
            isBusy={isBusy}
            canReply={voice.stage === 'idle'}
            cart={cart}
            onReply={reply}
          />
        ))}
      </div>
      <form className="composer" onSubmit={submit}>
        {voice.problem && (
          <p className="form-error" role="alert">
            {voice.problem}
          </p>
        )}
        {voice.stage === 'idle' ? (
          <>
            <input
              ref={input}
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
