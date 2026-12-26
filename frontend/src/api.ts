import { defer } from './defer'
import type { Script } from './script'
import type { ChatEvent } from './types'

const OFFLINE = 'You seem to be offline. Check your connection and try again.'

export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, message: string, code = '') {
    super(message)
    this.status = status
    this.code = code
  }
}

export function describeError(problem: unknown): string {
  return problem instanceof ApiError ? problem.message : 'Something went wrong. Try again.'
}

async function readError(response: Response): Promise<ApiError> {
  const fallback = 'Twiggy did not answer. Check your connection and try again.'
  const body = await response.json().catch(() => null)
  const error = body?.error
  if (error?.code === 'INVALID_INPUT' && Array.isArray(error.details)) {
    const problems = error.details.map(describeProblem)
    return new ApiError(response.status, problems.join(' '))
  }
  return new ApiError(response.status, error?.message ?? fallback, error?.code)
}

function describeProblem(problem: { field: string; message: string }): string {
  const field = problem.field.split('.').pop() ?? ''
  const message = problem.message.replace(/^Value error, /, '')
  if (field === 'email') return 'Enter a full email address, such as name@example.com.'
  if (problem.message.startsWith('String should have at least 1 ')) {
    return `Enter your ${field === 'line' ? 'address' : field}.`
  }
  return `${field}: ${message}.`
}

async function request(method: string, path: string, body?: object, signal?: AbortSignal): Promise<Response> {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal,
  }).catch(() => {
    throw new ApiError(0, OFFLINE)
  })
  if (!response.ok) throw await readError(response)
  return response
}

export async function callApi<T>(method: string, path: string, body?: object): Promise<T> {
  const response = await request(method, path, body)
  return response.status === 204 ? (undefined as T) : response.json()
}

export type LiveVoiceUse = 'dictation' | 'call'

interface LiveVoice {
  token: string
  setup: object
  seconds: number
}

/** A key for one live line to Google. It only writes down speech, and ends by itself. */
export async function openLiveVoice(use: LiveVoiceUse, signal: AbortSignal): Promise<LiveVoice> {
  const response = await request('POST', '/api/voice/live', { use }, signal)
  return response.json()
}

interface ChatBody {
  message: string
  chat_id: string | null
  ask_id: string | null
  keep_limits: boolean
  script: Script
  is_call: boolean
}

/** Send a message to Genie and hand over each event as it arrives.
 *  Resolves when the answer is saved. In a call, the rest of the speech still follows. */
export async function streamChat(
  body: ChatBody,
  onEvent: (event: ChatEvent) => void,
  silence?: AbortSignal,
): Promise<void> {
  const control = new AbortController()
  const response = await request('POST', '/api/chat', body, control.signal)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  const saved = defer<void>()
  let isSaved = false
  // Before that, the answer is still needed even when nobody listens.
  const stopSpeech = () => {
    if (isSaved) control.abort()
  }
  silence?.addEventListener('abort', stopSpeech)

  function take(event: ChatEvent): void {
    onEvent(event)
    if (event.type !== 'done') return
    isSaved = true
    saved.resolve()
    if (silence?.aborted) stopSpeech()
  }

  async function read(): Promise<void> {
    let unread = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) return
      const parts = (unread + value).split('\n\n')
      unread = parts.pop() ?? ''
      for (const part of parts) take(JSON.parse(part.slice('data: '.length)))
    }
  }

  read()
    .catch(() => undefined)
    .finally(() => {
      saved.reject(new Error('The answer stopped early'))
      onEvent({ type: 'spoken', is_whole: false })
    })
  return saved.promise
}
