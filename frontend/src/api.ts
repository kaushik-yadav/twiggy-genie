import type { ChatEvent } from './types'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function readError(response: Response): Promise<ApiError> {
  const fallback = 'Twiggy did not answer. Check your connection and try again.'
  const body = await response.json().catch(() => null)
  const error = body?.error
  if (error?.code === 'INVALID_INPUT' && Array.isArray(error.details)) {
    const problems = error.details.map(describeProblem)
    return new ApiError(response.status, problems.join(' '))
  }
  return new ApiError(response.status, error?.message ?? fallback)
}

function describeProblem(problem: { field: string; message: string }): string {
  const field = problem.field.split('.').pop() ?? ''
  const message = problem.message.replace(/^Value error, /, '')
  return `${field}: ${message}.`
}

async function request(method: string, path: string, body?: object): Promise<Response> {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => {
    throw new ApiError(0, 'You seem to be offline. Check your connection and try again.')
  })
  if (!response.ok) throw await readError(response)
  return response
}

export async function callApi<T>(method: string, path: string, body?: object): Promise<T> {
  const response = await request(method, path, body)
  return response.status === 204 ? (undefined as T) : response.json()
}

/** Send a message to Genie and hand over each event as it arrives. */
export async function streamChat(
  body: { message: string; chat_id: string | null; ask_id: string | null },
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await request('POST', '/api/chat', body)
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let unread = ''
  let isFinished = false
  while (true) {
    const { done, value } = await reader.read()
    if (done && isFinished) return
    if (done) throw new Error('The answer stopped early')
    const parts = (unread + value).split('\n\n')
    unread = parts.pop() ?? ''
    for (const part of parts) {
      const event: ChatEvent = JSON.parse(part.slice('data: '.length))
      isFinished = event.type === 'done'
      onEvent(event)
    }
  }
}
