import type { ReactNode } from 'react'
import type { Confidence, OutlookLabel } from '../../lib/types'

export type Tone = 'success' | 'warning' | 'danger' | 'info' | 'primary' | 'neutral'

/** Soft background + strong text + border, per semantic tone. */
const TONES: Record<Tone, string> = {
  success: 'bg-success-soft text-success border-success-border',
  warning: 'bg-warning-soft text-warning border-warning-border',
  danger: 'bg-danger-soft text-danger border-danger-border',
  info: 'bg-info-soft text-info border-info-border',
  primary: 'bg-primary-soft text-primary-strong border-transparent',
  neutral: 'bg-surface-muted text-text-muted border-border',
}
const DOTS: Record<Tone, string> = {
  success: 'bg-success', warning: 'bg-warning', danger: 'bg-danger', info: 'bg-info', primary: 'bg-primary', neutral: 'bg-text-muted',
}

export function Badge({ tone = 'neutral', dot, size = 'sm', children }: { tone?: Tone; dot?: boolean; size?: 'sm' | 'md'; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border font-medium ${TONES[tone]} ${
        size === 'md' ? 'px-2.5 py-1 text-sm' : 'px-2 py-0.5 text-xs'
      }`}
    >
      {dot && <span className={`size-1.5 rounded-full ${DOTS[tone]}`} aria-hidden />}
      {children}
    </span>
  )
}

const CONFIDENCE_TONE: Record<Confidence, Tone> = { High: 'success', Medium: 'warning', Low: 'danger' }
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

const OUTLOOK_TONE: Record<OutlookLabel, Tone> = { Favourable: 'success', Competitive: 'warning', 'Hard to fill': 'danger' }

export function OutlookBadge({ label, large }: { label: OutlookLabel; large?: boolean }) {
  return (
    <Badge tone={OUTLOOK_TONE[label]} dot size={large ? 'md' : 'sm'}>
      {label}
    </Badge>
  )
}
