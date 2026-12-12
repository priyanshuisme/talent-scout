import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '../ui/Card'
import { EmptyChart } from '../states/EmptyState'
import { chartTheme, tooltipStyle } from './chartTheme'
import { pctOf } from '../../lib/format'
import type { RecencyStats } from '../../lib/types'

export function RecencyChart({ recency, dark }: { recency?: RecencyStats; dark: boolean }) {
  const t = chartTheme(dark)
  const data = recency?.age_buckets ?? []
  return (
    <Card title="Posting recency"
      subtitle={recency?.n_with_date ? `${pctOf(recency.last_30_days, recency.n_with_date)} posted in the last 30 days · median age ${recency.median_age_days} days` : undefined}>
      {!recency?.n_with_date || !data.length ? (
        <EmptyChart message="Postings had no dates." />
      ) : (
        <div className="h-56">
          <ResponsiveContainer>
            <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={t.grid} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: t.axis }} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: t.axis }} axisLine={false} tickLine={false} width={40} />
              <Tooltip {...tooltipStyle(t)} formatter={(v) => [`${v} postings`, 'Posted']} />
              <Bar dataKey="count" fill={t.bar} radius={[6, 6, 0, 0]} barSize={36} animationDuration={600} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  )
}
