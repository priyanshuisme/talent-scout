import { BarChart3 } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Tone } from '../ui/Badge'

export function EmptyChart({ message }: { message: string }) {
  return (
    <div className="grid h-48 place-items-center rounded-input border border-dashed border-border-strong bg-surface-muted text-center">
      <div className="max-w-xs px-4">
        <BarChart3 className="mx-auto size-6 text-text-muted" aria-hidden />
        <p className="mt-2 text-xs text-text-muted">{message}</p>
      </div>
    </div>
  )
}

const ICON_TONE: Record<Exclude<Tone, 'primary'>, string> = {
  neutral: 'bg-surface-muted text-text-muted',
  danger: 'bg-danger-soft text-danger',
  warning: 'bg-warning-soft text-warning',
  info: 'bg-info-soft text-info',
  success: 'bg-success-soft text-success',
}

export function EmptyState({ icon, title, tone = 'neutral', children, action }: {
  icon: ReactNode; title: string; tone?: Exclude<Tone, 'primary'>; children?: ReactNode; action?: ReactNode
}) {
  return (
    <div className="mx-auto max-w-md animate-fade-in rounded-card border border-dashed border-border-strong bg-surface p-8 text-center shadow-card">
      <div className={`mx-auto grid size-12 place-items-center rounded-card [&_svg]:size-6 ${ICON_TONE[tone]}`}>{icon}</div>
      <h3 className="mt-4 text-base font-semibold text-text">{title}</h3>
      {children && <div className="mt-2 text-sm text-text-muted">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  )
}
