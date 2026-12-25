import { useEffect, useState } from 'react'
import type { Order } from './types'

export function isFinished(order: Order): boolean {
  return order.status === 'DELIVERED' || order.status === 'CANCELLED'
}

interface Followed {
  order: Order
  source: EventSource
  listeners: Set<(order: Order) => void>
}

// The chat and the ticket show the same order, so they share one connection.
const followed = new Map<string, Followed>()

function startFollowing(first: Order): Followed {
  const source = new EventSource(`/api/orders/${first.order_id}/events`)
  const entry: Followed = { order: first, source, listeners: new Set() }
  source.onmessage = (event) => {
    entry.order = JSON.parse(event.data)
    entry.listeners.forEach((listener) => listener(entry.order))
    if (isFinished(entry.order)) source.close()
  }
  followed.set(first.order_id, entry)
  return entry
}

function follow(first: Order, listener: (order: Order) => void): () => void {
  const entry = followed.get(first.order_id) ?? startFollowing(first)
  entry.listeners.add(listener)
  listener(entry.order)
  return () => {
    entry.listeners.delete(listener)
    if (entry.listeners.size > 0) return
    entry.source.close()
    followed.delete(first.order_id)
  }
}

/** Follow an order live. The server pushes every change of status. */
export function useOrder<Shown extends Order | null>(first: Shown): Shown {
  const [latest, setLatest] = useState<Order | null>(first)

  useEffect(() => {
    setLatest(first)
    if (!first || isFinished(first)) return
    return follow(first, setLatest)
  }, [first])

  // Until the effect has run, the state still holds the order shown before.
  return latest?.order_id === first?.order_id ? (latest as Shown) : first
}
