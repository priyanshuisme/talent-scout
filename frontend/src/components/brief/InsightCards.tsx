import { BadgeDollarSign, Building2, CalendarClock, Info, TrendingUp, Wrench } from 'lucide-react'
import { ConfidenceBadge } from '../ui/Badge'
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
    <div className="grid gap-3 md:grid-cols-2">
      {insights.map((ins, i) => (
        <article key={i} className="flex animate-fade-in flex-col gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900" style={{ animationDelay: `${i * 40}ms` }}>
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 text-xs font-medium capitalize text-slate-500 dark:text-slate-400 [&_svg]:size-3.5">
              {TOPIC_ICON[ins.topic] ?? <Info />} {ins.topic}
            </span>
            <ConfidenceBadge level={ins.confidence} />
          </div>
          <p className="flex-1 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{ins.text}</p>
          <p className="text-xs text-slate-400">Based on {ins.n_postings} posting{ins.n_postings === 1 ? '' : 's'}</p>
        </article>
      ))}
    </div>
  )
}
