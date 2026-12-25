import { useEffect, useRef } from 'react'

const DISHES = 3000
// Where the last dot stands, as a part of the width and height. The ticket opens from it.
const LAST_DOT = { x: 0.8, y: 0.5 }

interface Dot {
  x: number
  y: number
  light: number
}

/** Shuffles the dots into the order in which they go dark, the same on every visit. */
function rankDots(): number[] {
  const ranks = Array.from({ length: DISHES }, (_, index) => index)
  let seed = 7
  for (let index = DISHES - 1; index > 0; index--) {
    seed = (seed * 16807) % 2147483647
    const other = seed % (index + 1)
    const kept = ranks[index]
    ranks[index] = ranks[other]
    ranks[other] = kept
  }
  return ranks
}

function placeDots(width: number, height: number): { dots: Dot[]; last: number } {
  const gap = Math.sqrt((width * height) / DISHES)
  const columns = Math.ceil(width / gap)
  const dots = Array.from({ length: DISHES }, (_, index) => ({
    x: ((index % columns) + 0.5) * gap,
    y: (Math.floor(index / columns) + 0.5) * gap,
    light: 0,
  }))
  return { dots, last: Math.floor((LAST_DOT.y * height) / gap) * columns + Math.floor((LAST_DOT.x * width) / gap) }
}

/** One dot for every dish on Twiggy. The ones that no longer fit the wish go dark. */
export function DishField({ matching }: { matching: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const goal = useRef(matching)
  const wake = useRef<() => void>(() => undefined)
  goal.current = matching

  useEffect(() => wake.current(), [matching])

  useEffect(() => {
    const surface = canvas.current!
    const brush = surface.getContext('2d')!
    const isStill = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const ranks = rankDots()
    const pointer = { x: -999, y: -999 }
    let field = placeDots(1, 1)
    let frame = 0

    function draw(): void {
      const color = getComputedStyle(surface).color
      const scale = window.devicePixelRatio || 1
      brush.setTransform(scale, 0, 0, scale, 0, 0)
      brush.clearRect(0, 0, surface.width, surface.height)
      brush.fillStyle = color
      let isMoving = false
      field.dots.forEach((dot, index) => {
        const isLeft = index === field.last || ranks[index] < goal.current - 1
        const wanted = isLeft ? 1 : 0
        dot.light += isStill ? wanted - dot.light : (wanted - dot.light) * 0.07
        if (Math.abs(wanted - dot.light) > 0.01) isMoving = true
        const away = Math.hypot(dot.x - pointer.x, dot.y - pointer.y)
        const near = Math.max(0, 1 - away / 130)
        // Few dots left means each one matters more, so they grow.
        const growth = goal.current < 100 ? 2.6 : goal.current < 700 ? 1.6 : 1
        const radius = 1 + dot.light * growth * 0.75 + near * 1.6
        brush.globalAlpha = Math.min(1, 0.13 + dot.light * 0.72 + near * 0.35)
        brush.beginPath()
        brush.arc(dot.x, dot.y, radius, 0, Math.PI * 2)
        brush.fill()
      })
      frame = isMoving && !isStill ? requestAnimationFrame(draw) : 0
    }

    function redraw(): void {
      if (!frame) frame = requestAnimationFrame(draw)
    }

    function resize(): void {
      const { width, height } = surface.getBoundingClientRect()
      const scale = window.devicePixelRatio || 1
      surface.width = width * scale
      surface.height = height * scale
      field = placeDots(width, height)
      redraw()
    }

    function follow(event: PointerEvent): void {
      const box = surface.getBoundingClientRect()
      pointer.x = event.clientX - box.left
      pointer.y = event.clientY - box.top
      redraw()
    }

    wake.current = redraw
    const sizes = new ResizeObserver(resize)
    const theme = new MutationObserver(redraw)
    sizes.observe(surface)
    theme.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    if (!isStill) window.addEventListener('pointermove', follow)
    return () => {
      cancelAnimationFrame(frame)
      sizes.disconnect()
      theme.disconnect()
      window.removeEventListener('pointermove', follow)
    }
  }, [])

  return <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full text-text" />
}
