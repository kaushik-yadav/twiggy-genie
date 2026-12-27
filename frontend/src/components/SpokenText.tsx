import { useRef } from 'react'

const WORD_MS = 45
const LONGEST_WAIT_MS = 1200

/** Words come in one after the other while Genie answers. A saved answer is just there. */
export function SpokenText({ text, isLive }: { text: string; isLive: boolean }) {
  // Kept for each word, because a new delay would play its animation again.
  const delays = useRef<number[]>([])
  if (!isLive) return text

  const parts = text.split(/(\s+)/)
  const start = delays.current.length
  return parts.map((part, position) => {
    delays.current[position] ??= Math.min(LONGEST_WAIT_MS, ((position - start) / 2) * WORD_MS)
    if (!part.trim()) return part
    return (
      <span key={position} className="word" style={{ animationDelay: `${delays.current[position]}ms` }}>
        {part}
      </span>
    )
  })
}
