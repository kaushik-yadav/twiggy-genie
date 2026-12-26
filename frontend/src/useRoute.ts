import { useCallback, useEffect, useRef, useState } from 'react'

const TABS = ['home', 'orders', 'genie', 'cart', 'account'] as const
export type Tab = (typeof TABS)[number]

interface Route {
  tab: Tab
  /** A menu that is open over the page. */
  restaurantId: string | null
}

function readRoute(): Route {
  const [name, restaurantId] = window.location.hash.slice(1).split('/')
  const tab = TABS.find((known) => known === name) ?? 'home'
  return { tab, restaurantId: restaurantId || null }
}

export function positionOf(tab: Tab): number {
  return TABS.indexOf(tab)
}

/** The open page is part of the address, so the back button of a phone works as in any app. */
export function useRoute() {
  const [route, setRoute] = useState<Route>(readRoute)
  const openedHere = useRef(0)

  useEffect(() => {
    const update = () => setRoute(readRoute())
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  const show = useCallback((path: string) => {
    if (window.location.hash === `#${path}`) return
    openedHere.current += 1
    window.history.pushState(null, '', `#${path}`)
    setRoute(readRoute())
  }, [])

  const openTab = useCallback((tab: Tab) => show(tab), [show])
  const openRestaurant = useCallback((id: string) => show(`${readRoute().tab}/${id}`), [show])

  const closeRestaurant = useCallback(() => {
    if (!readRoute().restaurantId) return
    if (openedHere.current > 0) {
      openedHere.current -= 1
      window.history.back()
      return
    }
    // The page was opened with this menu, so going back would leave Twiggy.
    window.history.replaceState(null, '', `#${readRoute().tab}`)
    setRoute(readRoute())
  }, [])

  return { ...route, openTab, openRestaurant, closeRestaurant }
}
