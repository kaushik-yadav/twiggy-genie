import { useAnimationFrame } from 'motion/react'
import { useRef } from 'react'

const BARS = 5

/** Small bars that follow the voice, so the user sees that the microphone works. */
export function SoundBars({ measure, isMoving }: { measure: () => number; isMoving: boolean }) {
  const box = useRef<HTMLSpanElement>(null)
  const levels = useRef<number[]>(Array(BARS).fill(0))

  useAnimationFrame(() => {
    const level = isMoving ? Math.min(1, measure() * 9) : 0
    levels.current = levels.current.map((old, bar) => {
      const wanted = level * (1 - Math.abs(bar - 2) * 0.22)
      return old + (wanted - old) * (0.2 + bar * 0.05)
    })
    levels.current.forEach((height, bar) => {
      const line = box.current?.children[bar] as HTMLElement | undefined
      if (line) line.style.transform = `scaleY(${0.18 + height * 0.82})`
    })
  })

  return (
    <span ref={box} aria-hidden="true" className="flex h-6 items-center gap-[3px]">
      {levels.current.map((_, bar) => (
        <span key={bar} className="h-full w-[3px] rounded-full bg-text" />
      ))}
    </span>
  )
}
