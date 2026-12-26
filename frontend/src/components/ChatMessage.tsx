import { Check, ChevronDown, CircleX } from 'lucide-react'
import { motion } from 'motion/react'
import { useRef } from 'react'
import { languageOf, withRupeeSign } from '../format'
import { useWriter } from '../script'
import type { Cart, Message, Step } from '../types'
import { CardView } from './CardView'
import { Genie } from './Face'
import { SpokenText } from './SpokenText'
import { Notice } from './ui'

function StepLine({ step }: { step: Step }) {
  return (
    <li className="grid grid-cols-[auto_1fr_auto] items-baseline gap-x-2.5">
      {step.ok ? <Check size={15} className="translate-y-0.5" /> : <CircleX size={15} className="translate-y-0.5 text-bad" />}
      <span>
        {withRupeeSign(step.label)} <code className="font-sans text-soft">{step.tool}</code>
      </span>
      <span className="text-soft tabular-nums">{((step.milliseconds ?? 0) / 1000).toFixed(1)} s</span>
      {step.error && <span className="col-start-2 text-bad">{withRupeeSign(step.error)}</span>}
    </li>
  )
}

/** Every tool Genie used. Open for the newest answer, and folded away for older ones. */
function StepTrace({ steps, isOpen }: { steps: Step[]; isOpen: boolean }) {
  if (steps.length === 0) return null
  const count = steps.length === 1 ? '1 step' : `${steps.length} steps`
  return (
    <details open={isOpen} className="group text-[0.95rem]">
      <summary className="inline-flex min-h-8 list-none items-center gap-1.5 rounded-lg text-soft hover:text-text">
        What Genie did, {count}
        <ChevronDown size={15} className="transition-transform group-open:rotate-180" />
      </summary>
      <ol className="mt-1 grid gap-1.5 border-l border-line pl-3">
        {steps.map((step) => (
          <StepLine key={step.id} step={step} />
        ))}
      </ol>
    </details>
  )
}

/** One line for whatever Genie does right now, in place of a growing list. */
function WorkingLine({ steps }: { steps: Step[] }) {
  const running = steps.filter((step) => step.ok === undefined).at(-1)
  const label = running ? withRupeeSign(running.label) : steps.length > 0 ? 'Choosing what to say' : 'Reading your message'
  return (
    <div className="grid gap-3">
      <motion.p key={label} className="shimmer w-fit" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
        {label}
      </motion.p>
      {running?.tool.startsWith('search') && <SiftingDots />}
    </div>
  )
}

/** Dishes passing by while Genie looks through them. */
function SiftingDots() {
  return (
    <div className="grid w-fit grid-cols-[repeat(28,1fr)] gap-1.5" aria-hidden="true">
      {Array.from({ length: 84 }, (_, index) => (
        <span
          key={index}
          className="sifting size-1.5 rounded-full bg-text"
          style={{ animationDelay: `${(index % 28) * 45 + ((index * 37) % 11) * 40}ms` }}
        />
      ))}
    </div>
  )
}

interface Props {
  message: Message
  isLatest: boolean
  isBusy: boolean
  cart: Cart | null
  onReply: (text: string) => void
}

export function ChatMessage({ message, isLatest, isBusy, cart, onReply }: Props) {
  const write = useWriter()
  // Only an answer that was written while the page watched is played.
  const isLive = useRef(isLatest && isBusy).current
  if (message.role === 'user') {
    return (
      <motion.p
        className="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-lg bg-raised px-4 py-2.5"
        lang={languageOf(write(message.text))}
        initial={isLatest || isBusy ? { opacity: 0, y: 14 } : false}
        animate={{ opacity: 1, y: 0 }}
      >
        <span className="sr-only">You said: </span>
        {write(message.text)}
      </motion.p>
    )
  }
  const isWorking = isLatest && isBusy
  return (
    <article
      data-latest-offer={(isLatest && message.cards.some((card) => card.type === 'offer')) || undefined}
      className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3">
      <Genie mood={isWorking ? 'thinking' : 'calm'} className="size-8" />
      <div className="grid min-h-8 content-start gap-3 pt-0.5">
        <span className="sr-only">Genie: </span>
        {isWorking && !message.text && <WorkingLine steps={message.steps} />}
        {message.text && (
          <p className="leading-snug whitespace-pre-line" lang={languageOf(write(message.text))}>
            <SpokenText text={withRupeeSign(write(message.text)).replace(/\n{2,}/g, '\n')} isLive={isLive} />
          </p>
        )}
        {message.cards.map((card, position) => (
          <CardView
            key={position}
            card={card}
            cart={cart}
            isOpen={isLatest && !isBusy}
            canReply={isLatest && !isBusy}
            onReply={onReply}
          />
        ))}
        {message.error && <Notice isBad>{message.error}</Notice>}
        {!isWorking && <StepTrace steps={message.steps} isOpen={isLatest} />}
      </div>
    </article>
  )
}
