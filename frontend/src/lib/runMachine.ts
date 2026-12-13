/**
 * Run status state machine (pure reducer, no side effects):
 *
 *   idle ──START──▶ running ──PAUSE(clarify)──▶ paused_clarify ──RESUMED──▶ running
 *                      │    ──PAUSE(plan)─────▶ paused_plan    ──RESUMED──▶ running
 *                      ├──DONE──▶ done
 *                      └──FAIL──▶ error            (any state) ──RESET──▶ idle
 *   LOADED(snapshot) jumps to whatever state a saved/remote run is in (history).
 *
 * Side effects (API calls, SSE) live in hooks/useRun.ts and only dispatch these actions.
 */
import type { ApiErrorKind } from './api'
import type { MarketBrief, NodeName, Pause, RunEvent, RunSnapshot, StartRunBody } from './types'

export type RunStatus = 'idle' | 'running' | 'paused_clarify' | 'paused_plan' | 'done' | 'error'

export interface RunError {
  // expired = the server no longer has this run (restart / sleep); cancelled = the user stopped it at a pause
  kind: ApiErrorKind | 'run_failed' | 'expired' | 'cancelled'
  message: string
}

export interface RunState {
  status: RunStatus
  threadId: string | null
  request: StartRunBody | null
  events: RunEvent[]
  lastSeq: number
  pause: Pause | null
  brief: MarketBrief | null
  markdown: string | null
  error: RunError | null
  submitting: boolean // a POST is in flight (disables buttons)
}

export type RunAction =
  | { type: 'START'; request: StartRunBody }
  | { type: 'STARTED'; threadId: string }
  | { type: 'EVENT'; event: RunEvent }
  | { type: 'SUBMIT' }
  | { type: 'RESUMED' }
  | { type: 'DONE'; brief: MarketBrief | null; markdown: string | null }
  | { type: 'FAIL'; error: RunError }
  | { type: 'LOADED'; snapshot: RunSnapshot; request: StartRunBody | null }
  | { type: 'RESET' }

export const initialRunState: RunState = {
  status: 'idle',
  threadId: null,
  request: null,
  events: [],
  lastSeq: 0,
  pause: null,
  brief: null,
  markdown: null,
  error: null,
  submitting: false,
}

const pausedStatus = (p: Pause): RunStatus => (p.type === 'clarify' ? 'paused_clarify' : 'paused_plan')

export function runReducer(state: RunState, action: RunAction): RunState {
  switch (action.type) {
    case 'START':
      return { ...initialRunState, status: 'running', request: action.request, submitting: true }
    case 'STARTED':
      return { ...state, threadId: action.threadId, submitting: false }
    case 'EVENT': {
      const ev = action.event
      if (ev.seq <= state.lastSeq) return state // replayed event: ignore (idempotent)
      const next = { ...state, events: [...state.events, ev], lastSeq: ev.seq }
      if (ev.type === 'pause') return { ...next, status: pausedStatus(ev.pause), pause: ev.pause }
      if (ev.type === 'error') return { ...next, status: 'error', error: { kind: 'run_failed', message: ev.message } }
      if (ev.type === 'cancelled') return { ...next, status: 'error', pause: null, error: { kind: 'cancelled', message: ev.message } }
      return next // 'done' is handled by DONE once the full brief has been fetched
    }
    case 'SUBMIT':
      return { ...state, submitting: true }
    case 'RESUMED':
      if (state.status !== 'paused_clarify' && state.status !== 'paused_plan') return state
      return { ...state, status: 'running', pause: null, submitting: false }
    case 'DONE':
      return { ...state, status: 'done', brief: action.brief, markdown: action.markdown, submitting: false, pause: null }
    case 'FAIL':
      return { ...state, status: 'error', error: action.error, submitting: false }
    case 'LOADED': {
      const s = action.snapshot
      const status: RunStatus =
        s.status === 'done' ? 'done' : s.status === 'error' || s.status === 'cancelled' ? 'error' : s.pause ? pausedStatus(s.pause) : 'running'
      return {
        ...initialRunState,
        status,
        threadId: s.thread_id,
        request: action.request,
        events: s.events,
        lastSeq: s.events.length ? s.events[s.events.length - 1].seq : 0,
        pause: s.pause,
        brief: s.brief,
        markdown: s.brief_markdown,
        error:
          s.status === 'cancelled'
            ? { kind: 'cancelled', message: 'This run was cancelled before any postings were fetched.' }
            : s.error
              ? { kind: 'run_failed', message: s.error }
              : null,
      }
    }
    case 'RESET':
      return initialRunState
  }
}

// ---------------------------------------------------------------- graph progress (derived)
/** The graph's nodes in display order (mirrors backend app/graph.py NODE_ORDER). */
export const MAIN_NODES: NodeName[] = [
  'intake',
  'check_clarity',
  'plan_search',
  'approve_plan',
  'fetch_postings',
  'analyse_batch',
  'merge_analysis',
  'write_brief',
]

export interface Progress {
  done: Set<NodeName>
  active: NodeName | null // currently executing (best guess) or paused at
  clarifyRounds: number
  broadenRetries: number
  batchesDone: number
  batchesTotal: number | null
}

/** Derive which node is active from completed-node events: the backend reports a node when it
 * FINISHES, so the active node is the successor of the last finished one (following the graph's
 * edges and the routing info carried in the event data). */
export function deriveProgress(events: RunEvent[], status: RunStatus, pause: Pause | null): Progress {
  const done = new Set<NodeName>()
  let last: { node: NodeName; data: Record<string, unknown> } | null = null
  let clarifyRounds = 0
  let broadenRetries = 0
  let batchesDone = 0
  let batchesTotal: number | null = null
  for (const ev of events) {
    if (ev.type !== 'node') continue
    done.add(ev.node)
    last = { node: ev.node, data: ev.data }
    if (ev.node === 'clarify') clarifyRounds += 1
    if (ev.node === 'broaden_search') broadenRetries += 1
    if (ev.node === 'analyse_batch') batchesDone += 1
    if (ev.node === 'merge_analysis' && typeof ev.data.n_batches === 'number') batchesTotal = ev.data.n_batches
  }
  let active: NodeName | null = null
  if (status === 'paused_clarify' || pause?.type === 'clarify') active = 'clarify'
  else if (status === 'paused_plan' || pause?.type === 'approve_plan') active = 'approve_plan'
  else if (status === 'running') {
    if (!last) active = 'intake'
    else {
      const d = last.data
      const successor: Partial<Record<NodeName, NodeName>> = {
        intake: 'check_clarity',
        check_clarity: d.is_clear === false ? 'clarify' : 'plan_search',
        clarify: 'check_clarity',
        plan_search: 'approve_plan',
        approve_plan: 'fetch_postings',
        fetch_postings: d.needs_more ? 'broaden_search' : 'analyse_batch',
        broaden_search: 'fetch_postings',
        analyse_batch: 'analyse_batch', // more parallel batches may still be running, then merge
        merge_analysis: 'write_brief',
      }
      active = successor[last.node] ?? null
    }
  }
  return { done, active, clarifyRounds, broadenRetries, batchesDone, batchesTotal }
}
