import { useEffect, useRef, useState } from 'react'

/** Follow a value that may change many times a second, but show each one long enough to read. */
export function useSteady(value: string, shortestMs = 900): string {
  const [shown, setShown] = useState(value)
  const changedAt = useRef(performance.now())

  useEffect(() => {
    if (value === shown) return
    const waitMs = Math.max(0, changedAt.current + shortestMs - performance.now())
    const timer = setTimeout(() => {
      changedAt.current = performance.now()
      setShown(value)
    }, waitMs)
    return () => clearTimeout(timer)
  }, [value, shown, shortestMs])

  return shown
}
