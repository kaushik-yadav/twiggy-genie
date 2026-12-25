import type { Profile } from './types'

export const DEMO_PASSWORD = 'twiggy-demo-2026'
export const DEMOS = [
  { email: 'demo.veg@example.com', title: 'Vegetarian in Bengaluru', detail: 'Peanut allergy' },
  { email: 'demo.nonveg@example.com', title: 'Eats everything in Mumbai', detail: 'No allergies' },
]

/** Visitors share these accounts, so what is saved in them cannot be changed. */
export function isDemo(profile: Profile): boolean {
  return DEMOS.some((demo) => demo.email === profile.email)
}
