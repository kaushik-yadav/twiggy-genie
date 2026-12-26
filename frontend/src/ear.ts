import { openLiveVoice, type LiveVoiceUse } from './api'

const LONGEST_WAIT_FOR_WORDS_MS = 2500
// Words arrive a little after they are spoken. A call has already waited for a pause.
const NO_MORE_WORDS_MS = { dictation: 900, call: 350 }
const LONGEST_WAIT_TO_CONNECT_MS = 12_000
// People interrupt before we notice it, so a call sends sound this much later than it is heard.
const CALL_DELAY_SECONDS = 0.35
const LOWEST_NOISE_LEVEL = 0.002
const HIGHEST_NOISE_LEVEL = 0.015

/** The microphone and its live connection. Words arrive while they are spoken. */
export interface Ear {
  /** Seconds until the server ends this connection. */
  secondsAllowed: number
  measure: () => { level: number; noise: number }
  /** A closed gate sends silence, so nothing is heard or written down. */
  setGate: (isOpen: boolean) => void
  /** Close the gate and wait for the last words. The next sentence starts empty. */
  finishSentence: (isComplete?: boolean) => Promise<string>
  /** Close the gate and forget what was said since the last sentence. */
  dropSentence: () => void
  close: () => void
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

export const canListen = 'RTCPeerConnection' in window && Boolean(navigator.mediaDevices)

export function describeMicrophoneProblem(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError') return 'Allow the microphone in your browser to speak.'
  if (name === 'NotFoundError') return 'No microphone was found. You can still type.'
  return 'The microphone did not start. Try again, or type your message.'
}

/** Chrome needs seconds to start its first connection, so do that while nobody waits. */
export async function warmUpEar(): Promise<void> {
  if (!canListen) return
  const connection = new RTCPeerConnection()
  connection.addTransceiver('audio')
  await connection.createOffer().catch(() => undefined)
  connection.close()
}

/** Follows the noise of the room: down at once in every gap between words, up slowly. */
function createMeter(source: AudioNode): Ear['measure'] {
  const analyser = source.context.createAnalyser()
  source.connect(analyser)
  const samples = new Float32Array(analyser.fftSize)
  let noise = HIGHEST_NOISE_LEVEL
  return () => {
    analyser.getFloatTimeDomainData(samples)
    const total = samples.reduce((sum, sample) => sum + sample * sample, 0)
    const level = Math.sqrt(total / samples.length)
    noise = Math.max(LOWEST_NOISE_LEVEL, Math.min(level, noise * 1.01, HIGHEST_NOISE_LEVEL))
    return { level, noise }
  }
}

/** Connect the microphone. The server opens the connection, so the page never holds a key. */
export async function openEar(
  use: LiveVoiceUse,
  signal: AbortSignal,
  onWords: (text: string) => void,
  onLost: () => void,
): Promise<Ear> {
  const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
  const microphone = await navigator.mediaDevices.getUserMedia({ audio })
  const context = new AudioContext()
  const connection = new RTCPeerConnection()
  const request = new AbortController()
  let isClosed = false

  function close(): void {
    if (isClosed) return
    isClosed = true
    // The server sees the closed request and ends the connection on its side too.
    request.abort()
    connection.close()
    microphone.getTracks().forEach((track) => track.stop())
    void context.close()
  }
  signal.addEventListener('abort', close)

  try {
    signal.throwIfAborted()
    const source = context.createMediaStreamSource(microphone)
    const delay = context.createDelay(1)
    delay.delayTime.value = use === 'call' ? CALL_DELAY_SECONDS : 0
    const gate = context.createGain()
    const output = context.createMediaStreamDestination()
    source.connect(delay).connect(gate).connect(output)
    const measure = createMeter(source)
    let sentence = ''
    let isTakingWords = false
    let lastWordsAt = 0

    function takeWords(words: string): void {
      // Late words of an earlier sentence must not slip into the next one.
      if (!isTakingWords) return
      sentence += words
      lastWordsAt = performance.now()
      onWords(sentence.trim())
    }

    function startNext(): void {
      sentence = ''
      isTakingWords = false
    }

    connection.addTrack(output.stream.getAudioTracks()[0], output.stream)
    await connection.setLocalDescription(await connection.createOffer())
    const sdp = connection.localDescription!.sdp
    let secondsAllowed = 0
    await new Promise<void>((resolve, reject) => {
      signal.addEventListener('abort', () => reject(signal.reason))
      setTimeout(() => reject(new Error('No connection')), LONGEST_WAIT_TO_CONNECT_MS)
      openLiveVoice(sdp, use, request.signal, (event) => {
        if ('words' in event) takeWords(event.words)
        else if ('ready' in event) resolve()
        else {
          secondsAllowed = event.seconds
          connection.setRemoteDescription({ type: 'answer', sdp: event.answer }).catch(reject)
        }
      })
        .then(() => {
          reject(new Error('No connection'))
          if (!isClosed) onLost()
        })
        .catch((error) => {
          reject(error)
          if (!isClosed && secondsAllowed) onLost()
        })
    })

    const setGate = (isOpen: boolean) => {
      isTakingWords ||= isOpen
      gate.gain.setTargetAtTime(isOpen ? 1 : 0, context.currentTime, 0.01)
    }
    return {
      secondsAllowed,
      measure,
      close,
      setGate,
      finishSentence: async (isComplete = false) => {
        if (isComplete) {
          // It ends with a full stop and silence, so there are no words to wait for.
          const text = sentence.trim()
          setGate(false)
          startNext()
          return text
        }
        // Sound still in the delay belongs to this sentence.
        await sleep(delay.delayTime.value * 1000)
        setGate(false)
        const closedAt = performance.now()
        const isWaiting = () => {
          const now = performance.now()
          if (now - closedAt > LONGEST_WAIT_FOR_WORDS_MS) return false
          return now - Math.max(closedAt, lastWordsAt) < NO_MORE_WORDS_MS[use]
        }
        while (isWaiting()) await sleep(50)
        const text = sentence.trim()
        startNext()
        return text
      },
      dropSentence: () => {
        setGate(false)
        startNext()
      },
    }
  } catch (error) {
    close()
    throw error
  }
}
