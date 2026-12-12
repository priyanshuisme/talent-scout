import { History, Moon, Radar, Sun } from 'lucide-react'
import type { Theme } from '../../hooks/useTheme'
import type { Budget, Health } from '../../lib/types'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'

interface HeaderProps {
  theme: Theme
  onToggleTheme: () => void
  online: boolean | null
  waking: boolean
  health: Health | null
  budget: Budget | null
  onHome: () => void
  onToggleHistory: () => void
  historyCount: number
}

export function Header({ theme, onToggleTheme, online, waking, health, budget, onHome, onToggleHistory, historyCount }: HeaderProps) {
  const realSource = !!health?.jobs_sources.some((s) => s !== 'fixture')
  const live = !!health?.live_api && realSource
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-surface/85 backdrop-blur">
      {/* subtle brand gradient hairline */}
      <div className="h-0.5 bg-gradient-brand opacity-70" aria-hidden />
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
        <button onClick={onHome} className="flex items-center gap-2.5 rounded-input" aria-label="New brief">
          <span className="grid size-9 place-items-center rounded-input bg-gradient-brand text-on-primary shadow-card">
            <Radar className="size-5" />
          </span>
          <span className="text-left leading-tight">
            <span className="block text-sm font-semibold text-text">Talent Market Scout</span>
            <span className="hidden text-xs text-text-muted sm:block">Evidence-backed hiring briefs</span>
          </span>
        </button>

        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          <StatusPill online={online} waking={waking} live={live} cachedOnly={realSource && !live} />
          {budget && live && (
            <span
              className="hidden md:inline"
              title={`Live jobs-API calls used today (UTC): ${Object.entries(budget.by_scope).map(([k, v]) => `${k} ${v}`).join(', ') || 'none'}`}
            >
              <Badge tone="neutral">
                <span className="tabular-nums">API budget {budget.calls}/{budget.cap}</span>
              </Badge>
            </span>
          )}
          <span className="relative">
            <Button variant="ghost" size="icon" onClick={onToggleHistory} aria-label="Past runs" icon={<History className="!size-5" />} />
            {historyCount > 0 && (
              <span className="pointer-events-none absolute -right-0.5 -top-0.5 grid size-4 place-items-center rounded-full bg-primary text-[10px] font-semibold text-on-primary tabular-nums">
                {historyCount}
              </span>
            )}
          </span>
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            icon={theme === 'dark' ? <Sun className="!size-5" /> : <Moon className="!size-5" />}
          />
        </div>
      </div>
    </header>
  )
}

/** Server / data mode: waking from sleep, offline, live job-board calls, real data from the cache only
 * (live calls blocked), or synthetic demo fixtures. */
function StatusPill({ online, waking, live, cachedOnly }: { online: boolean | null; waking: boolean; live: boolean; cachedOnly: boolean }) {
  if (waking)
    return (
      <span title="The free hosting tier sleeps when idle; the first request takes about 30-60 seconds">
        <Badge tone="info" dot>Waking server…</Badge>
      </span>
    )
  if (online === null) return null
  if (!online) return <Badge tone="danger" dot>API offline</Badge>
  if (live) return <Badge tone="success" dot>Live data</Badge>
  if (cachedOnly)
    return (
      <span title="Real job-board data from the response cache; new searches are blocked (ALLOW_LIVE_API=0)">
        <Badge tone="info" dot>Cached data</Badge>
      </span>
    )
  return (
    <span title="No live jobs provider is configured: briefs use synthetic fixture postings">
      <Badge tone="warning" dot>Demo data</Badge>
    </span>
  )
}
