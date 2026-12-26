import { flushSync } from 'react-dom'

export function isMotionReduced(): boolean {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** Change the page and let the browser glide from the old state to the new one. */
export function morph(change: () => void): void {
  if (!document.startViewTransition || isMotionReduced()) {
    change()
    return
  }
  document.startViewTransition(() => flushSync(change))
}
