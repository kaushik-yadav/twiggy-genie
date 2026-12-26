import { createContext, useContext } from 'react'
import type { Cart } from './types'
import type { useQuickCart } from './useQuickCart'

/** What every dish on every page needs to be ordered. */
export interface Shop {
  cart: Cart | null
  quick: ReturnType<typeof useQuickCart>
  /** Genie is changing the cart right now. */
  isBusy: boolean
  openRestaurant: (restaurantId: string) => void
}

export const ShopContext = createContext<Shop | null>(null)

export function useShop(): Shop {
  const shop = useContext(ShopContext)
  if (!shop) throw new Error('There is no shop around this part of the page')
  return shop
}
