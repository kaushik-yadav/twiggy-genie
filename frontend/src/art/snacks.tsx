import type { ReactNode } from 'react'
import { At, Ball, BananaLeaf, Bowl, Butter, Chilli, Coriander, Cube, Dip, Gravy, Leaf, Peanut, Plate } from './parts'

function DosaRoll({ filling, children }: { filling: string; children?: ReactNode }) {
  return (
    <At x={56} y={54} turn={-14}>
      <path d="M-50-6C-30-14 24-15 46-11c7 3 7 21 0 25-24 4-74 5-95-1-6-4-6-15-1-19Z" fill="#dd8f33" />
      <path d="M-50-6C-30-14 24-15 46-11c4 2 5 8 5 13-20-7-78-6-104 4-1-5 0-9 3-12Z" fill="#f6b95a" />
      <path d="M-36-5C-12-10 18-10 38-7M-30 8c20-3 44-3 60-1" stroke="#c27322" strokeWidth="1.800" fill="none" strokeLinecap="round" />
      <ellipse cx="46" cy="1.500" rx="6" ry="12.500" fill="#b56a1f" />
      <ellipse cx="46.500" cy="1.500" rx="4.200" ry="10" fill={filling} />
      {children}
    </At>
  )
}

export const MasalaDosa = () => (
  <BananaLeaf>
    <DosaRoll filling="#f7d04a">
      <path d="M44-3h.1M48 4h.1" stroke="#4f9a3a" strokeWidth="2.600" strokeLinecap="round" />
    </DosaRoll>
    <Dip x={38} y={76} size={0.850} color="#d9691e" />
    <Dip x={64} y={78} size={0.850} color="#f4f7ea" />
  </BananaLeaf>
)

export const MysoreDosa = () => (
  <Plate color="#7a3e8e" shade="#592a69">
    <path d="M14 66C20 34 60 14 100 26c6 3 6 8 3 12L78 72c-20 12-50 10-64-6Z" fill="#d98327" />
    <path d="M14 66C20 34 60 14 100 26c3 1.500 4.500 3.500 5 5.500C70 32 38 46 22 72c-3-1.500-6-3.500-8-6Z" fill="#f4b04e" />
    <path d="M22 72C38 46 70 32 105 31.500c-.2 2.300-1 4.500-2 6.500C74 42 50 54 38 77c-6-1-11-2.500-16-5Z" fill="#c9301c" />
    <path d="M32 72C46 52 70 40 98 36" stroke="#ef6a4a" strokeWidth="2.400" fill="none" strokeLinecap="round" />
    <path d="M30 48c12-12 32-20 52-21" stroke="#ffd58a" strokeWidth="3" fill="none" strokeLinecap="round" />
    <Dip x={98} y={60} size={0.900} color="#fdfbef" />
    <Dip x={82} y={76} size={0.900} color="#d6381f" />
  </Plate>
)

export const MeduVada = () => (
  <BananaLeaf>
    {[[33, 62], [66, 66], [50, 42]].map(([x, y]) => (
      <At key={x} x={x} y={y}>
        <ellipse cy="5" rx="21" ry="14" fill="#9c5412" />
        <ellipse rx="21" ry="14" fill="#d98a2b" />
        <path d="M-14-6C-8-11 4-12 11-9" stroke="#ffc873" strokeWidth="3.500" fill="none" strokeLinecap="round" />
        <ellipse cy="1" rx="6.500" ry="4" fill="#7a3f0c" />
        <path d="M-12 4h.1M12 3h.1M4-8h.1" stroke="#a65f17" strokeWidth="2.800" strokeLinecap="round" />
      </At>
    ))}
    <Dip x={96} y={52} size={1.100} color="#f4f7ea" />
    <Leaf x={95} y={52} turn={-20} size={0.500} />
  </BananaLeaf>
)

/** A soft bun with room for a filling between its halves. */
function Bun({ children }: { children: ReactNode }) {
  return (
    <>
      <path d="M18 66h84c2 12-8 18-20 18H38c-12 0-22-6-20-18Z" fill="#d98a3a" />
      <path d="M18 74c4 8 12 10 20 10h44c8 0 16-2 20-10-24 5-60 5-84 0Z" fill="#b56a22" />
      {children}
      <path d="M16 48c0-24 20-34 44-34s44 10 44 34c0 5-88 5-88 0Z" fill="#e8a04a" />
      <path d="M104 48c0 5-88 5-88 0 30 2 66-2 76-22 8 6 12 13 12 22Z" fill="#c97c2a" />
      <path d="M30 32c6-8 15-11 26-11" stroke="#ffd291" strokeWidth="5" fill="none" strokeLinecap="round" />
    </>
  )
}

export const VadaPav = () => (
  <Plate color="#efe6d2" shade="#cbbd9c">
    <Bun>
      <path d="M14 66c10-6 82-6 92 0-4 7-12 2-18 6s-14-2-22 2-16-3-24 1-22 0-28-9Z" fill="#4f9a3a" />
      <ellipse cx="60" cy="58" rx="38" ry="14" fill="#e0a02c" />
      <path d="M26 54c10-6 24-8 36-8" stroke="#ffd36b" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M38 60h.1M52 64h.1M70 62h.1M84 58h.1" stroke="#a8690f" strokeWidth="3.400" strokeLinecap="round" />
    </Bun>
    <Chilli x={98} y={80} turn={-10} color="#49a63f" size={1.200} />
  </Plate>
)

export const Dabeli = () => (
  <Plate color="#3f8f95" shade="#2b6c71">
    <Bun>
      <path d="M15 64c0-10 10-14 45-14s45 4 45 14c-6 9-84 9-90 0Z" fill="#8f3b17" />
      <path d="M24 58l6 5M36 56l3 7M50 60l7-3M66 57l4 6M80 60l7-4M92 57l4 5M43 65l7-1M73 66l7-1" stroke="#ffc83d" strokeWidth="2.600" strokeLinecap="round" />
      <path d="M31 66h.1M45 57h.1M61 64h.1M76 57h.1M88 65h.1M98 62h.1M22 63h.1" stroke="#d81b4a" strokeWidth="6" strokeLinecap="round" />
      <Peanut x={39} y={67} turn={15} />
      <Peanut x={69} y={57} turn={-20} />
      <Peanut x={95} y={67} turn={10} />
    </Bun>
    <Coriander x={60} y={10} size={0.900} />
  </Plate>
)

export const PavBhaji = () => (
  <Plate color="#e9edf0" shade="#bcc6cd">
    <At x={38} y={57}>
      <ellipse cy="3" rx="30" ry="18" fill="#9c2a10" />
      <ellipse rx="30" ry="18" fill="#d6481d" />
      <path d="M-20-6c8-6 20-8 30-5M-18 6c10 5 24 5 34 0" stroke="#f47a45" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M-14 1h.1M12 7h.1M18-3h.1M-6 9h.1" stroke="#4caf3f" strokeWidth="4" strokeLinecap="round" />
    </At>
    <Butter x={39} y={52} />
    <Coriander x={56} y={60} size={0.900} />
    {[[82, 44], [90, 64]].map(([x, y]) => (
      <At key={x} x={x} y={y}>
        <path d="M-19 0c0-14 8-17 19-17S19-14 19 0v5c0 6-38 6-38 0Z" fill="#dd8f3c" />
        <path d="M-19 1v4c0 6 38 6 38 0V1c-6 4-32 4-38 0Z" fill="#f7dfb4" />
        <path d="M-12-8c3-4 8-5 13-5" stroke="#ffcd87" strokeWidth="3.400" fill="none" strokeLinecap="round" />
      </At>
    ))}
  </Plate>
)

export const BhelPuri = () => (
  <>
    <ellipse cx="60" cy="94" rx="22" ry="4" fill="#000" opacity=".22" />
    <path d="M22 40h76L66 92c-3 4-9 4-12 0Z" fill="#f4ead2" />
    <path d="M98 40L66 92c-2 2.600-5 3.500-8 2.800L78 40Z" fill="#d9c8a0" />
    <path d="M32 50h40M37 58h30M42 66h22M47 74h14" stroke="#b9a67c" strokeWidth="1.600" />
    <path d="M20 42c-2-14 10-14 14-20 6-10 18-8 26-10 10-1 16 4 22 10 8 4 20 8 18 20-14 8-66 8-80 0Z" fill="#f3d79a" />
    <g fill="#fff6df">
      {[[30, 34], [40, 24], [52, 18], [66, 18], [78, 26], [88, 34], [46, 34], [60, 29], [72, 37], [36, 42], [57, 41], [86, 43]].map(([x, y]) => (
        <ellipse key={x} cx={x} cy={y} rx="6" ry="4" transform={`rotate(${x * 7} ${x} ${y})`} />
      ))}
    </g>
    <path d="M34 28l6 4M48 25l7 2M70 25l5 5M82 31l6 1M52 37l6-3M64 42l7-2M42 40l5-3M28 40l5-2" stroke="#f5a81c" strokeWidth="2.400" strokeLinecap="round" />
    <path d="M42 30l5 2-3 4-4-2ZM64 32l5 1-2 4-5-1ZM80 38l5 0-1 4-5 0ZM56 14l5 1-2 4-4-1Z" fill="#e23b2e" />
    <path d="M53 45q5-5 9 0M74 20q4-3 7 1" stroke="#c674ae" strokeWidth="2.400" fill="none" strokeLinecap="round" />
    <Peanut x={48} y={43} turn={15} />
    <Peanut x={80} y={45} turn={-15} />
    <Peanut x={61} y={22} turn={30} />
    <Coriander x={64} y={11} />
    <Coriander x={34} y={36} size={0.800} />
  </>
)

export const PaniPuri = () => (
  <Plate color="#c9402f" shade="#9a2b1e">
    <path d="M76 22h32l-4 44c-1 5-23 5-24 0Z" fill="#dff3ea" opacity=".9" />
    <path d="M77.500 34h29l-3 31c-1 5-22 5-23 0Z" fill="#4f9a3a" />
    <ellipse cx="92" cy="34" rx="14.500" ry="4" fill="#79c25a" />
    <ellipse cx="92" cy="22" rx="16" ry="4" fill="none" stroke="#dff3ea" strokeWidth="2.400" />
    <path d="M83 40l2 20" stroke="#fff" strokeWidth="2.600" strokeLinecap="round" opacity=".55" />
    <Leaf x={92} y={33} turn={-25} size={0.700} color="#2c7a37" />
    {[[26, 62], [54, 68], [41, 42]].map(([x, y]) => (
      <At key={x} x={x} y={y}>
        <circle r="17" fill="#c4832b" />
        <circle cx="-1.500" cy="-1.500" r="15" fill="#efb75a" />
        <path d="M-12-5c1-4 3-6 6-7" stroke="#ffe2a6" strokeWidth="3" fill="none" strokeLinecap="round" />
        <ellipse cx="1" cy="-6" rx="9.500" ry="6" fill="#7a4312" />
        <ellipse cx="1" cy="-5" rx="8" ry="4.600" fill="#e7c25a" />
        <path d="M-2-6h.1M4-4h.1" stroke="#4f9a3a" strokeWidth="3" strokeLinecap="round" />
      </At>
    ))}
  </Plate>
)

export const KathiRoll = () => (
  <>
    <ellipse cx="60" cy="90" rx="34" ry="5" fill="#000" opacity=".22" />
    <At x={60} y={52} turn={-38}>
      <path d="M-8-17h50c5 4 5 30 0 34H-8Z" fill="#eec07c" />
      <path d="M-8 5h53c-.4 5-1.500 10-3 12H-8Z" fill="#cf944a" />
      <path d="M4-9h.1M18-12h.1M28-4h.1M12 1h.1M34-11h.1" stroke="#a6632a" strokeWidth="4" strokeLinecap="round" />
      <ellipse cx="42" cy="0" rx="9" ry="17" fill="#dba35a" />
      <ellipse cx="43" cy="0" rx="7" ry="14" fill="#6b2f12" />
      <path d="M41-8c3-2 6 0 6 3s-5 3-6 1M40 4c3-2 7 0 6 4s-6 2-6 0" fill="#d8792c" />
      <path d="M46-2l3 3M40-2l3 2M43 10l3 1" stroke="#6cc24a" strokeWidth="3" strokeLinecap="round" />
      <path d="M39 1h.1M46-11h.1" stroke="#d58ac0" strokeWidth="3.600" strokeLinecap="round" />
      <path d="M-50-18H6l-5 7 5 6-5 6 5 6-5 6 5 5h-56c-4-6-4-30 0-36Z" fill="#f5f7f8" />
      <path d="M-52 6H4l-3 1 5 6-5 0 5 5h-56c-1-3-2-7-2-12Z" fill="#cbd3d9" />
      <path d="M-40-18v36M-28-18v36M-16-18v36" stroke="#e2574c" strokeWidth="3.600" />
    </At>
  </>
)

export const CholeBhature = () => (
  <Plate color="#4a6fb0" shade="#335289">
    <path d="M8 58C4 32 28 16 50 20c20 3 30 20 26 36-6 18-60 22-68 2Z" fill="#e6a040" />
    <path d="M76 56c-6 18-60 22-68 2 20 6 52 2 60-24 7 6 10 14 8 22Z" fill="#c47a22" />
    <path d="M20 38c5-8 14-12 24-12" stroke="#ffd58a" strokeWidth="5" fill="none" strokeLinecap="round" />
    <path d="M34 44h.1M50 36h.1M26 54h.1M56 52h.1" stroke="#b56a1c" strokeWidth="4" strokeLinecap="round" />
    <Dip x={88} y={57} size={1.700} color="#6e2c10" />
    {[[78, 56], [86, 54], [95, 56], [90, 60], [82, 60], [99, 59]].map(([x, y]) => (
      <circle key={x} cx={x} cy={y} r="4" fill="#d99a4a" />
    ))}
    <Coriander x={88} y={51} size={0.700} />
    <path d="M44 79q8-7 16 0" stroke="#d58ac0" strokeWidth="3.200" fill="none" strokeLinecap="round" />
    <Chilli x={34} y={80} color="#49a63f" size={0.900} />
  </Plate>
)

export const AlooParatha = () => (
  <Plate color="#b7472a" shade="#8a311a">
    <ellipse cx="54" cy="66" rx="42" ry="19" fill="#a8682a" />
    <ellipse cx="54" cy="62" rx="42" ry="19" fill="#d99a4e" />
    <ellipse cx="54" cy="57" rx="42" ry="19" fill="#a8682a" />
    <ellipse cx="54" cy="53" rx="42" ry="19" fill="#ecb86c" />
    <g fill="#a35f22">
      <ellipse cx="32" cy="50" rx="5" ry="2.800" />
      <ellipse cx="50" cy="62" rx="6" ry="3" />
      <ellipse cx="72" cy="46" rx="6" ry="3" />
      <ellipse cx="46" cy="42" rx="4" ry="2.200" />
      <ellipse cx="80" cy="58" rx="4" ry="2.200" />
      <ellipse cx="28" cy="60" rx="3" ry="1.800" />
    </g>
    <path d="M44 51c2-4 20-5 24 0 1 5-5 4-8 7s-17 0-16-7Z" fill="#ffe680" />
    <Butter x={56} y={47} size={0.850} />
    <Dip x={98} y={68} size={1.050} color="#fffdf6" />
  </Plate>
)

export const GulabJamun = () => (
  <Bowl color="#e7ebee" shade="#b8c2ca">
    <Gravy color="#c87a1c" light="#f0b04a" />
    <Ball x={40} y={38} size={1.250} color="#8a3512" light="#e8a26a" shade="#5c1f08" />
    <Ball x={78} y={38} size={1.250} color="#8a3512" light="#e8a26a" shade="#5c1f08" />
    <Ball x={59} y={48} size={1.250} color="#96400f" light="#f0ae76" shade="#5c1f08" />
    <path d="M54 40l6-2 4 3-5 3ZM76 30l5-1 1 4-5 1Z" fill="#eef3f6" />
  </Bowl>
)

export const Rasmalai = () => (
  <Bowl color="#c25b86" shade="#963d64">
    <Gravy color="#ffe7a3" light="#fff6d6" />
    {[[39, 40], [81, 40], [60, 51]].map(([x, y]) => (
      <At key={x} x={x} y={y}>
        <ellipse cy="4" rx="16" ry="9" fill="#e6c25f" />
        <ellipse rx="16" ry="9" fill="#fff3bd" />
        <ellipse cx="-5" cy="-3" rx="5" ry="2" fill="#fff" />
        <path d="M-2 1l4 1M4-2l3 1M-7 3l3-1" stroke="#7fc04a" strokeWidth="2.800" strokeLinecap="round" />
      </At>
    ))}
    <path d="M56 36q4 3 7 0M30 53q4-2 7 1M88 52q4 1 5-3" stroke="#e2571c" strokeWidth="1.800" fill="none" strokeLinecap="round" />
  </Bowl>
)

export const FruitCustard = () => (
  <>
    <ellipse cx="60" cy="93" rx="26" ry="4.500" fill="#000" opacity=".22" />
    <path d="M54 72h12v12c8 1 14 3 14 6s-40 3-40 0 6-5 14-6Z" fill="#bfe0ec" />
    <path d="M16 36c2 26 18 40 44 40s42-14 44-40Z" fill="#cfeaf3" />
    <path d="M21 42c4 20 18 29 39 29s35-9 39-29Z" fill="#ffd45e" />
    <path d="M99 42C95 62 81 71 60 71c-4 0-8-.3-11.500-1C70 68 84 60 88 42Z" fill="#f0b02c" />
    <ellipse cx="60" cy="36" rx="44" ry="14" fill="#e4f4f9" />
    <ellipse cx="60" cy="37" rx="39.500" ry="11" fill="#ffe28a" />
    <path d="M26 50c2 8 6 13 11 16" stroke="#fff" strokeWidth="3.600" fill="none" strokeLinecap="round" opacity=".7" />
    <circle cx="40" cy="32" r="7.500" fill="#7a3fa0" />
    <ellipse cx="38" cy="29.500" rx="2.400" ry="1.500" fill="#d3a9ea" />
    <circle cx="52" cy="39" r="7" fill="#7fc04a" />
    <ellipse cx="50" cy="36.500" rx="2.200" ry="1.400" fill="#d9f3b0" />
    <path d="M58 24c10-3 18 2 20 11l-15 3Z" fill="#fff1c9" />
    <path d="M58 24c10-3 18 2 20 11l-2.600.5C73 28 67 25 58.700 27Z" fill="#d9302a" />
    <Cube x={84} y={35} size={0.750} top="#ffc04a" left="#ff9d1f" right="#e07d0a" />
    <path d="M66 43h.1M73 44h.1M31 39h.1M61 34h.1M92 40h.1" stroke="#c2185b" strokeWidth="5" strokeLinecap="round" />
  </>
)

export const Brownie = () => (
  <Plate color="#f2a7b5" shade="#cf7c8d">
    <path d="M60 60l38-16v18L60 80Z" fill="#3a1a0d" />
    <path d="M22 44l38 16v20L22 62Z" fill="#54270f" />
    <path d="M60 28l38 16-38 16-38-16Z" fill="#7a3d1c" />
    <path d="M60 28l38 16-6 2.500c-4 0-4 6-8 5s-3-2-7 1-1 9-6 9-3-6-7-5-5 5-10 1-3-8-9-7-6-4-12-3Z" fill="#a8602f" opacity=".55" />
    <path d="M45 42h.1M58 36h.1M70 43h.1M59 50h.1M80 45h.1" stroke="#2a1006" strokeWidth="6" strokeLinecap="round" />
    <path d="M44 41h.1M57 35h.1M69 42h.1M58 49h.1M79 44h.1" stroke="#c98a5a" strokeWidth="2" strokeLinecap="round" />
    <path d="M44 24c-2-12 30-14 32 0 5 8-6 13-14 10-7 4-21-1-18-10Z" fill="#fff7e8" />
    <path d="M76 24c5 8-6 13-14 10-7 4-21-1-18-10 6 6 24 8 32 0Z" fill="#e7d5b6" />
    <path d="M52 16c3-3 7-4 11-3" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" />
  </Plate>
)

const CHIKKI_NUTS = [
  [-25, -14, 20], [-11, -17, -30], [5, -15, 10], [20, -16, 60], [-18, -3, -15], [-2, -4, 45], [13, -3, -40],
  [27, -4, 15], [-27, 9, 50], [-10, 9, 5], [6, 9, -20], [21, 9, 35],
]

/** One solid piece: a dark edge under it, whole nuts in it, and a shine on the jaggery. */
function ChikkiPiece({ x, y, turn }: { x: number; y: number; turn: number }) {
  return (
    <At x={x} y={y} turn={turn}>
      <rect x="-37" y="-21" width="74" height="50" rx="8" fill="#8a4608" />
      <rect x="-37" y="-26" width="74" height="47" rx="8" fill="#d9851d" />
      <rect x="-34" y="-23.500" width="68" height="41" rx="6" fill="#eba233" />
      {CHIKKI_NUTS.map(([nutX, nutY, nutTurn]) => (
        <At key={`${nutX} ${nutY}`} x={nutX} y={nutY} turn={nutTurn}>
          <ellipse cy="1" rx="6.500" ry="4.600" fill="#a85a12" opacity=".55" />
          <ellipse rx="6.200" ry="4.200" fill="#f8dfae" />
          <path d="M-4.500-.4h8.500" stroke="#d6a45c" strokeWidth="1" strokeLinecap="round" />
        </At>
      ))}
      <path d="M-30-17c6-4 16-5 26-5" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" opacity=".65" />
    </At>
  )
}

export const Chikki = () => (
  <>
    <ellipse cx="60" cy="89" rx="46" ry="6" fill="#000" opacity=".2" />
    <ChikkiPiece x={67} y={36} turn={11} />
    <ChikkiPiece x={54} y={57} turn={-7} />
  </>
)
