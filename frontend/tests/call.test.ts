import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { isAskedAgain } from '../src/question'
import { preparePlayer, Speech } from '../src/speech'
import type { Card, Message } from '../src/types'

const RASMALAI = { dish_id: 'D0001', name: 'Rasmalai (Regular)', quantity: 1, unit_price: 156, line_total: 156 }

function ask(changes: Partial<Extract<Card, { type: 'preview' }>> = {}): Message {
  const card: Card = {
    type: 'preview',
    cart: { restaurant_name: 'Biryani Express 31', items: [RASMALAI], total: 156, eta_minutes: 31 },
    delivery_address: '1 Test Street, Pune',
    warnings: [],
    question: 'The total is Rs 156. Reply yes to place this order.',
    ask_id: crypto.randomUUID(),
    ...changes,
  }
  return { role: 'assistant', text: '', cards: [card], steps: [] }
}

describe('The same order asked again', () => {
  it('is known, although its id is new', () => {
    expect(isAskedAgain(ask(), ask({ removed: [] }))).toBe(true)
  })

  it('is another question when anything a yes agrees to has changed', () => {
    const cart = { restaurant_name: 'Biryani Express 31', items: [{ ...RASMALAI, quantity: 2 }], total: 312, eta_minutes: 31 }
    expect(isAskedAgain(ask(), ask({ cart }))).toBe(false)
    expect(isAskedAgain(ask(), ask({ warnings: ['Contains dairy'] }))).toBe(false)
    expect(isAskedAgain(ask(), ask({ question: 'Are you sure? Reply yes again.' }))).toBe(false)
    expect(isAskedAgain(ask(), ask({ delivery_address: '2 Test Street, Pune' }))).toBe(false)
  })

  it('needs an earlier question', () => {
    expect(isAskedAgain(null, ask())).toBe(false)
    expect(isAskedAgain({ ...ask(), cards: [] }, { ...ask(), cards: [] })).toBe(false)
  })
})

const clock = { currentTime: 0 }

class FakeAudio {
  destination = {}
  get currentTime() {
    return clock.currentTime
  }
  resume = async () => undefined
  createAnalyser = () => ({ connect: vi.fn() })
  createBuffer = (_: number, length: number, rate: number) => ({ duration: length / rate, copyToChannel: vi.fn() })
  createBufferSource = () => ({ connect: vi.fn(), start: vi.fn(), stop: vi.fn() })
}

/** Ten seconds of silence, as one piece of Genie's voice. */
const TEN_SECONDS = btoa('\0'.repeat(10 * 24000 * 2))

async function speakUntil(second: number, isComplete = true): Promise<Speech> {
  clock.currentTime = 0
  const speech = new Speech()
  speech.take({ type: 'sound', data: TEN_SECONDS })
  if (isComplete) speech.take({ type: 'spoken', is_whole: true })
  speech.begin(async () => '')
  await new Promise((resolve) => setTimeout(resolve, 20))
  clock.currentTime = second
  speech.stop()
  return speech
}

describe('Speaking over Genie', () => {
  beforeEach(() => {
    vi.stubGlobal('AudioContext', FakeAudio)
    preparePlayer()
  })
  afterEach(() => vi.unstubAllGlobals())

  it('during the closing words still counts as heard', async () => {
    const speech = await speakUntil(9)
    expect(speech.wasAlmostDone).toBe(true)
    expect(await speech.reading).toBe('interrupted')
  })

  it('before the total does not, also when stopped twice', async () => {
    const speech = await speakUntil(3)
    clock.currentTime = 9.5
    speech.stop()
    expect(speech.wasAlmostDone).toBe(false)
  })

  it('while more sound is still coming does not', async () => {
    expect((await speakUntil(9.5, false)).wasAlmostDone).toBe(false)
  })
})
