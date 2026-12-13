import { Clock, Trash2, X } from 'lucide-react'
import { OutlookBadge, Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { timeAgo } from '../../lib/format'
import { entryTitle, type HistoryEntry } from '../../hooks/useHistory'

const STATUS_LABEL: Record<string, string> = {
  running: 'Running', paused_clarify: 'Needs answers', paused_plan: 'Needs approval', error: 'Failed', idle: '', done: 'Done', cancelled: 'Cancelled',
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
      <div className={`fixed inset-0 z-40 bg-overlay backdrop-blur-sm transition-opacity duration-200 ${open ? 'opacity-100' : 'pointer-events-none opacity-0'}`} onClick={onClose} aria-hidden />
      <aside
        className={`fixed inset-y-0 right-0 z-50 flex w-full max-w-sm flex-col border-l border-border bg-surface shadow-overlay transition-transform duration-200 ease-out-soft ${open ? 'visible translate-x-0' : 'invisible translate-x-full'}`}
        aria-label="Past runs"
        inert={!open} // closed drawer: not focusable, not announced
      >
        <div className="flex h-16 items-center justify-between border-b border-border px-5">
          <h2 className="text-base font-semibold text-text">Past runs</h2>
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close" icon={<X />} />
        </div>
        <div className="flex-1 overflow-y-auto p-3">
          {entries.length === 0 ? (
            <div className="mt-16 text-center text-sm text-text-muted">
              <Clock className="mx-auto mb-2 size-6 text-text-muted" aria-hidden />
              Your runs will appear here.
            </div>
          ) : (
            <ul className="space-y-1.5">
              {entries.map((e) => (
                <li key={e.threadId} className="group relative">
                  <button
                    onClick={() => onOpen(e.threadId)}
                    className={`w-full rounded-input border px-3 py-2.5 text-left transition duration-150 ${
                      e.threadId === activeId ? 'border-primary bg-primary-soft' : 'border-transparent hover:border-border hover:bg-surface-muted'
                    }`}
                  >
                    <span className="block truncate pr-8 text-sm font-medium text-text">{entryTitle(e)}</span>
                    <span className="mt-1.5 flex items-center gap-2 text-xs text-text-muted">
                      {e.outlook ? <OutlookBadge label={e.outlook} /> : STATUS_LABEL[e.status] && <Badge>{STATUS_LABEL[e.status]}</Badge>}
                      {timeAgo(e.startedAt / 1000)}
                    </span>
                  </button>
                  <button
                    onClick={() => onRemove(e.threadId)}
                    className="absolute right-2 top-2.5 grid size-7 place-items-center rounded-input text-text-muted opacity-0 transition duration-150 hover:bg-danger-soft hover:text-danger group-hover:opacity-100 focus:opacity-100"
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
          <div className="border-t border-border p-3">
            <Button variant="danger" size="sm" className="w-full" onClick={onClear} icon={<Trash2 />}>
              Clear history
            </Button>
          </div>
        )}
      </aside>
    </>
  )
}
