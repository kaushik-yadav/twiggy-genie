import { ArrowLeft, Eye, EyeOff } from 'lucide-react'
import { motion } from 'motion/react'
import { useRef, useState, type FormEvent } from 'react'
import { AvatarPicker, type Avatar } from './Face'
import { ProfileFields, readProfileForm } from './ProfileFields'
import { Button, Field, INPUT_LOOK, Notice } from './ui'

interface Props {
  error: string
  isSending: boolean
  onEnter: (path: string, body: object) => void
  onSwitch: () => void
}

/** Log in, or sign up in two short steps, so that neither needs scrolling. */
export function AuthForm({ error, isSending, onEnter, onSwitch }: Props) {
  const [isSignup, setIsSignup] = useState(false)
  const [step, setStep] = useState(1)
  const [avatar, setAvatar] = useState<Avatar>('momo')
  const [isPasswordShown, setIsPasswordShown] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const isLastStep = !isSignup || step === 2

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    if (!isLastStep) {
      setStep(2)
      return
    }
    const data = new FormData(event.currentTarget)
    const login = { email: data.get('email'), password: data.get('password') }
    if (isSignup) onEnter('/api/auth/signup', { ...login, avatar, ...readProfileForm(data) })
    else onEnter('/api/auth/login', login)
  }

  function switchForm(): void {
    setIsSignup(!isSignup)
    setStep(1)
    onSwitch()
    form.current?.querySelector('input')?.focus()
  }

  const title = !isSignup ? 'Welcome back' : step === 1 ? 'Create your account' : 'What should Genie know?'
  return (
    <div className="grid w-full max-w-md gap-5">
      <header className="grid gap-1">
        {isSignup && (
          <div className="mb-2 flex gap-1.5" role="img" aria-label={`Step ${step} of 2`}>
            {[1, 2].map((number) => (
              <span key={number} className="h-1 flex-1 overflow-hidden rounded-full bg-line">
                <motion.span
                  className="block h-full origin-left bg-text"
                  initial={false}
                  animate={{ scaleX: step >= number ? 1 : 0 }}
                  transition={{ duration: 0.45 }}
                />
              </span>
            ))}
          </div>
        )}
        <h2 className="text-[1.7rem] leading-tight font-semibold">{title}</h2>
      </header>
      <form ref={form} onSubmit={submit} className="grid gap-4">
        {/* Hidden instead of removed, so going back keeps what was typed. */}
        <div hidden={isSignup && step === 2} className="grid gap-4">
          {isSignup && <AvatarPicker chosen={avatar} isLocked={isSending} onPick={setAvatar} />}
          {isSignup && (
            <Field label="Name">
              <input name="name" className={INPUT_LOOK} autoComplete="name" maxLength={200} required />
            </Field>
          )}
          <Field label="Email">
            <input name="email" type="email" className={INPUT_LOOK} autoComplete="email" required />
          </Field>
          <Field label="Password">
            <span className="relative">
              <input
                name="password"
                type={isPasswordShown ? 'text' : 'password'}
                className={`${INPUT_LOOK} pr-12`}
                placeholder={isSignup ? 'At least 8 characters' : undefined}
                autoComplete={isSignup ? 'new-password' : 'current-password'}
                minLength={isSignup ? 8 : undefined}
                maxLength={128}
                required
              />
              <button
                type="button"
                aria-label={isPasswordShown ? 'Hide password' : 'Show password'}
                className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-xl text-soft hover:text-text"
                onClick={() => setIsPasswordShown(!isPasswordShown)}
              >
                {isPasswordShown ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </span>
          </Field>
        </div>
        {isSignup && step === 2 && (
          <motion.div
            className="grid gap-4"
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.3 }}
          >
            <ProfileFields />
          </motion.div>
        )}
        {error && <Notice isBad>{error}</Notice>}
        <div className="flex gap-2">
          {isSignup && step === 2 && (
            <Button aria-label="Back" onClick={() => setStep(1)}>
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
