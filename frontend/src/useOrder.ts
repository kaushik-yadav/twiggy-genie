import { useEffect, useState } from 'react'
import type { Order } from './types'

export function isFinished(order: Order): boolean {
  return order.status === 'DELIVERED' || order.status === 'CANCELLED'
}

/** Follow an order live. The server pushes every change of status. */
export function useOrder(first: Order): Order {
  const [order, setOrder] = useState(first)

  useEffect(() => {
    if (isFinished(first)) return
    const source = new EventSource(`/api/orders/${first.order_id}/events`)
    source.onmessage = (event) => {
      const latest: Order = JSON.parse(event.data)
      setOrder(latest)
      if (isFinished(latest)) source.close()
    }
    return () => source.close()
  }, [first])

  return order
}
