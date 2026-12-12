import { BadgeDollarSign, Building2, CalendarClock, Info, TrendingUp, Wrench } from 'lucide-react'
import { ConfidenceBadge } from '../ui/Badge'
import { Card } from '../ui/Card'
import type { Insight } from '../../lib/types'

const TOPIC_ICON: Record<string, React.ReactNode> = {
  demand: <TrendingUp />,
  compensation: <BadgeDollarSign />,
  skills: <Wrench />,
  employers: <Building2 />,
  recency: <CalendarClock />,
  data: <Info />,
}

export function InsightCards({ insights }: { insights: Insight[] }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {insights.map((ins, i) => (
        <Card key={i} as="article" padding="md" interactive className="flex flex-col gap-3" style={{ animationDelay: `${i * 30}ms` }}>
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-xs font-medium capitalize text-text-muted [&_svg]:size-3.5">
              {TOPIC_ICON[ins.topic] ?? <Info />} {ins.topic}
            </span>
            <ConfidenceBadge level={ins.confidence} />
          </div>
          <p className="flex-1 text-sm leading-relaxed text-text">{ins.text}</p>
          <p className="text-xs text-text-muted tabular-nums">Based on {ins.n_postings} posting{ins.n_postings === 1 ? '' : 's'}</p>
        </Card>
      ))}
    </div>
  )
}
