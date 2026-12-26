import { openLiveVoice, type LiveVoiceUse } from './api'

const GOOGLE_URL =
  'wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained'
const LONGEST_WAIT_TO_CONNECT_MS = 12_000

/** What the live line sends back while someone speaks. */
export interface Heard {
  /** A first guess that still changes. */
  guess?: string
  /** Words that no longer change. */
  words?: string
  hasStarted?: boolean
  isComplete?: boolean
}

export interface Line {
  secondsAllowed: number
  send: (sound: ArrayBuffer) => void
  /** Ask for the last words now, instead of waiting for a long silence. */
  endPart: () => void
}

function toBase64(sound: ArrayBuffer): string {
  return btoa(String.fromCharCode(...new Uint8Array(sound)))
}

async function readHeard(data: unknown): Promise<Heard> {
  const text = data instanceof Blob ? await data.text() : String(data)
  const { serverContent: content, voiceActivity } = JSON.parse(text)
  return {
    guess: content?.interimInputTranscription?.text,
    words: content?.inputTranscription?.text,
    hasStarted: voiceActivity?.type === 'ACTIVITY_START',
    isComplete: content?.generationComplete,
  }
}

/** Connect to Google with a key from our server that works once and can only write down speech. */
export async function openLine(
  use: LiveVoiceUse,
  signal: AbortSignal,
  onHeard: (heard: Heard) => void,
  onLost: () => void,
): Promise<Line> {
  const { token, setup, seconds } = await openLiveVoice(use, signal)
  signal.throwIfAborted()
  const socket = new WebSocket(`${GOOGLE_URL}?access_token=${encodeURIComponent(token)}`)
  signal.addEventListener('abort', () => socket.close())
  // One after another, because reading a message takes a moment.
  let reading = Promise.resolve()
  await new Promise<void>((resolve, reject) => {
    let isReady = false
    const timer = setTimeout(() => reject(new Error('No connection')), LONGEST_WAIT_TO_CONNECT_MS)
    socket.onopen = () => socket.send(JSON.stringify({ setup }))
    socket.onmessage = ({ data }) => {
      if (isReady) {
        reading = reading.then(async () => onHeard(await readHeard(data))).catch(() => undefined)
        return
      }
      isReady = true
      clearTimeout(timer)
      resolve()
    }
    socket.onclose = () => {
      clearTimeout(timer)
      reject(new Error('No connection'))
      if (isReady && !signal.aborted) onLost()
    }
  }).catch((error) => {
    socket.close()
    throw error
  })
  const send = (input: object) => {
    if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ realtimeInput: input }))
  }
  return {
    secondsAllowed: seconds,
    send: (sound) => send({ audio: { data: toBase64(sound), mimeType: 'audio/pcm;rate=16000' } }),
    endPart: () => send({ audioStreamEnd: true }),
  }
}
