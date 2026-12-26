import { useEffect, useRef } from 'react'
import { Swarm } from '../swarm'

/** A coloured ring that starts at a place on the screen. */
export interface Wave {
  x: number
  y: number
  color: string
}

/** The living background, one dot for each dish. A changed burst number throws them apart. */
export function DotStage({ wave, burst = 0 }: { wave: Wave | null; burst?: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const swarm = useRef<Swarm | null>(null)

  useEffect(() => {
    swarm.current = new Swarm(canvas.current!)
    return () => swarm.current?.stop()
  }, [])

  useEffect(() => {
    if (wave) swarm.current?.wave(wave.x, wave.y, wave.color)
  }, [wave])

  useEffect(() => {
    if (burst > 0) swarm.current?.burst()
  }, [burst])

  return <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full text-text" />
}
