import { useMemo, useState } from 'react'
import { CheckCircle2, ClipboardList, Plus, RotateCcw, X } from 'lucide-react'
import { Button } from '../ui/Button'
import { Card } from '../ui/Card'
import type { PlanPause, SearchPlan } from '../../lib/types'

interface PlanApprovalProps {
  pause: PlanPause
  submitting: boolean
  onApprove: (edits?: Partial<SearchPlan>) => void
}

const inputCls =
  'h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15 dark:border-slate-700 dark:bg-slate-950'

/** PAUSE #2. The plan is shown as an editable form BEFORE any jobs-API budget is spent. Only the
 * changed fields are sent; the backend validates and clamps them (max 3 titles, max 2 pages). */
export function PlanApproval({ pause, submitting, onApprove }: PlanApprovalProps) {
  const original = pause.plan
  const { max_title_variants: maxTitles, max_pages_per_search: maxPages } = pause.limits
  // Initialised from the pause; the parent keys this component by the plan so a new pause remounts it.
  const [plan, setPlan] = useState<SearchPlan>(original)
  const [newTitle, setNewTitle] = useState('')

  const edits = useMemo(() => {
    const diff: Partial<SearchPlan> = {}
    if (JSON.stringify(plan.title_variants) !== JSON.stringify(original.title_variants)) diff.title_variants = plan.title_variants
    if (plan.location.trim() !== original.location) diff.location = plan.location.trim()
    if (plan.date_range_days !== original.date_range_days) diff.date_range_days = plan.date_range_days
    if (plan.target_postings !== original.target_postings) diff.target_postings = plan.target_postings
    if (plan.pages_per_search !== original.pages_per_search) diff.pages_per_search = plan.pages_per_search
    return diff
  }, [plan, original])
  const edited = Object.keys(edits).length > 0
  const valid = plan.title_variants.length > 0 && plan.location.trim().length > 0 &&
    plan.date_range_days >= 7 && plan.date_range_days <= 365 && plan.target_postings >= 10 && plan.target_postings <= 600

  const addTitle = () => {
    const t = newTitle.trim()
    if (!t || plan.title_variants.length >= maxTitles || plan.title_variants.some((v) => v.toLowerCase() === t.toLowerCase())) return
    setPlan({ ...plan, title_variants: [...plan.title_variants, t] })
    setNewTitle('')
  }
  const maxCalls = plan.title_variants.length * plan.pages_per_search

  return (
    <Card
      className="border-amber-200 ring-4 ring-amber-100 dark:border-amber-900 dark:ring-amber-950/50"
      title={
        <span className="flex items-center gap-2">
          <ClipboardList className="size-4 text-amber-500" /> Review the search plan
        </span>
      }
      subtitle="The agent is paused. Approve it as is, or edit it first; nothing has been fetched yet."
    >
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <span className="mb-1.5 block text-sm font-medium">
            Job titles to search <span className="text-xs font-normal text-slate-400">max {maxTitles}</span>
          </span>
          <div className="flex flex-wrap gap-2">
            {plan.title_variants.map((t) => (
              <span key={t} className="inline-flex items-center gap-1 rounded-full bg-brand-50 py-1 pl-3 pr-1.5 text-sm text-brand-700 dark:bg-brand-700/20 dark:text-brand-100">
                {t}
                <button
                  type="button"
                  onClick={() => setPlan({ ...plan, title_variants: plan.title_variants.filter((v) => v !== t) })}
                  className="grid size-5 place-items-center rounded-full hover:bg-brand-100 dark:hover:bg-brand-700/40"
                  aria-label={`Remove ${t}`}
                >
                  <X className="size-3" />
                </button>
              </span>
            ))}
          </div>
          {plan.title_variants.length < maxTitles && (
            <div className="mt-2 flex gap-2">
              <input
                className={inputCls}
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addTitle())}
                placeholder="Add a title variant"
                aria-label="Add a title variant"
              />
              <Button type="button" variant="secondary" onClick={addTitle} icon={<Plus className="size-4" />} aria-label="Add title">
                Add
              </Button>
            </div>
          )}
          {original.rationale && <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">Why: {original.rationale}</p>}
        </div>

        <div className="grid grid-cols-2 gap-4">
          <label className="col-span-2 block">
            <span className="mb-1.5 block text-sm font-medium">Location {plan.country && <span className="text-xs font-normal text-slate-400">({plan.country})</span>}</span>
            <input className={inputCls} value={plan.location} onChange={(e) => setPlan({ ...plan, location: e.target.value })} />
          </label>
          <NumberField label="Date range (days)" value={plan.date_range_days} min={7} max={365} onChange={(v) => setPlan({ ...plan, date_range_days: v })} />
          <NumberField label="Target postings" value={plan.target_postings} min={10} max={600} onChange={(v) => setPlan({ ...plan, target_postings: v })} />
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium">Pages per title</span>
            <select className={inputCls} value={plan.pages_per_search} onChange={(e) => setPlan({ ...plan, pages_per_search: Number(e.target.value) })}>
              {Array.from({ length: maxPages }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>{n}</option>
              ))}
            </select>
          </label>
          <div className="self-end rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
            Up to <b className="text-slate-700 dark:text-slate-200">{maxCalls}</b> search calls (cached calls are free)
          </div>
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-4 dark:border-slate-800">
        {edited && (
          <Button variant="ghost" onClick={() => setPlan(original)} icon={<RotateCcw className="size-4" />}>
            Reset
          </Button>
        )}
        <Button onClick={() => onApprove(edited ? edits : undefined)} loading={submitting} disabled={!valid} icon={<CheckCircle2 className="size-4" />}>
          {edited ? 'Save edits & run' : 'Approve plan'}
        </Button>
      </div>
    </Card>
  )
}

function NumberField({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  const invalid = value < min || value > max || Number.isNaN(value)
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium">{label}</span>
      <input
        type="number"
        min={min}
        max={max}
        value={Number.isNaN(value) ? '' : value}
        onChange={(e) => onChange(e.target.valueAsNumber)}
        aria-invalid={invalid}
        className={`${inputCls} ${invalid ? 'border-rose-400 focus:border-rose-500 focus:ring-rose-500/15' : ''}`}
      />
      {invalid && <span className="mt-1 block text-xs text-rose-500">{min}–{max}</span>}
    </label>
  )
}
