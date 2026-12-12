/** Shared Recharts colours for light/dark mode. */
export interface ChartTheme {
  bar: string
  barMuted: string
  grid: string
  axis: string
  tooltipBg: string
  tooltipBorder: string
  text: string
  accent: string
}

export const chartTheme = (dark: boolean): ChartTheme =>
  dark
    ? { bar: '#818cf8', barMuted: '#4f46e5', grid: '#1e293b', axis: '#64748b', tooltipBg: '#0f172a', tooltipBorder: '#334155', text: '#e2e8f0', accent: '#f59e0b' }
    : { bar: '#4f46e5', barMuted: '#a5b4fc', grid: '#eef2f7', axis: '#94a3b8', tooltipBg: '#ffffff', tooltipBorder: '#e2e8f0', text: '#0f172a', accent: '#d97706' }

export const tooltipStyle = (t: ChartTheme) => ({
  contentStyle: { background: t.tooltipBg, border: `1px solid ${t.tooltipBorder}`, borderRadius: 12, fontSize: 12, color: t.text },
  labelStyle: { color: t.text, fontWeight: 600 },
  cursor: { fill: t.grid },
})
