import { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'
import { describeMicrophoneProblem, mustAskForMicrophone, openEar, type Ear } from './ear'
import { isAskedAgain } from './question'
import { ScriptContext } from './script'
import { loadClips, measureSpeech, playClip, Speech, type Reading } from './speech'
import type { Message } from './types'
import { hasPlacedOrder, type useChat } from './useChat'

const CHECK_EVERY_MS = 50
const PAUSE_AFTER_WORDS_MS = 900
// The words end with a full stop or a question mark, so this really is the end.
const PAUSE_AFTER_SENTENCE_MS = 400
// 'Yes... wait' must not place an order.
const PAUSE_AFTER_YES_MS = 800
// 'Two dosas and' is not finished, so the user gets longer to think.
const PAUSE_IN_SENTENCE_MS = 2000
const FINISHED = /[.?!।]\s*$/
const YES = /^\W*(yes|yeah|yep|ok|okay|sure|confirm|place|haan?|ji|theek|हाँ|हां|जी|ठीक|ओके)/iu
// In a loud room there is never silence, but the words stop.
const NO_NEW_WORDS_MS = 3500
// Words come within half a second, so whatever is still loud after this is only noise.
const LAST_WORDS_MS = 1200
const NOBODY_THERE_MS = 45_000
// After an order there is mostly nothing left to say.
const NOTHING_MORE_MS = 5000
// Someone who is just starting to speak gets longer, but a loud room cannot keep the call open.
const NOTHING_MORE_IN_NOISE_MS = 9000
const SPEAKING_NOW_MS = 400
// Higher while Genie speaks, because a little of its own voice comes back.
const LOWEST_INTERRUPTION_LEVEL = 0.03
const INTERRUPTION_MS = 250
const ECHO_FADES_MS = 400
const UNFINISHED = /(?:,|\b(?:and|or|with|without|for|the|a|an|to|under|but|aur|ya|ke|ka|ki|se|mein|lekin)|और|या|के|का|की|से|में|लेकिन)\s*$/i

export type CallStage = 'starting' | 'asking' | 'listening' | 'thinking' | 'speaking' | 'ended'
type EndReason = 'silence' | 'time' | 'lost' | 'ordered' | 'goodbye'

const END_NOTES: Record<EndReason, string> = {
  silence: 'I heard nothing for a while, so I ended the call.',
  time: 'A call lasts up to 5 minutes.',
  lost: 'The call was cut off.',
  ordered: 'Your order is placed, so I ended the call.',
  goodbye: 'Bye! You can call me any time.',
}

const TAP_NOTE = 'I could not read everything out. Please check it and tap the button.'

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

function findQuestions(answer: Message | null): string[] {
  return (answer?.cards ?? []).flatMap((card) => ('question' in card ? [card.question] : []))
}

function readOut(answer: Message | null): string {
  return [answer?.text ?? '', ...findQuestions(answer)].join(' ')
}

/** How long the user must be quiet before these words count as finished. */
function pauseAfter(words: string, hasQuestion: boolean): number {
  if (UNFINISHED.test(words)) return PAUSE_IN_SENTENCE_MS
  if (hasQuestion && YES.test(words)) return PAUSE_AFTER_YES_MS
  return FINISHED.test(words) ? PAUSE_AFTER_SENTENCE_MS : PAUSE_AFTER_WORDS_MS
}

/** A call: listen, let Genie act, read its answer aloud, and listen again. */
export function useCall(chat: ReturnType<typeof useChat>) {
  const [stage, setStage] = useState<CallStage>('starting')
  const [heard, setHeard] = useState('')
  const [note, setNote] = useState('')
  const [isMuted, setIsMuted] = useState(false)
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null)
  // Genie ended the call because everything is done.
  const [isDone, setIsDone] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const ear = useRef<Ear | null>(null)
  const muted = useRef(false)
  const stageNow = useRef<CallStage>('starting')
  // Set by a tap on a card or on Genie, and read by the loop below.
  const tapped = useRef<string | null>(null)
  const wantsToTalk = useRef(false)
  // Kept when the user calls again, because the question is still waiting.
  const isQuestionHeard = useRef(true)
  const lastSpoken = useRef<Message | null>(null)
  const script = useContext(ScriptContext)
  const scriptNow = useRef(script)
  scriptNow.current = script
  const newest = useRef(chat)
  newest.current = chat

  useEffect(() => {
    const control = new AbortController()
    const { signal } = control
    let wordsChangedAt = 0
    let endsAt = Infinity
    let endReason: EndReason | null = null
    let isClosed = false
    // The order is placed, and nothing was offered or asked since.
    let isAllDone = false
    let problem: unknown = null

    function show(next: CallStage): void {
      stageNow.current = next
      setStage(next)
    }

    /** Wait until the user has finished a sentence, tapped a card, or left. */
    async function listen(active: Ear): Promise<void> {
      const startedAt = performance.now()
      let aloneSince = startedAt
      while (!signal.aborted && tapped.current === null) {
        await sleep(CHECK_EVERY_MS)
        const now = performance.now()
        const { text, quietMs, isSettled } = active.hear()
        // Someone with a muted microphone is still there.
        if (muted.current) aloneSince = now
        // Counted without words, because no room is ever completely silent.
        const isSpeaking = !muted.current && quietMs < SPEAKING_NOW_MS
        const patienceMs = isSpeaking ? NOTHING_MORE_IN_NOISE_MS : NOTHING_MORE_MS
        if (now > endsAt) endReason = 'time'
        else if (!text && isAllDone && now - startedAt > patienceMs) endReason = 'ordered'
        else if (!text && now - aloneSince > NOBODY_THERE_MS) endReason = 'silence'
        if (endReason) return
        const hasQuestion = isQuestionHeard.current && newest.current.currentAskId() !== null
        const isFinished = isSettled && quietMs >= pauseAfter(text, hasQuestion)
        if (text && (isFinished || now - wordsChangedAt > NO_NEW_WORDS_MS)) return
      }
    }

    /** True when the user went on speaking after we took their sentence. */
    async function isGoingOn(active: Ear): Promise<boolean> {
      const givesUpAt = performance.now() + LAST_WORDS_MS
      while (!active.hear().isSettled && performance.now() < givesUpAt && !signal.aborted) await sleep(CHECK_EVERY_MS)
      return active.hear().text !== ''
    }

    /** Stops early when the user speaks or taps. */
    async function waitForSpeech(active: Ear, speech: Speech): Promise<Reading> {
      let isDone = false
      let loudMs = 0
      void speech.reading.then(() => {
        isDone = true
      })
      while (!isDone && !signal.aborted) {
        await sleep(CHECK_EVERY_MS)
        const { level, noise } = active.measure()
        const isLoud = !muted.current && level > Math.max(LOWEST_INTERRUPTION_LEVEL, noise * 5)
        loudMs = isLoud ? loudMs + CHECK_EVERY_MS : 0
        if (loudMs >= INTERRUPTION_MS || wantsToTalk.current || tapped.current !== null) speech.stop()
      }
      return speech.reading
    }

    async function run(): Promise<void> {
      const onWords = (text: string) => {
        wordsChangedAt = performance.now()
        if (text) setHeard(text)
      }
      loadClips(scriptNow.current)
      if (await mustAskForMicrophone()) show('asking')
      const active = await openEar('call', signal, {
        onWords,
        onConnected: (seconds) => {
          endsAt = performance.now() + (seconds - 5) * 1000
        },
        onLost: (error) => {
          if (error) problem = error
          else endReason ??= 'lost'
          control.abort()
        },
      })
      ear.current = active
      active.setMuted(muted.current)
      const timer = setInterval(() => {
        if (endsAt < Infinity) setSecondsLeft(Math.max(0, Math.round((endsAt - performance.now()) / 1000)))
      }, 1000)
      signal.addEventListener('abort', () => clearInterval(timer))
      let hasMoreToSay = false
      while (!signal.aborted && !endReason) {
        if (!hasMoreToSay) setHeard('')
        hasMoreToSay = false
        wantsToTalk.current = false
        show('listening')
        await listen(active)
        if (signal.aborted || endReason) break
        show('thinking')
        const tap = tapped.current
        tapped.current = null
        const message = (tap ?? (await active.finishSentence())).trim().slice(0, 500)
        // Still listening, because a short pause is not always the end.
        active.startSentence()
        if (!message || signal.aborted) continue
        // A yes only counts when the user heard the question, or tapped its button.
        const askId = !isQuestionHeard.current && tap === null ? null : newest.current.currentAskId()
        setNote('')
        const speech = new Speech()
        signal.addEventListener('abort', () => speech.stop())
        const answering = newest.current.send(message, { askId, speech })
        isQuestionHeard.current = false
        void answering.then((answer) => {
          // Nothing was sent, so no speech will come either.
          if (!answer || answer.error) speech.take({ type: 'spoken', is_whole: false })
        })
        await speech.isReady
        hasMoreToSay = await isGoingOn(active)
        if (hasMoreToSay) speech.stop()
        else {
          active.pauseSentence()
          show('speaking')
          speech.begin(async () => readOut(await answering))
        }
        const reading = await waitForSpeech(active, speech)
        const isInterrupted = reading === 'interrupted'
        if (isInterrupted && !hasMoreToSay) active.startSentence(true)
        const answer = await answering
        if (signal.aborted) break
        if (answer?.error) setNote(answer.error)
        const questions = findQuestions(answer)
        const isRepeated = !hasMoreToSay && isAskedAgain(lastSpoken.current, answer)
        isQuestionHeard.current = reading === 'whole' || speech.wasAlmostDone || isRepeated
        if (!hasMoreToSay) lastSpoken.current = answer
        if (reading === 'partly' && questions.length > 0) setNote(TAP_NOTE)
        if (answer?.isGoodbye && !hasMoreToSay) endReason ??= 'goodbye'
        if (answer && hasPlacedOrder(answer)) isAllDone = true
        else if (answer?.cards.some((card) => card.type !== 'order')) isAllDone = false
        if (isInterrupted) continue
        await sleep(ECHO_FADES_MS)
        active.startSentence()
      }
    }

    run()
      .then(() => (endReason === 'ordered' ? playClip('goodbye') : undefined))
      .catch((error) => {
        if (!signal.aborted) problem = error
      })
      .finally(() => {
        if (isClosed) return
        control.abort()
        ear.current = null
        if (problem) setNote(problem instanceof ApiError ? problem.message : describeMicrophoneProblem(problem))
        else if (endReason) setNote(END_NOTES[endReason])
        setIsDone(endReason === 'ordered' || endReason === 'goodbye')
        show('ended')
      })
    return () => {
      isClosed = true
      control.abort()
    }
  }, [attempt])

  const measure = useCallback(() => {
    if (stageNow.current === 'speaking') return measureSpeech()
    return muted.current ? 0 : (ear.current?.measure().level ?? 0)
  }, [])

  return {
    stage,
    heard,
    note,
    isMuted,
    secondsLeft,
    isDone,
    measure,
    reply: (text: string) => {
      tapped.current = text
    },
    interrupt: () => {
      wantsToTalk.current = true
    },
    switchMute: () => {
      muted.current = !muted.current
      ear.current?.setMuted(muted.current)
      setIsMuted(muted.current)
    },
    callAgain: () => {
      tapped.current = null
      setNote('')
      setIsDone(false)
      setSecondsLeft(null)
      setStage('starting')
      setAttempt((count) => count + 1)
    },
  }
}
