import { useEffect, useRef } from 'react'
import { AlertTriangle, CheckCircle2, Circle, PauseCircle, PlayCircle } from 'lucide-react'
import { clockTime } from '../../lib/format'
import type { RunEvent } from '../../lib/types'

function describe(ev: RunEvent): { icon: React.ReactNode; title: string; detail?: string } {
  switch (ev.type) {
    case 'status':
      return { icon: <PlayCircle className="text-primary" />, title: ev.status === 'started' ? 'Run started' : `Resumed after ${ev.pause_type === 'clarify' ? 'your answers' : 'plan approval'}` }
    case 'node': {
      const d = ev.data
      const bits: string[] = []
      if (ev.node === 'check_clarity' && 'is_clear' in d) bits.push(d.is_clear ? 'request is clear' : `needs clarification: ${String(d.reason ?? '')}`)
      if (ev.node === 'fetch_postings') bits.push(`${d.relevant} relevant of ${d.unique} unique postings`, `live API calls: ${d.live_calls_used}`)
      if (ev.node === 'broaden_search') bits.push(`retry ${d.retry}/2`)
      if (ev.node === 'analyse_batch') bits.push(`batch ${Number(d.batch_id) + 1}: ${d.n_postings} postings (${d.method})`)
      if (ev.node === 'merge_analysis' && d.outlook) bits.push(`outlook: ${d.outlook}`)
      return { icon: <CheckCircle2 className="text-success" />, title: ev.label, detail: bits.join(' · ') || undefined }
    }
    case 'pause':
      return { icon: <PauseCircle className="text-warning" />, title: ev.pause.type === 'clarify' ? 'Waiting for your answers' : 'Waiting for plan approval' }
    case 'done':
      return { icon: <CheckCircle2 className="text-primary" />, title: 'Brief ready', detail: ev.outlook ? `Outlook: ${ev.outlook.label}` : undefined }
    case 'error':
      return { icon: <AlertTriangle className="text-danger" />, title: 'Run failed', detail: ev.message }
    default:
      return { icon: <Circle />, title: 'Event' }
  }
}

/** Scrolling log of SSE events (newest at the bottom). */
export function EventLog({ events }: { events: RunEvent[] }) {
  const endRef = useRef<HTMLLIElement>(null)
  useEffect(() => {
    // Block body on purpose: newer browsers return a Promise from scrollIntoView, and an effect
    // must return nothing or a cleanup function.
    endRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [events.length])
  if (!events.length) return <p className="py-6 text-center text-sm text-text-muted">Connecting to the agent…</p>
  return (
    <ol
      className="max-h-72 space-y-2.5 overflow-y-auto rounded-input pr-1 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      tabIndex={0}
      aria-label="Agent events"
    >
      {events.map((ev) => {
        const { icon, title, detail } = describe(ev)
        return (
          <li key={ev.seq} className="flex animate-fade-in gap-2.5">
            <span className="mt-0.5 [&_svg]:size-4">{icon}</span>
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-medium text-text">{title}</span>
                <time className="shrink-0 font-mono text-[11px] text-text-muted tabular-nums">{clockTime(ev.ts)}</time>
              </div>
              {detail && <p className="break-words text-xs text-text-muted">{detail}</p>}
            </div>
          </li>
        )
      })}
      <li ref={endRef} aria-hidden />
    </ol>
  )
}
