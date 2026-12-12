import { Bar, BarChart, CartesianGrid, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Card } from '../ui/Card'
import { EmptyChart } from '../states/EmptyState'
import { axisTick, tooltipStyle, useChartTheme } from './chartTheme'
import { formatMoney, formatMoneyShort } from '../../lib/format'
import type { SalaryStats } from '../../lib/types'

/** Distribution of disclosed annual salaries (buckets computed by the backend) with the
 * 25th / 50th / 75th percentiles marked by dash pattern + label (not colour alone). */
export function SalaryChart({ salary, dark }: { salary?: SalaryStats; dark: boolean }) {
  const t = useChartTheme('salary', dark)
  const data = (salary?.histogram ?? []).map((b) => ({ ...b, mid: (b.lo + b.hi) / 2 }))
  return (
    <Card
      title="Salary distribution"
      subtitle={salary?.n_disclosed ? `${salary.n_disclosed} postings with pay · annual, in ${salary.currency}` : 'Annual pay'}
    >
      {!salary || !data.length ? (
        <EmptyChart message="No posting in this sample states usable pay, so there is nothing to chart." />
      ) : (
        <>
          <div className="h-60">
            <ResponsiveContainer>
              <BarChart data={data} margin={{ top: 36, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={t.grid} />
                <XAxis dataKey="mid" type="number" domain={[data[0].lo, data[data.length - 1].hi]} tickFormatter={(v) => formatMoneyShort(v, salary.currency)}
                  tick={axisTick(t)} axisLine={false} tickLine={false} scale="linear" />
                <YAxis allowDecimals={false} tick={axisTick(t)} axisLine={false} tickLine={false} width={40} />
                <Tooltip {...tooltipStyle(t)}
                  labelFormatter={(_, p) => {
                    const b = p?.[0]?.payload
                    return b ? `${formatMoney(b.lo, salary.currency)} – ${formatMoney(b.hi, salary.currency)}` : ''
                  }}
                  formatter={(v) => [`${v} postings`, 'Count']} />
                <Bar dataKey="count" fill={t.series} radius={[6, 6, 0, 0]} barSize={Math.max(8, 260 / data.length)} animationDuration={600}>
                  <LabelList dataKey="count" position="top" style={{ fontSize: 10, fill: t.axis, fontVariantNumeric: 'tabular-nums' }}
                    formatter={(v: unknown) => (Number(v) > 0 ? String(v) : '')} />
                </Bar>
                {/* All three labels sit ABOVE the plot (never over bar value labels): median on a higher row, P25/P75 lower. */}
                {salary.p25 != null && <ReferenceLine x={salary.p25} stroke={t.axis} strokeDasharray="2 3" label={{ value: 'P25', position: 'top', offset: 4, fontSize: 10, fill: t.axis }} />}
                {salary.median != null && <ReferenceLine x={salary.median} stroke={t.median} strokeWidth={2} label={{ value: 'Median', position: 'top', offset: 18, fontSize: 10, fill: t.text, fontWeight: 600 }} />}
                {salary.p75 != null && <ReferenceLine x={salary.p75} stroke={t.axis} strokeDasharray="6 3" label={{ value: 'P75', position: 'top', offset: 4, fontSize: 10, fill: t.axis }} />}
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2 text-xs text-text-muted tabular-nums">
            Median <b className="text-text">{formatMoney(salary.median, salary.currency)}</b> · middle 50%{' '}
            {formatMoney(salary.p25, salary.currency)}–{formatMoney(salary.p75, salary.currency)}
            {salary.n_hourly_or_monthly > 0 && ` · ${salary.n_hourly_or_monthly} hourly/monthly rates annualised`}
            {salary.n_converted > 0 && ` · ${salary.n_converted} converted at ${salary.fx_date} FX`}
          </p>
        </>
      )}
    </Card>
  )
}
