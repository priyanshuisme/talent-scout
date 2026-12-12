import type { ReactNode } from 'react'

/** Shared input/select styling (8px radius, token border, primary focus ring). */
export const fieldClass =
  'h-10 w-full rounded-input border border-border bg-surface px-3 text-sm text-text shadow-card transition duration-150 placeholder:text-text-muted hover:border-border-strong focus:border-primary focus:outline-none focus:ring-4 focus:ring-primary-soft aria-[invalid=true]:border-danger aria-[invalid=true]:focus:ring-danger-soft'

export function Field({ label, hint, required, optional, error, children }: {
  label: ReactNode; hint?: ReactNode; required?: boolean; optional?: boolean; error?: ReactNode; children: ReactNode
}) {
  return (
    <label className="block">
      <span className="mb-1.5 flex items-center gap-1 text-sm font-medium text-text">
        {label}
        {required && <span className="text-danger" aria-hidden>*</span>}
        {optional && <span className="text-xs font-normal text-text-muted">optional</span>}
        {hint && <span className="text-xs font-normal text-text-muted">{hint}</span>}
      </span>
      {children}
      {error && <span className="mt-1 block text-xs text-danger">{error}</span>}
    </label>
  )
}
