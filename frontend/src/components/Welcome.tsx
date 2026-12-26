import { ArrowRight, Moon, Sun } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { ApiError, callApi } from '../api'
import { DEMO_PASSWORD, DEMOS } from '../demos'
import { useTheme } from '../theme'
import type { Profile } from '../types'
import { AuthForm } from './AuthForm'
import { DotStage, type Wave } from './DotStage'
import { Genie } from './Face'
import { Onboarding, type Progress } from './Onboarding'
import { Pitch } from './Pitch'
import { IconButton, Notice } from './ui'

export function Welcome({ onLoggedIn }: { onLoggedIn: (profile: Profile) => void }) {
  const [error, setError] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [chosenDemo, setChosenDemo] = useState('')
  const [progress, setProgress] = useState<Progress | null>(null)
  const [wave, setWave] = useState<Wave | null>(null)
  const [bursts, setBursts] = useState(0)
  const [theme, switchTheme] = useTheme()

  async function enter(path: string, body: object): Promise<void> {
    setIsSending(true)
    setError('')
    try {
      const profile = await callApi<Profile>('POST', path, body)
      sessionStorage.clear()
      setBursts((count) => count + 1)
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
      <section className="relative isolate flex flex-col justify-between gap-[clamp(0.75rem,2.6vh,1.5rem)] overflow-hidden px-[clamp(1.25rem,4.5vw,5rem)] py-[clamp(1.25rem,3.6vh,3rem)]">
        <div className="dot-window absolute inset-0 -z-10">
          <DotStage wave={wave} burst={bursts} />
        </div>
        <header className="flex items-center justify-between">
          <p className="flex items-center gap-2.5 text-2xl font-bold tracking-tight">
            <Genie className="size-7" /> Twiggy
          </p>
          <IconButton
            label={theme === 'dark' ? 'Use the light theme' : 'Use the dark theme'}
            className="bg-page"
            onClick={switchTheme}
          >
            {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
          </IconButton>
        </header>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={progress ? 'onboarding' : 'pitch'}
            className="grid min-h-0 grid-cols-[minmax(0,1fr)] lg:flex-1 lg:grid-rows-[minmax(0,1fr)]"
            initial={{ opacity: 0, y: 24 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -24 }}
            transition={{ duration: 0.3 }}
          >
            {progress ? (
              <Onboarding progress={progress} />
            ) : (
              <Pitch onSpotlight={setWave} />
            )}
          </motion.div>
        </AnimatePresence>
        {/* Kept in place on a laptop, so the part above does not jump. */}
        <div className={`grid gap-3 transition-opacity duration-300 ${progress ? 'invisible opacity-0 max-lg:hidden' : ''}`}>
          <p className="w-fit rounded-lg bg-page/80 pr-2 text-soft">
            Try it now, no sign-up. Type or talk, in English, Hindi or Hinglish.
          </p>
          <div className="flex flex-wrap gap-3">
            {DEMOS.map((demo) => (
              <button
                key={demo.email}
                type="button"
                disabled={isSending}
                className="group flex items-center gap-4 rounded-full bg-text py-2.5 pr-3 pl-6 text-left leading-snug text-page transition hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.98] disabled:brightness-75"
                onClick={() => tryDemo(demo.email)}
              >
                <span>
                  <strong className="block font-semibold">{demo.title}</strong>
                  <span className="opacity-70">
                    {isSending && chosenDemo === demo.email ? 'Opening' : demo.detail}
                  </span>
                </span>
                <span className="grid size-9 place-items-center rounded-full bg-page text-text">
                  <ArrowRight size={18} className="transition group-hover:translate-x-0.5" />
                </span>
              </button>
            ))}
          </div>
          {chosenDemo && error && <Notice isBad>{error}</Notice>}
        </div>
      </section>
      <section className="flex border-line bg-panel px-[clamp(1.25rem,2.4vw,2.5rem)] py-10 max-lg:border-t lg:min-h-0 lg:overflow-y-auto lg:border-l lg:py-5">
        <div className="m-auto w-full max-w-md">
          <AuthForm
            error={chosenDemo ? '' : error}
            isSending={isSending}
            onProgress={setProgress}
            onSwitch={() => {
              setError('')
              setChosenDemo('')
            }}
            onEnter={(path, body) => {
              setChosenDemo('')
              void enter(path, body)
            }}
          />
        </div>
      </section>
    </main>
  )
}
