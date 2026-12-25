import { languageOf, withRupeeSign } from '../format'
import type { Cart, Message, Step } from '../types'
import { CardView } from './CardView'

function StepLine({ step }: { step: Step }) {
  const isRunning = step.ok === undefined
  const state = isRunning ? 'running' : step.ok ? 'done' : 'failed'
  return (
    <li className={`step ${state}`}>
      <span>{withRupeeSign(step.label)}</span>
      <code>{step.tool}</code>
      {!isRunning && <span className="step-time">{((step.milliseconds ?? 0) / 1000).toFixed(1)} s</span>}
      {step.error && <span className="step-error">{withRupeeSign(step.error)}</span>}
    </li>
  )
}

/** For example "search_restaurants ×2, add_to_cart". */
function nameTools(steps: Step[]): string {
  const names = [...new Set(steps.map((step) => step.tool))]
  const parts = names.map((name) => {
    const times = steps.filter((step) => step.tool === name).length
    return times > 1 ? `${name} ×${times}` : name
  })
  return parts.join(', ')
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
      <summary>
        What Genie did: <code>{nameTools(steps)}</code>
      </summary>
      {list}
    </details>
  )
}

interface Props {
  message: Message
  isLatest: boolean
  isBusy: boolean
  canReply: boolean
  cart: Cart | null
  onReply: (text: string) => void
}

export function ChatMessage({ message, isLatest, isBusy, canReply, cart, onReply }: Props) {
  if (message.role === 'user') {
    return (
      <p className="said" lang={languageOf(message.text)}>
        <span className="sr-only">You said: </span>
        {message.text}
      </p>
    )
  }
  const isWorking = isLatest && isBusy
  const isWaiting = isWorking && !message.text && message.steps.every((step) => step.ok !== undefined)
  return (
    <article className="answer">
      <span className="sr-only">Genie: </span>
      <StepTrace steps={message.steps} isWorking={isWorking} />
      {message.text && (
        <p className="answer-text" lang={languageOf(message.text)}>
          {withRupeeSign(message.text)}
        </p>
      )}
      {isWaiting && <p className="thinking">Genie is thinking</p>}
      {message.cards.map((card, position) => (
        <CardView
          key={position}
          card={card}
          cart={cart}
          isOpen={isLatest && !isBusy}
          canReply={isLatest && !isBusy && canReply}
          onReply={onReply}
        />
      ))}
      {message.error && (
        <p className="form-error" role="alert">
          {message.error}
        </p>
      )}
    </article>
  )
}
