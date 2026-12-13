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
      <div className="divide-y divide-border">
        <Section title="Questions asked & answers" count={notes.answers_given.length} defaultOpen={notes.answers_given.length > 0}>
          {notes.answers_given.length ? (
            <ul className="space-y-2">
              {notes.answers_given.map((qa, i) => (
                <li key={i}>
                  <p className="text-text-muted">Round {qa.round}: {qa.question}</p>
                  <p className="font-medium">
                    → {qa.answer} {qa.vague && <Badge tone="warning">vague</Badge>}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-text-muted">The request was clear, so no questions were needed.</p>
          )}
        </Section>
        <Section title="Assumptions" count={notes.assumptions.length}>
          <List items={notes.assumptions} empty="No assumptions were needed." />
        </Section>
        <Section title="Warnings" count={notes.warnings.length} tone={notes.warnings.length ? 'warning' : undefined} defaultOpen={notes.warnings.length > 0}>
          <List items={notes.warnings} empty="No warnings." />
        </Section>
        <Section title="Data & processing">
          <ul className="grid gap-1.5 tabular-nums sm:grid-cols-2">
            <li>Postings fetched: <b>{notes.postings_fetched}</b></li>
            <li>Duplicates removed: <b>{notes.duplicates_removed}</b></li>
            <li>Postings analysed: <b>{notes.postings_analysed}</b></li>
            <li>Parallel analysis batches: <b>{notes.analysis_batches}</b></li>
            <li>Search broadened: <b>{notes.broaden_retries}×</b>{notes.retries_exhausted && ' (retries exhausted)'}</li>
            <li>Live API calls: <b>{notes.live_api_calls}</b></li>
            <li>Plan edited by you: <b>{notes.plan_edited_by_user ? 'yes' : 'no'}</b></li>
            <li>Sources: <b>{sources.map(([k, v]) => `${k} (${v})`).join(', ') || 'none'}</b></li>
          </ul>
          {notes.data_sources.adzuna ? (
            // Adzuna's terms ask research users to acknowledge "The Adzuna API" with a link.
            <p className="mt-3 text-xs text-text-muted">
              Includes job data from{' '}
              <a className="underline hover:text-primary-strong" href="https://www.adzuna.co.uk/" target="_blank" rel="noreferrer">
                The Adzuna API
              </a>
              .
            </p>
          ) : null}
        </Section>
        <Section title="LLM retries & fallbacks" count={notes.llm_fallbacks.length}>
          <List items={notes.llm_fallbacks} empty="Every LLM call succeeded first time." mono />
        </Section>
      </div>
    </Card>
  )
}

function Section({ title, count, tone, defaultOpen, children }: { title: string; count?: number; tone?: 'warning'; defaultOpen?: boolean; children: ReactNode }) {
  return (
    <details className="group py-3 first:pt-0 last:pb-0" open={defaultOpen}>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 rounded-input text-sm font-medium text-text transition duration-150 hover:text-primary-strong [&::-webkit-details-marker]:hidden">
        <span className="flex items-center gap-2">
          {title} {count !== undefined && count > 0 && <Badge tone={tone ?? 'neutral'}>{count}</Badge>}
        </span>
        <ChevronDown className="size-4 text-text-muted transition-transform duration-200 group-open:rotate-180" />
      </summary>
      <div className="mt-3 text-sm text-text">{children}</div>
    </details>
  )
}

function List({ items, empty, mono }: { items: string[]; empty: string; mono?: boolean }) {
  if (!items.length) return <p className="text-text-muted">{empty}</p>
  return (
    <ul className={`list-disc space-y-1 pl-5 ${mono ? 'font-mono text-xs' : ''}`}>
      {items.map((x, i) => (
        <li key={i} className="break-words">{x}</li>
      ))}
    </ul>
  )
}
