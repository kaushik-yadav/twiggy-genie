import {
  At, Ball, BananaLeaf, Bowl, Butter, Chilli, Coriander, CreamSwirl, Cube, Dip, Drumstick, Gravy, Kadai, Leaf, LemonSlice,
  MeatOnBone, PANEER, Peanut, Plate, Prawn, ROASTED_PANEER,
} from './parts'

/** A chunk of capsicum. */
function Pepper({ x, y, turn, color = '#3f9e3c' }: { x: number; y: number; turn: number; color?: string }) {
  return (
    <At x={x} y={y} turn={turn}>
      <path d="M-7-4c4-3 10-3 14 0l-1 8c-4-2-8-2-12 0Z" fill={color} />
      <path d="M-5-3c3-1.500 7-1.500 10 0" stroke="#fff" strokeWidth="1.400" fill="none" opacity=".5" strokeLinecap="round" />
    </At>
  )
}

export const CrabMasala = () => (
  <Kadai>
    <Gravy color="#b8390f" light="#d95a24" />
    <path d="M34 34C22 30 20 18 27 11M86 34c12-4 14-16 7-23" stroke="#e8432a" strokeWidth="6" fill="none" strokeLinecap="round" />
    <path d="M20 15C16 5 25-1 32 4l-6 5 9 2c-2 8-11 11-15 4ZM100 15c4-10-5-16-12-11l6 5-9 2c2 8 11 11 15 4Z" fill="#f0553a" />
    <path d="M38 44L22 46M40 50L27 56M82 44l16 2M80 50l13 6" stroke="#d13a22" strokeWidth="4.500" strokeLinecap="round" />
    <path d="M32 40c0-14 12-20 28-20s28 6 28 20-14 17-28 17-28-3-28-17Z" fill="#f0553a" />
    <path d="M88 40c0 14-14 17-28 17s-28-3-28-17c8 9 46 11 56 0Z" fill="#c93720" />
    <path d="M42 30c4-4 10-5 16-5" stroke="#ff9d80" strokeWidth="3.500" fill="none" strokeLinecap="round" />
    <path d="M52 21v-5M68 21v-5" stroke="#d13a22" strokeWidth="3" />
    <circle cx="52" cy="14" r="3.800" fill="#1d1310" />
    <circle cx="68" cy="14" r="3.800" fill="#1d1310" />
    <circle cx="51" cy="12.800" r="1.200" fill="#fff" />
    <circle cx="67" cy="12.800" r="1.200" fill="#fff" />
    <Coriander x={74} y={54} />
  </Kadai>
)

export const PrawnCurry = () => (
  <Bowl color="#2d7fa8" shade="#1b5c80">
    <Gravy color="#f0a02c" light="#ffc861" />
    <Prawn x={38} y={38} turn={-10} />
    <Prawn x={80} y={38} turn={30} />
    <Prawn x={59} y={49} turn={8} size={0.950} />
    <Leaf x={60} y={33} turn={-15} size={0.900} />
    <Chilli x={93} y={51} size={0.550} />
    <Coriander x={26} y={49} size={0.900} />
  </Bowl>
)

export const FishFry = () => (
  <Plate color="#2f8f8a" shade="#1f6d69">
    <path d="M10 60C24 38 60 34 84 54l22-16c-4 14-4 26 1 40L84 68C60 84 24 80 10 60Z" fill="#e2952f" />
    <path d="M10 60c14 20 50 24 74 8l23 10c-2-6-3.500-11-4-16-9 5-14 3-20 0C62 74 30 74 10 60Z" fill="#b96a18" />
    <path d="M24 49c12-8 28-9 42-4" stroke="#ffcb73" strokeWidth="3.500" fill="none" strokeLinecap="round" />
    <path d="M38 47c5 7 5 18 0 26M51 46c5 7 5 20 0 29M64 49c4 6 4 16 0 23" stroke="#8a4510" strokeWidth="2.800" fill="none" strokeLinecap="round" />
    <circle cx="23" cy="57" r="3.200" fill="#fff" />
    <circle cx="23" cy="57" r="1.700" fill="#2b1206" />
    <LemonSlice x={88} y={80} turn={20} size={0.900} />
    <ellipse cx="30" cy="82" rx="9" ry="5" fill="none" stroke="#e7a6d5" strokeWidth="2.600" />
    <ellipse cx="40" cy="84" rx="7" ry="4" fill="none" stroke="#c674ae" strokeWidth="2.200" />
    <Coriander x={64} y={84} />
  </Plate>
)

export const ChilliPaneer = () => (
  <Bowl color="#383c45" shade="#23262d">
    <Gravy color="#a8260f" light="#cc4620" />
    <Pepper x={33} y={42} turn={-20} />
    <Pepper x={87} y={45} turn={30} />
    <Pepper x={62} y={28} turn={10} />
    <Cube x={46} y={34} size={1.150} top="#ff8f5a" left="#e8542a" right="#bb3614" />
    <Cube x={76} y={35} size={1.150} top="#ff8f5a" left="#e8542a" right="#bb3614" />
    <Cube x={60} y={46} size={1.200} top="#ff9d66" left="#e8542a" right="#bb3614" />
    <Chilli x={34} y={52} size={0.800} color="#49a63f" />
    <path d="M52 30h.1M82 52h.1M70 54h.1M66 38h.1M44 47h.1" stroke="#fff4d6" strokeWidth="2.400" strokeLinecap="round" />
    <Coriander x={91} y={52} size={0.800} />
  </Bowl>
)

export const PaneerButterMasala = () => (
  <Bowl color="#d98f4a" shade="#ad662a">
    <Gravy color="#ea6a1f" light="#ff9447" />
    <Cube x={36} y={42} size={1.050} {...PANEER} />
    <Cube x={84} y={41} size={1.050} {...PANEER} />
    <Cube x={58} y={34} size={1.050} {...PANEER} />
    <path d="M42 53c8 5 26 6 36-1" stroke="#fff4e2" strokeWidth="3" fill="none" strokeLinecap="round" />
    <path d="M50 48c5 2 14 2 19-1" stroke="#fff4e2" strokeWidth="2.200" fill="none" strokeLinecap="round" />
    <Coriander x={71} y={40} />
  </Bowl>
)

export const KadaiPaneer = () => (
  <Kadai>
    <Gravy color="#b5480f" light="#d96b25" />
    <Pepper x={32} y={41} turn={-25} />
    <Pepper x={74} y={29} turn={12} color="#e8b321" />
    <Pepper x={90} y={46} turn={35} color="#d63a2a" />
    <Pepper x={50} y={56} turn={5} />
    <Cube x={50} y={34} size={1.100} {...ROASTED_PANEER} />
    <Cube x={76} y={44} size={1.100} {...ROASTED_PANEER} />
    <Cube x={57} y={47} size={0.950} {...PANEER} />
    <path d="M62 27q7-5 11 1M36 51q5 5 10 1" stroke="#f0cfe4" strokeWidth="2.800" fill="none" strokeLinecap="round" />
  </Kadai>
)

export const DalMakhani = () => (
  <Bowl color="#b9763f" shade="#8c5122">
    <Gravy color="#4a2115" light="#6d3524" />
    <path
      d="M30 44h.1M38 38h.1M86 40h.1M92 48h.1M34 54h.1M46 58h.1M80 57h.1M72 35h.1M50 34h.1M66 60h.1"
      stroke="#8a4a33"
      strokeWidth="5"
      strokeLinecap="round"
    />
    <CreamSwirl />
    <Butter x={60} y={43} size={0.850} />
    <Coriander x={88} y={52} size={0.900} />
  </Bowl>
)

export const ButterChicken = () => (
  <Bowl color="#7a4fa3" shade="#57337a">
    <Gravy color="#f07a24" light="#ffa552" />
    <Drumstick x={48} y={38} turn={-12} color="#c9551a" light="#f39a50" />
    <path d="M70 45c5-6 17-6 21 0 2 6-4 10-11 9-6 0-13-3-10-9Z" fill="#c9551a" />
    <path d="M74 44c4-3 9-3 12-1" stroke="#f39a50" strokeWidth="3" fill="none" strokeLinecap="round" />
    <path d="M28 51c10 9 40 12 58 5" stroke="#fff4e2" strokeWidth="3" fill="none" strokeLinecap="round" />
    <Leaf x={78} y={34} turn={-20} size={0.900} color="#3fa34a" />
  </Bowl>
)

export const ChettinadChicken = () => (
  <Kadai>
    <Gravy color="#5a2410" light="#7d3a1c" />
    <Drumstick x={42} y={36} turn={-8} color="#8f3f17" light="#c06a34" />
    <Drumstick x={74} y={44} turn={-28} color="#8f3f17" light="#c06a34" size={0.900} />
    <Leaf x={72} y={29} turn={-30} />
    <Leaf x={48} y={56} turn={8} />
    <Leaf x={28} y={47} turn={50} size={0.850} />
    <Chilli x={91} y={42} turn={30} size={0.850} />
    <path d="M60 32h.1M56 50h.1M66 56h.1M36 52h.1M84 36h.1M62 42h.1" stroke="#1f0d06" strokeWidth="2.600" strokeLinecap="round" />
  </Kadai>
)

export const RoganJosh = () => (
  <Bowl color="#3f6f52" shade="#294e38">
    <Gravy color="#9c1c12" light="#c23a26" />
    <MeatOnBone x={42} y={38} turn={-15} />
    <MeatOnBone x={76} y={37} turn={20} />
    <MeatOnBone x={60} y={50} turn={0} size={0.950} />
    <path d="M28 50q4 5 10 5M86 53q5-2 8-6" stroke="#ff7a45" strokeWidth="2.400" fill="none" strokeLinecap="round" />
    <Coriander x={59} y={31} />
    <Coriander x={90} y={44} size={0.700} />
  </Bowl>
)

export const KungPaoChicken = () => (
  <Bowl color="#c22f2a" shade="#93201c">
    <Gravy color="#7c2f12" light="#a44a20" />
    {[[36, 40, 10], [55, 33, -20], [75, 36, 25], [47, 50, -5], [68, 50, 15], [88, 46, -15]].map(([x, y, turn]) => (
      <At key={x} x={x} y={y} turn={turn}>
        <rect x="-9" y="-7" width="18" height="14" rx="5" fill="#c4702a" />
        <path d="M-5-4c3-1.500 7-1.500 10 0" stroke="#f1ab5d" strokeWidth="2.600" fill="none" strokeLinecap="round" />
      </At>
    ))}
    <Chilli x={64} y={42} turn={-30} size={0.900} />
    <Peanut x={46} y={41} turn={20} />
    <Peanut x={82} y={42} turn={-25} />
    <Peanut x={57} y={52} turn={5} />
    <Peanut x={78} y={56} turn={30} />
    <Chilli x={35} y={52} turn={10} size={0.800} />
    <path d="M44 38l5-2M82 55l5-3M62 29l5 1M58 57l5 0" stroke="#5cb84a" strokeWidth="3.800" strokeLinecap="round" />
  </Bowl>
)

export const Manchurian = () => (
  <Bowl color="#e8b23a" shade="#bb8318">
    <Gravy color="#5e1f0c" light="#8a3a1a" />
    {[[38, 38], [62, 32], [83, 40], [50, 50], [72, 51]].map(([x, y]) => (
      <Ball key={x} x={x} y={y} color="#a8401a" light="#f0935a" shade="#74260c" />
    ))}
    <path d="M44 30l5 1M70 42l5-2M58 44l5 2M34 49l4 2M88 50l4-2M60 24l4 2M78 32l4 2" stroke="#6cc24a" strokeWidth="3.600" strokeLinecap="round" />
  </Bowl>
)

export const Noodles = () => (
  <Bowl color="#d8362b" shade="#a3211a" inside="#7c1510">
    <path d="M20 46C20 26 36 18 60 18s40 8 40 28c-8 14-72 14-80 0Z" fill="#e9b04a" />
    <path
      d="M24 44c8-18 20 10 34-6s22 12 38 2M28 34c10-12 22 8 34-4s20 6 32 4M38 25c8-6 16 6 26-2s14 4 20 2M30 52c12-8 18 4 32-2s18 4 28-2"
      stroke="#ffd98a"
      strokeWidth="4"
      fill="none"
      strokeLinecap="round"
    />
    <path d="M26 40c10-10 20 8 34-5s22 9 36 2M36 30c8-6 18 6 28-3s16 6 24 2" stroke="#c4822a" strokeWidth="1.600" fill="none" strokeLinecap="round" />
    <path d="M40 36l9 4M66 27l8 5M76 43l8-4" stroke="#f47c20" strokeWidth="3.600" strokeLinecap="round" />
    <path d="M52 29l8-3M58 46l9 1M32 45l6-4" stroke="#59b04a" strokeWidth="3.600" strokeLinecap="round" />
    <path d="M70 40L104 2M77 43l35-36" stroke="#8a5a34" strokeWidth="3.800" strokeLinecap="round" />
  </Bowl>
)

export const ChickenBowl = () => (
  <Bowl color="#3a6ea5" shade="#264f7c">
    <ellipse cx="60" cy="46" rx="41" ry="17" fill="#4f9a3a" />
    <Leaf x={28} y={36} turn={-60} size={1.500} color="#6fbf4a" />
    <Leaf x={42} y={26} turn={-80} size={1.500} color="#57a63a" />
    <Leaf x={92} y={36} turn={60} size={1.400} color="#6fbf4a" />
    <Leaf x={78} y={25} turn={100} size={1.400} color="#57a63a" />
    {[0, 1, 2, 3].map((slice) => (
      <At key={slice} x={41 + slice * 12} y={36 + slice * 2.500} turn={16}>
        <path d="M-7-14c5-3 11-3 14 0v24c-4 4-10 4-14 0Z" fill="#d98b45" />
        <path d="M7-14v24c-1 1-3 2-4 2.500V-16c1.600.4 3 1 4 2Z" fill="#fbe6c8" />
        <path d="M-6-6l8 3M-6 1l8 3" stroke="#6b3410" strokeWidth="2.600" strokeLinecap="round" />
      </At>
    ))}
    <circle cx="32" cy="51" r="6" fill="#e23b2e" />
    <ellipse cx="30" cy="49" rx="2" ry="1.200" fill="#ff9c8c" />
    <path d="M88 52h.1M94 47h.1M82 57h.1M89 45h.1" stroke="#ffd23c" strokeWidth="5.500" strokeLinecap="round" />
  </Bowl>
)

export const PaneerTikkaSalad = () => (
  <Plate color="#ece7dc" shade="#c9c1b0">
    <Leaf x={24} y={56} turn={-30} size={1.900} color="#6fbf4a" />
    <Leaf x={42} y={74} turn={20} size={1.900} color="#57a63a" />
    <Leaf x={92} y={70} turn={-30} size={1.900} color="#6fbf4a" />
    <Leaf x={82} y={46} turn={30} size={1.800} color="#57a63a" />
    <Leaf x={52} y={42} turn={-10} size={1.700} color="#6fbf4a" />
    <path d="M12 76L108 38" stroke="#a9794a" strokeWidth="3" strokeLinecap="round" />
    {[[36, 64], [60, 55], [84, 45]].map(([x, y]) => (
      <Cube key={x} x={x} y={y} size={1.200} {...ROASTED_PANEER}>
        <path d="M-6-3L2 0M-1-5.500l7 3" stroke="#7a330c" strokeWidth="1.600" strokeLinecap="round" />
      </Cube>
    ))}
    <Pepper x={48} y={60} turn={70} />
    <Pepper x={72} y={50} turn={70} color="#d63a2a" />
    <circle cx="70" cy="74" r="6.500" fill="#e23b2e" />
    <ellipse cx="68" cy="71.500" rx="2.200" ry="1.300" fill="#ff9c8c" />
    <ellipse cx="28" cy="76" rx="8" ry="4" fill="none" stroke="#c674ae" strokeWidth="2.600" />
  </Plate>
)

export const Thali = () => (
  <>
    <ellipse cx="60" cy="90" rx="46" ry="5" fill="#000" opacity=".22" />
    <ellipse cx="60" cy="54" rx="58" ry="38" fill="#9aa4ad" />
    <ellipse cx="60" cy="51" rx="58" ry="38" fill="#d3dae0" />
    <ellipse cx="60" cy="51" rx="52" ry="33" fill="#b3bdc5" />
    <Dip x={29} y={35} size={0.950} color="#e2571c" />
    <Dip x={60} y={24} size={0.950} color="#f2b92e" />
    <Dip x={91} y={35} size={0.950} color="#4f9a3a" />
    <Dip x={95} y={57} size={0.850} color="#fffaf0" />
    <ellipse cx="33" cy="67" rx="20" ry="11" fill="#c98b45" />
    <ellipse cx="33" cy="65" rx="20" ry="11" fill="#eec07c" />
    <path d="M24 62h.1M34 68h.1M42 62h.1M31 60h.1" stroke="#a6632a" strokeWidth="4" strokeLinecap="round" />
    <path d="M52 66c2-14 30-14 34 0-6 8-28 8-34 0Z" fill="#fffdf5" />
    <path d="M60 62l4-1M70 59l4 1M66 66l4-1M77 65l4-1" stroke="#d8cfba" strokeWidth="1.800" strokeLinecap="round" />
    <Coriander x={69} y={52} size={0.800} />
  </>
)

export const IdliSambar = () => (
  <BananaLeaf>
    {[[36, 58], [62, 62], [48, 44]].map(([x, y]) => (
      <At key={x} x={x} y={y}>
        <path d="M-20 2c0 8 9 12 20 12S20 10 20 2Z" fill="#ddd3bd" />
        <ellipse rx="20" ry="11" cy="1" fill="#fffdf6" />
        <ellipse cx="-6" cy="-3" rx="7" ry="2.600" fill="#fff" />
        <path d="M-15 4c7 6 23 6 30 0" stroke="#eee5d0" strokeWidth="2" fill="none" />
      </At>
    ))}
    <Dip x={92} y={48} size={1.250} color="#d9691e" />
    <Dip x={90} y={71} size={0.850} color="#e6f2d8" />
    <Leaf x={92} y={48} turn={-15} size={0.500} />
  </BananaLeaf>
)
