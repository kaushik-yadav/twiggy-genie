export type Mood = 'calm' | 'thinking' | 'listening' | 'talking'

/** The food people a user can be. Each is a silhouette in a 40 by 40 box. */
const BODIES = {
  momo: 'M20 7c2 0 2 3 4 4 8 2 12 8 12 14 0 6-6 9-16 9S4 31 4 25c0-6 4-12 12-14 2-1 2-4 4-4Z',
  samosa: 'M20 5c1.6 0 2.8 1 3.8 2.8l12 20.6c1.8 3.2-.4 6.6-3.8 6.6H8c-3.4 0-5.6-3.4-3.8-6.6l12-20.6C17.2 6 18.4 5 20 5Z',
  mango: 'M25 5c-1 2-3 3-5 3C10 8 5 15 5 22c0 8 7 13 15 13 9 0 15-7 15-15 0-6-4-11-9-12 0-1 0-2-1-3Z',
  idli: 'M4 21C4 14 11 10 20 10s16 4 16 11-7 11-16 11S4 28 4 21Z',
  chilli: 'M22 4c0 3 1 4 4 5 6 2 9 7 8 13-1 8-9 14-22 14-3 0-3-2-1-3 4-2 4-6 3-11-2-8 2-13 6-14 0-2 0-3 2-4Z',
  chai: 'M7 8h26l-3 24c-.3 2-1.6 3-3.6 3H13.6c-2 0-3.3-1-3.6-3L7 8Z',
  ladoo: 'M20 6a14.5 14.5 0 1 0 0 29 14.5 14.5 0 1 0 0-29Z',
  kulfi: 'M20 4c7 0 11 5 11 11v13c0 2-1 3-3 3h-6v5h-4v-5h-6c-2 0-3-1-3-3V15C9 9 13 4 20 4Z',
}

export type Avatar = keyof typeof BODIES

const FACE_COLORS: Record<Avatar, string> = {
  momo: '#fbe6cf',
  samosa: '#e8a23c',
  mango: '#ffc42e',
  idli: '#fffaf0',
  chilli: '#e5402f',
  chai: '#c98352',
  ladoo: '#f59a2c',
  kulfi: '#f4a3b8',
}

/** The colour behind a big face. */
export const FACE_TILES: Record<Avatar, string> = {
  momo: '#e2725b',
  samosa: '#3f8f95',
  mango: '#e8674a',
  idli: '#4f9a6a',
  chilli: '#f7cf6b',
  chai: '#f3d9a4',
  ladoo: '#7a4f9c',
  kulfi: '#4d86b8',
}

const AVATARS = Object.keys(BODIES) as Avatar[]

function Eyes({ mood, y }: { mood: Mood; y: number }) {
  return (
    <g className={mood === 'thinking' ? 'animate-look' : 'animate-blink'} style={{ transformOrigin: `20px ${y}px` }}>
      <circle cx="15" cy={y} r={mood === 'listening' ? 2.6 : 2.1} />
      <circle cx="25" cy={y} r={mood === 'listening' ? 2.6 : 2.1} />
    </g>
  )
}

function Mouth({ mood, y }: { mood: Mood; y: number }) {
  if (mood !== 'talking') return null
  return (
    <ellipse className="animate-talk" cx="20" cy={y} rx="2.8" ry="2.4" style={{ transformOrigin: `20px ${y}px` }} />
  )
}

/** Genie: a small sprout with eyes. Its mood shows what it is doing. */
export function Genie({ mood = 'calm', className = 'size-9', isTravelling = false }: {
  mood?: Mood
  className?: string
  /** Glides from one page to the next instead of fading. Only one Genie at a time may do this. */
  isTravelling?: boolean
}) {
  return (
    <svg
      viewBox="0 0 40 40"
      className={`${className} shrink-0`}
      style={isTravelling ? { viewTransitionName: 'genie' } : undefined}
      aria-hidden="true"
    >
      <g className="fill-text">
        <path d="M20 13C20 6 14 3.5 8 3.5 8 9.5 13 13 20 13Z" />
        <path d="M20 13c0-5 4-7.5 10-7.5C30 10.5 26 13 20 13Z" />
        <rect x="6" y="12" width="28" height="25" rx="12.5" />
      </g>
      <g className="fill-page">
        <Eyes mood={mood} y={24} />
        <Mouth mood={mood} y={30.5} />
      </g>
    </svg>
  )
}

export function UserFace({ avatar, className = 'size-9' }: { avatar: Avatar; className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={`${className} shrink-0`} aria-hidden="true">
      <path d={BODIES[avatar] ?? BODIES.momo} fill={FACE_COLORS[avatar] ?? FACE_COLORS.momo} stroke="#000" strokeOpacity=".22" />
      <g className="fill-ink">
        <Eyes mood="calm" y={22} />
      </g>
    </svg>
  )
}

export function AvatarPicker({ chosen, isLocked, onPick }: {
  chosen: Avatar
  isLocked: boolean
  onPick: (avatar: Avatar) => void
}) {
  return (
    <div className="grid w-fit grid-cols-8 max-sm:gap-0 sm:gap-1" role="group" aria-label="Your avatar">
      {AVATARS.map((avatar) => (
        <button
          key={avatar}
          type="button"
          aria-label={avatar}
          title={avatar}
          aria-pressed={chosen === avatar}
          disabled={isLocked}
          className={`rounded-xl border-2 p-0.5 transition hover:bg-raised disabled:hover:bg-transparent ${chosen === avatar ? 'border-text' : 'border-transparent'}`}
          onClick={() => onPick(avatar)}
        >
          <UserFace avatar={avatar} className="size-9 max-sm:size-8" />
        </button>
      ))}
    </div>
  )
}
