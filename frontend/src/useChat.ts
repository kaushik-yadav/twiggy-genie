import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, callApi, streamChat } from './api'
import { STATUS_NAMES } from './format'
import type { Card, Cart, ChatEvent, Message } from './types'

const STORAGE_KEY = 'twiggy-chat'
// The server keeps only this many, so a full chat no longer grows.
const MOST_SAVED_MESSAGES = 60

function describeCard(card: Card): string {
  switch (card.type) {
    case 'question':
      return card.choices.join(', ')
    case 'offer':
      return card.dishes
        .map((dish, index) => `Number ${index + 1}: ${dish.name}, ${dish.price} rupees.`)
        .join(' ')
    case 'preview': {
      const items = card.cart.items.map((item) => `${item.quantity} ${item.name}`).join(', ')
      return `${items}, from ${card.cart.restaurant_name}. ${card.question}`
    }
    case 'action':
      return card.question
    case 'order':
      return `Status: ${STATUS_NAMES[card.order.status]}.`
  }
}

/** The answer as speech, with what the cards show. */
function readAloud(answer: Message): string {
  const parts = [answer.text, answer.error, ...answer.cards.map(describeCard)]
  return parts.filter(Boolean).join(' ').replace(/(?:Rs |₹)([\d,]*\d)/g, '$1 rupees')
}

function emptyAnswer(): Message {
  return { role: 'assistant', text: '', cards: [], steps: [] }
}

/** Apply one server event to the answer being written. */
function applyEvent(answer: Message, event: ChatEvent): Message {
  switch (event.type) {
    case 'text':
      return { ...answer, text: answer.text + event.text }
    case 'text_reset':
      return { ...answer, text: event.text }
    case 'step_start':
      return { ...answer, steps: [...answer.steps, event.step] }
    case 'step_end':
      return {
        ...answer,
        steps: answer.steps.map((step) => (step.id === event.step.id ? event.step : step)),
      }
    case 'card':
      return { ...answer, cards: [...answer.cards, event.card] }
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
) {
  const [messages, setMessages] = useState<Message[]>([])
  const [isBusy, setIsBusy] = useState(false)
  const chatId = useRef<string | null>(sessionStorage.getItem(STORAGE_KEY))
  const shown = useRef<Message[]>([])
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
        setMessages(chat.is_answering ? [...readMessages(chat), emptyAnswer()] : readMessages(chat))
        if (chat.is_answering) {
          setMessages(await waitForAnswer(id))
          onCartChanged()
        }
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
    if (chatId.current) loadSaved(chatId.current)
  }, [loadSaved])

  /** After a broken stream, show the answer the server saved, if there is one. */
  const recover = useCallback(
    async (countBefore: number): Promise<boolean> => {
      if (!chatId.current) return false
      const saved = await waitForAnswer(chatId.current).catch(() => [])
      onCartChanged()
      const wasSaved = saved.length > countBefore || saved.length === MOST_SAVED_MESSAGES
      if (wasSaved) setMessages(saved)
      return wasSaved
    },
    [onCartChanged],
  )

  const send = useCallback(
    async (text: string): Promise<string> => {
      const before = shown.current
      let answer = emptyAnswer()
      const show = () => setMessages((current) => [...current.slice(0, -1), answer])
      setIsBusy(true)
      setMessages((current) => [...current, { ...emptyAnswer(), role: 'user', text }, answer])
      const body = { message: text, chat_id: chatId.current, ask_id: findAskId(before) }
      try {
        await streamChat(body, (event) => {
          if (event.type === 'chat') {
            chatId.current = event.chat_id
            sessionStorage.setItem(STORAGE_KEY, event.chat_id)
          }
          if (event.type === 'cart') onCart(event.cart)
          answer = applyEvent(answer, event)
          show()
        })
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) onLoggedOut()
        if (error instanceof ApiError && error.status === 404) startNew()
        const isBroken = !(error instanceof ApiError)
        if (isBroken && (await recover(before.length))) return ''
        const lost = 'The connection was lost. Check Past orders before you order again.'
        answer = { ...answer, error: isBroken ? lost : error.message }
        show()
      } finally {
        setIsBusy(false)
      }
      return readAloud(answer)
    },
    [onCart, onLoggedOut, recover, startNew],
  )

  return { messages, isBusy, send, startNew }
}
