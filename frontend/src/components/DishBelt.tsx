import { DishDrawing } from './FoodArt'

const SECONDS_PER_DISH = 3.2

/** A kitchen belt that carries dishes past. A tap on one looks for it. */
export function DishBelt({ dishes, onPick }: { dishes: string[]; onPick: (dish: string) => void }) {
  // The second half is only there so that the belt never ends.
  const halves = [false, true]
  return (
    <div className="belt relative overflow-hidden">
      <div className="belt-track flex w-max" style={{ animationDuration: `${dishes.length * SECONDS_PER_DISH}s` }}>
        {halves.map((isCopy) => (
          <div key={String(isCopy)} className="flex" aria-hidden={isCopy}>
            {dishes.map((dish) => (
              <button
                key={dish}
                type="button"
                tabIndex={isCopy ? -1 : 0}
                aria-label={`Find ${dish}`}
                title={dish}
                className="group w-28 px-2 pb-1 sm:w-36"
                onClick={() => onPick(dish)}
              >
                <DishDrawing dish={dish} className="w-full transition-transform duration-300 group-hover:-translate-y-3 group-hover:-rotate-6" />
              </button>
            ))}
          </div>
        ))}
      </div>
      <div className="belt-floor h-3.5" aria-hidden="true" />
    </div>
  )
}
