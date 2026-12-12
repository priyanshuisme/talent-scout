import type { ReactNode } from 'react'

/** Centered dialog over a soft blurred backdrop (used by both pauses). */
export function Modal({ labelledBy, size = 'md', children }: { labelledBy: string; size?: 'md' | 'lg'; children: ReactNode }) {
  return (
    <div
      // m-0: parents use space-y-*, whose margin would otherwise shrink this fixed overlay.
      className="fixed inset-0 z-40 m-0 grid place-items-center overflow-y-auto bg-overlay p-4 backdrop-blur-sm animate-fade-in sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-labelledby={labelledBy}
    >
      <div className={`w-full ${size === 'lg' ? 'max-w-3xl' : 'max-w-xl'} animate-fade-in rounded-card border border-border bg-surface shadow-overlay`}>
        {children}
      </div>
    </div>
  )
}

export function ModalHeader({ id, icon, tone = 'primary', title, children }: {
  id: string; icon: ReactNode; tone?: 'primary' | 'warning'; title: string; children?: ReactNode
}) {
  return (
    <div className="flex items-start gap-3 border-b border-border p-5 sm:p-6">
      <span className={`grid size-10 shrink-0 place-items-center rounded-input [&_svg]:size-5 ${tone === 'warning' ? 'bg-warning-soft text-warning' : 'bg-primary-soft text-primary-strong'}`}>
        {icon}
      </span>
      <div className="min-w-0">
        <h2 id={id} className="text-lg font-semibold leading-snug text-text">{title}</h2>
        {children && <div className="mt-0.5 text-sm text-text-muted">{children}</div>}
      </div>
    </div>
  )
}

export function ModalFooter({ note, children }: { note?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-col-reverse gap-3 border-t border-border bg-surface-muted px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6 rounded-b-card">
      <p className="text-xs text-text-muted">{note}</p>
      <div className="flex flex-wrap justify-end gap-2">{children}</div>
    </div>
  )
}
