/** The pin on a piece of map, while someone gives their address. */
export function MapPin() {
  return (
    <>
      <path d="M0 0h120v100H0Z" fill="#bfe3c4" />
      <path d="M0 62C30 52 44 78 70 70s34-16 50-8v38H0Z" fill="#8fcbe6" />
      <path d="M-4 30L124 52M34-4L22 104M88-4l8 108" stroke="#fff" strokeWidth="7" fill="none" />
      <path d="M44 6h34v24l-36-6ZM4 40l16 3-3 14H4Z" fill="#a3d3ab" />
      <ellipse cx="60" cy="80" rx="14" ry="4" fill="#000" opacity=".22" />
      <path d="M60 14c15 0 25 11 25 25 0 16-15 26-25 41-10-15-25-25-25-41 0-14 10-25 25-25Z" fill="#ef4f3c" />
      <path d="M60 14c15 0 25 11 25 25 0 16-15 26-25 41 4-18 12-24 12-42 0-12-5-20-12-24Z" fill="#c8362a" />
      <circle cx="60" cy="38" r="10.500" fill="#fff" />
      <path d="M43 34c1-6 4-10 9-12" stroke="#ff9a86" strokeWidth="4" fill="none" strokeLinecap="round" />
    </>
  )
}

export function BagBack() {
  return (
    <>
      <path d="M38 40C38 6 82 6 82 40" stroke="#8a5a24" strokeWidth="5" fill="none" />
      <path d="M18 40h84l-3 16H21Z" fill="#a8702f" />
    </>
  )
}

export function BagFront() {
  return (
    <>
      <path d="M18 44h84l6 58c.4 4-2 6-6 6H18c-4 0-6.400-2-6-6Z" fill="#f2b950" />
      <path d="M102 44l6 58c.4 4-2 6-6 6H74c14-14 20-38 18-64Z" fill="#d89a30" />
      <path d="M18 44h84l.7 7H17.300Z" fill="#ffd580" />
      <circle cx="49" cy="73" r="4.500" fill="#2b1a08" />
      <circle cx="71" cy="73" r="4.500" fill="#2b1a08" />
      <path d="M53 84q7 7 14 0" stroke="#2b1a08" strokeWidth="3.600" fill="none" strokeLinecap="round" />
    </>
  )
}
