import { allergenName } from '../format'
import type { Profile } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const DIETS = [
  { value: 'veg', name: 'Vegetarian' },
  { value: 'jain', name: 'Jain' },
  { value: 'eggetarian', name: 'Vegetarian and eggs' },
  { value: 'nonveg', name: 'I eat everything' },
]
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'fish', 'shellfish', 'sesame', 'mustard']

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

/** The profile questions, shared by sign-up and the account page. */
export function ProfileFields({ profile }: { profile?: Profile }) {
  const saved = profile?.allergens ?? []
  const others = saved.filter((allergen) => !ALLERGENS.includes(allergen))
  return (
    <>
      <label className="field">
        Name
        <input name="name" autoComplete="name" maxLength={200} defaultValue={profile?.name} required />
      </label>
      <label className="field">
        Address
        <input
          name="line"
          autoComplete="street-address"
          maxLength={200}
          defaultValue={profile?.address.line}
          required
        />
      </label>
      <label className="field">
        City
        <select name="city" defaultValue={profile?.address.city ?? 'Bengaluru'}>
          {CITIES.map((city) => (
            <option key={city}>{city}</option>
          ))}
        </select>
      </label>
      <fieldset>
        <legend>What do you eat?</legend>
        {DIETS.map((diet) => (
          <label key={diet.value} className="choice">
            <input
              type="radio"
              name="diet"
              value={diet.value}
              defaultChecked={(profile?.diet ?? 'veg') === diet.value}
            />
            <span>{diet.name}</span>
          </label>
        ))}
      </fieldset>
      <fieldset>
        <legend>Allergies</legend>
        {ALLERGENS.map((allergen) => (
          <label key={allergen} className="choice">
            <input
              type="checkbox"
              name="allergens"
              value={allergen}
              defaultChecked={saved.includes(allergen)}
            />
            <span>{allergenName(allergen)}</span>
          </label>
        ))}
        <label className="field">
          Other allergies, separated by commas
          <input name="other_allergens" maxLength={200} defaultValue={others.join(', ')} />
        </label>
      </fieldset>
      <label className="field">
        Usual budget for an order, in rupees
        <input
          name="budget"
          type="number"
          min={1}
          max={100000}
          defaultValue={profile?.budget ?? ''}
          placeholder="Optional"
        />
      </label>
    </>
  )
}
