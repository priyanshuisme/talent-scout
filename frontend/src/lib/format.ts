/** Display helpers. Money formatting mirrors backend/app/salary.py `format_money` so the UI and the
 * Markdown brief show identical figures (₹ in lakh/crore, others in thousands). */

const SYMBOL: Record<string, string> = { USD: '$', GBP: '£', EUR: '€', INR: '₹' }

export function formatMoney(amount: number | null | undefined, currency: string): string {
  if (amount == null || Number.isNaN(amount)) return '—'
  if (currency === 'INR') {
    if (amount >= 1e7) return `₹${(amount / 1e7).toFixed(2)} Cr`
    return `₹${(amount / 1e5).toFixed(1)} L`
  }
  const symbol = SYMBOL[currency] ?? `${currency} `
  if (amount >= 1000) return `${symbol}${Math.round(amount / 1000).toLocaleString()}k`
  return `${symbol}${amount.toFixed(2)}`
}

/** Compact axis label: ₹8L, $120k. */
export function formatMoneyShort(amount: number, currency: string): string {
  if (currency === 'INR') return amount >= 1e7 ? `₹${(amount / 1e7).toFixed(1)}Cr` : `₹${Math.round(amount / 1e5)}L`
  const symbol = SYMBOL[currency] ?? ''
  return amount >= 1000 ? `${symbol}${Math.round(amount / 1000)}k` : `${symbol}${Math.round(amount)}`
}

export const pct = (share: number | null | undefined, digits = 0) =>
  share == null ? '—' : `${(share * 100).toFixed(digits)}%`

export function timeAgo(iso: string | number): string {
  const t = typeof iso === 'number' ? iso * 1000 : Date.parse(iso)
  const s = Math.max(0, (Date.now() - t) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export const clockTime = (ts: number) =>
  new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })

export const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
