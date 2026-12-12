import { BadgeDollarSign, Briefcase, Eye, Gauge } from 'lucide-react'
import type { ReactNode } from 'react'
import { OutlookBadge } from '../ui/Badge'
import { formatMoney, pctOf } from '../../lib/format'
import type { MarketBrief, MarketStats } from '../../lib/types'

export function KpiCards({ brief, stats }: { brief: MarketBrief; stats?: MarketStats }) {
  const n = brief.run_notes
  const sal = stats?.salary
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Kpi icon={<Briefcase />} label="Postings analysed" value={n.postings_analysed.toLocaleString()}
        sub={`${n.postings_fetched.toLocaleString()} fetched · ${n.duplicates_removed} duplicates removed`} />
      <Kpi icon={<BadgeDollarSign />} label="Median salary"
        value={sal?.median != null ? formatMoney(sal.median, sal.currency) : 'No data'}
        sub={sal?.median != null ? `per year · middle 50% ${formatMoney(sal.p25, sal.currency)}–${formatMoney(sal.p75, sal.currency)}` : 'No posting states usable pay'} />
      <Kpi icon={<Eye />} label="Disclose pay" value={sal ? pctOf(sal.n_disclosed, sal.n_postings) : '—'}
        sub={sal ? `${sal.n_disclosed} of ${sal.n_postings} postings` : undefined} />
      <Kpi icon={<Gauge />} label="Hiring outlook" value={<OutlookBadge label={brief.hiring_outlook.label} large />}
        sub={<span className="line-clamp-2">{brief.hiring_outlook.reason}</span>} />
    </div>
  )
}

function Kpi({ icon, label, value, sub }: { icon: ReactNode; label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="animate-fade-in rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-center gap-2 text-xs font-medium text-slate-500 dark:text-slate-400">
        <span className="grid size-7 place-items-center rounded-lg bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 [&_svg]:size-4">{icon}</span>
        {label}
      </div>
      <div className="mt-3 text-2xl font-semibold tracking-tight">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</div>}
    </div>
  )
}
