const NAMES = { veg: 'Vegetarian', egg: 'Contains egg', nonveg: 'Non-vegetarian' }
const COLORS = {
  veg: 'fill-veg stroke-veg',
  egg: 'fill-egg stroke-egg',
  nonveg: 'fill-nonveg stroke-nonveg',
}

/** India's food label marks: a green dot for vegetarian, a brown triangle for non-vegetarian. */
export function FoodMark({ type }: { type: keyof typeof NAMES }) {
  return (
    <svg className={`mt-1 size-4 shrink-0 ${COLORS[type]}`} viewBox="0 0 16 16" role="img" aria-label={NAMES[type]}>
      <rect x="1" y="1" width="14" height="14" rx="1.5" fill="none" strokeWidth="1.6" />
      {type === 'nonveg' ? (
        <path d="M8 4 12.2 11.5H3.8Z" stroke="none" />
      ) : (
        <circle cx="8" cy="8" r="3.6" stroke="none" />
      )}
    </svg>
  )
}
