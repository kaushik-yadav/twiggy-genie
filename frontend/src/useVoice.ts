import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, writeDown } from './api'
import { preparePlayer, stopSpeaking } from './speech'

// People stop to think. Only a silence this long ends the message.
const QUIET_BEFORE_SENDING_MS = 3000
const QUIET_BEFORE_COUNTDOWN_MS = 1000
const NOTHING_HEARD_MS = 10_000
// A message can hold 500 letters, which is about this long.
const LONGEST_MS = 40_000
const CHECK_EVERY_MS = 100
// A cough or a click is shorter than this.
const SHORTEST_SPEECH_MS = 300
const LOWEST_SPEECH_LEVEL = 0.01
const LOWEST_NOISE_LEVEL = 0.002
const HIGHEST_NOISE_LEVEL = 0.015
const AUDIO_TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus']

type Stage = 'idle' | 'starting' | 'listening' | 'writing'

interface Recording {
  recorder: MediaRecorder
  stream: MediaStream
  context: AudioContext
  timer: number
  isCancelled: boolean
}

function stopMicrophone(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => track.stop())
}

function measureLevel(analyser: AnalyserNode, samples: Float32Array<ArrayBuffer>): number {
  analyser.getFloatTimeDomainData(samples)
  const total = samples.reduce((sum, sample) => sum + sample * sample, 0)
  return Math.sqrt(total / samples.length)
}

/** Tells speech from the noise of the room, which it keeps measuring. */
function createSpeechDetector() {
  let noise = HIGHEST_NOISE_LEVEL
  return (level: number): boolean => {
    // Falls at once in every gap between words, and rises slowly when the room gets louder.
    noise = Math.max(LOWEST_NOISE_LEVEL, Math.min(level, noise * 1.02, HIGHEST_NOISE_LEVEL))
    return level > Math.max(LOWEST_SPEECH_LEVEL, noise * 3)
  }
}

function describeProblem(error: unknown): string {
  if (error instanceof ApiError) return error.message
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError') return 'Allow the microphone in your browser to speak.'
  if (name === 'NotFoundError') return 'No microphone was found. You can still type.'
  return 'The microphone did not start. Try again, or type your message.'
}

export function useVoice(onHeard: (text: string) => void) {
  const [stage, setStage] = useState<Stage>('idle')
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null)
  const [level, setLevel] = useState(0)
  const [problem, setProblem] = useState('')
  const recording = useRef<Recording | null>(null)
  // Counts up on Cancel, so an answer that comes later is ignored.
  const attempt = useRef(0)
  const isSupported = 'MediaRecorder' in window && Boolean(navigator.mediaDevices)

  const end = useCallback((isCancelled: boolean) => {
    const active = recording.current
    if (!active) return
    recording.current = null
    active.isCancelled = isCancelled
    window.clearInterval(active.timer)
    active.recorder.stop()
    stopMicrophone(active.stream)
    void active.context.close()
    setSecondsLeft(null)
    setLevel(0)
    setStage(isCancelled ? 'idle' : 'writing')
  }, [])

  // Never leave the microphone on after the page is gone.
  const isGone = useRef(false)
  useEffect(() => {
    isGone.current = false
    return () => {
      isGone.current = true
      end(true)
    }
  }, [end])

  async function send(audio: Blob): Promise<void> {
    const mine = attempt.current
    const isOver = () => isGone.current || mine !== attempt.current
    try {
      const text = await writeDown(audio)
      if (isOver()) return
      if (text) onHeard(text)
      else setProblem('I did not hear any words. Try again.')
    } catch (error) {
      if (!isOver()) setProblem(describeProblem(error))
    } finally {
      if (!isOver()) setStage('idle')
    }
  }

  function watchForSilence(analyser: AnalyserNode): number {
    const samples = new Float32Array(analyser.fftSize)
    const isSpeech = createSpeechDetector()
    const startedAt = performance.now()
    let lastSpeechAt = startedAt
    let spokenMs = 0
    return window.setInterval(() => {
      const now = performance.now()
      const current = measureLevel(analyser, samples)
      setLevel(Math.min(1, current * 8))
      if (isSpeech(current)) {
        spokenMs += CHECK_EVERY_MS
        lastSpeechAt = now
      }
      const quietMs = now - lastSpeechAt
      const hasSpoken = spokenMs >= SHORTEST_SPEECH_MS
      if (!hasSpoken && now - startedAt > NOTHING_HEARD_MS) {
        end(true)
        setProblem('I did not hear anything. Check your microphone and try again.')
        return
      }
      if ((hasSpoken && quietMs > QUIET_BEFORE_SENDING_MS) || now - startedAt > LONGEST_MS) {
        end(false)
        return
      }
      const isPausing = hasSpoken && quietMs > QUIET_BEFORE_COUNTDOWN_MS
      setSecondsLeft(isPausing ? Math.ceil((QUIET_BEFORE_SENDING_MS - quietMs) / 1000) : null)
    }, CHECK_EVERY_MS)
  }

  async function start(): Promise<void> {
    stopSpeaking()
    preparePlayer()
    setProblem('')
    setStage('starting')
    attempt.current += 1
    const mine = attempt.current
    const isOver = () => isGone.current || mine !== attempt.current
    let stream: MediaStream | null = null
    try {
      const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      stream = await navigator.mediaDevices.getUserMedia({ audio })
      if (isOver()) {
        stopMicrophone(stream)
        return
      }
      const context = new AudioContext()
      const analyser = context.createAnalyser()
      context.createMediaStreamSource(stream).connect(analyser)
      const mimeType = AUDIO_TYPES.find((type) => MediaRecorder.isTypeSupported(type))
      const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 32_000 })
      const chunks: Blob[] = []
      const active: Recording = { recorder, stream, context, timer: 0, isCancelled: false }
      recorder.ondataavailable = (event) => chunks.push(event.data)
      recorder.onstop = () => {
        if (!active.isCancelled) void send(new Blob(chunks, { type: recorder.mimeType }))
      }
      recording.current = active
      recorder.start()
      active.timer = watchForSilence(analyser)
      setStage('listening')
    } catch (error) {
      stopMicrophone(stream)
      if (isOver()) return
      recording.current = null
      setStage('idle')
      setProblem(describeProblem(error))
    }
  }

  function cancel(): void {
    attempt.current += 1
    end(true)
    setStage('idle')
  }
  const clearProblem = useCallback(() => setProblem(''), [])

  return {
    isSupported,
    stage,
    secondsLeft,
    level,
    problem,
    start,
    finish: () => end(false),
    cancel,
    clearProblem,
  }
}
