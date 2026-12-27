import { Mic, MicOff, Phone, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { languageOf, withRupeeSign } from '../format'
import { useWriter, type Script } from '../script'
import type { Cart, Message } from '../types'
import { useCall, type CallStage } from '../useCall'
import type { useChat } from '../useChat'
import { useSteady } from '../useSteady'
import { CardView } from './CardView'
import { Genie, type Mood } from './Face'
import { ScriptSwitch } from './ScriptSwitch'
import { Button, Notice } from './ui'
import { VoiceRing } from './VoiceRing'

interface Props {
  chat: ReturnType<typeof useChat>
  cart: Cart | null
  onScript: (script: Script) => void
  onClose: () => void
}

// Long enough to read why the call is over.
const CLOSES_AFTER_MS = 2000

const MOODS: Record<CallStage, Mood> = {
  starting: 'calm',
  asking: 'calm',
  listening: 'listening',
  thinking: 'thinking',
  speaking: 'talking',
  ended: 'calm',
}

function describeStage(stage: CallStage, isMuted: boolean, answer: Message | undefined): string {
  if (stage === 'starting') return ''
  if (stage === 'asking') return 'Allow the microphone, then speak'
  if (stage === 'speaking') return 'Speak or tap Genie to interrupt'
  if (stage === 'ended') return 'Call ended'
  if (stage === 'listening') return isMuted ? 'Your microphone is off' : 'Listening'
  return withRupeeSign(answer?.steps.at(-1)?.label ?? 'Thinking')
}

function formatTime(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

/** A live call with Genie. It uses the same chat, so every rule and card stays the same. */
export function CallScreen({ chat, cart, onScript, onClose }: Props) {
  const call = useCall(chat)
  const write = useWriter()
  const dialog = useRef<HTMLDialogElement>(null)
  const { stage, isMuted } = call
  const isOver = stage === 'ended'
  const answers = chat.messages.filter((message) => message.role === 'assistant')
  const answer = answers.at(-1)
  const said = chat.messages.filter((message) => message.role === 'user').at(-1)
  const words = stage === 'listening' ? call.heard : stage === 'thinking' ? (call.heard || said?.text) : answer?.text
  // The last card stays until the next one comes, or everything would jump with each message.
  const isWaiting = stage === 'thinking' && !answer?.cards.length
  const cards = (isWaiting ? answers.at(-2)?.cards : answer?.cards) ?? []
  const status = useSteady(describeStage(stage, isMuted, answer), 500)

  useEffect(() => {
    if (!isOver || !call.isDone) return
    const timer = setTimeout(() => dialog.current?.close(), CLOSES_AFTER_MS)
    return () => clearTimeout(timer)
  }, [isOver, call.isDone])

  useEffect(() => {
    dialog.current?.showModal()
    // A phone that goes to sleep would end the call.
    const lock = navigator.wakeLock?.request('screen').catch(() => null)
    return () => void lock?.then((held) => held?.release())
  }, [])

  return (
    <dialog
      ref={dialog}
      aria-label="Call with Genie"
      className="m-0 h-dvh max-h-none w-screen max-w-none bg-page text-text"
      onClose={onClose}
    >
      <div className="grid h-full grid-rows-[auto_minmax(0,1fr)_auto]">
        <header className="flex items-center justify-between gap-3 px-5 py-4">
          <p className="tabular-nums text-soft">
            {call.secondsLeft === null || isOver ? 'Up to 5 minutes' : `${formatTime(call.secondsLeft)} left`}
          </p>
          <ScriptSwitch onScript={onScript} />
        </header>
        <div
          className={`mx-auto grid min-h-0 w-full max-w-6xl items-center gap-x-12 gap-y-4 px-5 ${cards.length > 0 ? 'max-lg:grid-rows-[auto_minmax(0,1fr)] lg:grid-cols-2' : 'content-center'}`}
        >
          <div className="grid justify-items-center gap-3 text-center">
            <motion.button
              type="button"
              aria-label={stage === 'speaking' ? 'Interrupt Genie' : 'Genie'}
              disabled={stage !== 'speaking'}
              onClick={call.interrupt}
              className={`relative grid place-items-center rounded-full ${cards.length > 0 ? 'size-40 lg:size-80' : 'size-64 lg:size-80'}`}
              initial={{ scale: 0.6, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ type: 'spring', stiffness: 160, damping: 16 }}
            >
              <VoiceRing stage={stage} measure={call.measure} />
              <Genie mood={MOODS[stage]} className="size-[38%]" />
            </motion.button>
            <p className={stage === 'thinking' || stage === 'asking' ? 'shimmer' : 'text-soft'}>
              {status}
            </p>
            <p
              lang={languageOf(write(words ?? ''))}
              className="line-clamp-4 min-h-[1.3em] max-w-xl text-[clamp(1.25rem,2.4vw,1.75rem)] leading-tight font-medium whitespace-pre-line"
            >
              {withRupeeSign(write(words ?? ''))}
            </p>
            {call.note && <Notice isBad={!isOver}>{call.note}</Notice>}
          </div>
          {cards.length > 0 && (
            <div
              className={`grid max-h-full gap-3 self-center overflow-y-auto py-2 transition-opacity duration-500 max-lg:self-start ${isWaiting ? 'opacity-50' : ''}`}
            >
              {cards.map((card, position) => (
                <CardView
                  key={position}
                  card={card}
                  cart={cart}
                  isOpen={!chat.isBusy}
                  canReply={!chat.isBusy && !isOver && !isWaiting}
                  onReply={call.reply}
                />
              ))}
            </div>
          )}
        </div>
        <footer className="flex justify-center gap-3 px-5 py-5">
          {isOver ? (
            <Button className="!rounded-full" onClick={call.callAgain}>
              <Phone size={18} />
              Call again
            </Button>
          ) : (
            <Button className="!rounded-full" aria-pressed={isMuted} onClick={call.switchMute}>
              {isMuted ? <MicOff size={18} /> : <Mic size={18} />}
              {isMuted ? 'Turn microphone on' : 'Mute'}
            </Button>
          )}
          <Button look="solid" className="!rounded-full" onClick={() => dialog.current?.close()}>
            <X size={18} />
            {isOver ? 'Back to the chat' : 'End call'}
          </Button>
        </footer>
      </div>
    </dialog>
  )
}
