import { useState, type FormEvent } from 'react'
import { MessageCircleQuestion, Send } from 'lucide-react'
import { Button } from '../ui/Button'
import type { ClarifyPause } from '../../lib/types'

interface ClarifyModalProps {
  pause: ClarifyPause
  submitting: boolean
  onSubmit: (answers: Record<string, string>) => void
}

/** PAUSE #1. Shows the agent's 1-3 questions; submitting resumes the run on the same thread.
 * Empty answers are allowed: the agent treats them as vague and, after 2 rounds, proceeds with
 * stated assumptions. */
export function ClarifyModal({ pause, submitting, onSubmit }: ClarifyModalProps) {
  // Fresh state per pause: the parent renders this with key={round}, so no reset effect is needed.
  const [answers, setAnswers] = useState<Record<string, string>>({})

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(Object.fromEntries(pause.questions.map((q) => [q.id, (answers[q.id] ?? '').trim()])))
  }
  const set = (id: string, value: string) => setAnswers((a) => ({ ...a, [id]: value }))

  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-slate-950/40 p-0 backdrop-blur-sm sm:items-center sm:p-6" role="dialog" aria-modal="true" aria-labelledby="clarify-title">
      <form
        onSubmit={submit}
        className="max-h-[92vh] w-full max-w-xl animate-fade-in overflow-y-auto rounded-t-2xl border border-slate-200 bg-white p-6 shadow-2xl sm:rounded-2xl dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-amber-50 text-amber-600 dark:bg-amber-950/50 dark:text-amber-300">
            <MessageCircleQuestion className="size-5" />
          </span>
          <div>
            <h2 id="clarify-title" className="text-lg font-semibold">A couple of quick questions</h2>
            <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
              {pause.reason || 'The request is ambiguous.'} <span className="whitespace-nowrap">Round {pause.round} of {pause.max_rounds}.</span>
            </p>
          </div>
        </div>

        <div className="mt-6 space-y-6">
          {pause.questions.map((q, i) => (
            <fieldset key={q.id}>
              <legend className="text-sm font-medium text-slate-800 dark:text-slate-200">
                {i + 1}. {q.question}
              </legend>
              {q.why && <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{q.why}</p>}
              {q.options.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {q.options.map((opt) => {
                    const selected = answers[q.id] === opt
                    return (
                      <button
                        key={opt}
                        type="button"
                        onClick={() => set(q.id, opt)}
                        aria-pressed={selected}
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                          selected
                            ? 'border-brand-500 bg-brand-600 text-white'
                            : 'border-slate-200 text-slate-700 hover:border-brand-400 hover:bg-brand-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-brand-700/20'
                        }`}
                      >
                        {opt}
                      </button>
                    )
                  })}
                </div>
              )}
              <input
                autoFocus={i === 0}
                value={answers[q.id] ?? ''}
                onChange={(e) => set(q.id, e.target.value)}
                placeholder={q.options.length ? 'Pick an option or type your own answer' : 'Your answer'}
                aria-label={q.question}
                className="mt-2.5 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-sm focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-500/15 dark:border-slate-700 dark:bg-slate-950"
              />
            </fieldset>
          ))}
        </div>

        <div className="mt-7 flex items-center justify-between gap-3">
          <p className="text-xs text-slate-400">Not sure? Leave it blank and the agent will assume the most common option.</p>
          <Button type="submit" loading={submitting} icon={<Send className="size-4" />}>
            Continue
          </Button>
        </div>
      </form>
    </div>
  )
}
