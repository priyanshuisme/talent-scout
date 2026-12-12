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

/**
 * Whole-number percentage from COUNTS, rounded half-to-even on the exact fraction: the same rule
 * as backend/app/stats.py `pct`, so the dashboard and the brief text always show the same figure.
 * Integer arithmetic avoids float artefacts (0.605 * 100 = 60.49999… in one language, 60.5 in another).
 */
export function pctOf(numerator: number, denominator: number): string {
  if (!denominator) return '0%'
  const scaled = numerator * 100
  let q = Math.floor(scaled / denominator)
  const twiceRemainder = 2 * (scaled - q * denominator)
  if (twiceRemainder > denominator || (twiceRemainder === denominator && q % 2 === 1)) q += 1
  return `${q}%`
}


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
