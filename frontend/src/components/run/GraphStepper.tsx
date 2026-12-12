import { BarChart3, Check, CircleHelp, ClipboardCheck, Combine, FileText, Inbox, ListChecks, Loader2, PauseCircle, Search, SearchCheck, Expand } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Progress, RunStatus } from '../../lib/runMachine'
import type { NodeName } from '../../lib/types'

const META: Record<NodeName, { label: string; icon: ReactNode; hint: string }> = {
  intake: { label: 'Intake', icon: <Inbox />, hint: 'Read request + remembered preferences' },
  check_clarity: { label: 'Clarity check', icon: <SearchCheck />, hint: 'Is the role and location specific enough?' },
  clarify: { label: 'Ask you', icon: <CircleHelp />, hint: 'Pause #1: 1-3 clarifying questions' },
  plan_search: { label: 'Plan search', icon: <ListChecks />, hint: 'Title variants, location, date range' },
  approve_plan: { label: 'Approve plan', icon: <ClipboardCheck />, hint: 'Pause #2: approve or edit before spending API calls' },
  fetch_postings: { label: 'Fetch postings', icon: <Search />, hint: 'LLM calls the search_jobs tool, then dedupe' },
  broaden_search: { label: 'Broaden', icon: <Expand />, hint: 'Too few postings: widen and retry (max 2)' },
  analyse_batch: { label: 'Analyse', icon: <BarChart3 />, hint: 'Parallel batches (Send API) extract skills' },
  merge_analysis: { label: 'Merge stats', icon: <Combine />, hint: 'Reduce: all numbers computed in Python' },
  write_brief: { label: 'Write brief', icon: <FileText />, hint: 'Structured brief: JSON + Markdown' },
}

type NodeState = 'pending' | 'active' | 'paused' | 'done' | 'skipped'

function nodeState(node: NodeName, p: Progress, status: RunStatus): NodeState {
  if (p.active === node) return status.startsWith('paused') ? 'paused' : 'active'
  if (p.done.has(node)) return 'done'
  if (status === 'done') return 'skipped'
  return 'pending'
}

/** Visual map of the LangGraph: the main path left-to-right, with the two loops (clarify,
 * broaden) attached under the node they branch from. Highlights the active node from SSE events. */
export function GraphStepper({ progress, status }: { progress: Progress; status: RunStatus }) {
  const loops: Partial<Record<NodeName, { node: NodeName; note: string }>> = {
    check_clarity: { node: 'clarify', note: progress.clarifyRounds ? `${progress.clarifyRounds}/2 rounds` : 'if unclear' },
    fetch_postings: { node: 'broaden_search', note: progress.broadenRetries ? `${progress.broadenRetries}/2 retries` : 'if too few' },
  }
  const main: NodeName[] = ['intake', 'check_clarity', 'plan_search', 'approve_plan', 'fetch_postings', 'analyse_batch', 'merge_analysis', 'write_brief']
  return (
    <ol className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-4 xl:grid-cols-8" aria-label="Agent progress">
      {main.map((node, i) => {
        const loop = loops[node]
        const extra =
          node === 'analyse_batch' && progress.batchesDone > 0
            ? `${progress.batchesDone}${progress.batchesTotal ? `/${progress.batchesTotal}` : ''} batch${progress.batchesDone > 1 ? 'es' : ''}`
            : undefined
        return (
          <li key={node} className="relative">
            {i < main.length - 1 && (
              <span className="absolute left-[calc(50%+22px)] right-[calc(-50%+22px)] top-5 hidden h-px bg-slate-200 xl:block dark:bg-slate-700" aria-hidden />
            )}
            <NodeChip node={node} state={nodeState(node, progress, status)} extra={extra} />
            {loop && (
              <div className="mt-2 flex flex-col items-center">
                <span className="h-3 border-l border-dashed border-slate-300 dark:border-slate-600" aria-hidden />
                <NodeChip node={loop.node} state={nodeState(loop.node, progress, status)} extra={loop.note} small />
              </div>
            )}
          </li>
        )
      })}
    </ol>
  )
}

function NodeChip({ node, state, extra, small }: { node: NodeName; state: NodeState; extra?: string; small?: boolean }) {
  const m = META[node]
  const ring = {
    pending: 'border-slate-200 bg-white text-slate-400 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-500',
    skipped: 'border-dashed border-slate-200 bg-transparent text-slate-300 dark:border-slate-800 dark:text-slate-600',
    done: 'border-emerald-200 bg-emerald-50 text-emerald-600 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-400',
    active: 'border-brand-400 bg-brand-50 text-brand-600 animate-pulse-ring dark:bg-brand-700/20 dark:text-brand-100',
    paused: 'border-amber-400 bg-amber-50 text-amber-600 animate-pulse-ring dark:bg-amber-950/50 dark:text-amber-300',
  }[state]
  const icon =
    state === 'done' ? <Check /> : state === 'active' ? <Loader2 className="animate-spin" /> : state === 'paused' ? <PauseCircle /> : m.icon
  return (
    <div className="flex flex-col items-center text-center" title={m.hint} data-node={node} data-state={state}>
      <span className={`relative z-10 grid place-items-center rounded-full border-2 transition-colors ${small ? 'size-8 [&_svg]:size-3.5' : 'size-10 [&_svg]:size-4.5'} ${ring}`}>
        {icon}
      </span>
      <span className={`mt-1.5 font-medium ${small ? 'text-[11px]' : 'text-xs'} ${state === 'pending' || state === 'skipped' ? 'text-slate-400 dark:text-slate-500' : 'text-slate-700 dark:text-slate-200'}`}>
        {m.label}
      </span>
      {extra && <span className="text-[10px] text-slate-400 dark:text-slate-500">{extra}</span>}
    </div>
  )
}
