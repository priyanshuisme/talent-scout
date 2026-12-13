import { useState, type FormEvent } from 'react'
import { ArrowRight, Sparkles } from 'lucide-react'
import { Button } from '../ui/Button'
import { Card } from '../ui/Card'
import { Field, fieldClass } from '../ui/Field'
import type { StartRunBody, WorkMode } from '../../lib/types'

const EXAMPLES: { label: string; role: string; location: string; hint: string }[] = [
  { label: 'Data Analyst, Bangalore', role: 'Data Analyst', location: 'Bangalore', hint: 'Clear request: goes straight to the plan' },
  { label: 'Engineer, Karnataka', role: 'Engineer', location: 'Karnataka', hint: 'Ambiguous: the agent will ask questions' },
]

const CURRENCIES = ['', 'INR', 'USD', 'GBP', 'EUR', 'CAD', 'AUD', 'SGD', 'AED']

interface RequestFormProps {
  onSubmit: (body: StartRunBody) => void
  disabled?: boolean
}

const inputCls = fieldClass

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
        <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-primary-strong shadow-card">
          <Sparkles className="size-3.5" /> LangGraph agent · human-in-the-loop
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-text sm:text-4xl">Who are you hiring?</h1>
        <p className="mx-auto mt-3 max-w-xl text-base text-text-muted">
          Get open-role counts, pay bands, in-demand skills and a hiring outlook, all computed from real job postings.
        </p>
      </div>

      <Card as="div" padding="lg">
      <form onSubmit={submit}>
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
            <span className="text-xs text-text-muted">Try:</span>
            {EXAMPLES.map((ex) => (
              <button
                key={ex.label}
                type="button"
                title={ex.hint}
                onClick={() => {
                  setRole(ex.role)
                  setLocation(ex.location)
                }}
                className="rounded-full border border-border bg-surface px-3 py-1 text-xs font-medium text-text transition duration-150 hover:border-primary hover:bg-primary-soft hover:text-primary-strong"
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
      </Card>
    </div>
  )
}
