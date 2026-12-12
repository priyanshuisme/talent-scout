import { AlertTriangle, Database, FlaskConical, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Card } from '../ui/Card'
import { Alert } from '../ui/Alert'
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
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">Talent market brief</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-text sm:text-3xl">
            {brief.role} <span className="text-text-muted">·</span> {brief.location}
          </h1>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-text-muted">
            <OutlookBadge label={brief.hiring_outlook.label} /> Generated {new Date(brief.generated_at).toLocaleString()}
          </p>
        </div>
        <ExportBar brief={brief} markdown={markdown} />
      </div>

      {alerts.length > 0 && (
        <div className="space-y-2">
          {alerts.map((a, i) => (
            <Alert key={i} tone={a.tone} icon={a.icon} title={a.title}>
              {a.body}
            </Alert>
          ))}
        </div>
      )}

      {notes.postings_analysed === 0 ? (
        <EmptyState icon={<SearchX />} tone="warning" title="No relevant postings found" action={<Button onClick={onNew}>Try another search</Button>}>
          <p>The agent searched and broadened {notes.broaden_retries} time(s) but found no postings matching this role and location.</p>
          <p className="mt-2">Try a more common job title, a larger city, or a wider area.</p>
        </EmptyState>
      ) : (
        <>
          <KpiCards brief={brief} stats={stats} />
          <Card title="Summary">
            <p className="text-[15px] leading-relaxed text-text">{brief.summary}</p>
            <p className="mt-4 border-t border-border pt-4 text-sm text-text-muted">
              <b className="font-semibold text-text">Why {brief.hiring_outlook.label.toLowerCase()}:</b> {brief.hiring_outlook.reason}
            </p>
          </Card>
          <div className="grid gap-5 lg:grid-cols-2">
            <SalaryChart salary={stats?.salary} dark={dark} />
            <SkillsChart stats={stats} dark={dark} />
            <EmployersChart stats={stats} dark={dark} />
            <RecencyChart recency={stats?.recency} dark={dark} />
          </div>
          <div>
            <h2 className="mb-3 text-base font-semibold text-text">Insights</h2>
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

interface BriefAlert {
  icon: ReactNode
  title: string
  body: string
  tone: 'warning' | 'info'
}

/** Turn run notes into prominent banners: thin data, exhausted retries, rate limits, synthetic data. */
function buildAlerts(brief: MarketBrief): BriefAlert[] {
  const n = brief.run_notes
  const out: BriefAlert[] = []
  if (n.postings_analysed > 0 && n.postings_analysed < 10)
    out.push({ icon: <AlertTriangle />, title: 'Very few postings', body: `Only ${n.postings_analysed} relevant postings: treat every number as directional (Low confidence).`, tone: 'warning' })
  if (n.retries_exhausted)
    out.push({ icon: <AlertTriangle />, title: 'Search retries exhausted', body: `The search was broadened ${n.broaden_retries} times and still found limited data.`, tone: 'warning' })
  const limited = n.warnings.filter((w) => /\b429\b|quota|cap reached|rate.?limit|exhausted today|Partial results/i.test(w))
  if (limited.length)
    out.push({ icon: <Database />, title: 'Partial data: an API limit or error was hit', body: limited[0], tone: 'warning' })
  if (n.data_sources.fixture)
    out.push({ icon: <FlaskConical />, title: 'Synthetic demo data', body: 'These postings come from offline fixtures, not live job boards.', tone: 'info' })
  return out
}
