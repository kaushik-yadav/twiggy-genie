import type { Avatar } from './components/Face'

export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export interface Address {
  line: string
  city: string
  lat?: number
  lng?: number
}

/** A spot on the map. The city is null where Twiggy does not deliver. */
export interface Place {
  title: string
  detail: string
  city: string | null
  lat: number
  lng: number
}

export interface Profile {
  email: string
  name: string
  diet: Diet
  allergens: string[]
  budget: number | null
  avatar: Avatar
  address: Address
}

export interface CartLine {
  dish_id: string
  name: string
  quantity: number
  unit_price: number
  line_total: number
}

export interface Cart {
  restaurant_name: string | null
  items: CartLine[]
  total: number
  eta_minutes: number | null
  distance_km?: number | null
  applied_diets: string[]
  applied_allergens: string[]
  max_total: number | null
  warnings: string[]
  problems: string[]
}

export type OrderStatus =
  | 'PLACED'
  | 'ACCEPTED'
  | 'PREPARING'
  | 'OUT_FOR_DELIVERY'
  | 'DELIVERED'
  | 'CANCELLED'

export interface Order {
  order_id: string
  status: OrderStatus
  restaurant_name: string
  items: CartLine[]
  total: number
  delivery_address: string
  eta_minutes: number
  distance_km?: number
  placed_at: string
  timeline: { stage: OrderStatus; at: string; reached: boolean }[]
}

export interface UsualOrder {
  restaurant_name: string
  items: CartLine[]
}

export interface OfferedDish {
  dish_id: string
  name: string
  price: number
  veg_type: 'veg' | 'egg' | 'nonveg'
  spice_level: number
  allergens: string[]
  eta_minutes: number
  rating: number
  restaurant_name: string
  // Missing in chats that were saved before these were added.
  prep_minutes?: number
  distance_km?: number | null
  best_at?: string[]
}

/** A dish in a menu or a search, as the server judged it for this user. */
export interface MenuDish {
  dish_id: string
  name: string
  price: number
  veg_type: 'veg' | 'egg' | 'nonveg'
  spice_level: number
  allergens: string[]
  prep_minutes: number
  eta_minutes: number
  rating: number
  can_order: boolean
  blocked_reasons: string[]
}

export interface Restaurant {
  restaurant_id: string
  name: string
  city: string
  cuisine: string
  rating: number
  open_hours: string
  is_open: boolean
}

export interface RestaurantMatch extends Restaurant {
  distance_km: number
  fastest_eta_minutes: number
  matching_dish_count: number
  top_dishes: MenuDish[]
}

export interface Menu {
  restaurant: Restaurant
  delivers_to_you: boolean
  dishes: MenuDish[]
}

/** What was checked for these dishes. */
export interface Safety {
  diets: string[]
  allergens: string[]
}

export type Card =
  | { type: 'question'; choices: string[] }
  | { type: 'offer'; dishes: OfferedDish[]; safety?: Safety; portions?: number }
  | { type: 'action'; action: string; question: string; ask_id?: string }
  | { type: 'order'; order: Order }
  | {
      type: 'preview'
      cart: Pick<Cart, 'restaurant_name' | 'items' | 'total' | 'eta_minutes' | 'distance_km'>
      delivery_address: string
      warnings: string[]
      removed?: string[]
      safety?: Safety
      question: string
      ask_id?: string
      is_second_check?: boolean
    }

export interface Step {
  id: number
  tool: string
  label: string
  ok?: boolean
  error?: string
  milliseconds?: number
}

export interface Message {
  role: 'user' | 'assistant'
  text: string
  cards: Card[]
  steps: Step[]
  error?: string
  // Genie said goodbye, so a call ends after it.
  isGoodbye?: boolean
}

/** Only in a call: a recorded sentence, raw sound, or the end of the speech. */
export type SoundEvent =
  | { type: 'clip'; name: string }
  | { type: 'sound'; data: string }
  | { type: 'spoken'; is_whole: boolean }

export type ChatEvent =
  | SoundEvent
  | { type: 'chat'; chat_id: string }
  | { type: 'goodbye' }
  | { type: 'text'; text: string }
  | { type: 'step_start' | 'step_end'; step: Step }
  | { type: 'cart'; cart: Cart }
  | { type: 'card'; card: Card }
  | { type: 'error'; message: string }
  | { type: 'done' }

export interface AccessToken {
  id: string
  label: string
  created_at: string
  token?: string
}
