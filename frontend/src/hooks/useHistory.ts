/** Past runs, persisted in localStorage. Finished runs keep their brief so they still open after
 * the backend restarts (the in-memory checkpointer forgets threads). */
import { useCallback, useEffect, useState } from 'react'
import type { RunStatus } from '../lib/runMachine'
import type { MarketBrief, OutlookLabel, StartRunBody } from '../lib/types'

const KEY = 'talent-scout:runs:v1'
const MAX_ENTRIES = 15

export interface HistoryEntry {
  threadId: string
  request: StartRunBody
  status: RunStatus | 'cancelled'
  startedAt: number
  updatedAt: number
  outlook?: OutlookLabel
  brief?: MarketBrief
  markdown?: string
}

function read(): HistoryEntry[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function write(entries: HistoryEntry[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(entries.slice(0, MAX_ENTRIES)))
  } catch {
    // Quota exceeded: drop stored briefs from the oldest half and retry once.
    const slim = entries.map((e, i) => (i > 4 ? { ...e, brief: undefined, markdown: undefined } : e))
    try {
      localStorage.setItem(KEY, JSON.stringify(slim.slice(0, MAX_ENTRIES)))
    } catch {
      /* give up silently: history is a convenience */
    }
  }
}

/** Title for a history entry: the resolved role/location once a brief exists, else what was typed. */
export function entryTitle(e: Pick<HistoryEntry, 'request' | 'brief'>): string {
  return e.brief ? `${e.brief.role} · ${e.brief.location}` : requestTitle(e.request)
}

export function requestTitle(r: StartRunBody): string {
  if (r.role) return [r.role, r.location].filter(Boolean).join(' · ')
  return (r.raw_request ?? 'Untitled run').replace(/\s*,\s*/, ' · ')
}

export function useHistory() {
  const [entries, setEntries] = useState<HistoryEntry[]>(read)

  useEffect(() => {
    write(entries)
  }, [entries])

  const upsert = useCallback((entry: Partial<HistoryEntry> & { threadId: string }) => {
    setEntries((prev) => {
      const existing = prev.find((e) => e.threadId === entry.threadId)
      const merged = { ...(existing ?? { startedAt: Date.now() }), ...entry, updatedAt: Date.now() } as HistoryEntry
      return [merged, ...prev.filter((e) => e.threadId !== entry.threadId)].slice(0, MAX_ENTRIES)
    })
  }, [])

  const remove = useCallback((threadId: string) => setEntries((prev) => prev.filter((e) => e.threadId !== threadId)), [])
  const clear = useCallback(() => setEntries([]), [])
  const get = useCallback((threadId: string) => entries.find((e) => e.threadId === threadId), [entries])

  return { entries, upsert, remove, clear, get }
}
