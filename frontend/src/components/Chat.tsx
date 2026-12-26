import { motion } from 'motion/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { rupees, withRupeeSign } from '../format'
import { listStarters, nameMealTime } from '../starters'
import type { Card, Cart, Message, Profile, UsualOrder } from '../types'
import type { useChat } from '../useChat'
import { warmUpEar } from '../ear'
import { useWriter, type Script } from '../script'
import { morph } from '../motion'
import { preparePlayer } from '../speech'
import { useDictation } from '../useDictation'
import { CallScreen } from './CallScreen'
import { ChatMessage } from './ChatMessage'
import { Composer } from './Composer'
import { Genie } from './Face'
import { DeliverTo } from './DeliverTo'
import { FoodArt } from './FoodArt'
import { OrderMoment } from './OrderMoment'

interface Props {
  profile: Profile
  usual: UsualOrder | null
  chat: ReturnType<typeof useChat>
  cart: Cart | null
  onScript: (script: Script) => void
  onProfile: (profile: Profile) => void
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

export function Chat({ profile, usual, chat, cart, onScript, onProfile }: Props) {
  const [draft, setDraft] = useState('')
  const [isCalling, setIsCalling] = useState(false)
  const list = useRef<HTMLDivElement>(null)
  const isAtEnd = useRef(true)
  const input = useRef<HTMLTextAreaElement>(null)
  const { messages, isBusy, unsentText, send, placedOrder, forgetPlacedOrder } = chat
  const dictation = useDictation(useWriter(), setDraft)

  useEffect(() => {
    const timer = setTimeout(() => void warmUpEar(), 1500)
    return () => clearTimeout(timer)
  }, [])

  // It is never sent again by itself, because that could add a dish twice.
  useEffect(() => setDraft((current) => current || unsentText), [unsentText])

  const scrollToEnd = useCallback(() => {
    const box = list.current
    if (!box || !isAtEnd.current) return
    box.scrollTop = box.scrollHeight
    // Dishes to choose from are read from the first one, so a long list starts at the top.
    const offer = box.querySelector<HTMLElement>('[data-latest-offer]')
    if (offer) box.scrollTop = Math.min(box.scrollTop, offer.offsetTop - 16)
  }, [])

  // A new message always comes into view. While it grows, someone reading above is left alone.
  const { clearProblem } = dictation
  useEffect(() => {
    isAtEnd.current = true
    clearProblem()
  }, [messages.length, clearProblem])
  useEffect(scrollToEnd, [messages, scrollToEnd])

  // A taller message box and the phone keyboard make the list shorter, which would hide the last buttons.
  useEffect(() => {
    const observer = new ResizeObserver(scrollToEnd)
    observer.observe(list.current!)
    // Buttons and cards that appear later make the content taller.
    observer.observe(list.current!.firstElementChild!)
    return () => observer.disconnect()
  }, [scrollToEnd])

  // A button that was just used is gone, so the keyboard would start again at the top of the page.
  useEffect(() => {
    if (document.activeElement !== document.body) return
    const isTouch = window.matchMedia('(pointer: coarse)').matches
    const target = isTouch ? list.current : input.current
    target?.focus({ preventScroll: true })
  }, [messages.length, isBusy, dictation.stage])

  function noteScroll(): void {
    const box = list.current!
    isAtEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80
  }

  function reply(text: string): void {
    dictation.stop()
    void send(text)
  }

  async function sendDraft(): Promise<void> {
    if (isBusy || dictation.stage === 'starting' || dictation.stage === 'finishing') return
    const isListening = dictation.stage === 'listening'
    // Sent in the middle of speaking, so the last words come first.
    const text = (isListening ? await dictation.finish() : draft).trim()
    dictation.stop()
    if (!text) return
    setDraft('')
    const answer = await send(text)
    // A message that never reached Genie goes back into the box.
    if (answer?.error && answer.steps.length === 0) setDraft((current) => current || text)
  }

  function startCall(): void {
    // Browsers only allow sound that starts with a tap.
    preparePlayer()
    setIsCalling(true)
  }

  // A call has its own screen, which already shows the order.
  useEffect(() => {
    if (isCalling && placedOrder) forgetPlacedOrder()
  }, [isCalling, placedOrder, forgetPlacedOrder])

  const isOpening = messages.length === 0 && !isBusy
  return (
    <main className="flex min-h-0 min-w-0 flex-col">
      <DeliverTo profile={profile} onProfile={onProfile} />
      {messages.length > 0 && <h1 className="sr-only">Chat with Genie</h1>}
      <p className="sr-only" role="status">
        {announce(messages.at(-1), isBusy)}
      </p>
      <div
        ref={list}
        tabIndex={-1}
        className={`relative overflow-y-auto outline-none ${isOpening ? 'mt-auto' : 'flex-1'}`}
        onScroll={noteScroll}
      >
        <div className="mx-auto grid max-w-3xl gap-7 px-4 py-6">
          {messages.length === 0 && isBusy && <p className="shimmer w-fit">Loading your chat</p>}
          {isOpening && (
            <div className="grid justify-items-center gap-4 text-center">
              <motion.div
                initial={{ scale: 0.4, rotate: -20 }}
                animate={{ scale: 1, rotate: 0 }}
                transition={{ type: 'spring', stiffness: 220, damping: 13 }}
              >
                <Genie className="size-20" isTravelling />
              </motion.div>
              <h1 className="text-[clamp(1.9rem,4.5vw,2.75rem)] leading-tight font-semibold tracking-tight">
                What do you feel like, {profile.name.split(' ')[0]}?
              </h1>
              <p className="text-soft">Say it your way: a dish, a price, a time.</p>
            </div>
          )}
          {messages.map((message, position) => (
            <ChatMessage
              key={position}
              message={message}
              isLatest={position === messages.length - 1}
              isBusy={isBusy}
              cart={cart}
              onReply={reply}
            />
          ))}
        </div>
      </div>
      <div className={`mx-auto w-full max-w-3xl px-4 pb-4 ${isOpening ? 'mb-auto' : ''}`}>
        <Composer
          draft={draft}
          isBusy={isBusy}
          dictation={dictation}
          input={input}
          onDraft={setDraft}
          onSend={sendDraft}
          onCall={startCall}
          onScript={onScript}
        />
        {isOpening && (
          <section aria-label={`Ideas for ${nameMealTime()}`} className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-[repeat(auto-fit,minmax(9.5rem,1fr))]">
            {listStarters(profile, usual).map(({ text, dish }, position) => (
              <motion.button
                key={text}
                type="button"
                className="group grid content-start gap-2 rounded-3xl border border-line bg-panel p-3.5 text-left leading-snug transition-colors hover:border-text"
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                whileHover={{ y: -4 }}
                whileTap={{ scale: 0.97 }}
                transition={{ delay: 0.1 + position * 0.06, type: 'spring', stiffness: 300, damping: 24 }}
                onClick={() => reply(text)}
              >
                <FoodArt dish={dish} className="size-16 rounded-2xl" />
                {text}
              </motion.button>
            ))}
          </section>
        )}
      </div>
      {placedOrder && !isCalling && (
        <OrderMoment
          order={placedOrder}
          name={profile.name}
          onDone={() => morph(forgetPlacedOrder)}
        />
      )}
      {isCalling && (
        <CallScreen chat={chat} cart={cart} onScript={onScript} onClose={() => setIsCalling(false)} />
      )}
    </main>
  )
}
