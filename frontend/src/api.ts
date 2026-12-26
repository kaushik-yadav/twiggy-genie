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

type LiveVoiceEvent = { answer: string; seconds: number } | { ready: true } | { words: string }

/** Ask the server for a live voice connection. It lasts as long as this request stays open.
 *  The browser can only send sound on it. The words come back here, through our server. */
export async function openLiveVoice(
  offer: string,
  use: LiveVoiceUse,
  signal: AbortSignal,
  onEvent: (event: LiveVoiceEvent) => void,
): Promise<void> {
  const response = await request('POST', '/api/voice/live', { offer, use }, signal)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let unread = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) return
    const parts = (unread + value).split('\n\n')
    unread = parts.pop() ?? ''
    for (const part of parts) {
      // The other lines only keep the connection open.
      if (part.startsWith('data: ')) onEvent(JSON.parse(part.slice('data: '.length)))
    }
  }
}

/** Send a message to Genie and hand over each event as it arrives. */
export async function streamChat(
  body: {
    message: string
    chat_id: string | null
    ask_id: string | null
    keep_limits: boolean
    script: Script
    is_call: boolean
  },
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await request('POST', '/api/chat', body)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let unread = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) throw new Error('The answer stopped early')
    const parts = (unread + value).split('\n\n')
    unread = parts.pop() ?? ''
    for (const part of parts) {
      const event: ChatEvent = JSON.parse(part.slice('data: '.length))
      onEvent(event)
      // The server only tidies up after this.
      if (event.type === 'done') return
    }
  }
}
