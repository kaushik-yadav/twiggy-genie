import { useEffect, useRef } from 'react'
import type { useVoice } from '../useVoice'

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
      <div className="voice-status">
        <span className="voice-level" style={{ transform: `scale(${0.5 + voice.level / 2})` }} />
        <span aria-hidden="true">{describeStage(voice)}</span>
        {/* Without the countdown, which would be read aloud into the open microphone. */}
        <span className="sr-only" role="status">
          {isListening ? 'Listening. Genie sends after a 3 second pause.' : describeStage(voice)}
        </span>
      </div>
      <button type="button" onClick={voice.cancel}>
        Cancel
      </button>
      <button ref={done} type="button" className="primary" disabled={!isListening} onClick={voice.finish}>
        Done
      </button>
    </>
  )
}
