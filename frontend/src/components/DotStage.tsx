import { useEffect, useRef } from 'react'
import { Swarm } from '../swarm'

/** The moving dots, one for each dish that still fits. A changed burst number throws them apart. */
export function DotStage({ matching, burst = 0 }: { matching: number; burst?: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const swarm = useRef<Swarm | null>(null)

  useEffect(() => {
    swarm.current = new Swarm(canvas.current!)
    return () => swarm.current?.stop()
  }, [])

  useEffect(() => swarm.current?.show(matching), [matching])

  useEffect(() => {
    if (burst > 0) swarm.current?.burst()
  }, [burst])

  return <canvas ref={canvas} aria-hidden="true" className="absolute inset-0 size-full text-text" />
}
