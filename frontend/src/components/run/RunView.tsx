import { useMemo } from 'react'
import { Activity, X } from 'lucide-react'
import { Card } from '../ui/Card'
import { Button } from '../ui/Button'
import { DashboardSkeleton } from '../ui/Skeleton'
import { GraphStepper } from './GraphStepper'
import { EventLog } from './EventLog'
import { PlanApproval } from '../pauses/PlanApproval'
import { ClarifyModal } from '../pauses/ClarifyModal'
import { deriveProgress, type RunState } from '../../lib/runMachine'
import { requestTitle } from '../../hooks/useHistory'
import type { SearchPlan } from '../../lib/types'

interface Props {
  state: RunState
  onAnswer: (answers: Record<string, string>) => void
  onApprove: (edits?: Partial<SearchPlan>) => void
  /** At a pause: cancel the run on the server. While running: just leave this view. */
  onCancel: () => void
}

const STATUS_TEXT: Record<string, string> = {
  running: 'Agent is working',
  paused_clarify: 'Waiting for your answers',
  paused_plan: 'Waiting for plan approval',
  done: 'Finished',
  error: 'Failed',
}

/** Live view of a run: graph progress, the plan pause inline, the clarify pause as a modal. */
export function RunView({ state, onAnswer, onApprove, onCancel }: Props) {
  const progress = useMemo(() => deriveProgress(state.events, state.status, state.pause), [state.events, state.status, state.pause])
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-primary">
            <Activity className="size-3.5" /> {STATUS_TEXT[state.status]}
          </p>
          <h1 className="mt-1 truncate text-2xl font-semibold tracking-tight text-text">{state.request ? requestTitle(state.request) : 'Run'}</h1>
        </div>
        <Button variant="ghost" size="sm" onClick={onCancel} icon={<X />}>
          {state.status === 'running' ? 'Leave' : 'Cancel run'}
        </Button>
      </div>

      <Card title="Agent graph" subtitle="LangGraph nodes, live from the server's event stream">
        <GraphStepper progress={progress} status={state.status} />
      </Card>

      {state.status === 'paused_plan' && state.pause?.type === 'approve_plan' && (
        <PlanApproval key={JSON.stringify(state.pause.plan)} pause={state.pause} submitting={state.submitting} onApprove={onApprove} onReject={onCancel} />
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="lg:col-span-2">{state.status === 'running' ? <DashboardSkeleton /> : <WaitingNote status={state.status} />}</div>
        <Card title="Event log" subtitle={`${state.events.length} events`}>
          <EventLog events={state.events} />
        </Card>
      </div>

      {state.status === 'paused_clarify' && state.pause?.type === 'clarify' && (
        <ClarifyModal key={state.pause.round} pause={state.pause} submitting={state.submitting} onSubmit={onAnswer} onCancel={onCancel} />
      )}
    </div>
  )
}

function WaitingNote({ status }: { status: string }) {
  if (!status.startsWith('paused')) return null
  return (
    <div className="grid h-full min-h-40 place-items-center rounded-card border border-dashed border-border-strong bg-surface-muted p-6 text-center text-sm text-text-muted">
      The brief will build here once you {status === 'paused_clarify' ? 'answer the questions' : 'approve the plan'}.
    </div>
  )
}
