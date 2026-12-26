import { LogOut, MapPin, Moon, Sun } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { callApi, describeError } from '../api'
import { Connect } from '../components/Connect'
import { AvatarPicker, UserFace } from '../components/Face'
import { MoneyField } from '../components/MoneyField'
import { Preferences } from '../components/Preferences'
import { Button, Field, INPUT_LOOK, Notice } from '../components/ui'
import { isDemo } from '../demos'
import { useTheme } from '../theme'
import type { Cart, Profile } from '../types'

interface Props {
  profile: Profile
  cart: Cart | null
  isBusy: boolean
  /** Opened from 'Change' beside the list of food. */
  isFoodFirst: boolean
  onProfile: (profile: Profile) => void
  onCart: (cart: Cart) => void
  onAddress: () => void
  onLogOut: () => void
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid content-start gap-4 rounded-[2rem] border border-line bg-panel p-6">
      <h2 className="text-xl font-bold tracking-tight">{title}</h2>
      {children}
    </section>
  )
}

function ProfileForm({ profile, onProfile }: { profile: Profile; onProfile: (profile: Profile) => void }) {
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
    void save({ name: form.get('name'), budget: budget ? Number(budget) : null })
  }

  return (
    <>
      <AvatarPicker chosen={profile.avatar} isLocked={isLocked || isSaving} onPick={(avatar) => save({ avatar })} />
      <form className="grid gap-3" onSubmit={submit} onChange={() => setIsSaved(false)}>
        <fieldset disabled={isLocked} className="grid gap-3 disabled:opacity-70 sm:grid-cols-2">
          <Field label="Name" isRequired>
            <input name="name" className={INPUT_LOOK} autoComplete="name" maxLength={200} defaultValue={profile.name} required />
          </Field>
          <div className="grid gap-1 text-[0.95rem] font-medium">
            <label htmlFor="account-budget">Usual budget</label>
            <MoneyField id="account-budget" name="budget" amount={profile.budget} isLocked={isLocked} emptyText="No limit" />
          </div>
        </fieldset>
        {error && <Notice isBad>{error}</Notice>}
        {isLocked ? (
          <p className="text-soft">Visitors share this demo account, so it cannot be changed.</p>
        ) : (
          <div className="flex items-center gap-4">
            <Button type="submit" look="solid" className="!rounded-full !px-6" disabled={isSaving}>
              {isSaving ? 'Saving' : 'Save changes'}
            </Button>
            <p role="status" className="text-soft">
              {isSaved && 'Saved'}
            </p>
          </div>
        )}
      </form>
    </>
  )
}

/** Everything that belongs to the person: food, address, assistants, and the look of the app. */
export function AccountPage({ profile, cart, isBusy, isFoodFirst, onProfile, onCart, onAddress, onLogOut }: Props) {
  const food = useRef<HTMLDivElement>(null)
  const [theme, switchTheme] = useTheme()

  useEffect(() => {
    if (isFoodFirst) food.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, [isFoodFirst])

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)] items-start gap-4 px-4 pt-5 pb-28 lg:grid-cols-2">
        <header className="flex items-center gap-4 px-2 pb-2 lg:col-span-2">
          <UserFace avatar={profile.avatar} className="size-18" />
          <div className="min-w-0 leading-snug">
            <h1 className="truncate text-3xl font-bold tracking-tight">{profile.name}</h1>
            <p className="truncate text-soft">{profile.email}</p>
          </div>
        </header>
        <div className="grid gap-4">
          <div ref={food} className="scroll-mt-4">
            <Block title="What you eat">
              {cart && <Preferences profile={profile} cart={cart} isBusy={isBusy} onProfile={onProfile} onCart={onCart} />}
            </Block>
          </div>
          <Block title="You">
            <ProfileForm key={profile.email} profile={profile} onProfile={onProfile} />
          </Block>
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
          <Block title="Delivery address">
            <p className="flex items-start gap-3 leading-snug">
              <MapPin size={20} className="mt-0.5 shrink-0" />
              <span className="flex-1">
                {profile.address.line}, {profile.address.city}
              </span>
              {!isDemo(profile) && (
                <button type="button" className="font-medium underline underline-offset-4" onClick={onAddress}>
                  Change
                </button>
              )}
            </p>
          </Block>
          <Block title="Use in Claude or Cursor">
            <Connect />
          </Block>
          <div className="flex flex-wrap gap-3">
            <Button className="flex-1 !rounded-full" onClick={switchTheme}>
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
              {theme === 'dark' ? 'Light theme' : 'Dark theme'}
            </Button>
            <Button className="flex-1 !rounded-full" onClick={onLogOut}>
              <LogOut size={18} /> Log out
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
