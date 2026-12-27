import { defer } from './defer'
import type { Script } from './script'
import type { SoundEvent } from './types'

const SAMPLE_RATE = 24000
// Enough sound in hand that a short wait on the network does not chop the first words.
const START_DELAY_SECONDS = 0.08
// 'Reply yes to place this order' takes this long, and the total comes before it.
const CLOSING_WORDS_SECONDS = 2
const CLIPS = import.meta.glob<string>('./voice/*.mp3', { eager: true, query: '?url', import: 'default' })

interface Player {
  context: AudioContext
  analyser: AnalyserNode
}

let player: Player | null = null

/** Browsers only allow sound that starts with a tap, so call this while handling one. */
export function preparePlayer(): void {
  if (!player) {
    const context = new AudioContext({ sampleRate: SAMPLE_RATE })
    const analyser = context.createAnalyser()
    analyser.connect(context.destination)
    player = { context, analyser }
  }
  void player.context.resume()
}

/** How loud Genie speaks right now, for the moving ring on the call screen. */
export function measureSpeech(): number {
  if (!player) return 0
  const samples = new Float32Array(player.analyser.fftSize)
  player.analyser.getFloatTimeDomainData(samples)
  return Math.sqrt(samples.reduce((sum, sample) => sum + sample * sample, 0) / samples.length)
}

/** Join a sample that was split between two network chunks. */
function readSamples(left: Uint8Array, chunk: Uint8Array): { samples: Float32Array<ArrayBuffer>; left: Uint8Array } {
  const bytes = new Uint8Array(left.length + chunk.length)
  bytes.set(left)
  bytes.set(chunk, left.length)
  const count = Math.floor(bytes.length / 2)
  const view = new DataView(bytes.buffer)
  const samples = new Float32Array(count)
  for (let index = 0; index < count; index++) {
    samples[index] = view.getInt16(index * 2, true) / 32768
  }
  return { samples, left: bytes.slice(count * 2) }
}

const clips = new Map<string, Promise<AudioBuffer>>()

function loadClip(name: string, { context }: Player): Promise<AudioBuffer> {
  const saved = clips.get(name)
  if (saved) return saved
  const loading = fetch(CLIPS[`./voice/${name}.mp3`])
    .then((response) => response.arrayBuffer())
    .then((bytes) => context.decodeAudioData(bytes))
  clips.set(name, loading)
  loading.catch(() => clips.delete(name))
  return loading
}

/** Genie's fixed sentences, ready before the first answer so that they are heard at once. */
export function loadClips(script: Script): void {
  if (!player) return
  for (const path of Object.keys(CLIPS)) {
    const name = path.slice('./voice/'.length, -'.mp3'.length)
    if (name === 'goodbye' || name.startsWith(script) || name.startsWith('english')) loadClip(name, player).catch(() => undefined)
  }
}

/** The browser's own voice, only for when Genie's is not available. */
function speakWithBrowser(text: string, signal: AbortSignal): Promise<void> {
  if (!text || !('speechSynthesis' in window)) return Promise.resolve()
  return new Promise((resolve) => {
    const speech = new SpeechSynthesisUtterance(text)
    speech.lang = 'en-IN'
    speech.onend = () => resolve()
    speech.onerror = () => resolve()
    signal.addEventListener('abort', () => {
      window.speechSynthesis.cancel()
      resolve()
    })
    window.speechSynthesis.speak(speech)
  })
}

/** Only 'whole' means that the user heard everything, with each dish and the total. */
export type Reading = 'whole' | 'partly' | 'interrupted'

/** One answer, read aloud while the rest of it still arrives. */
export class Speech {
  private readonly control = new AbortController()
  private readonly allowed = defer<void>()
  private readonly started = defer<void>()
  private readonly ended = defer<Reading>()
  // One after another, because a recording may still be loading.
  private queue = this.allowed.promise
  private startAt = 0
  private left: Uint8Array = new Uint8Array()
  private hasSound = false
  private hasEnded = false
  private isAllPlaying = false
  /** The user spoke during the closing words, so the total was already heard. */
  wasAlmostDone = false

  readonly signal = this.control.signal
  /** The first sound is here, or there will be none. */
  readonly isReady = this.started.promise
  readonly reading = this.ended.promise

  take(event: SoundEvent): void {
    if (this.hasEnded || this.signal.aborted) return
    if (event.type === 'spoken') {
      this.hasEnded = true
      this.queue = this.queue.then(() => this.finish(event.is_whole))
    } else {
      this.hasSound = true
      const buffer = event.type === 'clip' ? loadClip(event.name, player!) : this.read(event.data)
      this.queue = this.queue.then(async () => this.play(await buffer)).catch(() => this.end('partly'))
    }
    this.started.resolve()
  }

  /** Nothing is heard before this. The text is only read out when Genie's voice has failed. */
  begin(fallback: () => Promise<string>): void {
    void player?.context.resume()
    if (this.hasSound) this.allowed.resolve()
    else {
      fallback()
        .then((text) => speakWithBrowser(text, this.signal))
        .finally(() => this.end('partly'))
    }
  }

  stop(): void {
    if (this.signal.aborted) return
    const secondsLeft = this.startAt - (player?.context.currentTime ?? 0)
    this.wasAlmostDone = this.isAllPlaying && secondsLeft <= CLOSING_WORDS_SECONDS
    this.end('interrupted')
  }

  private end(reading: Reading): void {
    this.ended.resolve(reading)
    this.started.resolve()
    if (reading !== 'whole') this.control.abort()
  }

  private async finish(isWhole: boolean): Promise<void> {
    this.isAllPlaying = isWhole
    await wait(this.startAt - player!.context.currentTime, this.signal)
    this.end(isWhole ? 'whole' : 'partly')
  }

  private read(data: string): AudioBuffer | null {
    const chunk = Uint8Array.from(atob(data), (letter) => letter.charCodeAt(0))
    const { samples, left } = readSamples(this.left, chunk)
    this.left = left
    if (samples.length === 0) return null
    const buffer = player!.context.createBuffer(1, samples.length, SAMPLE_RATE)
    buffer.copyToChannel(samples, 0)
    return buffer
  }

  private play(buffer: AudioBuffer | null): void {
    if (!buffer || !player || this.signal.aborted) return
    const { context, analyser } = player
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(analyser)
    if (this.startAt < context.currentTime) this.startAt = context.currentTime + START_DELAY_SECONDS
    source.start(this.startAt)
    this.startAt += buffer.duration
    this.signal.addEventListener('abort', () => source.stop())
  }
}

/** Say one recorded sentence, such as a goodbye. */
export async function playClip(name: string): Promise<void> {
  if (!player) return
  const speech = new Speech()
  speech.take({ type: 'clip', name })
  speech.take({ type: 'spoken', is_whole: true })
  speech.begin(async () => '')
  await speech.reading
}

function wait(seconds: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, Math.max(0, seconds * 1000))
    signal.addEventListener('abort', () => {
      clearTimeout(timer)
      resolve()
    })
  })
}
