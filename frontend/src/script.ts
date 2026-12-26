import { createContext, useCallback, useContext } from 'react'
import knownWords from './hinglishWords.json'

/** The letters Hindi is shown in. English always stays English. */
export type Script = 'hinglish' | 'hindi'

const STORAGE_KEY = 'twiggy-script'
export const ScriptContext = createContext<Script>('hinglish')

export function readSavedScript(): Script {
  return localStorage.getItem(STORAGE_KEY) === 'hindi' ? 'hindi' : 'hinglish'
}

export function saveScript(script: Script): void {
  localStorage.setItem(STORAGE_KEY, script)
}

/** Shows any text in the letters the user picked. */
export function useWriter(): (text: string) => string {
  const script = useContext(ScriptContext)
  return useCallback((text) => (script === 'hinglish' && hasHindi(text) ? writeHinglish(text) : text), [script])
}

// Speech is written down in Hindi letters. A word list turns it into Hinglish as people type it,
// and the rules below write the words that are not in the list.
const KNOWN_WORDS: Record<string, string> = knownWords

const VOWELS: Record<string, string> = {
  अ: 'a', आ: 'aa', इ: 'i', ई: 'ee', उ: 'u', ऊ: 'oo', ए: 'e', ऐ: 'ai', ओ: 'o', औ: 'au', ऑ: 'o', ऋ: 'ri', ऍ: 'e',
}
const SIGNS: Record<string, string> = {
  'ा': 'a', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ॉ': 'o', 'ृ': 'ri', 'ॅ': 'e',
}
const CONSONANTS: Record<string, string> = {
  क: 'k', ख: 'kh', ग: 'g', घ: 'gh', ङ: 'n', च: 'ch', छ: 'chh', ज: 'j', झ: 'jh', ञ: 'n', ट: 't', ठ: 'th', ड: 'd',
  ढ: 'dh', ण: 'n', त: 't', थ: 'th', द: 'd', ध: 'dh', न: 'n', प: 'p', फ: 'ph', ब: 'b', भ: 'bh', म: 'm', य: 'y',
  र: 'r', ल: 'l', व: 'v', श: 'sh', ष: 'sh', स: 's', ह: 'h', ळ: 'l', क़: 'q', ख़: 'kh', ग़: 'g', ज़: 'z', ड़: 'd',
  ढ़: 'dh', फ़: 'f',
}
const NUKTA = '़'
const VIRAMA = '्'
const NASALS = new Set(['ं', 'ँ'])
const OTHERS: Record<string, string> = { 'ः': '', '।': '.', '॥': '.', ऽ: '' }

interface Sound {
  text: string
  // Hindi letters carry a silent or spoken 'a' unless a vowel sign or a virama follows.
  hasOpenA: boolean
}

function readSounds(word: string): Sound[] {
  const sounds: Sound[] = []
  const letters = [...word]
  letters.forEach((letter, position) => {
    if (letter === NUKTA) return
    const withNukta = letters[position + 1] === NUKTA ? CONSONANTS[letter + NUKTA] : undefined
    const consonant = withNukta ?? CONSONANTS[letter]
    const last = sounds.at(-1)
    if (consonant) sounds.push({ text: consonant, hasOpenA: true })
    else if (letter === VIRAMA && last) last.hasOpenA = false
    else if (letter in SIGNS && last) {
      last.text += SIGNS[letter]
      last.hasOpenA = false
    } else if (NASALS.has(letter)) sounds.push({ text: 'n', hasOpenA: false })
    else sounds.push({ text: VOWELS[letter] ?? OTHERS[letter] ?? letter, hasOpenA: false })
  })
  return sounds
}

function endsInVowel(sound: Sound | undefined): boolean {
  return Boolean(sound) && (sound!.hasOpenA || /[aeiou]$/.test(sound!.text))
}

/** One key for all the ways to write a word: with or without the dot, and with either nasal sign. */
function wordKey(word: string): string {
  return word.normalize('NFC').replaceAll(NUKTA, '').replaceAll('ँ', 'ं')
}

/** The 'a' is silent at the end of a word, and between two syllables that have a vowel. */
function writeWord(word: string): string {
  const known = KNOWN_WORDS[wordKey(word)]
  if (known) return known
  const sounds = readSounds(word)
  let isLastSilent = false
  const written = sounds.map((sound, position) => {
    if (!sound.hasOpenA) {
      isLastSilent = false
      return sound.text
    }
    const next = sounds[position + 1]
    const isLast = position === sounds.length - 1 && sounds.length > 1
    const isBetween =
      position > 0 && !isLastSilent && endsInVowel(sounds[position - 1]) && endsInVowel(next) && !next?.hasOpenA
    isLastSilent = isLast || isBetween
    return isLastSilent ? sound.text : `${sound.text}a`
  })
  return written.join('').replace(/ee$/, 'i').replace(/oo$/, 'u')
}

const HINDI_WORD = /[\u0900-\u0963\u0970-\u097F]+/g
const HINDI_DIGIT = /[\u0966-\u096F]/g

export function hasHindi(text: string): boolean {
  return /[\u0900-\u097F]/.test(text)
}

export function writeHinglish(text: string): string {
  const latin = text
    .replace(HINDI_DIGIT, (digit) => String(digit.charCodeAt(0) - 0x0966))
    .replace(/।/g, '.')
    .replace(HINDI_WORD, writeWord)
  return latin.replace(/(^|[.!?]\s+)([a-z])/g, (_, before, letter) => before + letter.toUpperCase())
}
