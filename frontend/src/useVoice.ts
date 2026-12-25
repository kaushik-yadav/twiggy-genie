import { useRef, useState } from 'react'

interface Recognition {
  lang: string
  interimResults: boolean
  onresult: (event: { results: { isFinal: boolean; 0: { transcript: string } }[] }) => void
  onerror: (event: { error: string }) => void
  onend: () => void
  start: () => void
  stop: () => void
}

type RecognitionWindow = Window & {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}

function findRecognition() {
  const source = window as RecognitionWindow
  return source.SpeechRecognition ?? source.webkitSpeechRecognition
}

/** Read a reply aloud in an Indian English voice when the device has one. */
export function speak(text: string): void {
  if (!text || !('speechSynthesis' in window)) return
  const speech = new SpeechSynthesisUtterance(text)
  speech.lang = 'en-IN'
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(speech)
}

export function useVoice(onDraft: (text: string) => void, onFinal: (text: string) => void) {
  const [isListening, setIsListening] = useState(false)
  const [problem, setProblem] = useState('')
  const active = useRef<Recognition | null>(null)
  const SpeechRecognition = findRecognition()

  function toggle(): void {
    if (active.current) {
      active.current.stop()
      return
    }
    if (!SpeechRecognition) return
    window.speechSynthesis?.cancel()
    const recognition = new SpeechRecognition()
    recognition.lang = 'en-IN'
    recognition.interimResults = true
    recognition.onresult = (event) => {
      const results = Array.from(event.results)
      const text = results.map((result) => result[0].transcript).join('')
      const isFinal = results.every((result) => result.isFinal)
      if (isFinal) onFinal(text.trim())
      else onDraft(text)
    }
    recognition.onerror = (event) => {
      const isBlocked = event.error === 'not-allowed'
      setProblem(isBlocked ? 'Allow the microphone in your browser to speak.' : 'I did not hear that. Try again.')
    }
    recognition.onend = () => {
      active.current = null
      setIsListening(false)
    }
    active.current = recognition
    setProblem('')
    setIsListening(true)
    recognition.start()
  }

  return { isSupported: Boolean(SpeechRecognition), isListening, problem, toggle }
}
