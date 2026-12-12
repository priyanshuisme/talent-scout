import type { ReactNode } from 'react'
import { Card } from './Card'

interface StatProps {
  icon: ReactNode
  label: string
  value: ReactNode
  sub?: ReactNode
}

/** KPI tile: gradient icon chip, label, big tabular number, supporting line. */
export function Stat({ icon, label, value, sub }: StatProps) {
  return (
    <Card padding="md" interactive className="flex flex-col">
      <div className="flex items-center gap-2.5 text-xs font-medium text-text-muted">
        <span className="grid size-8 place-items-center rounded-input bg-gradient-subtle text-primary-strong [&_svg]:size-4">{icon}</span>
        {label}
      </div>
      <div className="mt-3 text-2xl font-semibold leading-tight tracking-tight text-text tabular-nums">{value}</div>
      {sub && <div className="mt-1 text-xs text-text-muted tabular-nums">{sub}</div>}
    </Card>
  )
}
