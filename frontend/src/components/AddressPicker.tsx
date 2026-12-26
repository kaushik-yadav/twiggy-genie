import { LoaderCircle, LocateFixed, MapPin, Search } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { ApiError, callApi } from '../api'
import { CITIES } from '../food'
import type { Address, Place } from '../types'
import { Field, INPUT_LOOK, Notice } from './ui'

const SHORTEST_SEARCH = 3
const TYPING_PAUSE_MS = 280
const LONGEST_LINE = 200
const CHOICE_LOOK =
  'rounded-full border px-3 py-1 text-[0.95rem] transition active:scale-95'

interface Props {
  /** The saved address, when there is one. */
  address?: Address
  onChange: (address: Address | null) => void
  onPlace?: (title: string) => void
}

function askForLocation(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(resolve, reject, { enableHighAccuracy: true, timeout: 10_000 })
  })
}

function explainLocation(error: unknown): string {
  if (error instanceof ApiError) return error.message
  const isRefused = error instanceof GeolocationPositionError && error.code === error.PERMISSION_DENIED
  return isRefused ? 'Your browser did not share the location. Search for your area.' : 'Your location was not found. Search for your area.'
}

/** Search while typing. Only the answer to the newest text is shown. */
function usePlaces(text: string, isOn: boolean) {
  const [places, setPlaces] = useState<Place[] | null>(null)
  const [isSearching, setIsSearching] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setPlaces(null)
    setError('')
    if (!isOn || text.trim().length < SHORTEST_SEARCH) {
      setIsSearching(false)
      return
    }
    let isOld = false
    setIsSearching(true)
    const timer = setTimeout(() => {
      callApi<Place[]>('POST', '/api/places/search', { text })
        .then((found) => !isOld && setPlaces(found))
        .catch((problem) => {
          if (!isOld) setError(problem instanceof ApiError ? problem.message : 'The search did not answer.')
        })
        .finally(() => !isOld && setIsSearching(false))
    }, TYPING_PAUSE_MS)
    return () => {
      isOld = true
      clearTimeout(timer)
    }
  }, [text, isOn])

  return { places, isSearching, error }
}

/** Without the map: type the address and choose one of our cities. */
function PlainAddress({ onChange }: { onChange: (address: Address | null) => void }) {
  const [line, setLine] = useState('')
  const [city, setCity] = useState('')

  function change(nextLine: string, nextCity: string): void {
    setLine(nextLine)
    setCity(nextCity)
    onChange(nextLine.trim() && nextCity ? { line: nextLine.trim(), city: nextCity } : null)
  }

  return (
    <div className="grid gap-3">
      <Field label="Address" isRequired>
        <input
          className={INPUT_LOOK}
          autoComplete="street-address"
          maxLength={LONGEST_LINE}
          value={line}
          required
          onChange={(event) => change(event.target.value, city)}
        />
      </Field>
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="City">
        {CITIES.map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={name === city}
            className={`${CHOICE_LOOK} ${name === city ? 'border-text bg-text text-page' : 'border-control hover:border-text'}`}
            onClick={() => change(line, name)}
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  )
}

/** Find an address like in a delivery app: share the location, or type an area or PIN code. */
export function AddressPicker({ address, onChange, onPlace }: Props) {
  const [text, setText] = useState('')
  const [picked, setPicked] = useState<Place | null>(null)
  const [house, setHouse] = useState('')
  const [isLocating, setIsLocating] = useState(false)
  const [locationProblem, setLocationProblem] = useState('')
  const [isPlain, setIsPlain] = useState(false)
  const [marked, setMarked] = useState(0)
  const search = useRef<HTMLInputElement>(null)
  const houseField = useRef<HTMLInputElement>(null)
  const listId = useId()
  const { places, isSearching, error } = usePlaces(text, !picked)
  const options = places ?? []

  useEffect(() => setMarked(0), [places])

  function report(place: Place | null, houseText: string): void {
    if (!place?.city) {
      onChange(null)
      return
    }
    const parts = [houseText.trim(), place.title, place.detail].filter(Boolean)
    onChange({ line: parts.join(', ').slice(0, LONGEST_LINE), city: place.city, lat: place.lat, lng: place.lng })
  }

  function pick(place: Place): void {
    setPicked(place)
    setLocationProblem('')
    report(place, house)
    onPlace?.(place.city ? place.title : '')
    if (place.city) requestAnimationFrame(() => houseField.current?.focus())
  }

  function searchAgain(): void {
    setPicked(null)
    setText('')
    report(null, house)
    onPlace?.('')
    requestAnimationFrame(() => search.current?.focus())
  }

  async function useLocation(): Promise<void> {
    setIsLocating(true)
    setLocationProblem('')
    try {
      const { coords } = await askForLocation()
      const spot = { lat: coords.latitude, lng: coords.longitude }
      const [nearest] = await callApi<Place[]>('POST', '/api/places/here', spot)
      if (nearest) pick({ ...nearest, ...spot })
      else setLocationProblem('No address was found there. Search for your area.')
    } catch (problem) {
      setLocationProblem(explainLocation(problem))
    } finally {
      setIsLocating(false)
    }
  }

  function moveMark(event: KeyboardEvent): void {
    if (options.length === 0) return
    if (event.key === 'ArrowDown') setMarked((marked + 1) % options.length)
    else if (event.key === 'ArrowUp') setMarked((marked - 1 + options.length) % options.length)
    else if (event.key === 'Enter') pick(options[marked])
    else return
    event.preventDefault()
  }

  if (isPlain) return <PlainAddress onChange={onChange} />
  if (picked) {
    return (
      <motion.div className="grid gap-3" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
        <div className="flex items-start gap-3 rounded-2xl border border-text p-3.5 leading-snug">
          <motion.span initial={{ y: -22, opacity: 0 }} animate={{ y: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 420, damping: 14 }}>
            <MapPin size={20} />
          </motion.span>
          <p className="min-w-0 flex-1">
            <strong className="block font-semibold">{picked.title}</strong>
            <span className="text-soft">{picked.detail}</span>
          </p>
          <button type="button" className="font-medium underline underline-offset-4" onClick={searchAgain}>
            Change
          </button>
        </div>
        {picked.city ? (
          <Field label="Flat, floor or landmark">
            <input
              ref={houseField}
              className={INPUT_LOOK}
              maxLength={80}
              placeholder="Optional, helps the rider"
              value={house}
              onChange={(event) => {
                setHouse(event.target.value)
                report(picked, event.target.value)
              }}
            />
          </Field>
        ) : (
          <Notice>Twiggy does not deliver there yet. It is in {CITIES.join(', ')}.</Notice>
        )}
      </motion.div>
    )
  }

  const isListOpen = places !== null
  return (
    <div className="grid gap-2.5">
      <Field label="Delivery address" isRequired>
        <span className="relative">
          <Search size={17} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-soft" />
          <input
            ref={search}
            role="combobox"
            aria-expanded={isListOpen}
            aria-controls={listId}
            aria-activedescendant={options.length > 0 ? `${listId}-${marked}` : undefined}
            aria-autocomplete="list"
            autoComplete="off"
            maxLength={100}
            className={`${INPUT_LOOK} pr-11 pl-10`}
            placeholder={address ? address.line : 'Area, street or PIN code'}
            value={text}
            required={!address}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={moveMark}
          />
          {isSearching && <LoaderCircle size={17} className="absolute top-1/2 right-3.5 -mt-2 animate-spin text-soft" />}
        </span>
      </Field>
      <AnimatePresence initial={false}>
        {isListOpen && (
          <motion.ul
            id={listId}
            role="listbox"
            aria-label="Addresses"
            className="overflow-hidden rounded-2xl border border-line bg-page"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.25, ease: [0.2, 0.8, 0.2, 1] }}
          >
            {options.map((place, position) => (
              <li
                key={`${place.title} ${place.detail}`}
                id={`${listId}-${position}`}
                role="option"
                aria-selected={position === marked}
                className={`flex cursor-pointer items-start gap-3 px-3.5 py-2 leading-snug ${position === marked ? 'bg-raised' : ''} ${place.city ? '' : 'opacity-60'}`}
                onPointerMove={() => setMarked(position)}
                onClick={() => pick(place)}
              >
                <MapPin size={16} className="mt-0.5 shrink-0 text-soft" />
                <span className="min-w-0">
                  <span className="block truncate font-medium">{place.title}</span>
                  <span className="block truncate text-[0.95rem] text-soft">
                    {place.city ? place.detail : `${place.detail}, no delivery yet`}
                  </span>
                </span>
              </li>
            ))}
            {options.length === 0 && <li className="px-3.5 py-2.5 text-soft">Nothing found. Try the area or PIN code.</li>}
          </motion.ul>
        )}
      </AnimatePresence>
      <button
        type="button"
        className="flex min-h-11 items-center gap-3 rounded-2xl border border-dashed border-control px-3.5 text-left font-medium transition hover:border-text hover:bg-raised disabled:opacity-60"
        disabled={isLocating}
        onClick={useLocation}
      >
        {isLocating ? <LoaderCircle size={18} className="animate-spin" /> : <LocateFixed size={18} />}
        {isLocating ? 'Finding you' : 'Use my current location'}
      </button>
      {(error || locationProblem) && <Notice isBad>{error || locationProblem}</Notice>}
      <p className="flex flex-wrap justify-between gap-x-4 text-[0.9rem] text-soft">
        <button type="button" className="underline underline-offset-4 hover:text-text" onClick={() => setIsPlain(true)}>
          Type it myself
        </button>
        <span>Map data from OpenStreetMap</span>
      </p>
    </div>
  )
}
