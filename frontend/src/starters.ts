import type { Profile, UsualOrder } from './types'

export interface Starter {
  text: string
  /** Only for the drawing. */
  dish: string
}

/** Every idea has a match in every city and for every diet. */
function mealIdeas(hour: number): Starter[] {
  const quick = { text: 'Something that arrives in 30 minutes', dish: 'Hakka Noodles' }
  if (hour < 5) return [{ text: 'A late-night snack under ₹250', dish: 'Vada Pav' }, quick]
  if (hour < 11) {
    return [
      { text: 'A quick breakfast under ₹200', dish: 'Masala Dosa' },
      { text: 'Something mild in 30 minutes', dish: 'Idli Sambar' },
    ]
  }
  if (hour < 16) {
    return [
      { text: 'A light lunch under ₹250', dish: 'Quinoa Salad' },
      { ...quick, text: 'Lunch that arrives in 30 minutes' },
    ]
  }
  if (hour < 19) {
    return [
      { text: 'An evening snack under ₹250', dish: 'Pani Puri' },
      { text: 'Something mild under ₹300', dish: 'Idli Sambar' },
    ]
  }
  return [
    { text: 'A dinner under ₹350', dish: 'Veg Dum Biryani' },
    { text: 'Dinner for two under ₹700', dish: 'Veg Thali' },
  ]
}

export function nameDayPart(): 'morning' | 'afternoon' | 'evening' | 'night' {
  const hour = new Date().getHours()
  if (hour < 5 || hour >= 21) return 'night'
  if (hour < 12) return 'morning'
  return hour < 17 ? 'afternoon' : 'evening'
}

/** Names the part of the day the ideas below are for. */
export function nameMealTime(): string {
  const hour = new Date().getHours()
  if (hour < 5) return 'tonight'
  if (hour < 11) return 'this morning'
  if (hour < 16) return 'this afternoon'
  if (hour < 19) return 'this evening'
  return 'tonight'
}

/** First messages that fit the time of day and what the user usually orders. */
export function listStarters(profile: Profile, usual: UsualOrder | null): Starter[] {
  const ideas = mealIdeas(new Date().getHours())
  const usualIdea = usual
    ? [{ text: `My usual from ${usual.restaurant_name}`, dish: usual.items[0]?.name ?? '' }]
    : []
  const mood =
    profile.diet === 'nonveg'
      ? { text: 'Kuch teekha chicken mein', dish: 'Chettinad Chicken' }
      : { text: 'Kuch halka khana hai, teekha nahi', dish: 'Rava Upma' }
  return [...usualIdea, ...ideas, mood]
}
