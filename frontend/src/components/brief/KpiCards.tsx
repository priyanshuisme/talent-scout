import { BadgeDollarSign, Briefcase, Eye, Gauge } from 'lucide-react'
import { OutlookBadge } from '../ui/Badge'
import { Stat } from '../ui/Stat'
import { formatMoney, pctOf } from '../../lib/format'
import type { MarketBrief, MarketStats } from '../../lib/types'

export function KpiCards({ brief, stats }: { brief: MarketBrief; stats?: MarketStats }) {
  const n = brief.run_notes
  const sal = stats?.salary
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <Stat icon={<Briefcase />} label="Postings analysed" value={n.postings_analysed.toLocaleString()}
        sub={`${n.postings_fetched.toLocaleString()} fetched · ${n.duplicates_removed} duplicates removed`} />
      <Stat icon={<BadgeDollarSign />} label="Median salary"
        value={sal?.median != null ? formatMoney(sal.median, sal.currency) : 'No data'}
        sub={sal?.median != null ? `per year · middle 50% ${formatMoney(sal.p25, sal.currency)}–${formatMoney(sal.p75, sal.currency)}` : 'No posting states usable pay'} />
      <Stat icon={<Eye />} label="Disclose pay" value={sal ? pctOf(sal.n_disclosed, sal.n_postings) : '—'}
        sub={sal ? `${sal.n_disclosed} of ${sal.n_postings} postings` : undefined} />
      <Stat icon={<Gauge />} label="Hiring outlook" value={<OutlookBadge label={brief.hiring_outlook.label} large />}
        sub={<span className="line-clamp-2">{brief.hiring_outlook.reason}</span>} />
    </div>
  )
}
