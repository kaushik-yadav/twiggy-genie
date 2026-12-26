import { isMotionReduced } from './motion'

export interface Flight {
  id: number
  dish: string
  from: DOMRect
  to: DOMRect
}

type Listener = (flight: Flight) => void
let listener: Listener | null = null
let count = 0

export function watchFlights(next: Listener | null): void {
  listener = next
}

/** Send a dish from its picture to the cart, wherever the cart is on this screen. */
export function flyToCart(dish: string, picture: Element | null): void {
  if (isMotionReduced() || !picture) return
  const page = document.querySelector('dialog[open]') ?? document
  const targets = [...page.querySelectorAll('[data-cart-target]')]
  const target = targets.find((element) => element.getClientRects().length > 0)
  // The bar with the cart comes up from the bottom only with the first dish.
  const to = target?.getBoundingClientRect() ?? new DOMRect(window.innerWidth / 2, window.innerHeight - 40)
  count += 1
  listener?.({ id: count, dish, from: picture.getBoundingClientRect(), to })
}
