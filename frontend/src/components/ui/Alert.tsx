import type { ReactNode } from 'react'
import type { Tone } from './Badge'

const TONES: Record<Exclude<Tone, 'primary'>, string> = {
  success: 'border-success-border bg-success-soft text-success',
  warning: 'border-warning-border bg-warning-soft text-warning',
  danger: 'border-danger-border bg-danger-soft text-danger',
  info: 'border-info-border bg-info-soft text-info',
  neutral: 'border-border bg-surface-muted text-text-muted',
}

/** Semantic banner: soft background, strong text, matching border. */
export function Alert({ tone = 'info', icon, title, children }: { tone?: Exclude<Tone, 'primary'>; icon?: ReactNode; title: ReactNode; children?: ReactNode }) {
  return (
    <div role={tone === 'danger' ? 'alert' : 'status'} className={`flex gap-3 rounded-card border px-4 py-3 text-sm animate-fade-in ${TONES[tone]}`}>
      {icon && <span className="mt-0.5 shrink-0 [&_svg]:size-4">{icon}</span>}
      <div className="min-w-0">
        <p className="font-semibold">{title}</p>
        {children && <div className="mt-0.5 text-text">{children}</div>}
      </div>
    </div>
  )
}
