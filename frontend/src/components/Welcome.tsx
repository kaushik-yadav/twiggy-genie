import { useState, type FormEvent } from 'react'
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
    const form = new FormData(event.currentTarget)
    const login = { email: form.get('email'), password: form.get('password') }
    if (isSignup) enter('/api/auth/signup', { ...login, ...readProfileForm(form) })
    else enter('/api/auth/login', login)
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
          ordering.
        </p>
        <div className="demos">
          <h2>Try it without signing up</h2>
          {DEMOS.map((demo) => (
            <button
              key={demo.email}
              className="demo"
              disabled={isSending}
              onClick={() =>
                enter('/api/auth/login', { email: demo.email, password: DEMO_PASSWORD })
              }
            >
              <strong>{demo.title}</strong>
              <span>{demo.detail}</span>
            </button>
          ))}
        </div>
      </section>
      <section className="welcome-form">
        <h2>{isSignup ? 'Create your account' : 'Log in'}</h2>
        <form onSubmit={submit}>
          <label className="field">
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label className="field">
            Password
            <input
              name="password"
              type="password"
              autoComplete={isSignup ? 'new-password' : 'current-password'}
              minLength={isSignup ? 8 : undefined}
              maxLength={128}
              required
            />
          </label>
          {isSignup && <ProfileFields />}
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button className="primary" disabled={isSending}>
            {isSignup ? 'Create account' : 'Log in'}
          </button>
        </form>
        <button className="link" onClick={() => setIsSignup(!isSignup)}>
          {isSignup ? 'I already have an account' : 'Create an account'}
        </button>
      </section>
    </main>
  )
}
