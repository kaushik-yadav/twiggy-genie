import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from './api'
import { describeMicrophoneProblem, openEar, type Ear } from './ear'
import { loadClips, measureSpeech, playClip, speakAnswer, stopSpeaking, type Clip, type Reading } from './speech'
import { hasPlacedOrder, type useChat } from './useChat'

const CHECK_EVERY_MS = 50
const PAUSE_AFTER_WORDS_MS = 1100
// The words end with a full stop or a question mark, so this really is the end.
const PAUSE_AFTER_SENTENCE_MS = 750
// 'Two dosas and' is not finished, so the user gets longer to think.
const PAUSE_IN_SENTENCE_MS = 2400
const PAUSE_AFTER_NEW_WORDS_MS = 350
const FINISHED = /[.?!।]\s*$/
// In a loud room there is never silence, but the words stop.
const NO_NEW_WORDS_MS = 3500
const NOBODY_THERE_MS = 45_000
// After an order there is mostly nothing left to say.
const NOTHING_MORE_MS = 8000
const WAITING_CLIPS: Clip[] = ['oneSecond', 'oneMoment', 'justASecond']
const LOWEST_SPEECH_LEVEL = 0.01
// Higher while Genie speaks, because a little of its own voice comes back.
const LOWEST_INTERRUPTION_LEVEL = 0.03
const INTERRUPTION_MS = 250
const ECHO_FADES_MS = 400
const UNFINISHED = /(?:,|\b(?:and|or|with|without|for|the|a|an|to|under|but|aur|ya|ke|ka|ki|se|mein|lekin)|और|या|के|का|की|से|में|लेकिन)\s*$/i

export type CallStage = 'starting' | 'listening' | 'thinking' | 'speaking' | 'ended'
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
  const newest = useRef(chat)
  newest.current = chat

  useEffect(() => {
    const control = new AbortController()
    const { signal } = control
    let words = ''
    let wordsChangedAt = 0
    let endsAt = Infinity
    let endReason: EndReason | null = null
    let isClosed = false
    let hasOrdered = false
    let turns = 0

    function show(next: CallStage): void {
      stageNow.current = next
      setStage(next)
    }

    /** Wait until the user has finished a sentence, tapped a card, or left. */
    async function listen(active: Ear): Promise<void> {
      const startedAt = performance.now()
      let lastLoudAt = startedAt
      while (!signal.aborted && tapped.current === null) {
        await sleep(CHECK_EVERY_MS)
        const now = performance.now()
        const { level, noise } = active.measure()
        active.setGate(!muted.current)
        if (!muted.current && level > Math.max(LOWEST_SPEECH_LEVEL, noise * 3)) lastLoudAt = now
        if (muted.current && !words) lastLoudAt = now
        if (now > endsAt) endReason = 'time'
        else if (!words && hasOrdered && now - lastLoudAt > NOTHING_MORE_MS) endReason = 'ordered'
        else if (!words && now - lastLoudAt > NOBODY_THERE_MS) endReason = 'silence'
        if (endReason) return
        const pauseAfterWords = FINISHED.test(words) ? PAUSE_AFTER_SENTENCE_MS : PAUSE_AFTER_WORDS_MS
        const pause = UNFINISHED.test(words) ? PAUSE_IN_SENTENCE_MS : pauseAfterWords
        const isQuiet = now - lastLoudAt > pause && now - wordsChangedAt > PAUSE_AFTER_NEW_WORDS_MS
        if (words && (isQuiet || now - wordsChangedAt > NO_NEW_WORDS_MS)) return
      }
    }

    /** Stops early when the user speaks or taps. */
    async function speak(active: Ear, chatId: string, fallback: string): Promise<Reading> {
      let isDone = false
      let loudMs = 0
      const speaking = speakAnswer(chatId, fallback).finally(() => {
        isDone = true
      })
      while (!isDone && !signal.aborted) {
        await sleep(CHECK_EVERY_MS)
        const { level, noise } = active.measure()
        const isLoud = !muted.current && level > Math.max(LOWEST_INTERRUPTION_LEVEL, noise * 5)
        loudMs = isLoud ? loudMs + CHECK_EVERY_MS : 0
        if (loudMs >= INTERRUPTION_MS || wantsToTalk.current || tapped.current !== null) stopSpeaking()
      }
      return speaking
    }

    async function run(): Promise<void> {
      const onWords = (text: string) => {
        words = text
        wordsChangedAt = performance.now()
        setHeard(text)
      }
      loadClips()
      const active = await openEar('call', signal, onWords, () => {
        endReason ??= 'lost'
        control.abort()
      })
      ear.current = active
      endsAt = performance.now() + (active.secondsAllowed - 5) * 1000
      const timer = setInterval(() => {
        setSecondsLeft(Math.max(0, Math.round((endsAt - performance.now()) / 1000)))
      }, 1000)
      signal.addEventListener('abort', () => clearInterval(timer))
      while (!signal.aborted && !endReason) {
        words = ''
        setHeard('')
        wantsToTalk.current = false
        show('listening')
        await listen(active)
        if (signal.aborted || endReason) break
        show('thinking')
        const tap = tapped.current
        tapped.current = null
        if (tap !== null) active.dropSentence()
        const message = (tap ?? (await active.finishSentence(FINISHED.test(words)))).trim().slice(0, 500)
        if (!message || signal.aborted) continue
        // A yes only counts when the user heard the whole question, or tapped its button.
        const askId = !isQuestionHeard.current && tap === null ? null : newest.current.currentAskId()
        setNote('')
        // Heard at once, so the user knows that Genie is at work.
        let waiting = Promise.resolve()
        const onTaken = (isQuick: boolean) => {
          if (isQuick) return
          waiting = playClip(WAITING_CLIPS[turns++ % WAITING_CLIPS.length], signal)
        }
        const answer = await newest.current.send(message, { askId, isCall: true, onTaken })
        await waiting
        isQuestionHeard.current = false
        if (signal.aborted) break
        if (answer?.error) setNote(answer.error)
        const { current: chatId } = newest.current.chatId
        if (!answer || answer.error || !chatId) continue
        show('speaking')
        const questions = answer.cards.map((card) => ('question' in card ? card.question : ''))
        const reading = await speak(active, chatId, [answer.text, ...questions].join(' '))
        isQuestionHeard.current = reading === 'whole'
        if (reading === 'partly' && questions.some(Boolean)) setNote(TAP_NOTE)
        if (answer.isGoodbye) endReason ??= 'goodbye'
        hasOrdered = hasPlacedOrder(answer)
        if (reading !== 'interrupted') await sleep(ECHO_FADES_MS)
      }
    }

    run()
      .then(() => (endReason === 'ordered' ? playClip('goodbye', signal) : undefined))
      .catch((error) => {
        if (!isClosed && !signal.aborted) setNote(error instanceof ApiError ? error.message : describeMicrophoneProblem(error))
      })
      .finally(() => {
        if (isClosed) return
        control.abort()
        ear.current = null
        stopSpeaking()
        if (endReason) setNote(END_NOTES[endReason])
        setIsDone(endReason === 'ordered' || endReason === 'goodbye')
        show('ended')
      })
    return () => {
      isClosed = true
      control.abort()
      stopSpeaking()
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
