const SAMPLE_RATE = 24000
// Enough sound in hand that a slow connection does not chop the first words.
const START_DELAY_SECONDS = 0.3

let player: AudioContext | null = null
let current: AbortController | null = null

/** Browsers only allow sound that starts with a tap, so call this while handling one. */
export function preparePlayer(): void {
  player ??= new AudioContext({ sampleRate: SAMPLE_RATE })
  void player.resume()
}

export function stopSpeaking(): void {
  current?.abort()
  current = null
  window.speechSynthesis?.cancel()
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

async function playStream(stream: ReadableStream<Uint8Array>, context: AudioContext, signal: AbortSignal) {
  const reader = stream.getReader()
  let left: Uint8Array = new Uint8Array()
  let startAt = context.currentTime + START_DELAY_SECONDS
  while (true) {
    const { done, value } = await reader.read()
    if (done || signal.aborted) return
    const read = readSamples(left, value)
    left = read.left
    if (read.samples.length === 0) continue
    const buffer = context.createBuffer(1, read.samples.length, SAMPLE_RATE)
    buffer.copyToChannel(read.samples, 0)
    const source = context.createBufferSource()
    source.buffer = buffer
    source.connect(context.destination)
    startAt = Math.max(startAt, context.currentTime)
    source.start(startAt)
    startAt += buffer.duration
    signal.addEventListener('abort', () => source.stop())
  }
}

/** The browser's own voice, only for when Genie's is not available. */
function speakWithBrowser(text: string): void {
  if (!text || !('speechSynthesis' in window)) return
  const speech = new SpeechSynthesisUtterance(text)
  speech.lang = 'en-IN'
  window.speechSynthesis.speak(speech)
}

/** Read Genie's newest answer aloud. The server knows its text, so only the chat id is sent. */
export async function speakAnswer(chatId: string, fallback: string): Promise<void> {
  stopSpeaking()
  const control = new AbortController()
  current = control
  let hasStarted = false
  try {
    const response = await fetch(`/api/chat/${chatId}/speech`, { method: 'POST', signal: control.signal })
    if (!response.ok || !response.body || !player) throw new Error('No voice')
    void player.resume()
    hasStarted = true
    await playStream(response.body, player, control.signal)
  } catch {
    if (!control.signal.aborted && !hasStarted) speakWithBrowser(fallback)
  }
}
