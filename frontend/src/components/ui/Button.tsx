import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Loader2 } from 'lucide-react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-primary text-on-primary shadow-card hover:bg-primary-hover',
  secondary: 'border border-border bg-surface text-text shadow-card hover:border-border-strong hover:bg-surface-muted',
  ghost: 'text-text-muted hover:bg-primary-soft hover:text-primary-strong',
  danger: 'text-danger hover:bg-danger-soft',
}

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  icon?: ReactNode
  loading?: boolean
  size?: 'sm' | 'md' | 'icon'
}

/** Primary / secondary / ghost / danger buttons with a visible focus ring. */
export function Button({ variant = 'primary', icon, loading, size = 'md', className = '', children, disabled, ...rest }: ButtonProps) {
  const sizing = { sm: 'h-8 gap-1.5 px-3 text-xs', md: 'h-10 gap-2 px-4 text-sm', icon: 'size-9' }[size]
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`inline-flex shrink-0 items-center justify-center rounded-input font-medium transition duration-150 ease-out-soft focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary active:translate-y-px disabled:cursor-not-allowed disabled:opacity-50 [&_svg]:size-4 ${sizing} ${VARIANTS[variant]} ${className}`}
    >
      {loading ? <Loader2 className="animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  )
}
