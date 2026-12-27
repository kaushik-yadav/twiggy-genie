import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Transcript } from '../src/transcript'

describe('The words of a call', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('replaces a guess with the final words', () => {
    const words = new Transcript()
    words.take({ hasStarted: true, guess: 'pan here' })
    expect(words.read()).toBe('pan here')
    words.take({ words: 'paneer ' })
    words.take({ words: 'tikka', isComplete: true })
    expect(words.read()).toBe('paneer tikka')
    expect(words.isSettled()).toBe(true)
  })

  it('never puts late words into the next sentence', () => {
    const words = new Transcript()
    words.take({ hasStarted: true, guess: 'yes' })
    words.startNext()
    expect(words.take({ words: 'yes', isComplete: true })).toBe(false)
    words.take({ hasStarted: true, words: 'two dosas' })
    expect(words.read()).toBe('two dosas')
  })

  it('hears the next sentence when the one before was never finished', () => {
    const words = new Transcript()
    words.take({ hasStarted: true, guess: 'Yes,' })
    words.startNext()
    words.take({ hasStarted: true })
    words.take({ words: 'Yes, order.', isComplete: true })
    expect(words.read()).toBe('Yes, order.')
  })

  it('waits for the last words, but not forever', () => {
    const words = new Transcript()
    words.take({ hasStarted: true })
    words.noteAsked()
    expect(words.isSettled()).toBe(false)
    vi.advanceTimersByTime(1600)
    expect(words.isSettled()).toBe(true)
  })
})
