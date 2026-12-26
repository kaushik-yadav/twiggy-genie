import { Minus, Plus, X } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { rupees } from '../format'

const STEP = 50
const FIRST_AMOUNT = 300
const LONGEST_NUMBER = 6
const PRESSING_PAUSE_MS = 600

interface Props {
  id?: string
  name?: string
  amount: number | null
  isLocked?: boolean
  emptyText: string
  /** Called when the amount is final, so not for every digit or press. */
  onDone?: (amount: number | null) => void
}

const BUTTON_LOOK =
  'grid size-9 shrink-0 place-items-center rounded-full transition hover:bg-raised active:scale-90 disabled:pointer-events-none disabled:opacity-35'

/** An amount in rupees: type it, or go up and down in steps of 50. */
export function MoneyField({ id, name, amount, isLocked = false, emptyText, onDone }: Props) {
  const [text, setText] = useState(amount === null ? '' : String(amount))
  const timer = useRef<number | undefined>(undefined)
  const value = text ? Number(text) : null

  // The saved amount can change elsewhere, for example when Genie sets a limit.
  useEffect(() => {
    if (timer.current === undefined) setText(amount === null ? '' : String(amount))
  }, [amount])
  useEffect(() => () => window.clearTimeout(timer.current), [])

  function finish(next: number | null): void {
    window.clearTimeout(timer.current)
    timer.current = undefined
    if (next === 0) setText('')
    onDone?.(next || null)
  }

  function change(next: number | null): void {
    setText(next === null ? '' : String(next))
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => finish(next), PRESSING_PAUSE_MS)
  }

  function step(direction: 1 | -1): void {
    if (value === null) change(FIRST_AMOUNT)
    else change(Math.max(STEP, value + direction * STEP))
  }

  function useKeys(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === 'Enter' && onDone) finish(value)
    else if (event.key === 'ArrowUp') step(1)
    else if (event.key === 'ArrowDown') step(-1)
    else return
    event.preventDefault()
  }

  return (
    <div
      className={`flex min-h-11 items-center gap-1 rounded-full border border-control bg-page px-1 transition focus-within:border-text ${isLocked ? 'opacity-60' : 'hover:border-soft'}`}
    >
      <button
        type="button"
        aria-label={`${rupees(STEP)} less`}
        className={BUTTON_LOOK}
        disabled={isLocked || value === null || value <= STEP}
        onClick={() => step(-1)}
      >
        <Minus size={15} />
      </button>
      <span className="flex min-w-0 flex-1 items-center justify-center font-medium">
        {value !== null && <span aria-hidden="true">₹</span>}
        <input
          id={id}
          name={name}
          inputMode="numeric"
          autoComplete="off"
          placeholder={emptyText}
          className={`min-w-0 bg-transparent py-1.5 font-medium outline-none placeholder:font-normal placeholder:text-soft ${value === null ? 'w-full text-center' : ''}`}
          style={value === null ? undefined : { width: `${text.length + 0.5}ch` }}
          disabled={isLocked}
          value={text}
          onChange={(event) => setText(event.target.value.replace(/\D/g, '').slice(0, LONGEST_NUMBER))}
          onBlur={() => finish(value)}
          onKeyDown={useKeys}
        />
      </span>
      {value !== null && (
        <button
          type="button"
          aria-label={emptyText}
          title={emptyText}
          className={`${BUTTON_LOOK} text-soft`}
          disabled={isLocked}
          onClick={() => change(null)}
        >
          <X size={15} />
        </button>
      )}
      <button
        type="button"
        aria-label={`${rupees(STEP)} more`}
        className={BUTTON_LOOK}
        disabled={isLocked}
        onClick={() => step(1)}
      >
        <Plus size={15} />
      </button>
    </div>
  )
}
