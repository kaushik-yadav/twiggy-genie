import type { Avatar } from './components/Face'

export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export interface Address {
  line: string
  city: string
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
}

/** What was checked for these dishes, and how many others that kept out. */
export interface Safety {
  diets: string[]
  allergens: string[]
  left_out_for_allergy: number
  left_out_for_diet: number
}

export type Card =
  | { type: 'question'; choices: string[] }
  | { type: 'offer'; dishes: OfferedDish[]; safety?: Safety }
  | { type: 'action'; action: string; question: string; ask_id?: string }
  | { type: 'order'; order: Order }
  | {
      type: 'preview'
      cart: Pick<Cart, 'restaurant_name' | 'items' | 'total' | 'eta_minutes'>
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
}

export type ChatEvent =
  | { type: 'chat'; chat_id: string }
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
