import { useEffect, useState } from 'react'
import { callApi, describeError } from './api'
import type { Cart, Menu, Profile, RestaurantMatch } from './types'

const KEPT_MS = 60_000
const answers = new Map<string, { at: number; answer: Promise<unknown> }>()

/** The same question within a minute is asked only once. */
function ask<Answer>(path: string, limits: string): Promise<Answer> {
  const key = `${path} ${limits}`
  const saved = answers.get(key)
  if (saved && Date.now() - saved.at < KEPT_MS) return saved.answer as Promise<Answer>
  const answer = callApi<Answer>('GET', path)
  answers.set(key, { at: Date.now(), answer })
  answer.catch(() => answers.delete(key))
  return answer
}

/** Changes whenever the server would show other dishes to this user. */
export function describeLimitsKey(profile: Profile, cart: Cart | null): string {
  const { city, lat, lng } = profile.address
  return JSON.stringify([profile.email, city, lat, lng, profile.diet, profile.allergens, cart?.applied_diets, cart?.applied_allergens])
}

/** Ask the server, and keep the last answer on the page until the next one is there. */
function useAnswer<Answer>(path: string | null, limits: string, waitMs = 0) {
  const [state, setState] = useState<{ answer: Answer | null; error: string }>({ answer: null, error: '' })
  const [isLoading, setIsLoading] = useState(path !== null)

  useEffect(() => {
    if (path === null) {
      setState({ answer: null, error: '' })
      setIsLoading(false)
      return
    }
    let isCurrent = true
    setIsLoading(true)
    const timer = setTimeout(() => {
      ask<Answer>(path, limits)
        .then((answer) => isCurrent && setState({ answer, error: '' }))
        .catch((problem) => isCurrent && setState({ answer: null, error: describeError(problem) }))
        .finally(() => isCurrent && setIsLoading(false))
    }, waitMs)
    return () => {
      isCurrent = false
      clearTimeout(timer)
    }
  }, [path, limits, waitMs])

  return { ...state, isLoading }
}

export function useRestaurants(options: Record<string, string> | null, limits: string, waitMs = 0) {
  const path = options && `/api/restaurants?${new URLSearchParams(options)}`
  const { answer, ...rest } = useAnswer<{ restaurants: RestaurantMatch[] }>(path, limits, waitMs)
  return { restaurants: answer?.restaurants ?? null, ...rest }
}

export function useMenu(restaurantId: string | null, limits: string) {
  const path = restaurantId && `/api/restaurants/${encodeURIComponent(restaurantId)}/menu`
  const { answer, ...rest } = useAnswer<Menu>(path, limits)
  return { menu: answer, ...rest }
}

/** The names of all dishes that fit this user's diet and allergies. */
export function useFittingDishes(profile: Profile, limits: string): string[] | null {
  const choice = new URLSearchParams([['diet', profile.diet], ...profile.allergens.map((name) => ['allergens', name])])
  const { answer } = useAnswer<{ dishes: string[] }>(`/api/restaurants/fit?${choice}`, limits)
  return answer?.dishes ?? null
}
