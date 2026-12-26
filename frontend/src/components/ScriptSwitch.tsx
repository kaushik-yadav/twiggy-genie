import { useContext } from 'react'
import { ScriptContext, type Script } from '../script'

const SCRIPTS: { value: Script; name: string; lang?: string }[] = [
  { value: 'hinglish', name: 'Hinglish' },
  { value: 'hindi', name: 'हिन्दी', lang: 'hi' },
]

/** Which letters Hindi is written in, for what the user says and for Genie's answers. */
export function ScriptSwitch({ onScript }: { onScript: (script: Script) => void }) {
  const chosen = useContext(ScriptContext)
  return (
    <div role="group" aria-label="Write Hindi in" className="flex shrink-0 rounded-full border border-line p-0.5">
      {SCRIPTS.map(({ value, name, lang }) => (
        <button
          key={value}
          type="button"
          lang={lang}
          aria-pressed={chosen === value}
          className={`min-h-8 rounded-full px-3 whitespace-nowrap text-[0.95rem] transition ${chosen === value ? 'bg-raised font-medium text-text' : 'text-soft hover:text-text'}`}
          onClick={() => onScript(value)}
        >
          {name}
        </button>
      ))}
    </div>
  )
}
