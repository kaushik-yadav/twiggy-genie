import type { useVoice } from '../useVoice'

type Voice = ReturnType<typeof useVoice>

function describeStage({ stage, secondsLeft }: Voice): string {
  if (stage === 'starting') return 'Starting the microphone'
  if (stage === 'writing') return 'Writing down what you said'
  if (secondsLeft !== null) return `Sending in ${secondsLeft}. Keep talking to add more.`
  return 'Listening. Take your time.'
}

/** Takes the place of the text box while Genie listens. */
export function VoiceBar({ voice }: { voice: Voice }) {
  const isListening = voice.stage === 'listening'
  return (
    <>
      <div className="voice-status">
        <span className="voice-level" style={{ transform: `scale(${0.5 + voice.level / 2})` }} />
        <span role="status">{describeStage(voice)}</span>
      </div>
      <button type="button" disabled={!isListening} onClick={voice.cancel}>
        Cancel
      </button>
      <button type="button" className="primary" disabled={!isListening} onClick={voice.finish}>
        Done
      </button>
    </>
  )
}
