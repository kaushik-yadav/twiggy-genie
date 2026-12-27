import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { useSteady } from '../src/useSteady'

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

function pass(milliseconds: number): void {
  act(() => {
    vi.advanceTimersByTime(milliseconds)
  })
}

it('shows a label long enough to read, and skips the ones that were too fast', () => {
  const { result, rerender } = renderHook(({ label }) => useSteady(label, 900), { initialProps: { label: 'Reading' } })
  rerender({ label: 'Searching' })
  pass(60)
  rerender({ label: 'Adding' })
  pass(700)
  expect(result.current).toBe('Reading')
  pass(200)
  expect(result.current).toBe('Adding')
  rerender({ label: 'Checking' })
  pass(500)
  expect(result.current).toBe('Adding')
  pass(400)
  expect(result.current).toBe('Checking')
})

it('changes at once when the last label was there for a while', () => {
  const { result, rerender } = renderHook(({ label }) => useSteady(label, 900), { initialProps: { label: 'Reading' } })
  pass(2000)
  rerender({ label: 'Searching' })
  pass(1)
  expect(result.current).toBe('Searching')
})
