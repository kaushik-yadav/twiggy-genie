import { useReducedMotion } from 'motion/react'
import { useEffect, useRef } from 'react'
import type { CallStage } from '../useCall'

const RAYS = 96
const SIZE = 340
const INNER = 104
const LONGEST_RAY = 58

/** Rays around Genie. A voice enters at the top and runs down both sides. */
export function VoiceRing({ stage, measure }: { stage: CallStage; measure: () => number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const isCalm = useReducedMotion()

  useEffect(() => {
    const board = canvas.current!
    const pen = board.getContext('2d')!
    const sharpness = Math.min(2, window.devicePixelRatio)
    board.width = SIZE * sharpness
    board.height = SIZE * sharpness
    pen.scale(sharpness, sharpness)
    pen.lineCap = 'round'
    pen.lineWidth = 2.5
    const history: number[] = Array(RAYS / 2 + 1).fill(0)
    let frame = 0
    let smooth = 0

    function draw(time: number): void {
      const wanted = Math.min(1, measure() * (stage === 'speaking' ? 5 : 8))
      smooth += (wanted - smooth) * 0.35
      history.unshift(smooth)
      history.pop()
      pen.clearRect(0, 0, SIZE, SIZE)
      pen.strokeStyle = getComputedStyle(board).color
      for (let ray = 0; ray < RAYS; ray++) {
        const fromTop = Math.min(ray, RAYS - ray)
        const wave = (Math.sin(ray * 0.39 + time / 700) + 1) / 2
        const voice = isCalm ? smooth * 0.5 : history[fromTop] * (0.65 + 0.35 * Math.sin(ray * 2.4) ** 2)
        const height = stage === 'thinking' && !isCalm ? wave * 0.3 : voice
        const angle = (ray / RAYS) * Math.PI * 2 - Math.PI / 2
        const end = INNER + 3 + height * LONGEST_RAY
        pen.globalAlpha = 0.25 + Math.min(0.75, height * 1.4)
        pen.beginPath()
        pen.moveTo(SIZE / 2 + Math.cos(angle) * INNER, SIZE / 2 + Math.sin(angle) * INNER)
        pen.lineTo(SIZE / 2 + Math.cos(angle) * end, SIZE / 2 + Math.sin(angle) * end)
        pen.stroke()
      }
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [stage, measure, isCalm])

  return <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full text-text" />
}
