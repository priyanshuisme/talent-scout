import type { HTMLAttributes, ReactNode } from 'react'

interface CardProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  title?: ReactNode
  subtitle?: ReactNode
  action?: ReactNode
  /** Gentle hover lift for clickable / scannable cards. */
  interactive?: boolean
  /** Semantic emphasis ring, e.g. the paused plan card. */
  tone?: 'default' | 'warning'
  padding?: 'md' | 'lg'
  as?: 'section' | 'article' | 'div'
}

/** The one surface style: white card, subtle border, soft layered shadow, 12px radius. */
export function Card({
  title, subtitle, action, interactive, tone = 'default', padding = 'lg', as: Tag = 'section', className = '', children, ...rest
}: CardProps) {
  const toneCls = tone === 'warning' ? 'border-warning-border ring-4 ring-warning-soft' : 'border-border'
  return (
    <Tag
      {...rest}
      className={`animate-fade-in rounded-card border bg-surface shadow-card transition duration-200 ease-out-soft ${toneCls} ${
        interactive ? 'hover:-translate-y-0.5 hover:shadow-raised' : ''
      } ${padding === 'lg' ? 'p-5 sm:p-6' : 'p-4'} ${className}`}
    >
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h3 className="text-sm font-semibold text-text">{title}</h3>}
            {subtitle && <p className="mt-0.5 text-xs text-text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </Tag>
  )
}
