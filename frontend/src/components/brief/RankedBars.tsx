import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useChartTheme, tooltipStyle, type Metric } from './chartTheme'
import { pctOf } from '../../lib/format'

/** Horizontal bar chart for ranked (name, count) pairs, directly labelled with % of postings. */
export function RankedBars({ items, total, dark, metric, unit = 'postings' }: { items: [string, number][]; total: number; dark: boolean; metric: Metric; unit?: string }) {
  const t = useChartTheme(metric, dark)
  const data = items.map(([name, count]) => ({ name, count, share: pctOf(count, total) }))
  return (
    <div style={{ height: Math.max(120, data.length * 30 + 10) }}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 44, left: 0, bottom: 0 }}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          {/* 17 chars of 12px Inter fit in 148px, so long names are truncated, never clipped on the left */}
          <YAxis type="category" dataKey="name" width={148} tick={{ fontSize: 12, fill: t.text }} axisLine={false} tickLine={false}
            tickFormatter={(v: string) => (v.length > 18 ? `${v.slice(0, 17).trimEnd()}…` : v)} />
          <Tooltip {...tooltipStyle(t)} formatter={(v, _n, p) => [`${v} ${unit} (${p.payload.share as string})`, 'Mentioned in']} />
          <Bar dataKey="count" fill={t.series} radius={[0, 6, 6, 0]} barSize={16} animationDuration={600}>
            <LabelList dataKey="share" position="right" formatter={(v: unknown) => String(v)} style={{ fontSize: 11, fill: t.axis, fontVariantNumeric: 'tabular-nums' }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
