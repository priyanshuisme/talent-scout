/** Light / dark theme, persisted; defaults to the OS preference.
 * The `dark` class is applied synchronously (not in an effect) so components that read CSS
 * variables during render (the charts) already see the new theme's values. */
import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'
const KEY = 'talent-scout:theme'

const apply = (theme: Theme) => document.documentElement.classList.toggle('dark', theme === 'dark')

const initial = (): Theme => {
  const saved = localStorage.getItem(KEY)
  const theme: Theme =
    saved === 'light' || saved === 'dark' ? saved : window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  apply(theme)
  return theme
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(initial)
  useEffect(() => {
    localStorage.setItem(KEY, theme)
  }, [theme])
  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    apply(next)
    setTheme(next)
  }
  return { theme, toggle }
}
