import { X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { callApi, describeError } from '../api'
import { isDemo } from '../demos'
import { CITIES, DIETS } from '../food'
import { allergenName, rupees, STATUS_NAMES } from '../format'
import type { Order, Profile } from '../types'
import { Connect } from './Connect'
import { AvatarPicker, UserFace } from './Face'
import { Button, Field, IconButton, INPUT_LOOK, Notice } from './ui'

export type Section = 'profile' | 'orders' | 'connect'
const ORDERS_SHOWN = 3

function Block({ title, id, children }: { title: string; id: Section; children: ReactNode }) {
  return (
    <section id={`account-${id}`} tabIndex={-1} className="grid content-start gap-4 rounded-2xl border border-line p-5 outline-none">
      <h3 className="text-lg font-semibold">{title}</h3>
      {children}
    </section>
  )
}

function ProfileBlock({ profile, onProfile }: { profile: Profile; onProfile: (profile: Profile) => void }) {
  const [error, setError] = useState('')
  const [isSaved, setIsSaved] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const isLocked = isDemo(profile)

  async function save(changes: object): Promise<void> {
    setError('')
    setIsSaved(false)
    setIsSaving(true)
    try {
      onProfile(await callApi<Profile>('PATCH', '/api/me', changes))
      setIsSaved(true)
    } catch (problem) {
      setError(describeError(problem))
    } finally {
      setIsSaving(false)
    }
  }

  function submit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const budget = form.get('budget')
    void save({
      name: form.get('name'),
      budget: budget ? Number(budget) : null,
      address: { line: form.get('line'), city: form.get('city') },
    })
  }

  return (
    <Block title="You" id="profile">
      <AvatarPicker chosen={profile.avatar} isLocked={isLocked || isSaving} onPick={(avatar) => save({ avatar })} />
      <form className="grid gap-3" onSubmit={submit} onChange={() => setIsSaved(false)}>
        <fieldset disabled={isLocked} className="grid gap-3 disabled:opacity-70 sm:grid-cols-2">
          <Field label="Name">
            <input name="name" className={INPUT_LOOK} autoComplete="name" maxLength={200} defaultValue={profile.name} required />
          </Field>
          <Field label="Usual budget">
            <input
              name="budget"
              type="number"
              min={1}
              max={100000}
              className={INPUT_LOOK}
              placeholder="₹, optional"
              defaultValue={profile.budget ?? ''}
            />
          </Field>
          <Field label="Address">
            <input
              name="line"
              className={INPUT_LOOK}
              autoComplete="street-address"
              maxLength={200}
              defaultValue={profile.address.line}
              required
            />
          </Field>
          <Field label="City">
            <select name="city" className={INPUT_LOOK} defaultValue={profile.address.city}>
              {CITIES.map((city) => (
                <option key={city}>{city}</option>
              ))}
            </select>
          </Field>
        </fieldset>
        {error && <Notice isBad>{error}</Notice>}
        {isLocked ? (
          <p className="text-soft">Visitors share this demo account, so it cannot be changed.</p>
        ) : (
          <div className="flex items-center gap-4">
            <Button type="submit" look="solid" disabled={isSaving}>
              {isSaving ? 'Saving' : 'Save changes'}
            </Button>
            <p role="status" className="text-soft">
              {isSaved && 'Saved'}
            </p>
          </div>
        )}
      </form>
    </Block>
  )
}

function OrdersBlock({ orders, error }: { orders: Order[] | null; error: string }) {
  const [isAllShown, setIsAllShown] = useState(false)
  const shown = isAllShown ? orders : orders?.slice(0, ORDERS_SHOWN)
  return (
    <Block title="Past orders" id="orders">
      {error && <Notice isBad>{error}</Notice>}
      {!orders && !error && <p className="shimmer w-fit">Loading your orders</p>}
      {orders?.length === 0 && <p className="text-soft">No orders yet. Ask Genie for something to eat.</p>}
      <ul className="grid gap-3">
        {shown?.map((order) => (
          <li key={order.order_id} className="grid grid-cols-[1fr_auto] gap-x-4 leading-snug">
            <strong className="font-medium">{order.restaurant_name}</strong>
            <span>{rupees(order.total)}</span>
            <span className="text-soft">{order.items.map((item) => `${item.quantity} × ${item.name}`).join(', ')}</span>
            <span className="text-right text-soft">
              {STATUS_NAMES[order.status]}
              <br />
              {new Date(order.placed_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
            </span>
          </li>
        ))}
      </ul>
      {orders && orders.length > ORDERS_SHOWN && !isAllShown && (
        <Button className="justify-self-start" onClick={() => setIsAllShown(true)}>
          Show all {orders.length}
        </Button>
      )}
    </Block>
  )
}

/** For example "Vegetarian, no peanut". */
function describeFood(profile: Profile): string {
  const diet = profile.diet === 'nonveg' ? 'Eats everything' : DIETS.find((option) => option.value === profile.diet)?.name
  return [diet, ...profile.allergens.map((allergen) => `no ${allergenName(allergen)}`)].join(', ')
}

interface Props {
  profile: Profile
  section: Section
  onProfile: (profile: Profile) => void
  onClose: () => void
}

/** Everything about the account on one page. */
export function Account({ profile, section, onProfile, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [orders, setOrders] = useState<Order[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    dialog.current?.showModal()
    if (section !== 'profile') document.getElementById(`account-${section}`)?.focus()
    callApi<Order[]>('GET', '/api/orders')
      .then(setOrders)
      .catch((problem) => setError(describeError(problem)))
  }, [section])

  return (
    <dialog
      ref={dialog}
      aria-label="Account"
      className="m-auto max-h-[94dvh] w-[min(68rem,96vw)] max-w-none overflow-y-auto rounded-3xl border border-line bg-panel text-text transition duration-200 backdrop:bg-black/60 max-sm:h-dvh max-sm:max-h-none max-sm:w-full max-sm:rounded-none starting:open:scale-95 starting:open:opacity-0"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
    >
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 p-5">
        <header className="flex items-center gap-4">
          <UserFace avatar={profile.avatar} className="size-16" />
          <div className="min-w-0 flex-1 leading-snug">
            <h2 className="truncate text-2xl font-semibold">{profile.name}</h2>
            <p className="truncate text-soft">{profile.email}</p>
            <p>{describeFood(profile)}</p>
          </div>
          <IconButton label="Close" className="self-start" onClick={() => dialog.current?.close()}>
            <X size={20} />
          </IconButton>
        </header>
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-[repeat(2,minmax(0,1fr))]">
          <ProfileBlock key={profile.email} profile={profile} onProfile={onProfile} />
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
            <OrdersBlock orders={orders} error={error} />
            <Block title="Use in Claude or Cursor" id="connect">
              <Connect />
            </Block>
          </div>
        </div>
      </div>
    </dialog>
  )
}
