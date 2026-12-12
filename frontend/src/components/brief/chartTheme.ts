/**
 * Chart colours come from the design tokens in src/index.css (no hex values here).
 * Recharts needs concrete colour strings, so we read the CSS variables at render time;
 * `dark` is a dependency so values refresh when the theme toggles.
 *
 * One colour per metric across all charts (series order chart-1..6 in index.css):
 *   salary -> chart-1 (indigo) · skills -> chart-2 (teal) · recency -> chart-3 (amber) · employers -> chart-4 (sky)
 * Colour is never the only cue: bars carry direct value labels and reference lines differ by
 * dash pattern + text label, so charts stay readable for colour-blind users and in greyscale.
 */
import { useMemo } from 'react'

export type Metric = 'salary' | 'skills' | 'recency' | 'employers'
const METRIC_SERIES: Record<Metric, number> = { salary: 1, skills: 2, recency: 3, employers: 4 }

export interface ChartTheme {
  series: string // the metric's colour
  median: string // reference line for the median (chart-5)
  grid: string
  axis: string
  text: string
  surface: string
  border: string
}

const read = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim()

export function useChartTheme(metric: Metric, dark: boolean): ChartTheme {
  return useMemo(
    () => ({
      series: read(`--chart-${METRIC_SERIES[metric]}`),
      median: read('--chart-5'),
      grid: read('--chart-grid'),
      axis: read('--text-muted'),
      text: read('--text'),
      surface: read('--surface'),
      border: read('--border'),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [metric, dark],
  )
}

export const tooltipStyle = (t: ChartTheme) => ({
  contentStyle: {
    background: t.surface,
    border: `1px solid ${t.border}`,
    borderRadius: 8,
    fontSize: 12,
    color: t.text,
    boxShadow: 'var(--elevation-raised)',
  },
  labelStyle: { color: t.text, fontWeight: 600 },
  itemStyle: { color: t.text },
  cursor: { fill: t.grid },
})

export const axisTick = (t: ChartTheme) => ({ fontSize: 11, fill: t.axis })
