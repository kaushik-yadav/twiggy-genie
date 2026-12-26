import { useCallback, useMemo, useRef, useState } from 'react'
import { ApiError, callApi } from './api'
import type { Cart } from './types'

const WHOLE_CART = 'whole cart'

export interface NewLine {
  dish_id: string
  quantity: number
}

/** The cart holds another restaurant's dishes, so the user decides. */
interface ReplaceQuestion {
  lines: NewLine[]
  restaurant: string
}

interface Change {
  method: 'PUT' | 'DELETE'
  path: string
  body?: object
}

/** The cart with the changes that the server has not confirmed yet. */
function applyChanges(cart: Cart | null, wanted: Record<string, number>): Cart | null {
  if (!cart || Object.keys(wanted).length === 0) return cart
  const items = cart.items
    .map((item) => {
      const quantity = wanted[item.dish_id] ?? item.quantity
      return { ...item, quantity, line_total: quantity * item.unit_price }
    })
    .filter((item) => item.quantity > 0)
  return { ...cart, items, total: items.reduce((sum, item) => sum + item.line_total, 0) }
}

/** Show a change at once and save it behind the scenes. The server's cart always has the last word. */
export function useQuickCart(cart: Cart | null, onCart: (cart: Cart) => void, onFailed: () => void) {
  const [wanted, setWanted] = useState<Record<string, number>>({})
  const [error, setError] = useState('')
  const [adding, setAdding] = useState<string[]>([])
  const [question, setQuestion] = useState<ReplaceQuestion | null>(null)
  const waiting = useRef(new Map<string, Change>())
  const saving = useRef<Promise<boolean> | null>(null)

  const saveAll = useCallback(async (): Promise<boolean> => {
    let latest: Cart | null = null
    try {
      while (waiting.current.size > 0) {
        const [key, change] = [...waiting.current][0]
        waiting.current.delete(key)
        latest = await callApi<Cart>(change.method, change.path, change.body)
      }
      if (latest) onCart(latest)
      return true
    } catch (problem) {
      waiting.current.clear()
      setError(problem instanceof ApiError ? problem.message : 'The cart did not change. Try again.')
      onFailed()
      return false
    } finally {
      setWanted({})
      saving.current = null
    }
  }, [onCart, onFailed])

  const save = useCallback(
    (key: string, change: Change) => {
      setError('')
      // Only the newest amount of each dish is sent.
      waiting.current.set(key, change)
      saving.current ??= saveAll()
    },
    [saveAll],
  )

  const setQuantity = useCallback(
    (dishId: string, quantity: number) => {
      setWanted((current) => ({ ...current, [dishId]: quantity }))
      save(dishId, { method: 'PUT', path: `/api/cart/items/${dishId}`, body: { quantity } })
    },
    [save],
  )

  /** The server checks each dish and decides if it may join the cart. */
  const add = useCallback(
    async (lines: NewLine[], restaurant: string, replace = false): Promise<boolean> => {
      setError('')
      setQuestion(null)
      setAdding(lines.map((line) => line.dish_id))
      let latest: Cart | null = null
      try {
        // A dish that was just taken out must be gone on the server first.
        await saving.current
        for (const [position, line] of lines.entries()) {
          const body = { ...line, replace_cart: replace && position === 0 }
          latest = await callApi<Cart>('POST', '/api/cart/items', body)
        }
        return true
      } catch (problem) {
        const isOther = problem instanceof ApiError && problem.code === 'DIFFERENT_RESTAURANT'
        if (isOther) setQuestion({ lines, restaurant })
        else setError(problem instanceof ApiError ? problem.message : 'The dish was not added. Try again.')
        return false
      } finally {
        if (latest) onCart(latest)
        setAdding([])
      }
    },
    [onCart],
  )

  const empty = useCallback(() => {
    const dishIds = cart?.items.map((item) => item.dish_id) ?? []
    setWanted(Object.fromEntries(dishIds.map((dishId) => [dishId, 0])))
    waiting.current.clear()
    save(WHOLE_CART, { method: 'DELETE', path: '/api/cart/items' })
  }, [cart, save])

  /** Resolves when everything is saved. False when something was not. */
  const settle = useCallback(() => saving.current ?? Promise.resolve(true), [])

  const shown = useMemo(() => applyChanges(cart, wanted), [cart, wanted])
  const forgetError = useCallback(() => setError(''), [])
  const answerQuestion = useCallback(
    (isYes: boolean) => {
      setQuestion(null)
      if (isYes && question) void add(question.lines, question.restaurant, true)
    },
    [add, question],
  )

  return { shown, error, forgetError, adding, add, question, answerQuestion, setQuantity, empty, settle }
}
