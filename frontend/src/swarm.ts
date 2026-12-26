import { isMotionReduced } from './motion'

export const ALL_DISHES = 3000
const STAMP_SIZE = 24
const POINTER_REACH = 130
const WAVE_SPEED = 0.62
const WAVE_WIDTH = 70

/** One round dot in a colour. Copying it is much quicker than drawing 3,000 circles. */
function makeStamp(color: string): HTMLCanvasElement {
  const stamp = document.createElement('canvas')
  stamp.width = STAMP_SIZE
  stamp.height = STAMP_SIZE
  const brush = stamp.getContext('2d')!
  brush.fillStyle = color
  brush.arc(STAMP_SIZE / 2, STAMP_SIZE / 2, STAMP_SIZE / 2, 0, Math.PI * 2)
  brush.fill()
  return stamp
}

/** Math.hypot is several times slower, and this runs for every dot in every frame. */
function measure(x: number, y: number): number {
  return Math.sqrt(x * x + y * y)
}

interface Wave {
  x: number
  y: number
  start: number
  tone: number
}

/** One dot for every dish on Twiggy. They breathe, make way for the pointer and carry coloured waves. */
export class Swarm {
  private brush: CanvasRenderingContext2D
  private x = new Float32Array(ALL_DISHES)
  private y = new Float32Array(ALL_DISHES)
  private speedX = new Float32Array(ALL_DISHES)
  private speedY = new Float32Array(ALL_DISHES)
  private homeX = new Float32Array(ALL_DISHES)
  private homeY = new Float32Array(ALL_DISHES)
  /** How much of its colour a dot shows, from 0 to 1. */
  private heat = new Float32Array(ALL_DISHES)
  private tone = new Uint8Array(ALL_DISHES)
  private tones = ['#f5cd79']
  private stamps = this.tones.map(makeStamp)
  private plainStamp: HTMLCanvasElement
  private latestTone = 0
  private waves: Wave[] = []
  private pointer = { x: -999, y: -999 }
  private frame = 0
  private width = 0
  private height = 0
  private isPlaced = false
  private sizes: ResizeObserver
  private themes: MutationObserver

  constructor(private canvas: HTMLCanvasElement) {
    this.brush = canvas.getContext('2d')!
    this.plainStamp = makeStamp(getComputedStyle(canvas).color)
    this.sizes = new ResizeObserver(() => this.resize())
    this.sizes.observe(canvas)
    this.themes = new MutationObserver(() => {
      this.plainStamp = makeStamp(getComputedStyle(canvas).color)
      this.wake()
    })
    this.themes.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    if (isMotionReduced()) return
    window.addEventListener('pointermove', this.followPointer)
    window.addEventListener('pointerdown', this.startWave)
  }

  stop(): void {
    cancelAnimationFrame(this.frame)
    this.sizes.disconnect()
    this.themes.disconnect()
    window.removeEventListener('pointermove', this.followPointer)
    window.removeEventListener('pointerdown', this.startWave)
  }

  /** Send a ring of colour outwards from a place on the screen. */
  wave(screenX: number, screenY: number, color?: string): void {
    if (isMotionReduced()) return
    if (color) this.latestTone = this.findTone(color)
    const { x, y } = this.locate(screenX, screenY)
    this.waves.push({ x, y, start: performance.now(), tone: this.latestTone })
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
  }

  private findTone(color: string): number {
    const known = this.tones.indexOf(color)
    if (known >= 0) return known
    this.tones.push(color)
    this.stamps.push(makeStamp(color))
    return this.tones.length - 1
  }

  private locate(screenX: number, screenY: number): { x: number; y: number } {
    const box = this.canvas.getBoundingClientRect()
    return { x: screenX - box.left, y: screenY - box.top }
  }

  private followPointer = (event: PointerEvent): void => {
    this.pointer = this.locate(event.clientX, event.clientY)
  }

  private startWave = (event: PointerEvent): void => {
    const { x, y } = this.locate(event.clientX, event.clientY)
    const isInside = x >= 0 && y >= 0 && x <= this.width && y <= this.height
    if (isInside) this.wave(event.clientX, event.clientY)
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
    this.wake()
  }

  private arrange(): void {
    const gap = Math.sqrt((this.width * this.height) / ALL_DISHES)
    const columns = Math.ceil(this.width / gap)
    for (let index = 0; index < ALL_DISHES; index++) {
      this.homeX[index] = ((index % columns) + 0.5) * gap
      this.homeY[index] = (Math.floor(index / columns) + 0.5) * gap
    }
    if (this.isPlaced && !isMotionReduced()) return
    this.x.set(this.homeX)
    this.y.set(this.homeY)
    this.isPlaced = true
  }

  private wake(): void {
    if (!this.frame) this.frame = requestAnimationFrame(this.draw)
  }

  /** Push a dot away from a point, and give it colour. */
  private push(index: number, fromX: number, fromY: number, strength: number, tone: number): void {
    const awayX = this.x[index] - fromX
    const awayY = this.y[index] - fromY
    const away = measure(awayX, awayY) || 1
    this.speedX[index] += (awayX / away) * strength
    this.speedY[index] += (awayY / away) * strength
    if (strength < this.heat[index]) return
    this.heat[index] = Math.min(1, strength)
    this.tone[index] = tone
  }

  private move(index: number, now: number): void {
    // Some dots are quicker than others, so a shape builds up instead of sliding in.
    const pull = 0.014 + (index % 13) * 0.0016
    this.heat[index] *= 0.955
    const fromPointer = measure(this.x[index] - this.pointer.x, this.y[index] - this.pointer.y)
    if (fromPointer < POINTER_REACH) {
      this.push(index, this.pointer.x, this.pointer.y, 1 - fromPointer / POINTER_REACH, this.latestTone)
    }
    for (const wave of this.waves) {
      const radius = (now - wave.start) * WAVE_SPEED
      const fromEdge = Math.abs(measure(this.homeX[index] - wave.x, this.homeY[index] - wave.y) - radius)
      if (fromEdge < WAVE_WIDTH) this.push(index, wave.x, wave.y, (1 - fromEdge / WAVE_WIDTH) * 0.9, wave.tone)
    }
    this.speedX[index] = (this.speedX[index] + (this.homeX[index] - this.x[index]) * pull) * 0.86
    this.speedY[index] = (this.speedY[index] + (this.homeY[index] - this.y[index]) * pull) * 0.86
    this.x[index] += this.speedX[index]
    this.y[index] += this.speedY[index]
  }

  /** Slow swells that cross the field, from 0 to 1. */
  private swell(index: number, now: number): number {
    const across = Math.sin(this.homeX[index] * 0.011 + this.homeY[index] * 0.006 + now * 0.0009)
    const down = Math.sin(this.homeY[index] * 0.013 - this.homeX[index] * 0.004 + now * 0.0006)
    return (across + down + 2) / 4
  }

  private draw = (now: number): void => {
    this.frame = 0
    const isStill = isMotionReduced()
    const reach = measure(this.width, this.height) + WAVE_WIDTH
    this.waves = this.waves.filter((wave) => (now - wave.start) * WAVE_SPEED < reach)
    this.brush.clearRect(0, 0, this.width, this.height)
    for (let index = 0; index < ALL_DISHES; index++) {
      if (!isStill) this.move(index, now)
      this.stampDot(index, now)
    }
    if (!isStill) this.wake()
  }

  private stampDot(index: number, now: number): void {
    const heat = this.heat[index]
    const swell = this.swell(index, now)
    const isColored = heat > 0.06
    const stamp = isColored ? this.stamps[this.tone[index]] : this.plainStamp
    const radius = 0.8 + swell * 1.1 + heat * 2.4
    this.brush.globalAlpha = isColored ? 0.35 + heat * 0.65 : 0.12 + swell * 0.5
    this.brush.drawImage(stamp, this.x[index] - radius, this.y[index] - radius, radius * 2, radius * 2)
  }
}
