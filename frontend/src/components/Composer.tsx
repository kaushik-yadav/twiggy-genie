import { AudioLines, Check, Mic, Pause, Play, Send } from 'lucide-react'
import { useEffect, type FormEvent, type KeyboardEvent, type RefObject } from 'react'
import { canListen } from '../ear'
import type { Script } from '../script'
import type { DictationStage, useDictation } from '../useDictation'
import { ScriptSwitch } from './ScriptSwitch'
import { SoundBars } from './SoundBars'
import { IconButton, Notice } from './ui'

interface Props {
  draft: string
  isBusy: boolean
  dictation: ReturnType<typeof useDictation>
  input: RefObject<HTMLTextAreaElement | null>
  onDraft: (text: string) => void
  onSend: () => void
  onCall: () => void
  onScript: (script: Script) => void
}

const STAGE_NAMES: Record<DictationStage, string> = {
  idle: '',
  starting: '',
  asking: 'Allow the microphone, then speak',
  listening: 'Listening. Your words appear above.',
  paused: 'Paused. Change the text, go on speaking, or send it.',
  finishing: 'Writing the last words',
}

/** The message box. Speaking types into it, and only the user sends. */
export function Composer({ draft, isBusy, dictation, input, onDraft, onSend, onCall, onScript }: Props) {
  const { stage, problem } = dictation
  const isSpeaking = stage !== 'idle'
  const isTextFixed = isSpeaking && stage !== 'paused'

  useEffect(() => {
    const box = input.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${box.scrollHeight}px`
    if (isTextFixed) box.scrollTop = box.scrollHeight
  }, [draft, input, isTextFixed])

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
    <form className="grid grid-cols-[minmax(0,1fr)] gap-2" onSubmit={submit}>
      {problem && <Notice isBad>{problem}</Notice>}
      <div
        className={`rounded-[1.75rem] border bg-panel p-1.5 transition focus-within:border-text ${isSpeaking ? 'border-text' : 'border-control'}`}
      >
        <div className="flex items-end gap-1">
          <textarea
            ref={input}
            rows={1}
            aria-label="Message to Genie"
            placeholder={isSpeaking ? 'Say what you feel like' : 'Message Genie'}
            value={draft}
            maxLength={500}
            autoComplete="off"
            autoFocus
            readOnly={isTextFixed}
            className="max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-4 py-2.5 placeholder:whitespace-nowrap max-sm:pr-0 outline-none placeholder:text-soft"
            onChange={(event) => onDraft(event.target.value)}
            onKeyDown={sendOnEnter}
          />
          {canListen && !isSpeaking && (
            <>
              <IconButton label="Speak your message" disabled={isBusy} onClick={() => dictation.start(draft)}>
                <Mic size={20} />
              </IconButton>
              <IconButton label="Call Genie" disabled={isBusy} onClick={onCall}>
                <AudioLines size={20} />
              </IconButton>
            </>
          )}
          <IconButton
            label="Send"
            type="submit"
            look="solid"
            disabled={isBusy || !draft.trim() || stage === 'starting' || stage === 'asking' || stage === 'finishing'}
          >
            <Send size={18} className="-translate-x-px translate-y-px" />
          </IconButton>
        </div>
        {isSpeaking && (
          <div className="flex items-center gap-2 pt-1 pl-4">
            <SoundBars measure={dictation.measure} isMoving={stage === 'listening'} />
            <p
              className={`flex-1 text-[0.95rem] leading-snug ${stage === 'listening' || stage === 'paused' ? 'text-soft' : 'shimmer'}`}
              role="status"
            >
              {STAGE_NAMES[stage]}
            </p>
            {stage === 'paused' ? (
              <IconButton label="Go on speaking" onClick={() => dictation.resume(draft)}>
                <Play size={18} />
              </IconButton>
            ) : (
              <IconButton label="Pause" disabled={stage !== 'listening'} onClick={dictation.pause}>
                <Pause size={18} />
              </IconButton>
            )}
            <IconButton
              label="Stop speaking and keep the text"
              onClick={() => (stage === 'listening' ? dictation.finish() : dictation.stop())}
            >
              <Check size={20} />
            </IconButton>
          </div>
        )}
      </div>
      <div className="flex items-center justify-between gap-3 px-2">
        <p className="text-[0.9rem] leading-tight text-soft">Nothing is ordered without your yes.</p>
        <ScriptSwitch onScript={onScript} />
      </div>
    </form>
  )
}
