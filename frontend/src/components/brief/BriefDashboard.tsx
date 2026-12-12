import { AlertTriangle, Database, FlaskConical, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Card } from '../ui/Card'
import { OutlookBadge } from '../ui/Badge'
import { EmptyState } from '../states/EmptyState'
import { Button } from '../ui/Button'
import { KpiCards } from './KpiCards'
import { SalaryChart } from './SalaryChart'
import { EmployersChart, SkillsChart } from './SkillsAndEmployers'
import { RecencyChart } from './RecencyChart'
import { InsightCards } from './InsightCards'
import { RecommendationsPanel } from './RecommendationsPanel'
import { RunNotesAccordion } from './RunNotesAccordion'
import { ExportBar } from './ExportBar'
import type { MarketBrief } from '../../lib/types'

interface Props {
  brief: MarketBrief
  markdown: string | null
  dark: boolean
  onNew: () => void
}

export function BriefDashboard({ brief, markdown, dark, onNew }: Props) {
  const stats = brief.evidence.stats
  const notes = brief.run_notes
  const alerts = buildAlerts(brief)

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wider text-brand-600 dark:text-brand-400">Talent market brief</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">
            {brief.role} <span className="text-slate-400">·</span> {brief.location}
          </h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
            <OutlookBadge label={brief.hiring_outlook.label} /> Generated {new Date(brief.generated_at).toLocaleString()}
          </p>
        </div>
        <ExportBar brief={brief} markdown={markdown} />
      </div>

      {alerts.length > 0 && (
        <div className="space-y-2">
          {alerts.map((a, i) => (
            <div key={i} className={`flex gap-3 rounded-xl border px-4 py-3 text-sm ${a.cls}`}>
              <span className="mt-0.5 [&_svg]:size-4">{a.icon}</span>
              <div>
                <p className="font-medium">{a.title}</p>
                <p className="opacity-90">{a.body}</p>
              </div>
            </div>
          ))}
        </div>
      )}

      {notes.postings_analysed === 0 ? (
        <EmptyState icon={<SearchX />} title="No relevant postings found" action={<Button onClick={onNew}>Try another search</Button>}>
          <p>The agent searched and broadened {notes.broaden_retries} time(s) but found no postings matching this role and location.</p>
          <p className="mt-2">Try a more common job title, a larger city, or a wider area.</p>
        </EmptyState>
      ) : (
        <>
          <KpiCards brief={brief} stats={stats} />
          <Card title="Summary">
            <p className="leading-relaxed text-slate-700 dark:text-slate-300">{brief.summary}</p>
            <p className="mt-3 border-t border-slate-100 pt-3 text-sm text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <b className="text-slate-700 dark:text-slate-200">Why {brief.hiring_outlook.label.toLowerCase()}:</b> {brief.hiring_outlook.reason}
            </p>
          </Card>
          <div className="grid gap-5 lg:grid-cols-2">
            <SalaryChart salary={stats?.salary} dark={dark} />
            <SkillsChart stats={stats} dark={dark} />
            <EmployersChart stats={stats} dark={dark} />
            <RecencyChart recency={stats?.recency} dark={dark} />
          </div>
          <div>
            <h2 className="mb-3 text-sm font-semibold">Insights</h2>
            <InsightCards insights={brief.insights} />
          </div>
        </>
      )}

      <div className="grid gap-5 lg:grid-cols-5">
        <div className="lg:col-span-2">
          <RecommendationsPanel rec={brief.recommendations} />
        </div>
        <div className="lg:col-span-3">
          <RunNotesAccordion notes={notes} />
        </div>
      </div>
    </div>
  )
}

interface Alert {
  icon: ReactNode
  title: string
  body: string
  cls: string
}

const AMBER = 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200'
const SLATE = 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300'

/** Turn run notes into prominent banners: thin data, exhausted retries, rate limits, synthetic data. */
function buildAlerts(brief: MarketBrief): Alert[] {
  const n = brief.run_notes
  const out: Alert[] = []
  if (n.postings_analysed > 0 && n.postings_analysed < 10)
    out.push({ icon: <AlertTriangle />, title: 'Very few postings', body: `Only ${n.postings_analysed} relevant postings: treat every number as directional (Low confidence).`, cls: AMBER })
  if (n.retries_exhausted)
    out.push({ icon: <AlertTriangle />, title: 'Search retries exhausted', body: `The search was broadened ${n.broaden_retries} times and still found limited data.`, cls: AMBER })
  const limited = n.warnings.filter((w) => /\b429\b|quota|cap reached|rate.?limit|exhausted today|Partial results/i.test(w))
  if (limited.length)
    out.push({ icon: <Database />, title: 'Partial data: an API limit or error was hit', body: limited[0], cls: AMBER })
  if (n.data_sources.fixture)
    out.push({ icon: <FlaskConical />, title: 'Synthetic demo data', body: 'These postings come from offline fixtures, not live job boards.', cls: SLATE })
  return out
}
