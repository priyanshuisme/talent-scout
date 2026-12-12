import { Clock, Trash2, X } from 'lucide-react'
import { OutlookBadge, Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { timeAgo } from '../../lib/format'
import { entryTitle, type HistoryEntry } from '../../hooks/useHistory'

const STATUS_LABEL: Record<string, string> = {
  running: 'Running', paused_clarify: 'Needs answers', paused_plan: 'Needs approval', error: 'Failed', idle: '', done: 'Done',
}

interface Props {
  open: boolean
  entries: HistoryEntry[]
  activeId: string | null
  onOpen: (threadId: string) => void
  onRemove: (threadId: string) => void
  onClear: () => void
  onClose: () => void
}

export function HistoryPanel({ open, entries, activeId, onOpen, onRemove, onClear, onClose }: Props) {
  return (
    <>
      <div className={`fixed inset-0 z-40 bg-slate-950/30 transition-opacity ${open ? 'opacity-100' : 'pointer-events-none opacity-0'}`} onClick={onClose} aria-hidden />
      <aside
        className={`fixed inset-y-0 right-0 z-50 flex w-full max-w-sm flex-col border-l border-slate-200 bg-white shadow-2xl transition-transform duration-300 dark:border-slate-800 dark:bg-slate-900 ${open ? 'visible translate-x-0' : 'invisible translate-x-full'}`}
        aria-label="Past runs"
        inert={!open} // closed drawer: not focusable, not announced
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-100 px-5 dark:border-slate-800">
          <h2 className="font-semibold">Past runs</h2>
          <button onClick={onClose} className="grid size-8 place-items-center rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Close">
            <X className="size-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-3">
          {entries.length === 0 ? (
            <div className="mt-16 text-center text-sm text-slate-500">
              <Clock className="mx-auto mb-2 size-6 text-slate-300" />
              Your runs will appear here.
            </div>
          ) : (
            <ul className="space-y-1.5">
              {entries.map((e) => (
                <li key={e.threadId} className="group relative">
                  <button
                    onClick={() => onOpen(e.threadId)}
                    className={`w-full rounded-xl px-3 py-2.5 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800 ${e.threadId === activeId ? 'bg-brand-50 dark:bg-brand-700/20' : ''}`}
                  >
                    <span className="block truncate pr-8 text-sm font-medium">{entryTitle(e)}</span>
                    <span className="mt-1 flex items-center gap-2 text-xs text-slate-500">
                      {e.outlook ? <OutlookBadge label={e.outlook} /> : STATUS_LABEL[e.status] && <Badge>{STATUS_LABEL[e.status]}</Badge>}
                      {timeAgo(e.startedAt / 1000)}
                    </span>
                  </button>
                  <button
                    onClick={() => onRemove(e.threadId)}
                    className="absolute right-2 top-2.5 grid size-7 place-items-center rounded-lg text-slate-400 opacity-0 hover:bg-slate-100 hover:text-rose-500 group-hover:opacity-100 focus:opacity-100 dark:hover:bg-slate-700"
                    aria-label={`Remove ${entryTitle(e)}`}
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {entries.length > 0 && (
          <div className="border-t border-slate-100 p-3 dark:border-slate-800">
            <Button variant="danger" size="sm" className="w-full" onClick={onClear} icon={<Trash2 className="size-3.5" />}>
              Clear history
            </Button>
          </div>
        )}
      </aside>
    </>
  )
}
