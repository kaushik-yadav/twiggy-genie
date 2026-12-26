import {
  At, Bowl, Cashew, Chilli, Coriander, Cube, Drumstick, Gravy, HalfEgg, Handi, Leaf, LemonSlice, MeatOnBone, Mound, PANEER, Peanut, Plate,
} from './parts'

const BIRYANI_GRAINS = ['#fffaf0', '#ffd257', '#fffaf0', '#f59a23', '#ffe9a8']

function Biryani({ seed }: { seed: number }) {
  return <Mound base="#fbe3a2" shade="#eebf62" grains={BIRYANI_GRAINS} seed={seed} />
}

function FriedOnions() {
  return (
    <path
      d="M34 28q6-5 9 0M72 20q6-3 8 2M48 48q5 4 9 0M80 40q5-3 8 1M27 42q4 4 8 1"
      stroke="#8a4513"
      strokeWidth="2.200"
      fill="none"
      strokeLinecap="round"
    />
  )
}

function Peas({ spots }: { spots: [number, number][] }) {
  return (
    <>
      {spots.map(([x, y]) => (
        <g key={`${x} ${y}`}>
          <circle cx={x} cy={y} r="3.400" fill="#4caf3f" />
          <circle cx={x - 1} cy={y - 1.200} r="1.100" fill="#b5ea93" />
        </g>
      ))}
    </>
  )
}

function Carrots({ spots }: { spots: [number, number, number][] }) {
  return (
    <>
      {spots.map(([x, y, turn]) => (
        <rect key={`${x} ${y}`} x={x - 3.500} y={y - 2.200} width="7" height="4.400" rx="1.200" fill="#f47c20" transform={`rotate(${turn} ${x} ${y})`} />
      ))}
    </>
  )
}

export const ChickenBiryani = () => (
  <Handi color="#cf7a3e" shade="#a55526" inside="#7d3f1b">
    <Biryani seed={11} />
    <FriedOnions />
    <Drumstick x={58} y={27} turn={-18} size={1.050} />
    <Leaf x={36} y={34} turn={-50} size={0.700} color="#3fa34a" />
    <Leaf x={43} y={39} turn={20} size={0.700} color="#2f8a43" />
  </Handi>
)

export const VegBiryani = () => (
  <Handi color="#b5533a" shade="#8a3826" inside="#66291b">
    <Biryani seed={23} />
    <Peas spots={[[40, 26], [58, 19], [74, 30], [50, 40], [84, 42], [32, 42]]} />
    <Carrots spots={[[50, 28, 30], [67, 22, -25], [40, 38, -10], [66, 41, 20], [80, 34, 60]]} />
    <path d="M54 33l9-3M73 38l8 2M33 34l7-3" stroke="#6cb33f" strokeWidth="3.400" strokeLinecap="round" />
    <Cashew x={43} y={33} turn={-20} />
    <Cashew x={77} y={22} turn={30} />
    <Coriander x={60} y={12} size={1.100} />
  </Handi>
)

export const EggBiryani = () => (
  <Handi color="#d9a441" shade="#ae7a22" inside="#82570f">
    <Biryani seed={37} />
    <FriedOnions />
    <HalfEgg x={46} y={26} turn={-14} size={1.050} />
    <HalfEgg x={73} y={32} turn={16} size={1.050} />
    <Coriander x={60} y={42} />
  </Handi>
)

export const PaneerBiryani = () => (
  <Handi color="#4f8a8b" shade="#33686a" inside="#214b4d">
    <Biryani seed={41} />
    <Cube x={43} y={28} {...PANEER} />
    <Cube x={62} y={20} {...PANEER} />
    <Cube x={77} y={33} {...PANEER} />
    <Cube x={56} y={40} size={0.850} {...PANEER} />
    <Cashew x={51} y={16} turn={-15} />
    <Cashew x={70} y={44} turn={20} />
    <Leaf x={33} y={40} turn={-30} size={0.700} />
    <Leaf x={88} y={43} turn={40} size={0.600} />
  </Handi>
)

export const MuttonBiryani = () => (
  <Handi color="#8d5a3c" shade="#673c25" inside="#472612">
    <Biryani seed={53} />
    <MeatOnBone x={45} y={28} turn={-12} />
    <MeatOnBone x={73} y={30} turn={24} size={0.950} />
    <FriedOnions />
    <Leaf x={59} y={14} turn={-20} size={0.700} color="#3fa34a" />
    <Leaf x={58} y={42} turn={30} size={0.700} color="#3fa34a" />
  </Handi>
)

export const LemonRice = () => (
  <Bowl color="#3d8f5a" shade="#286b40">
    <Mound base="#ffe25e" shade="#f0bd2c" grains={['#fff3a6', '#ffd52e', '#fff9cf']} seed={61} />
    <LemonSlice x={76} y={25} turn={15} />
    <Leaf x={43} y={24} turn={-35} size={0.900} />
    <Leaf x={53} y={36} turn={15} size={0.900} />
    <Chilli x={40} y={39} size={0.750} />
    <Peanut x={61} y={25} turn={25} />
    <Peanut x={67} y={43} turn={-20} />
    <Peanut x={86} y={39} turn={40} />
    <Peanut x={50} y={46} turn={10} />
    <path d="M60 18h.1M66 38h.1M50 17h.1M83 42h.1M30 34h.1M70 45h.1" stroke="#3b2413" strokeWidth="2.600" strokeLinecap="round" />
  </Bowl>
)

export const JeeraRice = () => (
  <Bowl color="#c9874a" shade="#9c602b">
    <Mound base="#fffdf5" shade="#e4dcc8" grains={['#ffffff', '#efe8d6', '#ffffff', '#f6efdf']} seed={71} />
    <path
      d="M38 26l4 2M52 18l4-1M66 22l3 3M78 30l4-2M45 38l4-2M60 33l4 2M73 42l4-1M30 40l3-3M56 45l4 1"
      stroke="#7a4a1e"
      strokeWidth="2.200"
      strokeLinecap="round"
    />
    <Coriander x={60} y={9} size={1.200} />
  </Bowl>
)

export const SchezwanRice = () => (
  <Bowl color="#2b2f38" shade="#171a20">
    <Mound base="#e9682f" shade="#c2451a" grains={['#ffa25c', '#f27c38', '#ffc48a', '#d64a1d']} seed={83} />
    <Carrots spots={[[45, 24, 30], [70, 36, -20], [36, 40, 10]]} />
    <path d="M56 18l8 3M74 25l6 5M50 36l7-2M84 42l5-4" stroke="#4caf3f" strokeWidth="3.400" strokeLinecap="round" />
    <Chilli x={57} y={31} turn={55} />
    <path d="M78 40L112 6M85 43L118 13" stroke="#e8c48f" strokeWidth="3.400" strokeLinecap="round" />
  </Bowl>
)

export const EggFriedRice = () => (
  <Bowl color="#3579b8" shade="#22598f">
    <Mound base="#fbe7b5" shade="#e6c377" grains={['#fffaf0', '#f7d98c', '#fff3cf']} seed={97} />
    <Peas spots={[[32, 38], [40, 46], [88, 42], [78, 47], [60, 50]]} />
    <Carrots spots={[[84, 33, 40], [50, 47, -15], [70, 50, 10]]} />
    <path d="M38 28c-4-11 9-18 20-15 9-6 25 0 24 11 5 9-8 15-18 12-10 4-23 1-26-8Z" fill="#fffef9" />
    <path d="M38 28c3 9 16 12 26 8 10 3 23-3 18-12 1 8-8 11-18 9-10 3-21 1-26-5Z" fill="#e5dcc6" />
    <circle cx="60" cy="23" r="7.500" fill="#f9a51a" />
    <ellipse cx="57.500" cy="20.500" rx="2.600" ry="1.600" fill="#ffe08a" />
  </Bowl>
)

export const Khichdi = () => (
  <Bowl color="#b86a3d" shade="#8d4a25">
    <Mound base="#f3c64c" shade="#d9a02a" grains={['#ffe08a', '#e3ad33', '#f9d468']} seed={103} length={1.700} count={120} />
    <Peas spots={[[38, 32], [74, 26], [84, 40], [48, 44]]} />
    <Carrots spots={[[52, 21, 20], [72, 40, -20], [32, 43, 40]]} />
    <Coriander x={61} y={11} size={1.200} />
  </Bowl>
)

export const Upma = () => (
  <Plate color="#5b7fa6" shade="#40607f">
    <path d="M24 64C24 36 40 26 60 26s36 10 36 38c-10 14-62 14-72 0Z" fill="#fbeecb" />
    <path d="M96 64c-10 14-62 14-72 0 24 6 54 2 62-24 7 6 10 14 10 24Z" fill="#e9d29b" />
    <Peas spots={[[44, 42], [66, 37], [78, 56], [52, 60]]} />
    <Carrots spots={[[56, 47, 25], [38, 56, -20], [73, 47, 50]]} />
    <Leaf x={59} y={31} turn={-25} />
    <Cashew x={46} y={57} turn={-15} size={1.200} />
    <Cashew x={63} y={45} turn={25} size={1.200} />
    <Cashew x={82} y={64} turn={-10} size={1.200} />
    <Leaf x={66} y={62} turn={12} size={0.850} />
    <path d="M48 34h.1M72 32h.1M34 60h.1M62 54h.1M84 48h.1M46 52h.1" stroke="#3b2413" strokeWidth="2.800" strokeLinecap="round" />
  </Plate>
)

export const QuinoaSalad = () => (
  <Bowl color="#f4f1ea" shade="#d5cfc2" inside="#c2baa9">
    <Mound base="#e8cf9c" shade="#cba768" grains={['#fff0cd', '#d9b577', '#a8552f', '#f7e0b0']} seed={113} length={1.500} count={130} />
    <At x={42} y={25} turn={-20}>
      <ellipse rx="9.500" ry="8" fill="#4d9e45" />
      <ellipse rx="7.800" ry="6.400" fill="#d6f0b4" />
      <path d="M-3-1h.1M3-1h.1M0 3h.1" stroke="#8fc46e" strokeWidth="2.200" strokeLinecap="round" />
    </At>
    <circle cx="66" cy="20" r="7.500" fill="#e23b2e" />
    <ellipse cx="63.500" cy="17" rx="2.500" ry="1.600" fill="#ff9c8c" />
    <circle cx="80" cy="33" r="7" fill="#e23b2e" />
    <ellipse cx="78" cy="30.500" rx="2.200" ry="1.400" fill="#ff9c8c" />
    <Leaf x={55} y={38} turn={-10} size={1.100} color="#57a63a" />
    <Cashew x={52} y={16} turn={-20} />
    <Cashew x={68} y={33} turn={15} />
    <Leaf x={85} y={45} turn={30} color="#3f8f36" />
    <path d="M36 41h.1M43 45h.1M71 44h.1M58 28h.1" stroke="#c2185b" strokeWidth="5" strokeLinecap="round" />
  </Bowl>
)

export const SproutsChaat = () => (
  <Bowl color="#e2574c" shade="#b53a31">
    <Gravy color="#5d7a2a" light="#7a9a3a" />
    <Mound base="#a9c95a" shade="#7fa337" grains={['#d4e88f', '#8fb544']} seed={127} count={26} length={3} />
    {[[36, 34, 0], [48, 22, 40], [62, 18, -30], [76, 27, 80], [86, 42, 10], [58, 34, 120], [42, 45, -20], [72, 43, 200]].map(([x, y, turn]) => (
      <At key={x} x={x} y={y} turn={turn}>
        <path d="M2 1c6 0 7-6 12-5" stroke="#fdf8e3" strokeWidth="2.400" fill="none" strokeLinecap="round" />
        <ellipse rx="5" ry="4" fill="#6d9a2c" />
        <ellipse cx="-1.200" cy="-1.300" rx="2" ry="1.200" fill="#d4ed92" />
      </At>
    ))}
    <path d="M52 27l5 3-4 4-5-3ZM68 35l6 1-3 5-5-2ZM38 40l5-1 1 5-5 1ZM70 14l5 2-3 4-4-2Z" fill="#e23b2e" />
    <path d="M56 42q6-5 11 0M30 40q3-6 8-5" stroke="#d58ac0" strokeWidth="2.600" fill="none" strokeLinecap="round" />
    <Coriander x={56} y={12} />
  </Bowl>
)
