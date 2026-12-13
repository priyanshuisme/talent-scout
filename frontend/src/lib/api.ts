/**
 * The ONE module that talks to the backend. Every request goes through `request()`, which turns
 * network failures and HTTP errors into a typed ApiError the UI can render.
 */
import type {
  Budget,
  Health,
  ResumeBody,
  RunEvent,
  RunSnapshot,
  StartRunBody,
  StartRunResponse,
} from './types'

export const API_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || 'http://localhost:8000'

export type ApiErrorKind = 'network' | 'not_found' | 'conflict' | 'validation' | 'rate_limited' | 'server'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status?: number
  constructor(kind: ApiErrorKind, message: string, status?: number) {
    super(message)
    this.kind = kind
    this.status = status
  }
}

function kindFor(status: number): ApiErrorKind {
  if (status === 404) return 'not_found'
  if (status === 409) return 'conflict'
  if (status === 422) return 'validation'
  if (status === 429) return 'rate_limited'
  return 'server'
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    })
  } catch {
    throw new ApiError('network', `Can't reach the API at ${API_URL}. Is the backend running?`)
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail ?? body)
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(kindFor(res.status), detail || `HTTP ${res.status}`, res.status)
  }
  return (await res.json()) as T
}

export const api = {
  health: () => request<Health>('/health'),
  budget: () => request<Budget>('/budget'),
  startRun: (body: StartRunBody) => request<StartRunResponse>('/runs', { method: 'POST', body: JSON.stringify(body) }),
  resume: (threadId: string, body: ResumeBody) =>
    request<{ thread_id: string; resumed: string; stream_url: string }>(`/runs/${threadId}/resume`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  cancel: (threadId: string) => request<{ thread_id: string }>(`/runs/${threadId}/cancel`, { method: 'POST' }),
  getRun: (threadId: string) => request<RunSnapshot>(`/runs/${threadId}`),
}

/**
 * Read GET /runs/{id}/stream?after=<seq> as Server-Sent Events using fetch.
 *
 * We deliberately do NOT use EventSource: the backend ends the stream at every pause, and
 * EventSource would auto-reconnect and replay from its original `after`. Here the caller decides
 * when to reconnect (after a resume) and from which seq. Resolves when the server closes the stream.
 */
export async function readRunStream(
  threadId: string,
  after: number,
  onEvent: (event: RunEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  let res: Response
  try {
    res = await fetch(`${API_URL}/runs/${threadId}/stream?after=${after}`, {
      headers: { Accept: 'text/event-stream' },
      signal,
    })
  } catch {
    if (signal.aborted) return
    throw new ApiError('network', `Lost connection to the API at ${API_URL}.`)
  }
  if (!res.ok || !res.body) throw new ApiError(kindFor(res.status), `Stream failed (HTTP ${res.status})`, res.status)

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let sep: number
      while ((sep = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        const data = block
          .split('\n')
          .filter((line) => line.startsWith('data: '))
          .map((line) => line.slice(6))
          .join('\n')
        if (data) onEvent(JSON.parse(data) as RunEvent) // ": keepalive" comment blocks have no data
      }
    }
  } catch {
    if (signal.aborted) return
    throw new ApiError('network', 'The live event stream was interrupted.')
  }
}
