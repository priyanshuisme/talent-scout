import { CloudOff, Gauge, RefreshCw, ServerCrash, SearchX } from 'lucide-react'
import { Button } from '../ui/Button'
import { EmptyState } from './EmptyState'
import { API_URL } from '../../lib/api'
import type { RunError } from '../../lib/runMachine'

/** Maps a failure to a helpful message: API down, rate limited, unknown run, or a run error. */
export function ErrorState({ error, onRetry, onReset }: { error: RunError; onRetry?: () => void; onReset: () => void }) {
  const rateLimited = error.kind === 'rate_limited' || /\b429\b|rate.?limit|quota|cap reached|exhausted/i.test(error.message)
  const actions = (
    <>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry} icon={<RefreshCw />}>
          Try again
        </Button>
      )}
      <Button onClick={onReset}>New brief</Button>
    </>
  )
  if (error.kind === 'network')
    return (
      <EmptyState icon={<CloudOff />} tone="danger" title="Can't reach the API" action={actions}>
        <p>{error.message}</p>
        <p className="mt-3 rounded-input border border-border bg-surface-muted px-3 py-2 font-mono text-xs text-text">cd backend && .venv/bin/uvicorn app.api:app --port 8000</p>
        <p className="mt-1 text-xs">Expected at {API_URL} (set VITE_API_URL to change it).</p>
      </EmptyState>
    )
  if (rateLimited)
    return (
      <EmptyState icon={<Gauge />} tone="warning" title="Rate limited" action={actions}>
        <p>A jobs-API or LLM quota was hit. The daily jobs-API cap resets at midnight UTC, and cached searches still work.</p>
        <p className="mt-2 text-xs">{error.message}</p>
      </EmptyState>
    )
  if (error.kind === 'not_found')
    return (
      <EmptyState icon={<SearchX />} tone="info" title="Run not found" action={actions}>
        <p>The server no longer has this run (it may have restarted). Finished runs stay available from history.</p>
      </EmptyState>
    )
  return (
    <EmptyState icon={<ServerCrash />} tone="danger" title="Something went wrong" action={actions}>
      <p className="break-words">{error.message}</p>
    </EmptyState>
  )
}
