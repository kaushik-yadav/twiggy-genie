import type { Profile, UsualOrder } from './types'

function mealIdeas(hour: number): string[] {
  if (hour < 11) return ['A quick breakfast under ₹200', 'Idli or dosa in 30 minutes']
  if (hour < 16) return ['A light lunch under ₹250', 'Something spicy that arrives in 30 minutes']
  if (hour < 19) return ['An evening snack under ₹150', 'Chai-time chaat, not too spicy']
  return ['A dinner under ₹350', 'Biryani for two']
}

/** Names the part of the day the ideas below are for. */
export function nameMealTime(): string {
  const hour = new Date().getHours()
  if (hour < 11) return 'this morning'
  if (hour < 16) return 'this afternoon'
  if (hour < 19) return 'this evening'
  return 'tonight'
}

/** First messages that fit the time of day and what the user usually orders. */
export function listStarters(profile: Profile, usual: UsualOrder | null): string[] {
  const ideas = mealIdeas(new Date().getHours())
  const usualIdea = usual ? [`My usual from ${usual.restaurant_name}`] : []
  const mood = profile.diet === 'nonveg' ? 'Kuch teekha chicken mein' : 'Kuch meetha chahiye'
  return [...usualIdea, ...ideas, mood]
}
