import { Award, BadgeDollarSign, Tags } from 'lucide-react'
import { Card } from '../ui/Card'
import type { Recommendations } from '../../lib/types'

export function RecommendationsPanel({ rec }: { rec: Recommendations }) {
  return (
    <Card title="Recommendations" subtitle="What to put in the job ad">
      <dl className="space-y-4 text-sm">
        <Row icon={<Award />} label="Job title">
          <span className="font-semibold">{rec.job_title}</span>
        </Row>
        <Row icon={<BadgeDollarSign />} label="Salary band">
          {rec.salary_band ? (
            <>
              <span className="font-semibold">{rec.salary_band}</span>
              <span className="mt-0.5 block text-xs text-text-muted">{rec.salary_band_basis}</span>
            </>
          ) : (
            <span className="text-text-muted">Not enough pay data to recommend a band</span>
          )}
        </Row>
        <Row icon={<Tags />} label="Lead the description with">
          {rec.top_skills.length ? (
            <div className="mt-1 flex flex-wrap gap-1.5">
              {rec.top_skills.map((s) => (
                <span key={s} className="rounded-input border border-border bg-surface-muted px-2 py-1 text-xs font-medium text-text">{s}</span>
              ))}
            </div>
          ) : (
            <span className="text-text-muted">No clear skill signal in the postings</span>
          )}
          {rec.top_skills_basis && <span className="mt-1 block text-xs text-text-muted">{rec.top_skills_basis}</span>}
        </Row>
      </dl>
    </Card>
  )
}

/** One dt/dd pair. The wrapping div is a direct child of the <dl> (valid HTML); the icon is
 * placed with a grid and lives inside <dt> so no element sits between dl > div and dt/dd. */
function Row({ icon, label, children }: { icon: React.ReactNode; label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[2rem_1fr] gap-x-3">
      <dt className="contents">
        <span className="row-span-2 mt-0.5 grid size-8 place-items-center rounded-input bg-primary-soft text-primary-strong [&_svg]:size-4" aria-hidden>
          {icon}
        </span>
        <span className="text-xs text-text-muted">{label}</span>
      </dt>
      <dd className="col-start-2 mt-0.5 min-w-0 text-text">{children}</dd>
    </div>
  )
}
