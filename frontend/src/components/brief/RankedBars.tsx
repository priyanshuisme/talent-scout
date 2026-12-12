import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartTheme, tooltipStyle } from './chartTheme'

/** Horizontal bar chart for ranked (name, count) pairs, labelled with % of postings. */
export function RankedBars({ items, total, dark, unit = 'postings' }: { items: [string, number][]; total: number; dark: boolean; unit?: string }) {
  const t = chartTheme(dark)
  const data = items.map(([name, count]) => ({ name, count, share: total ? count / total : 0 }))
  return (
    <div style={{ height: Math.max(120, data.length * 30 + 10) }}>
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: 44, left: 0, bottom: 0 }}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          <YAxis type="category" dataKey="name" width={132} tick={{ fontSize: 12, fill: t.text }} axisLine={false} tickLine={false}
            tickFormatter={(v: string) => (v.length > 20 ? `${v.slice(0, 19)}…` : v)} />
          <Tooltip {...tooltipStyle(t)} formatter={(v, _n, p) => [`${v} ${unit} (${Math.round((p.payload.share as number) * 100)}%)`, 'Mentioned in']} />
          <Bar dataKey="count" fill={t.bar} radius={[0, 6, 6, 0]} barSize={16} animationDuration={600}>
            <LabelList dataKey="share" position="right" formatter={(v: unknown) => `${Math.round(Number(v) * 100)}%`} style={{ fontSize: 11, fill: t.axis }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
