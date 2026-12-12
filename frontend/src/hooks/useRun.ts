/**
 * Orchestrates one run: API calls + the SSE stream, feeding the pure state machine in
 * lib/runMachine.ts. Components only call start / answer / approvePlan / load / reset.
 */
import { useCallback, useEffect, useReducer, useRef } from 'react'
import { api, ApiError, readRunStream } from '../lib/api'
import { initialRunState, runReducer } from '../lib/runMachine'
import type { ResumeBody, RunSnapshot, StartRunBody } from '../lib/types'
import type { HistoryEntry } from './useHistory'

const RECOVER_ATTEMPTS = 3
const RECOVER_DELAY_MS = 1500

const toError = (err: unknown) =>
  err instanceof ApiError ? { kind: err.kind, message: err.message } : { kind: 'server' as const, message: String(err) }

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

export function useRun(history: { upsert: (e: Partial<HistoryEntry> & { threadId: string }) => void; get: (id: string) => HistoryEntry | undefined }) {
  const [state, dispatch] = useReducer(runReducer, initialRunState)
  const abortRef = useRef<AbortController | null>(null)
  const seqRef = useRef(0) // latest seq seen, readable inside async callbacks
  const requestRef = useRef<StartRunBody | null>(null)

  useEffect(() => {
    seqRef.current = state.lastSeq
  }, [state.lastSeq])

  const applySnapshot = useCallback((snap: RunSnapshot) => {
    dispatch({ type: 'LOADED', snapshot: snap, request: requestRef.current })
    seqRef.current = snap.events.length ? snap.events[snap.events.length - 1].seq : seqRef.current
  }, [])

  /** Follow the SSE stream from `after` until it ends at a pause / done / error. If it ends early or
   * the connection drops, re-sync from GET /runs/{id} and reconnect (bounded retries). */
  const follow = useCallback(
    async function followStream(threadId: string, after: number, attempt = 0): Promise<void> {
      abortRef.current?.abort()
      const ctrl = new AbortController()
      abortRef.current = ctrl
      let terminal = false
      try {
        await readRunStream(
          threadId,
          after,
          (event) => {
            dispatch({ type: 'EVENT', event })
            seqRef.current = Math.max(seqRef.current, event.seq)
            if (event.type === 'pause' || event.type === 'error') terminal = true
            if (event.type === 'done') {
              terminal = true
              api
                .getRun(threadId)
                .then((snap) => dispatch({ type: 'DONE', brief: snap.brief, markdown: snap.brief_markdown }))
                .catch((err) => dispatch({ type: 'FAIL', error: toError(err) }))
            }
          },
          ctrl.signal,
        )
      } catch (err) {
        if (ctrl.signal.aborted) return
        if (attempt >= RECOVER_ATTEMPTS) return dispatch({ type: 'FAIL', error: toError(err) })
      }
      if (terminal || ctrl.signal.aborted) return
      // Stream closed without a terminal event: ask the server where the run is.
      try {
        const snap = await api.getRun(threadId)
        if (snap.status === 'running' && attempt < RECOVER_ATTEMPTS) {
          await sleep(RECOVER_DELAY_MS)
          return followStream(threadId, seqRef.current, attempt + 1)
        }
        applySnapshot(snap)
      } catch (err) {
        dispatch({ type: 'FAIL', error: toError(err) })
      }
    },
    [applySnapshot],
  )

  const start = useCallback(
    async (request: StartRunBody) => {
      requestRef.current = request
      dispatch({ type: 'START', request })
      try {
        const { thread_id } = await api.startRun(request)
        dispatch({ type: 'STARTED', threadId: thread_id })
        history.upsert({ threadId: thread_id, request, status: 'running', startedAt: Date.now() })
        await follow(thread_id, 0)
      } catch (err) {
        dispatch({ type: 'FAIL', error: toError(err) })
      }
    },
    [follow, history],
  )

  const resume = useCallback(
    async (body: ResumeBody) => {
      if (!state.threadId) return
      dispatch({ type: 'SUBMIT' })
      try {
        await api.resume(state.threadId, body)
        dispatch({ type: 'RESUMED' })
        await follow(state.threadId, seqRef.current)
      } catch (err) {
        dispatch({ type: 'FAIL', error: toError(err) })
      }
    },
    [follow, state.threadId],
  )

  /** Open a past run: from the server if it still has it, else from the saved brief. */
  const load = useCallback(
    async (threadId: string) => {
      abortRef.current?.abort()
      const saved = history.get(threadId)
      requestRef.current = saved?.request ?? null
      try {
        const snap = await api.getRun(threadId)
        applySnapshot(snap)
        if (snap.status === 'running') await follow(threadId, seqRef.current)
      } catch (err) {
        if (saved?.brief && err instanceof ApiError && (err.kind === 'not_found' || err.kind === 'network')) {
          applySnapshot({
            thread_id: threadId, status: 'done', next: [], pause: null, request: null, plan: null, qa_history: [],
            counts: { unique_postings: 0, relevant: 0, broaden_retries: 0, live_calls_used: 0 },
            brief: saved.brief, brief_markdown: saved.markdown ?? null, events: [], error: null,
          })
        } else {
          dispatch({ type: 'FAIL', error: toError(err) })
        }
      }
    },
    [applySnapshot, follow, history],
  )

  const reset = useCallback(() => {
    abortRef.current?.abort()
    requestRef.current = null
    dispatch({ type: 'RESET' })
  }, [])

  useEffect(() => () => abortRef.current?.abort(), [])

  // Keep history in sync with the run's lifecycle.
  useEffect(() => {
    if (!state.threadId || state.status === 'idle') return
    history.upsert({
      threadId: state.threadId,
      ...(state.request ? { request: state.request } : {}),
      status: state.status,
      ...(state.brief
        ? { outlook: state.brief.hiring_outlook.label, brief: state.brief, markdown: state.markdown ?? undefined }
        : {}),
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.threadId, state.status, state.brief])

  return {
    state,
    start,
    answer: (answers: Record<string, string>) => resume({ answers }),
    approvePlan: (plan?: ResumeBody['plan']) => resume(plan ? { plan } : { approved: true }),
    load,
    reset,
  }
}
