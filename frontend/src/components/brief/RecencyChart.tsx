import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '../ui/Card'
import { EmptyChart } from '../states/EmptyState'
import { axisTick, tooltipStyle, useChartTheme } from './chartTheme'
import { pctOf } from '../../lib/format'
import type { RecencyStats } from '../../lib/types'

export function RecencyChart({ recency, dark }: { recency?: RecencyStats; dark: boolean }) {
  const t = useChartTheme('recency', dark)
  const data = recency?.age_buckets ?? []
  return (
    <Card title="Posting recency"
      subtitle={recency?.n_with_date ? `${pctOf(recency.last_30_days, recency.n_with_date)} posted or refreshed in the last 30 days · median age ${recency.median_age_days} days` : undefined}>
      {!recency?.n_with_date || !data.length ? (
        <EmptyChart message="Postings had no dates." />
      ) : (
        <div className="h-60">
          <ResponsiveContainer>
            <BarChart data={data} margin={{ top: 20, right: 8, left: -12, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke={t.grid} />
              <XAxis dataKey="label" tick={axisTick(t)} axisLine={false} tickLine={false} />
              <YAxis allowDecimals={false} tick={axisTick(t)} axisLine={false} tickLine={false} width={40} />
              <Tooltip {...tooltipStyle(t)} formatter={(v) => [`${v} postings`, 'Posted']} />
              <Bar dataKey="count" fill={t.series} radius={[6, 6, 0, 0]} barSize={36} animationDuration={600}>
                <LabelList dataKey="count" position="top" style={{ fontSize: 11, fill: t.axis, fontVariantNumeric: 'tabular-nums' }} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </Card>
  )
}
