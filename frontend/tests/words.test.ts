import { describe, expect, it } from 'vitest'
import { clockTime, describeArrival, describeDish, describeLimits, describeSpice, withRupeeSign } from '../src/format'
import { writeHinglish } from '../src/script'
import type { Order } from '../src/types'

describe('Hindi written in English letters', () => {
  it.each([
    ['मुझे पनीर चाहिए', 'Mujhe paneer chahiye'],
    ['हाँ', 'Haan'],
    ['२ डोसा', '2 dosa'],
    ['ठीक है। order karo', 'Theek hai. Order karo'],
  ])('%s becomes %s', (hindi, hinglish) => {
    expect(writeHinglish(hindi)).toBe(hinglish)
  })

  it('leaves English as it is', () => {
    expect(writeHinglish('Two Masala Dosas, please.')).toBe('Two Masala Dosas, please.')
  })
})

describe('Prices and limits', () => {
  it('shows the rupee sign with Indian commas', () => {
    expect(withRupeeSign('The total is Rs 123,456.')).toBe('The total is ₹1,23,456.')
  })

  it('names every limit, and nothing for someone who eats everything', () => {
    expect(describeLimits(['veg'], ['tree_nut'], 300)).toBe('vegetarian, no tree nut, up to ₹300')
    expect(describeLimits(['nonveg'], [])).toBe('')
  })

  it('calls only spice 0 and 1 mild', () => {
    expect([0, 1, 2, 3, 4, 5].map(describeSpice)).toEqual([
      'Mild', 'Mild', 'Medium spicy', 'Medium spicy', 'Spicy', 'Spicy',
    ])
    expect(describeDish({ spice_level: 1, allergens: ['peanut'] })).toBe('Mild. Contains peanut')
  })
})

describe('Arrival', () => {
  const at = '2026-12-27T09:05:00Z'
  const order: Pick<Order, 'status' | 'timeline' | 'eta_minutes'> = {
    status: 'PREPARING',
    eta_minutes: 45,
    timeline: [{ stage: 'DELIVERED', at, reached: false }],
  }

  it('gives one time for the demo order', () => {
    expect(describeArrival(order)).toContain(`Arrives at ${clockTime(at)}`)
  })

  it('says nothing after the order has ended', () => {
    expect(describeArrival({ ...order, status: 'DELIVERED' })).toBe('')
    expect(describeArrival({ ...order, status: 'CANCELLED' })).toBe('')
  })
})
