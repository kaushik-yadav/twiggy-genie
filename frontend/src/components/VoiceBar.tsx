import { useEffect, useRef } from 'react'
import type { useVoice } from '../useVoice'
import { Button } from './ui'

type Voice = ReturnType<typeof useVoice>

function describeStage({ stage, secondsLeft }: Voice): string {
  if (stage === 'starting') return 'Starting the microphone'
  if (stage === 'writing') return 'Writing down what you said'
  if (secondsLeft !== null) return `Sending in ${Math.max(1, secondsLeft)}. Keep talking to add more.`
  return 'Listening. Take your time.'
}

/** Takes the place of the text box while Genie listens. */
export function VoiceBar({ voice }: { voice: Voice }) {
  const isListening = voice.stage === 'listening'
  const done = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (isListening) done.current?.focus()
  }, [isListening])

  return (
    <>
      <div className="flex min-h-11 flex-1 items-center gap-3 px-4">
        <span className="size-4 shrink-0 rounded-full bg-text" style={{ transform: `scale(${0.5 + voice.level / 2})` }} />
        <span aria-hidden="true">{describeStage(voice)}</span>
        {/* Without the countdown, which would be read aloud into the open microphone. */}
        <span className="sr-only" role="status">
          {isListening ? 'Listening. Genie sends after a 3 second pause.' : describeStage(voice)}
        </span>
      </div>
      <Button look="quiet" className="!rounded-full" onClick={voice.cancel}>
        Cancel
      </Button>
      <Button ref={done} look="solid" className="!rounded-full" disabled={!isListening} onClick={voice.finish}>
        Done
      </Button>
    </>
  )
}
