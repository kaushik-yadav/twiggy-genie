import { Mic, Send } from 'lucide-react'
import { useEffect, useRef, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import type { useVoice } from '../useVoice'
import { IconButton, Notice } from './ui'
import { VoiceBar } from './VoiceBar'

interface Props {
  draft: string
  isBusy: boolean
  voice: ReturnType<typeof useVoice>
  input: RefObject<HTMLTextAreaElement | null>
  onDraft: (text: string) => void
  onSend: () => void
  onSpeak: () => void
}

/** The message box. It grows with the text, and Enter sends. */
export function Composer({ draft, isBusy, voice, input, onDraft, onSend, onSpeak }: Props) {
  const form = useRef<HTMLFormElement>(null)

  useEffect(() => {
    const box = input.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${box.scrollHeight}px`
  }, [draft, input, voice.stage])

  function submit(event: FormEvent): void {
    event.preventDefault()
    onSend()
  }

  function sendOnEnter(event: KeyboardEvent): void {
    // While a Hindi keyboard still offers a word, Enter picks that word.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    onSend()
  }

  return (
    <form ref={form} className="grid gap-2" onSubmit={submit}>
      {voice.problem && <Notice isBad>{voice.problem}</Notice>}
      <div className="flex items-end gap-1 rounded-[1.75rem] border border-control bg-panel p-1.5 transition focus-within:border-text">
        {voice.stage === 'idle' ? (
          <>
            <textarea
              ref={input}
              rows={1}
              aria-label="Message to Genie"
              placeholder="Message Genie"
              value={draft}
              maxLength={500}
              autoComplete="off"
              autoFocus
              className="max-h-40 min-h-11 flex-1 resize-none bg-transparent px-4 py-2.5 outline-none placeholder:text-soft"
              onChange={(event) => onDraft(event.target.value)}
              onKeyDown={sendOnEnter}
            />
            {voice.isSupported && (
              <IconButton label="Speak your message" disabled={isBusy} onClick={onSpeak}>
                <Mic size={20} />
              </IconButton>
            )}
            <IconButton label="Send" type="submit" look="solid" disabled={isBusy || !draft.trim()}>
              <Send size={18} className="-translate-x-px translate-y-px" />
            </IconButton>
          </>
        ) : (
          <VoiceBar voice={voice} />
        )}
      </div>
    </form>
  )
}
