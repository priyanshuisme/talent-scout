import type { ReactNode } from 'react'
import type { Confidence, OutlookLabel } from '../../lib/types'

type Tone = 'green' | 'amber' | 'red' | 'blue' | 'slate'

const TONES: Record<Tone, string> = {
  green: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950/50 dark:text-emerald-300 dark:ring-emerald-400/20',
  amber: 'bg-amber-50 text-amber-800 ring-amber-600/20 dark:bg-amber-950/50 dark:text-amber-300 dark:ring-amber-400/20',
  red: 'bg-rose-50 text-rose-700 ring-rose-600/20 dark:bg-rose-950/50 dark:text-rose-300 dark:ring-rose-400/20',
  blue: 'bg-brand-50 text-brand-700 ring-brand-600/20 dark:bg-brand-700/20 dark:text-brand-100 dark:ring-brand-400/30',
  slate: 'bg-slate-100 text-slate-600 ring-slate-500/20 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-400/20',
}

export function Badge({ tone = 'slate', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}>
      {children}
    </span>
  )
}

const CONFIDENCE_TONE: Record<Confidence, Tone> = { High: 'green', Medium: 'amber', Low: 'red' }
const CONFIDENCE_HELP: Record<Confidence, string> = {
  High: '30+ postings with consistent evidence: safe to share',
  Medium: '10-29 postings or mixed evidence: share with a caveat',
  Low: 'Fewer than 10 postings: directional only',
}

export function ConfidenceBadge({ level }: { level: Confidence }) {
  return (
    <span title={CONFIDENCE_HELP[level]}>
      <Badge tone={CONFIDENCE_TONE[level]}>{level} confidence</Badge>
    </span>
  )
}

const OUTLOOK_TONE: Record<OutlookLabel, Tone> = { Favourable: 'green', Competitive: 'amber', 'Hard to fill': 'red' }

export function OutlookBadge({ label, large }: { label: OutlookLabel; large?: boolean }) {
  const dot = { Favourable: 'bg-emerald-500', Competitive: 'bg-amber-500', 'Hard to fill': 'bg-rose-500' }[label]
  return (
    <span className={large ? 'text-base' : ''}>
      <Badge tone={OUTLOOK_TONE[label]}>
        <span className={`size-1.5 rounded-full ${dot}`} />
        {label}
      </Badge>
    </span>
  )
}
