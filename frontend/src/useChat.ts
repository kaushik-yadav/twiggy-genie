import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, callApi, streamChat } from './api'
import type { Script } from './script'
import type { Speech } from './speech'
import type { Cart, ChatEvent, Message, Order } from './types'

const STORAGE_KEY = 'twiggy-chat'
const UNSENT_KEY = 'twiggy-unsent'
// The server keeps only this many, so a full chat no longer grows.
const MOST_SAVED_MESSAGES = 60

function emptyAnswer(): Message {
  return { role: 'assistant', text: '', cards: [], steps: [] }
}

/** Apply one server event to the answer being written. */
function applyEvent(answer: Message, event: ChatEvent): Message {
  switch (event.type) {
    case 'text':
      return { ...answer, text: answer.text + event.text }
    case 'step_start':
      return { ...answer, steps: [...answer.steps, event.step] }
    case 'step_end':
      return {
        ...answer,
        steps: answer.steps.map((step) => (step.id === event.step.id ? event.step : step)),
      }
    case 'card':
      return { ...answer, cards: [...answer.cards, event.card] }
    case 'goodbye':
      return { ...answer, isGoodbye: true }
    case 'error':
      return { ...answer, error: event.message }
    default:
      return answer
  }
}

interface SavedChat {
  messages: Partial<Message>[]
  is_answering: boolean
}

function readMessages(chat: SavedChat): Message[] {
  return chat.messages.map((message) => ({ ...emptyAnswer(), ...message }))
}

/** Genie keeps working when the page is closed, so wait for the saved answer. */
async function waitForAnswer(chatId: string): Promise<Message[]> {
  while (true) {
    const chat = await callApi<SavedChat>('GET', `/api/chat/${chatId}`)
    if (!chat.is_answering) return readMessages(chat)
    await new Promise((resolve) => setTimeout(resolve, 2000))
  }
}

/** Text sent just before a reload, unless the server already has it. Read only once. */
function takeUnsentText(saved: Message[]): string {
  const text = sessionStorage.getItem(UNSENT_KEY) ?? ''
  sessionStorage.removeItem(UNSENT_KEY)
  const lastSent = saved.filter((message) => message.role === 'user').at(-1)
  return lastSent?.text === text ? '' : text
}

/** An order that is only tracked does not count. */
export function hasPlacedOrder(answer: Message): boolean {
  return answer.steps.some((step) => step.tool === 'place_order' && step.ok) && answer.cards.some((card) => card.type === 'order')
}

/** The order this event has just placed. */
function findPlacedOrder(answer: Message, event: ChatEvent): Order | null {
  if (event.type !== 'card' || event.card.type !== 'order') return null
  return hasPlacedOrder(answer) ? event.card.order : null
}

interface SendOptions {
  askId?: string | null
  /** Reads the answer aloud, in a call. */
  speech?: Speech
}

/** The newest question on this page. The server ignores a yes to any other one. */
function findAskId(messages: Message[]): string | null {
  const cards = messages.flatMap((message) => message.cards)
  const askIds = cards.map((card) => ('question' in card ? card.ask_id : undefined))
  return askIds.filter(Boolean).at(-1) ?? null
}

export function useChat(
  onCart: (cart: Cart) => void,
  onCartChanged: () => void,
  onLoggedOut: () => void,
  script: Script,
) {
  const [messages, setMessages] = useState<Message[]>([])
  const [isBusy, setIsBusy] = useState(false)
  const [unsentText, setUnsentText] = useState('')
  const [placedOrder, setPlacedOrder] = useState<Order | null>(null)
  const chatId = useRef<string | null>(sessionStorage.getItem(STORAGE_KEY))
  const shown = useRef<Message[]>([])
  const isSending = useRef(false)
  shown.current = messages

  const startNew = useCallback(() => {
    chatId.current = null
    sessionStorage.removeItem(STORAGE_KEY)
    setMessages([])
  }, [])

  const loadSaved = useCallback(
    async (id: string): Promise<void> => {
      setIsBusy(true)
      try {
        const chat = await callApi<SavedChat>('GET', `/api/chat/${id}`)
        let saved = readMessages(chat)
        setMessages(chat.is_answering ? [...saved, emptyAnswer()] : saved)
        if (chat.is_answering) {
          saved = await waitForAnswer(id)
          setMessages(saved)
          onCartChanged()
        }
        // Checked last, because the message may have reached the server during the reload.
        const unsent = takeUnsentText(saved)
        if (unsent) setUnsentText(unsent)
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) startNew()
        else setMessages([{ ...emptyAnswer(), error: 'Your chat did not load. Reload the page to try again.' }])
      } finally {
        setIsBusy(false)
      }
    },
    [onCartChanged, startNew],
  )

  useEffect(() => {
    if (chatId.current) {
      loadSaved(chatId.current)
      return
    }
    const unsent = takeUnsentText([])
    if (unsent) setUnsentText(unsent)
  }, [loadSaved])

  /** After a broken stream, show the answer the server saved, if there is one. */
  const recover = useCallback(
    async (countBefore: number): Promise<boolean> => {
      if (!chatId.current) return false
      const saved = await waitForAnswer(chatId.current).catch(() => [])
      onCartChanged()
      // The message itself is saved at once, so only a second one is an answer.
      const wasSaved = saved.length > countBefore + 1 || saved.length === MOST_SAVED_MESSAGES
      if (wasSaved) setMessages(saved)
      return wasSaved
    },
    [onCartChanged],
  )

  const send = useCallback(
    async (text: string, options: SendOptions = {}): Promise<Message | null> => {
      if (isSending.current) return null
      isSending.current = true
      const before = shown.current
      const { askId = findAskId(before), speech } = options
      let answer = emptyAnswer()
      const show = () => setMessages((current) => [...current.slice(0, -1), answer])
      setIsBusy(true)
      setMessages((current) => [...current, { ...emptyAnswer(), role: 'user', text }, answer])
      sessionStorage.setItem(UNSENT_KEY, text)
      // The page drops old limits itself, so the ones it shows now were chosen for this chat.
      const body = {
        message: text,
        chat_id: chatId.current,
        ask_id: askId,
        keep_limits: true,
        script,
        is_call: speech !== undefined,
      }
      try {
        const takeEvent = (event: ChatEvent) => {
          if (event.type === 'clip' || event.type === 'sound' || event.type === 'spoken') {
            speech?.take(event)
            return
          }
          if (event.type === 'chat') {
            chatId.current = event.chat_id
            sessionStorage.setItem(STORAGE_KEY, event.chat_id)
            sessionStorage.removeItem(UNSENT_KEY)
          }
          if (event.type === 'cart') onCart(event.cart)
          answer = applyEvent(answer, event)
          show()
          const placed = findPlacedOrder(answer, event)
          if (placed) setPlacedOrder(placed)
        }
        await streamChat(body, takeEvent, speech?.signal)
      } catch (error) {
        if (error instanceof ApiError) sessionStorage.removeItem(UNSENT_KEY)
        if (error instanceof ApiError && error.status === 401) onLoggedOut()
        if (error instanceof ApiError && error.status === 404) startNew()
        const isBroken = !(error instanceof ApiError)
        if (isBroken && (await recover(before.length))) return null
        const lost = 'The connection was lost. Check Orders before you order again.'
        answer = { ...answer, error: isBroken ? lost : error.message }
        show()
      } finally {
        isSending.current = false
        setIsBusy(false)
      }
      return answer
    },
    [onCart, onLoggedOut, recover, script, startNew],
  )

  const currentAskId = useCallback(() => findAskId(shown.current), [])

  const forgetPlacedOrder = useCallback(() => setPlacedOrder(null), [])

  return { messages, isBusy, unsentText, chatId, placedOrder, forgetPlacedOrder, currentAskId, send, startNew }
}
