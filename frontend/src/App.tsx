import { lazy, Suspense, useState } from 'react'
import { Header } from './components/layout/Header'
import { RequestForm } from './components/request/RequestForm'
import { ExampleResults } from './components/request/ExampleResults'
import { isExampleId } from './examples'
import { RunView } from './components/run/RunView'
import { ErrorState } from './components/states/ErrorState'
import { HistoryPanel } from './components/history/HistoryPanel'
import { Alert } from './components/ui/Alert'
import { CloudOff, Hourglass } from 'lucide-react'
import { useTheme } from './hooks/useTheme'
import { useHistory } from './hooks/useHistory'
import { useRun } from './hooks/useRun'
import { useBackendStatus } from './hooks/useBackendStatus'
import { DashboardSkeleton } from './components/ui/Skeleton'

// Charts (recharts) are only needed once a brief exists: load them in a separate chunk.
const BriefDashboard = lazy(() => import('./components/brief/BriefDashboard').then((m) => ({ default: m.BriefDashboard })))

export default function App() {
  const { theme, toggle } = useTheme()
  const history = useHistory()
  const { state, start, answer, approvePlan, load, showExample, cancel, reset } = useRun(history)
  const backend = useBackendStatus()
  const [historyOpen, setHistoryOpen] = useState(false)

  const openRun = (threadId: string) => {
    setHistoryOpen(false)
    void load(threadId)
  }

  return (
    <div className="min-h-screen">
      <Header
        theme={theme}
        onToggleTheme={toggle}
        online={backend.online}
        waking={backend.waking}
        health={backend.health}
        budget={backend.budget}
        onHome={reset}
        onToggleHistory={() => setHistoryOpen((o) => !o)}
        historyCount={history.entries.length}
      />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 sm:py-10">
        {state.status === 'idle' && (
          <>
            {backend.waking && (
              <div className="mx-auto mb-6 max-w-3xl">
                <Alert tone="info" icon={<Hourglass />} title="Waking the server…">
                  The free hosting tier sleeps when idle, so the first request takes about 30-60 seconds. Meanwhile, open an
                  example result below.
                </Alert>
              </div>
            )}
            {backend.online === false && (
              <div className="mx-auto mb-6 max-w-3xl">
                <Alert tone="danger" icon={<CloudOff />} title="The API is offline">
                  Start the backend, then try again. The example results below still work.
                </Alert>
              </div>
            )}
            <RequestForm onSubmit={(body) => void start(body)} disabled={backend.online !== true} />
            <ExampleResults onOpen={showExample} />
          </>
        )}
        {(state.status === 'running' || state.status === 'paused_clarify' || state.status === 'paused_plan') && (
          <RunView state={state} onAnswer={(a) => void answer(a)} onApprove={(p) => void approvePlan(p)} onCancel={() => void cancel()} />
        )}
        {state.status === 'done' && state.brief && (
          <Suspense fallback={<DashboardSkeleton />}>
            <BriefDashboard
              brief={state.brief}
              markdown={state.markdown}
              dark={theme === 'dark'}
              onNew={reset}
              example={isExampleId(state.threadId)}
            />
          </Suspense>
        )}
        {state.status === 'error' && state.error && (
          <ErrorState
            error={state.error}
            onRetry={
              // A lost session can't be reloaded: start the same request again instead.
              state.error.kind === 'expired' || state.error.kind === 'cancelled' || !state.threadId
                ? state.request
                  ? () => void start(state.request!)
                  : undefined
                : () => void load(state.threadId!)
            }
            onReset={reset}
          />
        )}
      </main>
      <HistoryPanel
        open={historyOpen}
        entries={history.entries}
        activeId={state.threadId}
        onOpen={openRun}
        onRemove={history.remove}
        onClear={history.clear}
        onClose={() => setHistoryOpen(false)}
      />
    </div>
  )
}
