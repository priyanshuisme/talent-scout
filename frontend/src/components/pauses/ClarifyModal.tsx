import { useState, type FormEvent } from 'react'
import { Ban, MessageCircleQuestion, Send } from 'lucide-react'
import { Button } from '../ui/Button'
import { fieldClass } from '../ui/Field'
import { Modal, ModalFooter, ModalHeader } from '../ui/Modal'
import type { ClarifyPause } from '../../lib/types'

interface ClarifyModalProps {
  pause: ClarifyPause
  submitting: boolean
  onSubmit: (answers: Record<string, string>) => void
  /** Stop the run instead of answering (the backend routes the graph to END). */
  onCancel: () => void
}

/** PAUSE #1. Shows the agent's 1-3 questions; submitting resumes the run on the same thread.
 * Empty answers are allowed: the agent treats them as vague and, after 2 rounds, proceeds with
 * stated assumptions. */
export function ClarifyModal({ pause, submitting, onSubmit, onCancel }: ClarifyModalProps) {
  // Fresh state per pause: the parent renders this with key={round}, so no reset effect is needed.
  const [answers, setAnswers] = useState<Record<string, string>>({})

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onSubmit(Object.fromEntries(pause.questions.map((q) => [q.id, (answers[q.id] ?? '').trim()])))
  }
  const set = (id: string, value: string) => setAnswers((a) => ({ ...a, [id]: value }))

  return (
    <Modal labelledBy="clarify-title">
      <form onSubmit={submit}>
        <ModalHeader id="clarify-title" icon={<MessageCircleQuestion />} tone="warning" title="A couple of quick questions">
          {pause.reason || 'The request is ambiguous.'} <span className="whitespace-nowrap">Round {pause.round} of {pause.max_rounds}.</span>
        </ModalHeader>

        <div className="space-y-6 p-5 sm:p-6">
          {pause.questions.map((q, i) => (
            <fieldset key={q.id}>
              <legend className="text-sm font-medium text-text">
                {i + 1}. {q.question}
              </legend>
              {q.why && <p className="mt-0.5 text-xs text-text-muted">{q.why}</p>}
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
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition duration-150 ${
                          selected
                            ? 'border-primary bg-primary text-on-primary shadow-card'
                            : 'border-border bg-surface text-text hover:border-primary hover:bg-primary-soft hover:text-primary-strong'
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
                className={`mt-2.5 ${fieldClass}`}
              />
            </fieldset>
          ))}
        </div>

        <ModalFooter note="Not sure? Leave it blank and the agent will assume the most common option.">
          <Button type="button" variant="ghost" onClick={onCancel} disabled={submitting} icon={<Ban />}>
            Cancel run
          </Button>
          <Button type="submit" loading={submitting} icon={<Send />}>
            Continue
          </Button>
        </ModalFooter>
      </form>
    </Modal>
  )
}
