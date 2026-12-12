import { useState, type FormEvent } from 'react'
import { ArrowRight, Sparkles } from 'lucide-react'
import { Button } from '../ui/Button'
import type { StartRunBody, WorkMode } from '../../lib/types'

const EXAMPLES: { label: string; role: string; location: string; hint: string }[] = [
  { label: 'Data Analyst, Bangalore', role: 'Data Analyst', location: 'Bangalore', hint: 'Clear request: goes straight to the plan' },
  { label: 'Engineer, Texas', role: 'Engineer', location: 'Texas', hint: 'Ambiguous: the agent will ask questions' },
]

const CURRENCIES = ['', 'INR', 'USD', 'GBP', 'EUR', 'CAD', 'AUD', 'SGD', 'AED']

interface RequestFormProps {
  onSubmit: (body: StartRunBody) => void
  disabled?: boolean
}

const inputCls =
  'h-11 w-full rounded-xl border border-slate-200 bg-white px-3.5 text-sm shadow-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15 dark:border-slate-700 dark:bg-slate-900 dark:placeholder:text-slate-500'

export function RequestForm({ onSubmit, disabled }: RequestFormProps) {
  const [role, setRole] = useState('')
  const [location, setLocation] = useState('')
  const [seniority, setSeniority] = useState('')
  const [workMode, setWorkMode] = useState<WorkMode | ''>('')
  const [currency, setCurrency] = useState('')

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!role.trim()) return
    onSubmit({
      role: role.trim(),
      location: location.trim(),
      ...(seniority ? { seniority } : {}),
      ...(workMode ? { work_mode: workMode } : {}),
      ...(currency ? { currency } : {}),
    })
  }

  return (
    <div className="mx-auto max-w-3xl animate-fade-in">
      <div className="mb-8 text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700 dark:bg-brand-700/20 dark:text-brand-100">
          <Sparkles className="size-3.5" /> LangGraph agent · human-in-the-loop
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight sm:text-4xl">Who are you hiring?</h1>
        <p className="mx-auto mt-3 max-w-xl text-slate-600 dark:text-slate-400">
          Get open-role counts, pay bands, in-demand skills and a hiring outlook, all computed from real job postings.
        </p>
      </div>

      <form onSubmit={submit} className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm sm:p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Role" required>
            <input className={inputCls} value={role} onChange={(e) => setRole(e.target.value)} placeholder="e.g. Data Analyst" autoFocus required />
          </Field>
          <Field label="Location">
            <input className={inputCls} value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Bangalore" />
          </Field>
          <Field label="Seniority" optional>
            <select className={inputCls} value={seniority} onChange={(e) => setSeniority(e.target.value)}>
              <option value="">Any</option>
              <option value="junior">Junior</option>
              <option value="mid">Mid-level</option>
              <option value="senior">Senior</option>
              <option value="lead">Lead</option>
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field label="Work mode" optional>
              <select className={inputCls} value={workMode} onChange={(e) => setWorkMode(e.target.value as WorkMode | '')}>
                <option value="">Any</option>
                <option value="onsite">On-site</option>
                <option value="hybrid">Hybrid</option>
                <option value="remote">Remote</option>
              </select>
            </Field>
            <Field label="Currency" optional>
              <select className={inputCls} value={currency} onChange={(e) => setCurrency(e.target.value)}>
                {CURRENCIES.map((c) => (
                  <option key={c} value={c}>
                    {c || 'Auto'}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </div>

        <div className="mt-5 flex flex-col-reverse items-stretch gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-500 dark:text-slate-400">Try:</span>
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                title={ex.hint}
                onClick={() => {
                  setRole(ex.role)
                  setLocation(ex.location)
                }}
                className="rounded-full border border-slate-200 px-3 py-1 text-xs text-slate-700 transition hover:border-brand-400 hover:bg-brand-50 hover:text-brand-700 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-brand-700/20 dark:hover:text-brand-100"
              >
                {ex.label}
              </button>
            ))}
          </div>
          <Button type="submit" disabled={disabled || !role.trim()} icon={<ArrowRight className="size-4" />} className="sm:min-w-40">
            Scout the market
          </Button>
        </div>
      </form>
    </div>
  )
}

function Field({ label, optional, required, children }: { label: string; optional?: boolean; required?: boolean; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 flex items-center gap-1 text-sm font-medium text-slate-700 dark:text-slate-300">
        {label}
        {required && <span className="text-rose-500">*</span>}
        {optional && <span className="text-xs font-normal text-slate-400">optional</span>}
      </span>
      {children}
    </label>
  )
}
