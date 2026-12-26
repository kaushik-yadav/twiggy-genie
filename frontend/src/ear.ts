import type { LiveVoiceUse } from './api'
import { openLine, type Heard, type Line } from './line'
import recorderUrl from './recorder.js?url'
import { Transcript } from './transcript'

const CHUNK_MS = 50
// After this much quiet the last words are asked for. They come about a quarter second later.
const QUIET_BEFORE_ASKING_MS = 200
// People interrupt before we notice it, so this much earlier sound is kept.
const KEPT_CHUNKS = 12
const LOWEST_NOISE_LEVEL = 0.002
const HIGHEST_NOISE_LEVEL = 0.015
const LOWEST_SPEECH_LEVEL = 0.01
// Higher sounds would turn into noise at 16,000 samples a second.
const HIGHEST_PITCH_HZ = 7500

/** What was heard since the sentence started. */
export interface Sentence {
  text: string
  quietMs: number
  /** Every sound was written down, so the text no longer changes. */
  isSettled: boolean
}

/** The microphone and its live line. It records at once, also while the line still connects. */
export interface Ear {
  measure: () => { level: number; noise: number }
  /** A muted microphone records silence. */
  setMuted: (isMuted: boolean) => void
  /** Start an empty sentence, with the last moment before it when the user has already begun. */
  startSentence: (keepsLastMoment?: boolean) => void
  /** Stop recording for a while, and keep the words. */
  pauseSentence: () => void
  hear: () => Sentence
  /** Stop recording and wait for the last words. */
  finishSentence: () => Promise<string>
  close: () => void
}

interface EarEvents {
  onWords: (text: string) => void
  /** The line is open, and it ends after this many seconds. */
  onConnected: (seconds: number) => void
  onLost: (error?: unknown) => void
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

export const canListen = 'AudioWorkletNode' in window && Boolean(navigator.mediaDevices)

/** True when the browser will ask the user first. Some browsers do not tell. */
export async function mustAskForMicrophone(): Promise<boolean> {
  const name = 'microphone' as PermissionName
  const permission = await navigator.permissions?.query({ name }).catch(() => null)
  return permission?.state === 'prompt'
}

export function describeMicrophoneProblem(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError') return 'Allow the microphone in your browser to speak.'
  if (name === 'NotFoundError') return 'No microphone was found. You can still type.'
  return 'The microphone did not start. Try again, or type your message.'
}

function measureLevel(sound: ArrayBuffer): number {
  const samples = new Int16Array(sound)
  let total = 0
  for (const sample of samples) total += (sample / 32768) ** 2
  return Math.sqrt(total / samples.length)
}

/** Hand over the sound of the microphone in small chunks. */
async function record(microphone: MediaStream, context: AudioContext, onChunk: (sound: ArrayBuffer) => void) {
  await context.audioWorklet.addModule(recorderUrl)
  const recorder = new AudioWorkletNode(context, 'recorder', { channelCount: 1, channelCountMode: 'explicit' })
  recorder.port.onmessage = ({ data }) => onChunk(data)
  const filter = context.createBiquadFilter()
  filter.frequency.value = HIGHEST_PITCH_HZ
  context.createMediaStreamSource(microphone).connect(filter).connect(recorder)
  // Some browsers only run what leads to the speakers. The recorder itself makes no sound.
  recorder.connect(context.destination)
}

/** Resolves as soon as the microphone is on. The line follows, and no sound is lost until then. */
export async function openEar(use: LiveVoiceUse, signal: AbortSignal, events: EarEvents): Promise<Ear> {
  const control = new AbortController()
  const context = new AudioContext()
  const transcript = new Transcript()
  let microphone: MediaStream | null = null
  let line: Line | null = null
  // Sound from before the line was open.
  let waiting: ArrayBuffer[] = []
  let recent: ArrayBuffer[] = []
  let isRecording = false
  let hasUnaskedWords = false
  let quietMs = 0
  let level = 0
  let noise = HIGHEST_NOISE_LEVEL

  function close(): void {
    if (control.signal.aborted) return
    control.abort()
    microphone?.getTracks().forEach((track) => track.stop())
    void context.close()
  }

  function askForWords(): void {
    hasUnaskedWords = false
    transcript.noteAsked()
    line?.endPart()
  }

  function sendSound(sound: ArrayBuffer): void {
    if (line) line.send(sound)
    else waiting.push(sound)
    const isLoud = measureLevel(sound) > Math.max(LOWEST_SPEECH_LEVEL, noise * 3)
    quietMs = isLoud ? 0 : quietMs + CHUNK_MS
    hasUnaskedWords ||= isLoud
    if (hasUnaskedWords && quietMs >= QUIET_BEFORE_ASKING_MS) askForWords()
  }

  function takeSound(sound: ArrayBuffer): void {
    level = measureLevel(sound)
    // Follows the noise of the room: down at once in every gap between words, up slowly.
    noise = Math.max(LOWEST_NOISE_LEVEL, Math.min(level, noise * 1.01, HIGHEST_NOISE_LEVEL))
    if (isRecording) sendSound(sound)
    else recent = [...recent, sound].slice(-KEPT_CHUNKS)
  }

  function takeWords(heard: Heard): void {
    if (transcript.take(heard)) events.onWords(transcript.read())
  }

  function loseLine(error?: unknown): void {
    if (!control.signal.aborted) events.onLost(error)
  }

  async function connect(): Promise<void> {
    const open = await openLine(use, control.signal, takeWords, loseLine)
    line = open
    waiting.forEach(open.send)
    waiting = []
    if (!hasUnaskedWords) askForWords()
    events.onConnected(open.secondsAllowed)
  }

  const isSettled = () => line !== null && !hasUnaskedWords && transcript.isSettled()

  signal.addEventListener('abort', close)
  try {
    const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
    microphone = await navigator.mediaDevices.getUserMedia({ audio })
    if (signal.aborted) microphone.getTracks().forEach((track) => track.stop())
    signal.throwIfAborted()
    isRecording = true
    await record(microphone, context, takeSound)
  } catch (error) {
    close()
    throw error
  }
  const track = microphone.getAudioTracks()[0]
  connect().catch(loseLine)
  return {
    measure: () => ({ level, noise }),
    setMuted: (isMuted) => {
      track.enabled = !isMuted
    },
    startSentence: (keepsLastMoment = false) => {
      transcript.startNext()
      quietMs = 0
      hasUnaskedWords = false
      isRecording = true
      if (keepsLastMoment) recent.forEach(sendSound)
      recent = []
    },
    pauseSentence: () => {
      isRecording = false
      if (hasUnaskedWords) askForWords()
    },
    hear: () => ({ text: transcript.read(), quietMs, isSettled: isSettled() }),
    finishSentence: async () => {
      isRecording = false
      if (hasUnaskedWords || quietMs < QUIET_BEFORE_ASKING_MS) askForWords()
      while (!isSettled() && !control.signal.aborted) await sleep(CHUNK_MS)
      return transcript.read()
    },
    close,
  }
}
