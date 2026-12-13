import { AlertTriangle, BookOpen, Database, FlaskConical, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Card } from '../ui/Card'
import { Alert } from '../ui/Alert'
import { ConfidenceBadge, OutlookBadge } from '../ui/Badge'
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
  /** A pre-generated example (from samples/), not a run the user just made. */
  example?: boolean
}

export function BriefDashboard({ brief, markdown, dark, onNew, example = false }: Props) {
  const stats = brief.evidence.stats
  const notes = brief.run_notes
  const alerts = buildAlerts(brief, example)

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
              {brief.hiring_outlook.confidence && <> <ConfidenceBadge level={brief.hiring_outlook.confidence} /></>}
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

const DEMO_DATA_NOTICE = 'Demo data, live API unavailable' // same wording as the backend (models.py)

/** Turn run notes into prominent banners: synthetic data, example, thin data, exhausted retries, rate limits. */
function buildAlerts(brief: MarketBrief, example: boolean): BriefAlert[] {
  const n = brief.run_notes
  const out: BriefAlert[] = []
  // Synthetic data must never pass as real postings: this banner comes first.
  if (n.demo_data || n.data_sources.fixture) {
    // Backend warning: "Demo data, live API unavailable: every posting is a synthetic fixture, ... (<reason>)."
    const detail = n.warnings.find((w) => w.startsWith(DEMO_DATA_NOTICE))?.slice(DEMO_DATA_NOTICE.length + 2)
    out.push({
      icon: <FlaskConical />,
      title: DEMO_DATA_NOTICE,
      body: detail ? detail.charAt(0).toUpperCase() + detail.slice(1) : 'Every number here comes from synthetic fixture postings, not real job ads.',
      tone: 'warning',
    })
  }
  if (example)
    out.push({
      icon: <BookOpen />,
      title: 'Example result (pre-generated)',
      body: `A recorded run of the real agent on real Jooble postings, generated ${new Date(brief.generated_at).toLocaleDateString()}. It is not a live search: start a new search for current data.`,
      tone: 'info',
    })
  if (n.postings_analysed > 0 && n.postings_analysed < 10)
    out.push({ icon: <AlertTriangle />, title: 'Very few postings', body: `Only ${n.postings_analysed} relevant postings: treat every number as directional (Low confidence).`, tone: 'warning' })
  if (n.retries_exhausted)
    out.push({ icon: <AlertTriangle />, title: 'Search retries exhausted', body: `The search was broadened ${n.broaden_retries} times and still found limited data.`, tone: 'warning' })
  const limited = n.warnings.filter((w) => !w.startsWith(DEMO_DATA_NOTICE) && /\b429\b|quota|cap reached|rate.?limit|exhausted today|Partial results|partly unavailable/i.test(w))
  if (limited.length)
    out.push({ icon: <Database />, title: 'Partial data: an API limit or error was hit', body: limited[0], tone: 'warning' })
  return out
}
