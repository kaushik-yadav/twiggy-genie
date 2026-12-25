import type { Profile, UsualOrder } from './types'

/** Every idea has a match in every city and for every diet. */
function mealIdeas(hour: number): string[] {
  if (hour < 5) return ['A late-night snack under ₹250', 'Something that arrives in 30 minutes']
  if (hour < 11) return ['A quick breakfast under ₹200', 'Something mild in 30 minutes']
  if (hour < 16) return ['A light lunch under ₹250', 'Lunch that arrives in 30 minutes']
  if (hour < 19) return ['An evening snack under ₹250', 'Something mild under ₹300']
  return ['A dinner under ₹350', 'Dinner for two under ₹700']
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
export function listStarters(profile: Profile, usual: UsualOrder | null): string[] {
  const ideas = mealIdeas(new Date().getHours())
  const usualIdea = usual ? [`My usual from ${usual.restaurant_name}`] : []
  const mood = profile.diet === 'nonveg' ? 'Kuch teekha chicken mein' : 'Kuch halka khana hai, teekha nahi'
  return [...usualIdea, ...ideas, mood]
}
