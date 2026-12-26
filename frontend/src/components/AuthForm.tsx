import { ArrowLeft, Eye, EyeOff } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ALL_DISHES } from '../swarm'
import type { Address } from '../types'
import { AddressPicker } from './AddressPicker'
import { AvatarPicker, type Avatar } from './Face'
import type { Progress } from './Onboarding'
import { FoodFields, readFoodForm, type Fitting } from './ProfileFields'
import { Button, Field, INPUT_LOOK, Notice } from './ui'

interface Props {
  error: string
  isSending: boolean
  onEnter: (path: string, body: object) => void
  onSwitch: () => void
  /** Null while someone logs in. */
  onProgress: (progress: Progress | null) => void
}

const STEPS = ['you', 'address', 'food'] as const
const TITLES = { you: 'Create your account', address: 'Where should we deliver?', food: 'What should Genie know?' }

function StepBar({ position }: { position: number }) {
  return (
    <div className="mb-2 flex gap-1.5" role="img" aria-label={`Step ${position + 1} of ${STEPS.length}`}>
      {STEPS.map((name, number) => (
        <span key={name} className="h-1 flex-1 overflow-hidden rounded-full bg-line">
          <motion.span
            className="block h-full origin-left bg-text"
            initial={false}
            animate={{ scaleX: position >= number ? 1 : 0 }}
            transition={{ duration: 0.45 }}
          />
        </span>
      ))}
    </div>
  )
}

function PasswordField({ isNew }: { isNew: boolean }) {
  const [isShown, setIsShown] = useState(false)
  return (
    <Field label="Password" isRequired={isNew}>
      <span className="relative">
        <input
          name="password"
          type={isShown ? 'text' : 'password'}
          className={`${INPUT_LOOK} pr-12`}
          placeholder={isNew ? 'At least 8 characters' : undefined}
          autoComplete={isNew ? 'new-password' : 'current-password'}
          minLength={isNew ? 8 : undefined}
          maxLength={128}
          required
        />
        <button
          type="button"
          aria-label={isShown ? 'Hide password' : 'Show password'}
          className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-xl text-soft hover:text-text"
          onClick={() => setIsShown(!isShown)}
        >
          {isShown ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </span>
    </Field>
  )
}

/** Log in, or sign up in three short steps, so that none of them needs scrolling. */
export function AuthForm({ error, isSending, onEnter, onSwitch, onProgress }: Props) {
  const [isSignup, setIsSignup] = useState(false)
  const [position, setPosition] = useState(0)
  const [furthest, setFurthest] = useState(0)
  const [avatar, setAvatar] = useState<Avatar>('momo')
  const [address, setAddress] = useState<Address | null>(null)
  const [place, setPlace] = useState('')
  const [fitting, setFitting] = useState<Fitting>({ fitting: ALL_DISHES, dishes: [] })
  const [hint, setHint] = useState('')
  const form = useRef<HTMLFormElement>(null)
  const step = isSignup ? STEPS[position] : null
  const isLastStep = !isSignup || step === 'food'

  useEffect(() => {
    if (step === 'you') onProgress({ step, avatar })
    else if (step === 'address') onProgress({ step, place })
    else if (step === 'food') onProgress({ step, ...fitting })
    else onProgress(null)
  }, [step, avatar, place, fitting, onProgress])

  function goTo(next: number): void {
    setHint('')
    setPosition(next)
    setFurthest(Math.max(furthest, next))
  }

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    if (step === 'address' && !address) {
      setHint('Pick your address from the list, or type it yourself.')
      return
    }
    if (!isLastStep) {
      goTo(position + 1)
      return
    }
    const data = new FormData(event.currentTarget)
    const login = { email: data.get('email'), password: data.get('password') }
    const account = { ...login, name: data.get('name'), avatar, address, ...readFoodForm(data) }
    if (isSignup) onEnter('/api/auth/signup', account)
    else onEnter('/api/auth/login', login)
  }

  function switchForm(): void {
    setIsSignup(!isSignup)
    setPosition(0)
    setHint('')
    onSwitch()
    // The name field is only there after the next paint.
    requestAnimationFrame(() => form.current?.querySelector('input')?.focus())
  }

  const message = hint || error
  return (
    <div className="grid w-full max-w-md gap-5">
      <header className="grid gap-1">
        {isSignup && <StepBar position={position} />}
        <motion.h2
          key={step}
          className="text-[1.7rem] leading-tight font-semibold"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
        >
          {step ? TITLES[step] : 'Welcome back'}
        </motion.h2>
        {isSignup && step !== 'food' && (
          <p className="text-[0.95rem] text-soft">
            <span className="text-bad">*</span> Required
          </p>
        )}
      </header>
      <form ref={form} onSubmit={submit} className="grid gap-4">
        {/* The steps are hidden instead of removed, so going back keeps what was typed. */}
        <div hidden={position !== 0} className="grid gap-4">
          {isSignup && <AvatarPicker chosen={avatar} isLocked={isSending} onPick={setAvatar} />}
          {isSignup && (
            <Field label="Name" isRequired>
              <input name="name" className={INPUT_LOOK} autoComplete="name" maxLength={200} required />
            </Field>
          )}
          <Field label="Email" isRequired={isSignup}>
            <input name="email" type="email" className={INPUT_LOOK} autoComplete="email" required />
          </Field>
          <PasswordField isNew={isSignup} />
        </div>
        {isSignup && furthest >= 1 && (
          <fieldset hidden={step !== 'address'} disabled={step !== 'address'} className="min-w-0">
            <AddressPicker
              onPlace={setPlace}
              onChange={(chosen) => {
                setAddress(chosen)
                setHint('')
              }}
            />
          </fieldset>
        )}
        {isSignup && furthest >= 2 && (
          <div hidden={step !== 'food'} className="grid gap-4">
            <FoodFields onFitting={setFitting} />
          </div>
        )}
        {message && <Notice isBad>{message}</Notice>}
        <div className="flex gap-2">
          {position > 0 && (
            <Button aria-label="Back" onClick={() => goTo(position - 1)}>
              <ArrowLeft size={18} />
            </Button>
          )}
          <Button type="submit" look="solid" className="flex-1" disabled={isSending}>
            {!isLastStep ? 'Continue' : isSignup ? 'Create account' : 'Log in'}
          </Button>
        </div>
      </form>
      <p className="text-soft">
        {isSignup ? 'Already have an account?' : 'New to Twiggy?'}{' '}
        <button
          type="button"
          className="font-medium text-text underline underline-offset-4"
          disabled={isSending}
          onClick={switchForm}
        >
          {isSignup ? 'Log in' : 'Create an account'}
        </button>
      </p>
    </div>
  )
}
