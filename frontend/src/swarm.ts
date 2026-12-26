import { isMotionReduced } from './motion'

export const ALL_DISHES = 3000
const LIGHT_STEPS = 8
const POINTER_REACH = 95

/** The same order on every visit, so the same dots go dark each time. */
function shuffle(count: number): Uint16Array {
  const ranks = Uint16Array.from({ length: count }, (_, index) => index)
  let seed = 7
  for (let index = count - 1; index > 0; index--) {
    seed = (seed * 16807) % 2147483647
    const other = seed % (index + 1)
    const kept = ranks[index]
    ranks[index] = ranks[other]
    ranks[other] = kept
  }
  return ranks
}

/** One dot for every dish on Twiggy. Each one is pulled to its place like a spring. */
export class Swarm {
  private brush: CanvasRenderingContext2D
  private ranks = shuffle(ALL_DISHES)
  private x = new Float32Array(ALL_DISHES)
  private y = new Float32Array(ALL_DISHES)
  private speedX = new Float32Array(ALL_DISHES)
  private speedY = new Float32Array(ALL_DISHES)
  private size = new Float32Array(ALL_DISHES)
  private light = new Float32Array(ALL_DISHES)
  private goalX = new Float32Array(ALL_DISHES)
  private goalY = new Float32Array(ALL_DISHES)
  private goalSize = new Float32Array(ALL_DISHES)
  private goalLight = new Float32Array(ALL_DISHES)
  private matching = ALL_DISHES
  private pointer = { x: -999, y: -999 }
  private frame = 0
  private width = 0
  private height = 0
  private isPlaced = false
  private sizes: ResizeObserver
  private themes: MutationObserver

  constructor(private canvas: HTMLCanvasElement) {
    this.brush = canvas.getContext('2d')!
    this.sizes = new ResizeObserver(() => this.resize())
    this.sizes.observe(canvas)
    this.themes = new MutationObserver(() => this.wake())
    this.themes.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    if (!isMotionReduced()) window.addEventListener('pointermove', this.followPointer)
  }

  stop(): void {
    cancelAnimationFrame(this.frame)
    this.sizes.disconnect()
    this.themes.disconnect()
    window.removeEventListener('pointermove', this.followPointer)
  }

  /** Light up as many dots as there are dishes that still fit. */
  show(matching: number): void {
    this.matching = matching
    this.arrange()
  }

  /** Throw every dot outwards. The springs bring them back. */
  burst(): void {
    if (isMotionReduced()) return
    for (let index = 0; index < ALL_DISHES; index++) {
      const angle = Math.random() * Math.PI * 2
      const force = 6 + Math.random() * 26
      this.speedX[index] += Math.cos(angle) * force
      this.speedY[index] += Math.sin(angle) * force
    }
    this.wake()
  }

  private followPointer = (event: PointerEvent): void => {
    const box = this.canvas.getBoundingClientRect()
    this.pointer = { x: event.clientX - box.left, y: event.clientY - box.top }
    this.wake()
  }

  private resize(): void {
    const { clientWidth, clientHeight } = this.canvas
    if (!clientWidth || !clientHeight) return
    const scale = Math.min(2, window.devicePixelRatio || 1)
    this.width = clientWidth
    this.height = clientHeight
    this.canvas.width = clientWidth * scale
    this.canvas.height = clientHeight * scale
    this.brush.setTransform(scale, 0, 0, scale, 0, 0)
    this.arrange()
  }

  private arrange(): void {
    if (!this.width) return
    this.arrangeField(this.matching)
    if (!this.isPlaced) this.jump()
    this.isPlaced = true
    this.wake()
  }

  private arrangeField(matching: number): void {
    const gap = Math.sqrt((this.width * this.height) / ALL_DISHES)
    const columns = Math.ceil(this.width / gap)
    // Few dots left means that each one matters more, so they grow.
    const growth = matching < 100 ? 2.9 : matching < 700 ? 2.1 : 1.5
    for (let index = 0; index < ALL_DISHES; index++) {
      const isLeft = this.ranks[index] < matching
      this.goalX[index] = ((index % columns) + 0.5) * gap
      this.goalY[index] = (Math.floor(index / columns) + 0.5) * gap
      this.goalSize[index] = isLeft ? growth : 0.9
      this.goalLight[index] = isLeft ? 0.9 : 0.16
    }
  }

  private jump(): void {
    this.x.set(this.goalX)
    this.y.set(this.goalY)
    this.size.set(this.goalSize)
    this.light.set(this.goalLight)
  }

  private wake(): void {
    if (!this.frame) this.frame = requestAnimationFrame(this.draw)
  }

  /** Move one dot a little. Returns how far it still has to go. */
  private move(index: number): number {
    // Some dots are quicker than others, so a shape builds up instead of sliding in.
    const pull = 0.014 + (index % 13) * 0.0016
    let forceX = (this.goalX[index] - this.x[index]) * pull
    let forceY = (this.goalY[index] - this.y[index]) * pull
    const awayX = this.x[index] - this.pointer.x
    const awayY = this.y[index] - this.pointer.y
    const away = Math.hypot(awayX, awayY)
    if (away < POINTER_REACH && away > 0.1) {
      const push = (1 - away / POINTER_REACH) * 1.1
      forceX += (awayX / away) * push
      forceY += (awayY / away) * push
    }
    this.speedX[index] = (this.speedX[index] + forceX) * 0.86
    this.speedY[index] = (this.speedY[index] + forceY) * 0.86
    this.x[index] += this.speedX[index]
    this.y[index] += this.speedY[index]
    this.size[index] += (this.goalSize[index] - this.size[index]) * 0.09
    this.light[index] += (this.goalLight[index] - this.light[index]) * 0.09
    const isFading = Math.abs(this.goalLight[index] - this.light[index]) > 0.01
    return Math.abs(this.speedX[index]) + Math.abs(this.speedY[index]) + (isFading ? 1 : 0)
  }

  private draw = (): void => {
    this.frame = 0
    if (isMotionReduced()) this.jump()
    let movement = 0
    const groups: number[][] = Array.from({ length: LIGHT_STEPS + 1 }, () => [])
    for (let index = 0; index < ALL_DISHES; index++) {
      if (!isMotionReduced()) movement = Math.max(movement, this.move(index))
      groups[Math.round(this.light[index] * LIGHT_STEPS)]?.push(index)
    }
    this.brush.clearRect(0, 0, this.width, this.height)
    this.brush.fillStyle = getComputedStyle(this.canvas).color
    groups.forEach((group, step) => {
      this.brush.globalAlpha = Math.max(0.05, step / LIGHT_STEPS)
      this.brush.beginPath()
      for (const index of group) {
        const radius = Math.max(0.3, this.size[index])
        this.brush.moveTo(this.x[index] + radius, this.y[index])
        this.brush.arc(this.x[index], this.y[index], radius, 0, Math.PI * 2)
      }
      this.brush.fill()
    })
    if (movement > 0.02) this.wake()
  }
}
