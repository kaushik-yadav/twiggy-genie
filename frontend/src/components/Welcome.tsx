import { ArrowRight, Moon, Sun } from 'lucide-react'
import { useState } from 'react'
import { ApiError, callApi } from '../api'
import { DEMO_PASSWORD, DEMOS } from '../demos'
import { useTheme } from '../theme'
import type { Profile } from '../types'
import { AuthForm } from './AuthForm'
import { Pitch } from './Pitch'
import { IconButton, Notice } from './ui'

export function Welcome({ onLoggedIn }: { onLoggedIn: (profile: Profile) => void }) {
  const [error, setError] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [chosenDemo, setChosenDemo] = useState('')
  const [theme, switchTheme] = useTheme()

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

  function tryDemo(email: string): void {
    setChosenDemo(email)
    void enter('/api/auth/login', { email, password: DEMO_PASSWORD })
  }

  return (
    <main className="grid min-h-dvh lg:h-dvh lg:grid-cols-[7fr_3fr]">
      <section className="relative isolate flex flex-col justify-between gap-8 overflow-hidden px-[clamp(1.25rem,4.5vw,5rem)] py-[clamp(1.25rem,3.6vh,3rem)]">
        <header className="flex items-center justify-between">
          <p className="text-2xl font-bold tracking-tight">Twiggy</p>
          <IconButton
            label={theme === 'dark' ? 'Use the light theme' : 'Use the dark theme'}
            className="bg-page"
            onClick={switchTheme}
          >
            {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
        </header>
        <Pitch />
        <div className="grid gap-3">
          <p className="text-soft">Try it now, no sign-up. Type or talk, in English, Hindi or Hinglish.</p>
          <div className="flex flex-wrap gap-3">
            {DEMOS.map((demo) => (
              <button
                key={demo.email}
                type="button"
                disabled={isSending}
                className="group flex items-center gap-4 rounded-2xl bg-text py-2.5 pr-4 pl-5 text-left leading-snug text-page transition hover:opacity-90 active:scale-[0.98] disabled:opacity-50"
                onClick={() => tryDemo(demo.email)}
              >
                <span>
                  <strong className="block font-semibold">{demo.title}</strong>
                  <span className="opacity-70">
                    {isSending && chosenDemo === demo.email ? 'Opening' : demo.detail}
                  </span>
                </span>
                <ArrowRight size={20} className="transition group-hover:translate-x-1" />
              </button>
            ))}
          </div>
          {chosenDemo && error && <Notice isBad>{error}</Notice>}
        </div>
      </section>
      <section className="flex items-center justify-center border-line bg-panel px-[clamp(1.25rem,2.4vw,2.5rem)] py-10 lg:py-5 max-lg:border-t lg:min-h-0 lg:overflow-y-auto lg:border-l">
        <AuthForm
          error={chosenDemo ? '' : error}
          isSending={isSending}
          onSwitch={() => {
            setError('')
            setChosenDemo('')
          }}
          onEnter={(path, body) => {
            setChosenDemo('')
            void enter(path, body)
          }}
        />
      </section>
    </main>
  )
}
