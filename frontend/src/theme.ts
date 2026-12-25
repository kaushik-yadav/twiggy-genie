import { useState } from 'react'

export type Theme = 'dark' | 'light'
const STORAGE_KEY = 'twiggy-theme'

function readTheme(): Theme {
  return localStorage.getItem(STORAGE_KEY) === 'light' ? 'light' : 'dark'
}

function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme
  const color = theme === 'dark' ? '#0a0a0a' : '#f5f5f5'
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', color)
}

export function applySavedTheme(): void {
  applyTheme(readTheme())
}

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState(readTheme)
  function switchTheme(): void {
    const next = theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem(STORAGE_KEY, next)
    applyTheme(next)
    setTheme(next)
  }
  return [theme, switchTheme]
}
