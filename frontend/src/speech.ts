import goodbye from './voice/goodbye.mp3'
import justASecond from './voice/just-a-second.mp3'
import oneMoment from './voice/one-moment.mp3'
import oneSecond from './voice/one-second.mp3'

const SAMPLE_RATE = 24000
// Enough sound in hand that a slow connection does not chop the first words.
const START_DELAY_SECONDS = 0.25

interface Player {
  context: AudioContext
  analyser: AnalyserNode
}

let player: Player | null = null
let current: AbortController | null = null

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

export function stopSpeaking(): void {
  current?.abort()
  current = null
  window.speechSynthesis?.cancel()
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

/** Short sentences in Genie's voice that never change, such as 'Okay, one second'. */
const CLIPS = { oneSecond, oneMoment, justASecond, goodbye }
export type Clip = keyof typeof CLIPS

function loadClip(name: Clip, { context }: Player): Promise<AudioBuffer> {
  const saved = clips.get(name)
  if (saved) return saved
  const loading = fetch(CLIPS[name])
    .then((response) => response.arrayBuffer())
    .then((bytes) => context.decodeAudioData(bytes))
  clips.set(name, loading)
  loading.catch(() => clips.delete(name))
  return loading
}

/** Ready before the first answer, so a clip never comes late. */
export function loadClips(): void {
  if (!player) return
  for (const name of Object.keys(CLIPS)) {
    loadClip(name as Clip, player).catch(() => undefined)
  }
}

/** Resolves when the clip is over. A clip that cannot play is left out. */
export async function playClip(name: Clip, signal: AbortSignal): Promise<void> {
  if (!player) return
  const buffer = await loadClip(name, player).catch(() => null)
  if (!buffer || signal.aborted) return
  const source = player.context.createBufferSource()
  source.buffer = buffer
  source.connect(player.analyser)
  source.start()
  signal.addEventListener('abort', () => source.stop())
  await wait(buffer.duration, signal)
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

async function playStream(stream: ReadableStream<Uint8Array>, { context, analyser }: Player, signal: AbortSignal) {
  const reader = stream.getReader()
  let left: Uint8Array = new Uint8Array()
  let startAt = context.currentTime + START_DELAY_SECONDS
  while (true) {
    const { done, value } = await reader.read()
    if (signal.aborted) return
    if (done) break
    const read = readSamples(left, value)
    left = read.left
    if (read.samples.length === 0) continue
    const buffer = context.createBuffer(1, read.samples.length, SAMPLE_RATE)
    buffer.copyToChannel(read.samples, 0)
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(analyser)
    startAt = Math.max(startAt, context.currentTime)
    source.start(startAt)
    startAt += buffer.duration
    signal.addEventListener('abort', () => source.stop())
  }
  await wait(startAt - context.currentTime, signal)
}

/** The browser's own voice, only for when Genie's is not available. */
function speakWithBrowser(text: string, signal: AbortSignal): Promise<void> {
  if (!text || !('speechSynthesis' in window)) return Promise.resolve()
  return new Promise((resolve) => {
    const speech = new SpeechSynthesisUtterance(text)
    speech.lang = 'en-IN'
    speech.onend = () => resolve()
    speech.onerror = () => resolve()
    signal.addEventListener('abort', () => resolve())
    window.speechSynthesis.speak(speech)
  })
}

/** Only 'whole' means that the user heard everything, with each dish and the total. */
export type Reading = 'whole' | 'partly' | 'interrupted'

/** Read Genie's newest answer aloud. The server knows its text, so only the chat id is sent. */
export async function speakAnswer(chatId: string, fallback: string): Promise<Reading> {
  stopSpeaking()
  const control = new AbortController()
  current = control
  let hasStarted = false
  try {
    const response = await fetch(`/api/chat/${chatId}/speech`, { method: 'POST', signal: control.signal })
    if (!response.ok || !response.body || !player) throw new Error('No voice')
    void player.context.resume()
    hasStarted = true
    await playStream(response.body, player, control.signal)
  } catch {
    if (control.signal.aborted) return 'interrupted'
    if (!hasStarted) await speakWithBrowser(fallback, control.signal)
    return control.signal.aborted ? 'interrupted' : 'partly'
  }
  return control.signal.aborted ? 'interrupted' : 'whole'
}
