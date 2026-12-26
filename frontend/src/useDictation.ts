import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'
import { describeMicrophoneProblem, mustAskForMicrophone, openEar, type Ear } from './ear'

const NOTHING_HEARD_MS = 9000
const LONGEST_MESSAGE = 500

export type DictationStage = 'idle' | 'starting' | 'asking' | 'listening' | 'paused' | 'finishing'

/** Types what the user says into the message box. It never sends anything by itself. */
export function useDictation(write: (spoken: string) => string, onDraft: (text: string) => void) {
  const [stage, setStage] = useState<DictationStage>('idle')
  const [problem, setProblem] = useState('')
  const ear = useRef<Ear | null>(null)
  const control = useRef<AbortController | null>(null)
  // What was in the box before this sentence, so speaking adds to it.
  const textBefore = useRef('')
  const isHeard = useRef(false)

  const join = useCallback(
    (spoken: string) => [textBefore.current, write(spoken)].filter(Boolean).join(' ').slice(0, LONGEST_MESSAGE),
    [write],
  )
  const joinNow = useRef(join)
  joinNow.current = join

  const stop = useCallback(() => {
    control.current?.abort()
    ear.current = null
    setStage('idle')
  }, [])

  // Never leave the microphone on after the page is gone.
  useEffect(() => stop, [stop])

  async function start(draft: string): Promise<void> {
    setProblem('')
    setStage('starting')
    textBefore.current = draft.trim()
    isHeard.current = false
    const mine = new AbortController()
    control.current = mine
    const showWords = (spoken: string) => {
      if (mine.signal.aborted) return
      isHeard.current ||= Boolean(spoken)
      setProblem('')
      if (spoken) onDraft(joinNow.current(spoken))
    }
    const later = (action: () => void, milliseconds: number) => {
      const timer = setTimeout(action, milliseconds)
      mine.signal.addEventListener('abort', () => clearTimeout(timer))
    }
    const fail = (error: unknown) => {
      if (mine.signal.aborted) return
      stop()
      if (error) setProblem(error instanceof ApiError ? error.message : describeMicrophoneProblem(error))
    }
    try {
      if (await mustAskForMicrophone()) setStage('asking')
      ear.current = await openEar('dictation', mine.signal, {
        onWords: showWords,
        // The text stays in the box when the time is up.
        onConnected: (seconds) => later(() => void finish(), (seconds - 4) * 1000),
        onLost: fail,
      })
      setStage('listening')
      later(() => {
        if (!isHeard.current) setProblem('I do not hear anything yet. Check your microphone.')
      }, NOTHING_HEARD_MS)
    } catch (error) {
      fail(error)
    }
  }

  /** Get the last words and keep the text in the box, where it can be changed. */
  async function endSentence(): Promise<string> {
    const active = ear.current
    if (!active) return textBefore.current
    const text = join(await active.finishSentence())
    textBefore.current = text
    onDraft(text)
    return text
  }

  async function pause(): Promise<void> {
    setStage('finishing')
    await endSentence()
    if (ear.current) setStage('paused')
  }

  function resume(draft: string): void {
    textBefore.current = draft.trim()
    ear.current?.startSentence()
    setStage('listening')
  }

  async function finish(): Promise<string> {
    setStage('finishing')
    const text = await endSentence()
    stop()
    return text
  }

  const measure = useCallback(() => ear.current?.measure().level ?? 0, [])
  const clearProblem = useCallback(() => setProblem(''), [])
  return { stage, problem, start, pause, resume, finish, stop, measure, clearProblem }
}
