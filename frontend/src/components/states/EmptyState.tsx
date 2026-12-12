import { BarChart3 } from 'lucide-react'
import type { ReactNode } from 'react'

export function EmptyChart({ message }: { message: string }) {
  return (
    <div className="grid h-48 place-items-center rounded-xl border border-dashed border-slate-200 text-center dark:border-slate-800">
      <div className="max-w-xs px-4">
        <BarChart3 className="mx-auto size-6 text-slate-300 dark:text-slate-600" />
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{message}</p>
      </div>
    </div>
  )
}

export function EmptyState({ icon, title, children, action }: { icon: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mx-auto max-w-md animate-fade-in rounded-2xl border border-dashed border-slate-300 bg-white/60 p-8 text-center dark:border-slate-700 dark:bg-slate-900/60">
      <div className="mx-auto grid size-12 place-items-center rounded-2xl bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 [&_svg]:size-6">{icon}</div>
      <h3 className="mt-4 font-semibold">{title}</h3>
      {children && <div className="mt-2 text-sm text-slate-600 dark:text-slate-400">{children}</div>}
      {action && <div className="mt-5 flex justify-center gap-2">{action}</div>}
    </div>
  )
}
