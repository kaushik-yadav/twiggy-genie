import { useCallback, useEffect, useState } from 'react'
import { ApiError, callApi } from './api'
import { Home } from './components/Home'
import { Welcome } from './components/Welcome'
import type { Profile } from './types'

export function App() {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [problem, setProblem] = useState('')

  useEffect(() => {
    callApi<Profile>('GET', '/api/me')
      .then(setProfile)
      .catch((error) => {
        // 401 only means that nobody is logged in yet.
        const isLoggedOut = error instanceof ApiError && error.status === 401
        if (!isLoggedOut) setProblem('Twiggy did not answer. Reload the page to try again.')
      })
      .finally(() => setIsLoading(false))
  }, [])

  const forgetUser = useCallback(() => {
    sessionStorage.clear()
    setProfile(null)
  }, [])

  async function logOut(): Promise<void> {
    try {
      await callApi('POST', '/api/auth/logout')
    } catch (error) {
      const isLoggedOut = error instanceof ApiError && error.status === 401
      if (!isLoggedOut) {
        window.alert('You are still logged in. Check your connection and try again.')
        return
      }
    }
    forgetUser()
  }

  if (isLoading) return <p className="grid h-dvh place-items-center"><span className="shimmer">Opening Twiggy</span></p>
  if (problem) return <p className="grid h-dvh place-items-center p-6 text-center">{problem}</p>
  if (!profile) return <Welcome onLoggedIn={setProfile} />
  return (
    <Home profile={profile} onProfile={setProfile} onLogOut={logOut} onLoggedOut={forgetUser} />
  )
}
