import type { Heard } from './line'

const LONGEST_WAIT_FOR_WORDS_MS = 1500
// Google notices a voice within this time, so after it there was only noise.
const VOICE_NOTICED_MS = 500

/** The words of one sentence, and whether more are still on their way. */
export class Transcript {
  private text = ''
  private guess = ''
  // Google heard a voice, and has not finished writing it down.
  private isWriting = false
  private isAnswered = true
  private askedAt = 0
  // What is still being written belongs to an earlier sentence.
  private isLeftOver = false

  startNext(): void {
    this.text = ''
    this.guess = ''
    this.isLeftOver = this.isWriting
  }

  /** The last words were asked for just now. */
  noteAsked(): void {
    this.isAnswered = false
    this.askedAt = performance.now()
  }

  /** True when the words changed. */
  take(heard: Heard): boolean {
    if (heard.hasStarted) {
      this.isWriting = true
      // Google does not always finish a sentence, and that must not hide the next one.
      this.isLeftOver = false
    }
    const before = this.read()
    if (!this.isLeftOver && heard.guess !== undefined) this.guess = heard.guess
    if (!this.isLeftOver && heard.words !== undefined) {
      this.text += heard.words
      this.guess = ''
    }
    if (heard.isComplete) {
      this.isWriting = false
      this.isAnswered = true
      this.isLeftOver = false
    }
    return this.read() !== before
  }

  read(): string {
    return `${this.text}${this.guess}`.trim()
  }

  /** False while words may still arrive for sound that was already sent. */
  isSettled(): boolean {
    if (this.isAnswered && !this.isWriting) return true
    const waited = performance.now() - this.askedAt
    return waited > (this.isWriting ? LONGEST_WAIT_FOR_WORDS_MS : VOICE_NOTICED_MS)
  }
}
