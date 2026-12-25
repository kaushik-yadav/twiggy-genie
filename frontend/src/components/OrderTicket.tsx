import { rupees, STATUS_NAMES } from '../format'
import type { Order } from '../types'

function clockTime(moment: string): string {
  return new Date(moment).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

/** The ticket after ordering: what was ordered, and a stamp with its live status. */
export function OrderTicket({ order }: { order: Order }) {
  const isCancelled = order.status === 'CANCELLED'
  return (
    <div className="ticket">
      <h2>{order.restaurant_name}</h2>
      <p key={order.status} className={isCancelled ? 'status-stamp cancelled' : 'status-stamp'}>
        {STATUS_NAMES[order.status]}
      </p>
      <p className="ticket-address">
        Order {order.order_id}, to {order.delivery_address}
      </p>
      <ul className="ticket-lines ordered">
        {order.items.map((item) => (
          <li key={item.dish_id}>
            <span>
              {item.quantity} × {item.name}
            </span>
            <span className="ticket-price">{rupees(item.line_total)}</span>
          </li>
        ))}
      </ul>
      <p className="ticket-total">
        <span>Total</span>
        <span>{rupees(order.total)}</span>
      </p>
      {!isCancelled && (
        <ol className="stage-times">
          {order.timeline.map((stage) => (
            <li key={stage.stage} className={stage.reached ? 'reached' : ''}>
              <span>
                {STATUS_NAMES[stage.stage]}
                <span className="sr-only">{stage.reached ? ', done' : ', expected'}</span>
              </span>
              <span>{clockTime(stage.at)}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
