// Runs beside the page, so a busy page never loses sound. Google wants 16,000 samples a second.
const SAMPLE_RATE = 16000
// 50 milliseconds
const CHUNK_SAMPLES = 800

class Recorder extends AudioWorkletProcessor {
  constructor() {
    super()
    this.step = sampleRate / SAMPLE_RATE
    // Where the next sample is read, counted from the start of the current block.
    this.position = 0
    this.previous = 0
    this.chunk = new Int16Array(CHUNK_SAMPLES)
    this.filled = 0
  }

  keep(sample) {
    this.chunk[this.filled] = Math.max(-1, Math.min(1, sample)) * 32767
    this.filled += 1
    if (this.filled < CHUNK_SAMPLES) return
    this.port.postMessage(this.chunk.buffer, [this.chunk.buffer])
    this.chunk = new Int16Array(CHUNK_SAMPLES)
    this.filled = 0
  }

  process([[samples]]) {
    if (!samples) return true
    while (this.position < samples.length) {
      const index = Math.floor(this.position)
      const before = index === 0 ? this.previous : samples[index - 1]
      const share = this.position - index
      this.keep(before + (samples[index] - before) * share)
      this.position += this.step
    }
    this.position -= samples.length
    this.previous = samples[samples.length - 1]
    return true
  }
}

registerProcessor('recorder', Recorder)
