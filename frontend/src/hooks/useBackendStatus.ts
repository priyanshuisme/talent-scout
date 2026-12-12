/** Polls /health and /budget so the header can show "API offline" and the live-call budget. */
import { useCallback, useEffect, useState } from 'react'
import { api } from '../lib/api'
import type { Budget, Health } from '../lib/types'

const POLL_MS = 30_000

export function useBackendStatus() {
  const [health, setHealth] = useState<Health | null>(null)
  const [budget, setBudget] = useState<Budget | null>(null)
  const [online, setOnline] = useState<boolean | null>(null) // null = still checking

  const refresh = useCallback(async () => {
    try {
      const [h, b] = await Promise.all([api.health(), api.budget()])
      setHealth(h)
      setBudget(b)
      setOnline(true)
    } catch {
      setOnline(false)
    }
  }, [])

  useEffect(() => {
    // refresh() is async: its setState calls happen after the fetch resolves, not synchronously.
    // eslint-disable-next-line react/set-state-in-effect
    void refresh()
    const id = setInterval(refresh, POLL_MS)
    return () => clearInterval(id)
  }, [refresh])

  return { health, budget, online, refresh }
}
