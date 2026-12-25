import { ALLERGENS, CITIES, DIETS } from '../food'
import { allergenName } from '../format'
import { Field, INPUT_LOOK } from './ui'

const CHOICE_LOOK =
  'relative cursor-pointer rounded-full border border-control px-3 py-1 text-[0.95rem] transition first-letter:uppercase hover:border-text has-checked:border-text has-checked:bg-text has-checked:text-page has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-text'

function splitWords(text: string): string[] {
  return text
    .split(',')
    .map((word) => word.trim())
    .filter(Boolean)
}

export function readProfileForm(form: FormData) {
  const budget = String(form.get('budget') ?? '')
  return {
    name: form.get('name'),
    diet: form.get('diet'),
    allergens: [...form.getAll('allergens'), ...splitWords(String(form.get('other_allergens') ?? ''))],
    budget: budget ? Number(budget) : null,
    address: { line: form.get('line'), city: form.get('city') },
  }
}

/** The food and delivery questions of sign-up. */
export function ProfileFields() {
  return (
    <>
      <div className="grid grid-cols-[1.4fr_1fr] gap-3">
        <Field label="Address">
          <input name="line" className={INPUT_LOOK} autoComplete="street-address" maxLength={200} required />
        </Field>
        <Field label="City">
          <select name="city" className={INPUT_LOOK}>
            {CITIES.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </Field>
      </div>
      <fieldset className="flex flex-wrap gap-1.5">
        <legend className="mb-1.5 text-[0.95rem] font-medium">What do you eat?</legend>
        {DIETS.map((diet, position) => (
          <label key={diet.value} className={CHOICE_LOOK}>
            <input type="radio" name="diet" className="sr-only" value={diet.value} defaultChecked={position === 0} />
            {diet.name}
          </label>
        ))}
      </fieldset>
      <fieldset className="flex flex-wrap gap-1.5">
        <legend className="mb-1.5 text-[0.95rem] font-medium">Allergies</legend>
        {ALLERGENS.map((allergen) => (
          <label key={allergen} className={CHOICE_LOOK}>
            <input type="checkbox" name="allergens" className="sr-only" value={allergen} />
            {allergenName(allergen)}
          </label>
        ))}
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Other allergies">
          <input name="other_allergens" className={INPUT_LOOK} maxLength={200} placeholder="kiwi, corn" />
        </Field>
        <Field label="Usual budget">
          <input
            name="budget"
            type="number"
            className={INPUT_LOOK}
            min={1}
            max={100000}
            placeholder="₹, optional"
          />
        </Field>
      </div>
    </>
  )
}
