import { Card } from '../ui/Card'
import { EmptyChart } from '../states/EmptyState'
import { RankedBars } from './RankedBars'
import { pctOf } from '../../lib/format'
import type { MarketStats } from '../../lib/types'

export function SkillsChart({ stats, dark }: { stats?: MarketStats; dark: boolean }) {
  const skills = stats?.top_skills.slice(0, 10) ?? []
  return (
    <Card title="Most requested skills" subtitle={stats ? `Share of ${stats.n_relevant} postings · counted once per posting, variants merged` : undefined}>
      {skills.length ? (
        <>
          <RankedBars items={skills} total={stats!.n_relevant} dark={dark} metric="skills" />
          {stats!.n_postings_with_skills < stats!.n_relevant && (
            <p className="mt-2 text-xs text-text-muted">
              Only {stats!.n_postings_with_skills} of {stats!.n_relevant} postings mention any skill: job boards return short
              snippets, so these shares are lower bounds.
            </p>
          )}
        </>
      ) : (
        <EmptyChart message="No skills were mentioned in the posting snippets." />
      )}
    </Card>
  )
}

export function EmployersChart({ stats, dark }: { stats?: MarketStats; dark: boolean }) {
  const employers = stats?.top_employers.slice(0, 8) ?? []
  return (
    <Card title="Top hiring employers"
      subtitle={stats ? `${stats.distinct_employers} employers · top 5 hold ${pctOf(stats.top5_employer_count, stats.n_with_company)} of postings` : undefined}>
      {employers.length ? <RankedBars items={employers} total={stats!.n_relevant} dark={dark} metric="employers" /> : <EmptyChart message="No employer names in the postings." />}
    </Card>
  )
}
