import { animate } from 'motion/react'
import { useEffect, useRef } from 'react'
import { isMotionReduced } from '../motion'

/** A number that runs to its new value. */
export function Count({ value, format = (number) => number.toLocaleString('en-IN') }: {
  value: number
  format?: (number: number) => string
}) {
  const text = useRef<HTMLSpanElement>(null)
  const shown = useRef(value)

  useEffect(() => {
    const write = (number: number) => {
      shown.current = number
      if (text.current) text.current.textContent = format(Math.round(number))
    }
    if (isMotionReduced()) {
      write(value)
      return
    }
    const running = animate(shown.current, value, { duration: 0.6, ease: [0.2, 0.8, 0.2, 1], onUpdate: write })
    return () => running.stop()
  }, [value, format])

  return (
    <span ref={text} className="tabular-nums">
      {format(Math.round(shown.current))}
    </span>
  )
}
