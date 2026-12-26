import type { ComponentProps, ReactNode } from 'react'

const LOOKS = {
  solid: 'bg-text text-page font-semibold hover:opacity-85',
  outline: 'border border-control text-text hover:border-text hover:bg-raised',
  quiet: 'text-soft hover:text-text hover:bg-raised',
  // On the white ticket, which has the same colours in both themes.
  inkSolid: 'bg-ink text-white font-semibold hover:opacity-85',
  inkOutline: 'border border-[#8a8a8a] text-ink hover:border-ink',
}

interface ButtonProps extends ComponentProps<'button'> {
  look?: keyof typeof LOOKS
}

export function Button({ look = 'outline', className = '', type = 'button', ...rest }: ButtonProps) {
  const base =
    'inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 py-1.5 transition active:scale-[0.97] disabled:pointer-events-none disabled:opacity-45'
  return <button type={type} className={`${base} ${LOOKS[look]} ${className}`} {...rest} />
}

/** A round button with only an icon. The label is for screen readers and the tooltip. */
export function IconButton({ label, className = '', look = 'quiet', ...rest }: ButtonProps & { label: string }) {
  return <Button look={look} aria-label={label} title={label} className={`size-11 !rounded-full !p-0 ${className}`} {...rest} />
}

export function Notice({ children, isBad = false }: { children: ReactNode; isBad?: boolean }) {
  const tone = isBad ? 'border-bad text-bad' : 'border-warn text-warn'
  return (
    <p role={isBad ? 'alert' : undefined} className={`border-l-2 pl-3 ${tone}`}>
      {children}
    </p>
  )
}

export const INPUT_LOOK =
  'w-full min-h-11 rounded-xl border border-control bg-page px-3.5 py-1.5 font-normal transition placeholder:text-soft hover:border-soft focus-visible:border-text'

/** The star is only for the eyes. Screen readers hear "required" from the field itself. */
export function RequiredStar() {
  return (
    <span aria-hidden="true" className="text-bad">
      {' *'}
    </span>
  )
}

export function Field({ label, isRequired = false, children }: {
  label: string
  isRequired?: boolean
  children: ReactNode
}) {
  return (
    <label className="grid gap-1 text-[0.95rem] font-medium">
      <span>
        {label}
        {isRequired && <RequiredStar />}
      </span>
      {children}
    </label>
  )
}
