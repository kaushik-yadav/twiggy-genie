import { withRupeeSign } from '../format'
import type { Message, Step } from '../types'
import { CardView } from './CardView'

function StepLine({ step }: { step: Step }) {
  const isRunning = step.ok === undefined
  const state = isRunning ? 'running' : step.ok ? 'done' : 'failed'
  return (
    <li className={`step ${state}`}>
      <span>{step.label}</span>
      <code>{step.tool}</code>
      {!isRunning && <span className="step-time">{((step.milliseconds ?? 0) / 1000).toFixed(1)} s</span>}
      {step.error && <span className="step-error">{withRupeeSign(step.error)}</span>}
    </li>
  )
}

function StepTrace({ steps, isWorking }: { steps: Step[]; isWorking: boolean }) {
  if (steps.length === 0) return null
  const list = (
    <ol className="steps">
      {steps.map((step) => (
        <StepLine key={step.id} step={step} />
      ))}
    </ol>
  )
  if (isWorking) return list
  return (
    <details className="trace">
      <summary>{steps.length === 1 ? 'What Genie did: 1 step' : `What Genie did: ${steps.length} steps`}</summary>
      {list}
    </details>
  )
}

interface Props {
  message: Message
  isLatest: boolean
  isBusy: boolean
  canReply: boolean
  onReply: (text: string) => void
}

export function ChatMessage({ message, isLatest, isBusy, canReply, onReply }: Props) {
  if (message.role === 'user') return <p className="said">{message.text}</p>
  const isWorking = isLatest && isBusy
  const isWaiting = isWorking && !message.text && message.steps.every((step) => step.ok !== undefined)
  return (
    <article className="answer" aria-live={isLatest ? 'polite' : undefined}>
      <StepTrace steps={message.steps} isWorking={isWorking} />
      {message.text && <p className="answer-text">{withRupeeSign(message.text)}</p>}
      {isWaiting && <p className="thinking">Genie is thinking</p>}
      {message.cards.map((card, position) => (
        <CardView key={position} card={card} canReply={isLatest && !isBusy && canReply} onReply={onReply} />
      ))}
      {message.error && (
        <p className="form-error" role="alert">
          {message.error}
        </p>
      )}
    </article>
  )
}
