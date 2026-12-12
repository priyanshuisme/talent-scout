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
              <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">{rec.salary_band_basis}</span>
            </>
          ) : (
            <span className="text-slate-500">Not enough pay data to recommend a band</span>
          )}
        </Row>
        <Row icon={<Tags />} label="Lead the description with">
          {rec.top_skills.length ? (
            <div className="mt-1 flex flex-wrap gap-1.5">
              {rec.top_skills.map((s) => (
                <span key={s} className="rounded-lg bg-slate-100 px-2 py-1 text-xs font-medium dark:bg-slate-800">{s}</span>
              ))}
            </div>
          ) : (
            <span className="text-slate-500">No clear skill signal in the postings</span>
          )}
        </Row>
      </dl>
    </Card>
  )
}

function Row({ icon, label, children }: { icon: React.ReactNode; label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-600 dark:bg-brand-700/20 dark:text-brand-100 [&_svg]:size-4">{icon}</span>
      <div className="min-w-0">
        <dt className="text-xs text-slate-500 dark:text-slate-400">{label}</dt>
        <dd className="mt-0.5">{children}</dd>
      </div>
    </div>
  )
}
