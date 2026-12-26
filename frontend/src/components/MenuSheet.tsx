import { Search, Star, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useMenu } from '../useFood'
import type { MenuDish } from '../types'
import { DishRow, LoadingRows } from './DishRow'
import { CartBar } from './CartBar'
import { Flights } from './Flights'
import { Toast } from './Toast'
import { IconButton, Notice } from './ui'

interface Props {
  restaurantId: string | null
  limits: string
  onClose: () => void
  onCart: () => void
}

const SEARCH_FROM = 8

/** The menu of one restaurant. It slides up over the page, and the back button closes it. */
export function MenuSheet({ restaurantId, limits, onClose, onCart }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  // The last menu stays while the sheet slides away.
  const lastId = useRef(restaurantId)
  if (restaurantId) lastId.current = restaurantId
  const { menu, error, isLoading } = useMenu(limits ? lastId.current : null, limits)
  const [search, setSearch] = useState('')
  const shown = menu?.restaurant.restaurant_id === lastId.current ? menu : null

  useEffect(() => {
    if (restaurantId) dialog.current?.showModal()
    else dialog.current?.close()
    setSearch('')
  }, [restaurantId])

  const fits = (dish: MenuDish) => dish.name.toLowerCase().includes(search.trim().toLowerCase())
  const dishes = shown?.dishes.filter(fits) ?? []
  const allowed = dishes.filter((dish) => dish.can_order)
  const blocked = dishes.filter((dish) => !dish.can_order)
  return (
    <dialog
      ref={dialog}
      aria-label={shown ? `Menu of ${shown.restaurant.name}` : 'Menu'}
      className="sheet mx-auto mt-auto mb-0 h-[92dvh] max-h-none w-full max-w-2xl flex-col overflow-hidden rounded-t-[2rem] bg-page text-text open:flex"
      onClose={() => restaurantId && onClose()}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
    >
      <header className="flex items-start gap-3 border-b border-line px-5 pt-5 pb-4">
        <div className="min-w-0 flex-1 leading-snug">
          <h2 className="text-2xl leading-tight font-bold tracking-tight">{shown?.restaurant.name ?? 'Opening the menu'}</h2>
          {shown && (
            <p className="flex flex-wrap items-center gap-x-1.5 text-soft">
              <Star size={15} className="fill-current" aria-hidden="true" />
              <span className="sr-only">Rated</span> {shown.restaurant.rating}, {shown.restaurant.cuisine}, open {shown.restaurant.open_hours}
            </p>
          )}
        </div>
        <IconButton label="Close the menu" className="-mt-1 -mr-2" onClick={() => dialog.current?.close()}>
          <X size={22} />
        </IconButton>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-28">
        {shown && shown.dishes.length >= SEARCH_FROM && (
          <label className="mt-4 flex items-center gap-2.5 rounded-2xl bg-raised px-4">
            <Search size={18} className="text-soft" />
            <span className="sr-only">Search this menu</span>
            <input
              className="min-h-11 flex-1 bg-transparent outline-none placeholder:text-soft"
              placeholder="Search this menu"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
        )}
        {error && <div className="py-6"><Notice isBad>{error}</Notice></div>}
        {!shown && isLoading && <LoadingRows />}
        {shown && (
          <ul>
            {allowed.map((dish, position) => (
              <DishRow key={dish.dish_id} dish={dish} restaurant={shown.restaurant} position={position} />
            ))}
          </ul>
        )}
        {shown && dishes.length === 0 && <p className="py-8 text-soft">No dish here has that name.</p>}
        {shown && blocked.length > 0 && (
          <details className="mt-2 border-t border-line pt-3">
            <summary className="min-h-11 py-2 font-medium">Not for you ({blocked.length})</summary>
            <ul>
              {blocked.map((dish) => (
                <DishRow key={dish.dish_id} dish={dish} restaurant={shown.restaurant} />
              ))}
            </ul>
          </details>
        )}
      </div>
      <CartBar className="absolute inset-x-4 bottom-4" onOpen={onCart} />
      {restaurantId && (
        <>
          <Toast className="absolute inset-x-0 bottom-24" />
          <Flights />
        </>
      )}
    </dialog>
  )
}
