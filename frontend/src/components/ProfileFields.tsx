import { useEffect, useState } from 'react'
import { callApi } from '../api'
import { ALLERGENS, DIETS } from '../food'
import { allergenName } from '../format'
import { ALL_DISHES } from '../swarm'
import type { Diet } from '../types'
import { Count } from './Count'
import { MoneyField } from './MoneyField'
import { Field, INPUT_LOOK } from './ui'

const CHOICE_LOOK =
  'relative cursor-pointer rounded-full border border-control px-3 py-1 text-[0.95rem] transition first-letter:uppercase hover:border-text active:scale-95 has-checked:border-text has-checked:bg-text has-checked:text-page has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-text'

function splitWords(text: string): string[] {
  return text
    .split(',')
    .map((word) => word.trim())
    .filter(Boolean)
}

export function readFoodForm(form: FormData) {
  const budget = String(form.get('budget') ?? '')
  return {
    diet: form.get('diet'),
    allergens: [...form.getAll('allergens'), ...splitWords(String(form.get('other_allergens') ?? ''))],
    budget: budget ? Number(budget) : null,
  }
}

export interface Fitting {
  fitting: number
  /** The different dishes that fit, without their sizes. */
  dishes: string[]
}

/** What the new user eats. Every choice shows how many dishes are left. */
export function FoodFields({ onFitting }: { onFitting: (fitting: Fitting) => void }) {
  const [diet, setDiet] = useState<Diet>('veg')
  const [allergens, setAllergens] = useState<string[]>([])
  const [fitting, setFitting] = useState(ALL_DISHES)

  useEffect(() => {
    let isOld = false
    const query = new URLSearchParams([['diet', diet], ...allergens.map((name) => ['allergens', name])])
    callApi<Fitting>('GET', `/api/restaurants/fit?${query}`)
      .then((count) => {
        if (isOld) return
        setFitting(count.fitting)
        onFitting(count)
      })
      // The count is only a picture, so signing up goes on without it.
      .catch(() => undefined)
    return () => {
      isOld = true
    }
  }, [diet, allergens, onFitting])

  function switchAllergen(name: string, isOn: boolean): void {
    setAllergens((current) => (isOn ? [...current, name] : current.filter((other) => other !== name)))
  }

  return (
    <>
      <fieldset className="flex flex-wrap gap-1.5">
        <legend className="mb-1.5 text-[0.95rem] font-medium">What do you eat?</legend>
        {DIETS.map((option) => (
          <label key={option.value} className={CHOICE_LOOK}>
            <input
              type="radio"
              name="diet"
              className="sr-only"
              value={option.value}
              checked={diet === option.value}
              onChange={() => setDiet(option.value)}
            />
            {option.name}
          </label>
        ))}
      </fieldset>
      <fieldset className="flex flex-wrap gap-1.5">
        <legend className="mb-1.5 text-[0.95rem] font-medium">Allergies</legend>
        {ALLERGENS.map((allergen) => (
          <label key={allergen} className={CHOICE_LOOK}>
            <input
              type="checkbox"
              name="allergens"
              className="sr-only"
              value={allergen}
              checked={allergens.includes(allergen)}
              onChange={(event) => switchAllergen(allergen, event.target.checked)}
            />
            {allergenName(allergen)}
          </label>
        ))}
      </fieldset>
      <Field label="Other allergies">
        <input name="other_allergens" className={INPUT_LOOK} maxLength={200} placeholder="kiwi, corn" />
      </Field>
      <div className="grid gap-1 text-[0.95rem] font-medium">
        <label htmlFor="usual-budget">Usual budget</label>
        <MoneyField id="usual-budget" name="budget" amount={null} emptyText="No limit" />
      </div>
      <p className="text-soft lg:hidden" role="status">
        <strong className="text-lg text-text">
          <Count value={fitting} />
        </strong>{' '}
        of {ALL_DISHES.toLocaleString('en-IN')} dishes fit you
      </p>
    </>
  )
}
