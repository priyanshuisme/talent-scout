import { ChevronDown } from 'lucide-react'
import type { ReactNode } from 'react'
import { Card } from '../ui/Card'
import { Badge } from '../ui/Badge'
import type { RunNotes } from '../../lib/types'

/** Everything a reviewer needs to trust (or question) the brief, in collapsible sections. */
export function RunNotesAccordion({ notes }: { notes: RunNotes }) {
  const sources = Object.entries(notes.data_sources)
  return (
    <Card title="Run notes" subtitle="How this brief was produced">
      <div className="divide-y divide-slate-100 dark:divide-slate-800">
        <Section title="Questions asked & answers" count={notes.answers_given.length} defaultOpen={notes.answers_given.length > 0}>
          {notes.answers_given.length ? (
            <ul className="space-y-2">
              {notes.answers_given.map((qa, i) => (
                <li key={i}>
                  <p className="text-slate-500 dark:text-slate-400">Round {qa.round}: {qa.question}</p>
                  <p className="font-medium">
                    → {qa.answer} {qa.vague && <Badge tone="amber">vague</Badge>}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-slate-500">The request was clear, so no questions were needed.</p>
          )}
        </Section>
        <Section title="Assumptions" count={notes.assumptions.length}>
          <List items={notes.assumptions} empty="No assumptions were needed." />
        </Section>
        <Section title="Warnings" count={notes.warnings.length} tone={notes.warnings.length ? 'amber' : undefined} defaultOpen={notes.warnings.length > 0}>
          <List items={notes.warnings} empty="No warnings." />
        </Section>
        <Section title="Data & processing">
          <ul className="grid gap-1.5 sm:grid-cols-2">
            <li>Postings fetched: <b>{notes.postings_fetched}</b></li>
            <li>Duplicates removed: <b>{notes.duplicates_removed}</b></li>
            <li>Postings analysed: <b>{notes.postings_analysed}</b></li>
            <li>Parallel analysis batches: <b>{notes.analysis_batches}</b></li>
            <li>Search broadened: <b>{notes.broaden_retries}×</b>{notes.retries_exhausted && ' (retries exhausted)'}</li>
            <li>Live API calls: <b>{notes.live_api_calls}</b></li>
            <li>Plan edited by you: <b>{notes.plan_edited_by_user ? 'yes' : 'no'}</b></li>
            <li>Sources: <b>{sources.map(([k, v]) => `${k} (${v})`).join(', ') || 'none'}</b></li>
          </ul>
        </Section>
        <Section title="LLM retries & fallbacks" count={notes.llm_fallbacks.length}>
          <List items={notes.llm_fallbacks} empty="Every LLM call succeeded first time." mono />
        </Section>
      </div>
    </Card>
  )
}

function Section({ title, count, tone, defaultOpen, children }: { title: string; count?: number; tone?: 'amber'; defaultOpen?: boolean; children: ReactNode }) {
  return (
    <details className="group py-3 first:pt-0 last:pb-0" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          {title} {count !== undefined && count > 0 && <Badge tone={tone ?? 'slate'}>{count}</Badge>}
        </span>
        <ChevronDown className="size-4 text-slate-400 transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-3 text-sm text-slate-700 dark:text-slate-300">{children}</div>
    </details>
  )
}

function List({ items, empty, mono }: { items: string[]; empty: string; mono?: boolean }) {
  if (!items.length) return <p className="text-slate-500">{empty}</p>
  return (
    <ul className={`list-disc space-y-1 pl-5 ${mono ? 'font-mono text-xs' : ''}`}>
      {items.map((x, i) => (
        <li key={i} className="break-words">{x}</li>
      ))}
    </ul>
  )
}
