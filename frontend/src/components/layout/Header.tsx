import { History, Moon, Radar, Sun } from 'lucide-react'
import type { Theme } from '../../hooks/useTheme'
import type { Budget, Health } from '../../lib/types'

interface HeaderProps {
  theme: Theme
  onToggleTheme: () => void
  online: boolean | null
  health: Health | null
  budget: Budget | null
  onHome: () => void
  onToggleHistory: () => void
  historyCount: number
}

export function Header({ theme, onToggleTheme, online, health, budget, onHome, onToggleHistory, historyCount }: HeaderProps) {
  const live = health?.live_api && health.jobs_sources.some((s) => s !== 'fixture')
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-950/80">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-3 px-4 sm:px-6">
        <button onClick={onHome} className="flex items-center gap-2.5 rounded-lg" aria-label="New brief">
          <span className="grid size-9 place-items-center rounded-xl bg-brand-600 text-white shadow-sm">
            <Radar className="size-5" />
          </span>
          <span className="text-left leading-tight">
            <span className="block text-sm font-semibold">Talent Market Scout</span>
            <span className="hidden text-xs text-slate-500 sm:block dark:text-slate-400">Evidence-backed hiring briefs</span>
          </span>
        </button>

        <div className="ml-auto flex items-center gap-2">
          <StatusPill online={online} live={!!live} />
          {budget && live && (
            <span
              className="hidden rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 md:inline dark:bg-slate-800 dark:text-slate-300"
              title={`Live jobs-API calls used today (UTC): ${Object.entries(budget.by_scope).map(([k, v]) => `${k} ${v}`).join(', ') || 'none'}`}
            >
              API budget {budget.calls}/{budget.cap}
            </span>
          )}
          <button
            onClick={onToggleHistory}
            className="relative grid size-9 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label="Past runs"
          >
            <History className="size-5" />
            {historyCount > 0 && (
              <span className="absolute -right-0.5 -top-0.5 grid size-4 place-items-center rounded-full bg-brand-600 text-[10px] font-semibold text-white">
                {historyCount}
              </span>
            )}
          </button>
          <button
            onClick={onToggleTheme}
            className="grid size-9 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {theme === 'dark' ? <Sun className="size-5" /> : <Moon className="size-5" />}
          </button>
        </div>
      </div>
    </header>
  )
}

function StatusPill({ online, live }: { online: boolean | null; live: boolean }) {
  if (online === null) return null
  const [dot, text] = !online
    ? ['bg-rose-500', 'API offline']
    : live
      ? ['bg-emerald-500', 'Live data']
      : ['bg-amber-500', 'Offline fixtures']
  return (
    <span className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
      <span className={`size-1.5 rounded-full ${dot}`} />
      {text}
    </span>
  )
}
