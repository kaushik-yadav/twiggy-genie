import { useRef, useState, type FormEvent } from 'react'
import { ApiError, callApi } from '../api'
import type { Profile } from '../types'
import { ProfileFields, readProfileForm } from './ProfileFields'

const DEMO_PASSWORD = 'twiggy-demo-2026'
const DEMOS = [
  { email: 'demo.veg@example.com', title: 'Vegetarian in Bengaluru', detail: 'Peanut allergy' },
  { email: 'demo.nonveg@example.com', title: 'Eats everything in Mumbai', detail: 'No allergies' },
]

export function Welcome({ onLoggedIn }: { onLoggedIn: (profile: Profile) => void }) {
  const [isSignup, setIsSignup] = useState(false)
  const [error, setError] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [chosenDemo, setChosenDemo] = useState('')
  const [isPasswordShown, setIsPasswordShown] = useState(false)
  const email = useRef<HTMLInputElement>(null)
  const formError = chosenDemo ? '' : error

  async function enter(path: string, body: object): Promise<void> {
    setIsSending(true)
    setError('')
    try {
      const profile = await callApi<Profile>('POST', path, body)
      sessionStorage.clear()
      onLoggedIn(profile)
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : 'Something went wrong. Try again.')
      setIsSending(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    setChosenDemo('')
    const form = new FormData(event.currentTarget)
    const login = { email: form.get('email'), password: form.get('password') }
    if (isSignup) enter('/api/auth/signup', { ...login, ...readProfileForm(form) })
    else enter('/api/auth/login', login)
  }

  function switchForm(): void {
    setIsSignup(!isSignup)
    setError('')
    setChosenDemo('')
    email.current?.focus()
  }

  return (
    <main className="welcome">
      <section className="welcome-pitch">
        <p className="brand">Twiggy</p>
        <h1>Tell Genie what you feel like eating</h1>
        <blockquote className="sample">
          Something spicy under ₹300 that arrives in 30 minutes. No peanuts, I'm vegetarian.
        </blockquote>
        <p>
          Genie finds it, checks it against your diet and allergies, and waits for your yes before
          ordering. Type or speak, in English or Hinglish, or order from Claude and Cursor.
        </p>
        <div className="demos">
          <h2>Try it now, no sign-up</h2>
          {DEMOS.map((demo) => (
            <button
              key={demo.email}
              className="demo primary"
              disabled={isSending}
              onClick={() => {
                setChosenDemo(demo.email)
                enter('/api/auth/login', { email: demo.email, password: DEMO_PASSWORD })
              }}
            >
              <strong>{demo.title}</strong>
              <span>{isSending && chosenDemo === demo.email ? 'Opening' : demo.detail}</span>
            </button>
          ))}
          {chosenDemo && error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
        </div>
      </section>
      <section className="welcome-form">
        <h2>{isSignup ? 'Create your account' : 'Log in'}</h2>
        <form onSubmit={submit}>
          <label className="field">
            Email
            <input
              ref={email}
              name="email"
              type="email"
              autoComplete="email"
              aria-invalid={Boolean(formError)}
              aria-describedby={formError ? 'form-error' : undefined}
              required
            />
          </label>
          <label className="field">
            Password
            <input
              name="password"
              type={isPasswordShown ? 'text' : 'password'}
              placeholder={isSignup ? 'At least 8 characters' : undefined}
              aria-invalid={Boolean(formError)}
              aria-describedby={formError ? 'form-error' : undefined}
              autoComplete={isSignup ? 'new-password' : 'current-password'}
              minLength={isSignup ? 8 : undefined}
              maxLength={128}
              required
            />
          </label>
          <button type="button" className="link" onClick={() => setIsPasswordShown(!isPasswordShown)}>
            {isPasswordShown ? 'Hide password' : 'Show password'}
          </button>
          {isSignup && <ProfileFields />}
          {formError && (
            <p id="form-error" className="form-error" role="alert">
              {formError}
            </p>
          )}
          <button className="primary" disabled={isSending}>
            {isSignup ? 'Create account' : 'Log in'}
          </button>
        </form>
        <button className="link" disabled={isSending} onClick={switchForm}>
          {isSignup ? 'I already have an account' : 'Create an account'}
        </button>
      </section>
    </main>
  )
}
