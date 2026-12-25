import type { Diet } from './types'

export const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
export const DIETS: { value: Diet; name: string }[] = [
  { value: 'veg', name: 'Vegetarian' },
  { value: 'jain', name: 'Jain' },
  { value: 'eggetarian', name: 'Veg and eggs' },
  { value: 'nonveg', name: 'Everything' },
]
export const ALLERGENS = [
  'peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'fish', 'shellfish', 'sesame', 'mustard',
]
