import type { ReactNode } from 'react'

interface Spot {
  x: number
  y: number
  turn?: number
  size?: number
}

/** Puts a small part, drawn around 0,0, in its place. */
export function At({ x, y, turn = 0, size = 1, children }: Spot & { children: ReactNode }) {
  return <g transform={`translate(${x} ${y}) rotate(${turn}) scale(${size})`}>{children}</g>
}

interface Vessel {
  color: string
  shade: string
  inside?: string
  children?: ReactNode
}

function Shadow({ y = 92, width = 38 }: { y?: number; width?: number }) {
  return <ellipse cx="60" cy={y} rx={width} ry="5" fill="#000" opacity=".22" />
}

export function Bowl({ color, shade, inside = shade, children }: Vessel) {
  return (
    <>
      <Shadow />
      <path d="M12 46c0 28 18 46 48 46s48-18 48-46Z" fill={color} />
      <path d="M108 46c0 28-18 46-48 46-5 0-9-.5-13-1.400 32-4 47-22 47-44.600Z" fill={shade} />
      <ellipse cx="60" cy="46" rx="48" ry="21" fill={color} />
      <ellipse cx="60" cy="47" rx="43" ry="17.500" fill={inside} />
      {children}
    </>
  )
}

/** The round pot that biryani is cooked and served in. */
export function Handi({ color, shade, inside = shade, children }: Vessel) {
  return (
    <>
      <Shadow width={34} />
      <path d="M20 44C2 58 14 93 60 93s58-35 40-49Z" fill={color} />
      <path d="M100 44c18 14 6 49-40 49-6 0-11-.6-16-1.600C86 88 98 64 86 44Z" fill={shade} />
      <ellipse cx="60" cy="43" rx="44" ry="18" fill={color} />
      <ellipse cx="60" cy="44" rx="39" ry="14.500" fill={inside} />
      {children}
    </>
  )
}

/** The iron pan with two rings. */
export function Kadai({ children }: { children: ReactNode }) {
  return (
    <>
      <path d="M13 42C-2 34-2 58 14 54M107 42c15-8 15 16-1 12" stroke="#24272c" strokeWidth="5" fill="none" />
      <Bowl color="#4a5059" shade="#30343a">
        {children}
      </Bowl>
    </>
  )
}

export function Plate({ color, shade, children }: Vessel) {
  return (
    <>
      <Shadow y={88} width={46} />
      <ellipse cx="60" cy="64" rx="57" ry="28" fill={shade} />
      <ellipse cx="60" cy="61" rx="57" ry="28" fill={color} />
      <ellipse cx="60" cy="61" rx="45" ry="20.500" fill={shade} opacity=".45" />
      {children}
    </>
  )
}

export function BananaLeaf({ children }: { children: ReactNode }) {
  return (
    <>
      <Shadow y={88} width={48} />
      <path d="M2 66C16 40 92 32 119 52c-8 32-88 46-117 14Z" fill="#2f8a4a" />
      <path d="M2 66c28-2 80-4 117-14-8 32-88 46-117 14Z" fill="#267540" />
      <path d="M4 66c30-1 78-4 113-13" stroke="#8fcf7c" strokeWidth="2" fill="none" />
      <path d="M26 65l-6-12M46 64l-5-17M88 59l8-16M34 65l3 14M58 63l4 19M84 60l8 15" stroke="#3fa35c" strokeWidth="1.500" />
      {children}
    </>
  )
}

/** A small round bowl for a chutney, a curry or curd. */
export function Dip({ x, y, size = 1, color, rim = '#dfe4e8' }: Spot & { color: string; rim?: string }) {
  return (
    <At x={x} y={y} size={size}>
      <path d="M-14 0c0 10 5 15 14 15S14 10 14 0Z" fill={rim} />
      <path d="M14 0C14 10 9 15 0 15c-2 0-4-.2-5-.6C5 13 9 8 9 0Z" fill="#000" opacity=".14" />
      <ellipse rx="14" ry="6.500" fill={rim} />
      <ellipse cy=".5" rx="11.500" ry="4.800" fill={color} />
      <ellipse cx="-4" cy="-.8" rx="3.500" ry="1" fill="#fff" opacity=".45" />
    </At>
  )
}

/** The sauce in a bowl, with light on it. */
export function Gravy({ color, light }: { color: string; light: string }) {
  return (
    <>
      <ellipse cx="60" cy="47.500" rx="41.500" ry="16" fill={color} />
      <path d="M22 43c6-7 20-11 38-11 8 0 16 1 22 2.500-20-1-44 1-60 8.500Z" fill={light} />
    </>
  )
}

/** The same "random" numbers on every visit. */
function rollDice(seed: number): () => number {
  let state = seed
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}

interface Heap {
  base: string
  shade: string
  grains: string[]
  seed: number
  count?: number
  /** Long for rice, close to 1 for round grains. */
  length?: number
}

/** A heap of rice or small grains above the rim of a bowl. */
export function Mound({ base, shade, grains, seed, count = 95, length = 2.900 }: Heap) {
  const roll = rollDice(seed)
  const pieces = Array.from({ length: count }, (_, index) => {
    const angle = roll() * Math.PI * 2
    const reach = Math.sqrt(roll()) * 0.93
    const y = Math.sin(angle) * reach
    return {
      x: 60 + Math.cos(angle) * reach * 37,
      y: 44 + y * (y < 0 ? 31 : 11),
      turn: roll() * 180,
      color: grains[index % grains.length],
    }
  })
  return (
    <>
      <path d="M20 45C20 23 38 11 60 11s40 12 40 34c-6 15-74 15-80 0Z" fill={base} />
      <path d="M100 45c-6 15-74 15-80 0 22 7 60 6 70-20 6 5 10 12 10 20Z" fill={shade} />
      {pieces.map((piece, index) => (
        <ellipse
          key={index}
          rx={length}
          ry="1.200"
          fill={piece.color}
          transform={`translate(${piece.x.toFixed(1)} ${piece.y.toFixed(1)}) rotate(${piece.turn.toFixed(0)})`}
        />
      ))}
    </>
  )
}

export function Coriander(spot: Spot) {
  return (
    <At {...spot}>
      <path d="M0 9V0" stroke="#2c7a37" strokeWidth="1.600" />
      <path d="M0 3c-5 1-8-1-8-4s3-4 5-3c-1-4 1-6 3-6s4 2 3 6c2-1 5 0 5 3s-3 5-8 4Z" fill="#3fa34a" />
      <path d="M0 3v-9M0 1l-5-2M0 1l5-2" stroke="#7ccf6f" strokeWidth="1" fill="none" />
    </At>
  )
}

/** One long leaf: a curry leaf, mint or salad. */
export function Leaf({ color = '#2f8a43', ...spot }: Spot & { color?: string }) {
  return (
    <At {...spot}>
      <path d="M-9 0C-5-6 4-6 10 0 4 6-5 6-9 0Z" fill={color} />
      <path d="M-8 0H8" stroke="#fff" strokeWidth=".9" opacity=".4" />
    </At>
  )
}

export function Chilli({ color = '#d92d20', ...spot }: Spot & { color?: string }) {
  return (
    <At {...spot}>
      <path d="M-11-3c7-2 16 0 22 7C1 7-9 5-11-3Z" fill={color} />
      <path d="M-8-1.500c5-.5 10 .5 14 3" stroke="#fff" strokeWidth="1.200" fill="none" opacity=".5" strokeLinecap="round" />
      <path d="M-10-2c-3-1-4-3-4-5" stroke="#3b8a3c" strokeWidth="2.200" fill="none" strokeLinecap="round" />
    </At>
  )
}

export function LemonSlice(spot: Spot) {
  return (
    <At {...spot}>
      <circle r="9" fill="#f2b705" />
      <circle r="7.400" fill="#fff6c9" />
      <circle r="6.400" fill="#ffdf4d" />
      <path d="M0-6.400V6.400M-5.500-3.200l11 6.400M-5.500 3.200l11-6.400" stroke="#fff6c9" strokeWidth="1.300" />
    </At>
  )
}

interface CubeColors {
  top: string
  left: string
  right: string
}

export const PANEER: CubeColors = { top: '#fffaf0', left: '#f3e3c3', right: '#dfc79b' }
export const ROASTED_PANEER: CubeColors = { top: '#ffb347', left: '#f08a24', right: '#c9641a' }

export function Cube({ top, left, right, children, ...spot }: Spot & CubeColors & { children?: ReactNode }) {
  return (
    <At {...spot}>
      <path d="M0-8l10 5v8L0 10l-10-5v-8Z" fill={left} stroke={left} strokeWidth="1.500" strokeLinejoin="round" />
      <path d="M10-3v8L0 10V2Z" fill={right} stroke={right} strokeWidth="1.500" strokeLinejoin="round" />
      <path d="M0-8l10 5L0 2l-10-5Z" fill={top} stroke={top} strokeWidth="1.500" strokeLinejoin="round" />
      {children}
    </At>
  )
}

/** A round piece with light from the top left. */
export function Ball({ color, light, shade, ...spot }: Spot & { color: string; light: string; shade: string }) {
  return (
    <At {...spot}>
      <circle r="11" fill={shade} />
      <circle cx="-1" cy="-1.200" r="9.800" fill={color} />
      <ellipse cx="-4" cy="-5" rx="3.600" ry="2.200" fill={light} transform="rotate(-30 -4 -5)" />
    </At>
  )
}

export function Drumstick({ color = '#c8641f', light = '#eb9442', ...spot }: Spot & { color?: string; light?: string }) {
  return (
    <At {...spot}>
      <path d="M10 9l14 9" stroke="#b98a63" strokeWidth="10" strokeLinecap="round" />
      <path d="M8 6L23 17" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
      <circle cx="25" cy="15" r="3.600" fill="#fff" />
      <circle cx="22" cy="19.500" r="3.600" fill="#fff" />
      <path d="M-15-3C-15-14-3-17 5-10c7 6 10 13 9 19-6 3-15 3-21 0-5-2-8-6-8-12Z" fill={color} />
      <path d="M-11-5c1-6 8-8 13-4" stroke={light} strokeWidth="4" fill="none" strokeLinecap="round" />
    </At>
  )
}

/** Meat on a round bone. */
export function MeatOnBone({ color = '#8c3a1e', light = '#b9592f', ...spot }: Spot & { color?: string; light?: string }) {
  return (
    <At {...spot}>
      <path d="M-14 1c-1-9 7-13 15-12S16-4 14 4 3 13-4 11-13 8-14 1Z" fill={color} />
      <path d="M-10-2c1-4 5-6 9-6" stroke={light} strokeWidth="3.500" fill="none" strokeLinecap="round" />
      <circle cx="4" cy="1" r="5" fill="#f6e4c8" />
      <circle cx="4" cy="1" r="2.200" fill="#b98a63" />
    </At>
  )
}

export function HalfEgg(spot: Spot) {
  return (
    <At {...spot}>
      <path d="M-13 2C-13-7-5-11 2-10S14-3 13 4-1 12-6 10s-7-4-7-8Z" fill="#d9d2c3" />
      <path d="M-13 0C-13-8-5-12 2-11S14-4 13 2-1 10-6 8s-7-4-7-8Z" fill="#fffdf6" />
      <circle cx="1" cy="-1" r="5.800" fill="#f7a71b" />
      <ellipse cx="-1" cy="-3" rx="2" ry="1.200" fill="#ffd673" />
    </At>
  )
}

export function Prawn(spot: Spot) {
  return (
    <At {...spot}>
      <path d="M9-9C-3-15-14-6-11 5S5 16 11 8" stroke="#e8623a" strokeWidth="9" fill="none" strokeLinecap="round" />
      <path d="M8-10C-3-14-12-6-10 3" stroke="#ff9d72" strokeWidth="3.500" fill="none" strokeLinecap="round" />
      <path d="M-1-15l2 7M-10-9l6 4M-15 2l8-1M-10 13l5-7M1 17l0-8" stroke="#b8431f" strokeWidth="1.500" />
      <path d="M10 8l9-4-2 6 4 5-10-1Z" fill="#c94a22" />
      <circle cx="9" cy="-10" r="1.500" fill="#2b1206" />
    </At>
  )
}

/** Cream poured in a ring over a gravy. */
export function CreamSwirl({ color = '#fff4e2' }: { color?: string }) {
  return (
    <path
      d="M40 47c2-8 34-10 39-1 3 7-26 10-28 3-1-5 14-6 17-2"
      stroke={color}
      strokeWidth="2.800"
      fill="none"
      strokeLinecap="round"
    />
  )
}

export function Butter(spot: Spot) {
  return <Cube {...spot} top="#fff2a8" left="#ffdd55" right="#eab92e" />
}

export function Peanut(spot: Spot) {
  return (
    <At {...spot}>
      <ellipse rx="5" ry="3.200" fill="#c98a3c" />
      <ellipse cx="-.6" cy="-.6" rx="4.200" ry="2.500" fill="#f5d9a2" />
      <path d="M-3.500-.5h6" stroke="#c98a3c" strokeWidth=".8" />
    </At>
  )
}

export function Cashew(spot: Spot) {
  return (
    <At {...spot}>
      <path d="M-5 2C-4-3 2-4 5 0" stroke="#d9a75c" strokeWidth="5" fill="none" strokeLinecap="round" />
      <path d="M-5 1.500C-4-3 2-4.500 5-.6" stroke="#fbe3b4" strokeWidth="3.400" fill="none" strokeLinecap="round" />
    </At>
  )
}
