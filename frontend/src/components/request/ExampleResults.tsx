import { useState } from 'react'
import { BookOpen, ChevronRight } from 'lucide-react'
import { Card } from '../ui/Card'
import { EXAMPLE_RUNS } from '../../examples'
import type { MarketBrief } from '../../lib/types'

/** Pre-generated briefs from samples/: open instantly, no API call, work while the server sleeps. */
export function ExampleResults({ onOpen }: { onOpen: (id: string, brief: MarketBrief, markdown: string) => void }) {
  const [loading, setLoading] = useState<string | null>(null)

  const open = async (id: string) => {
    const run = EXAMPLE_RUNS.find((r) => r.id === id)
    if (!run) return
    setLoading(id)
    try {
      const { brief, markdown } = await run.load()
      onOpen(id, brief, markdown)
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className="mx-auto mt-6 max-w-3xl">
      <Card as="div">
        <div className="flex items-start gap-3">
          <span className="grid size-8 shrink-0 place-items-center rounded-input bg-primary-soft text-primary-strong [&_svg]:size-4">
            <BookOpen />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-text">Example results</h2>
            <p className="mt-0.5 text-sm text-text-muted">
              Pre-generated briefs from recorded runs of this agent on real Jooble postings. They open instantly and use no API calls.
            </p>
          </div>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {EXAMPLE_RUNS.map((run) => (
            <button
              key={run.id}
              type="button"
              onClick={() => void open(run.id)}
              disabled={loading !== null}
              className="group flex items-center justify-between gap-3 rounded-input border border-border bg-surface px-4 py-3 text-left transition duration-150 hover:border-primary hover:bg-primary-soft disabled:opacity-60"
            >
              <span>
                <span className="block text-sm font-medium text-text">{run.title}</span>
                <span className="block text-xs text-text-muted">{loading === run.id ? 'Opening…' : run.description}</span>
              </span>
              <ChevronRight className="size-4 shrink-0 text-text-muted transition group-hover:translate-x-0.5 group-hover:text-primary-strong" />
            </button>
          ))}
        </div>
      </Card>
    </div>
  )
}
