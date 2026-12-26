import { createContext, useCallback, useContext } from 'react'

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

// Speech is written down in Hindi letters. The rules below turn it into Hinglish, as people type it.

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

// Words whose usual spelling no rule finds. Allergens and yes or no matter most here.
const KNOWN_WORDS: Record<string, string> = {
  मैं: 'main', में: 'mein', है: 'hai', हैं: 'hain', हूँ: 'hoon', हूं: 'hoon', हाँ: 'haan', हां: 'haan', नहीं: 'nahi',
  मुझे: 'mujhe', मुझको: 'mujhko', चाहिए: 'chahiye', चाहिये: 'chahiye', क्या: 'kya', और: 'aur', वह: 'woh', वो: 'woh',
  यह: 'yeh', ये: 'yeh', कुछ: 'kuch', बहुत: 'bahut', अच्छा: 'accha', लिए: 'liye', लिये: 'liye', दो: 'do', दे: 'de',
  कर: 'kar', करो: 'karo', तीखा: 'teekha', मीठा: 'meetha', खाना: 'khana', पानी: 'paani', रुपये: 'rupaye', रुपए: 'rupaye',
  रूपये: 'rupaye', तीन: 'teen', चार: 'char', पाँच: 'paanch', पांच: 'paanch', सौ: 'sau', बिना: 'bina', वाला: 'wala',
  वाली: 'wali', वाले: 'wale', मूंगफली: 'moongfali', मूँगफली: 'moongfali', काजू: 'kaju', बादाम: 'badam', अखरोट: 'akhrot',
  दूध: 'doodh', दही: 'dahi', घी: 'ghee', पनीर: 'paneer', अंडा: 'anda', अंडे: 'ande', मछली: 'machli', झींगा: 'jhinga',
  गेहूं: 'gehu', गेहूँ: 'gehu', मैदा: 'maida', सोया: 'soya', एलर्जी: 'allergy', एलर्जिक: 'allergic', वेज: 'veg',
  नॉनवेज: 'nonveg', नॉन: 'non', शाकाहारी: 'shakahari', चिकन: 'chicken', मटन: 'mutton', फिश: 'fish', एग: 'egg',
  बिरयानी: 'biryani', बिरियानी: 'biryani', डोसा: 'dosa', इडली: 'idli', समोसा: 'samosa', समोसे: 'samose', पिज़्ज़ा: 'pizza',
  पिज्जा: 'pizza', बर्गर: 'burger', नूडल्स: 'noodles', मंचूरियन: 'manchurian', थाली: 'thali', राइस: 'rice', फ्राइड: 'fried',
  मसाला: 'masala', रोटी: 'roti', नान: 'naan', दाल: 'dal', चाय: 'chai', कॉफी: 'coffee', कॉफ़ी: 'coffee', लस्सी: 'lassi',
  ऑर्डर: 'order', आर्डर: 'order', कैंसल: 'cancel', कैंसिल: 'cancel', प्लीज: 'please', प्लीज़: 'please', ओके: 'ok',
  येस: 'yes', यस: 'yes', नो: 'no', मिनट: 'minute', प्लेट: 'plate', स्पाइसी: 'spicy', अंडर: 'under', लोगों: 'logon',
  फ्रूट: 'fruit', कस्टर्ड: 'custard', स्वीट: 'sweet', कर्ड: 'curd', टिक्का: 'tikka', बजट: 'budget', एड्रेस: 'address',
}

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

/** The 'a' is silent at the end of a word, and between two syllables that have a vowel. */
function writeWord(word: string): string {
  const known = KNOWN_WORDS[word.normalize('NFC')]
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
