import { useCallback, useEffect, useState } from 'react'

const TABS = ['genie', 'orders', 'cart', 'account'] as const
export type Tab = (typeof TABS)[number]

function readTab(): Tab {
  const name = window.location.hash.slice(1)
  return TABS.find((known) => known === name) ?? 'genie'
}

export function positionOf(tab: Tab): number {
  return TABS.indexOf(tab)
}

/** The open page is part of the address, so the back button of a phone works as in any app. */
export function useRoute() {
  const [tab, setTab] = useState<Tab>(readTab)

  useEffect(() => {
    const update = () => setTab(readTab())
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  const openTab = useCallback((next: Tab) => {
    if (readTab() !== next) window.history.pushState(null, '', `#${next}`)
    setTab(next)
  }, [])

  return { tab, openTab }
}
