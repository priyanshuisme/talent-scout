/**
 * Polls /health and /budget so the header can show the data mode, the live-call budget and
 * "API offline".
 *
 * Cold starts: a free Render instance sleeps after ~15 min idle and takes ~30-60 s to answer the
 * first request. While that happens we report `waking` (not "offline"): a health check that is
 * slower than WAKE_HINT_AFTER_MS, or failures during the first WAKE_WINDOW_MS, are retried every
 * WAKE_RETRY_MS. Only after the window do we say offline. A local API (localhost) never sleeps, so
 * there a failure means "offline" straight away.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { API_URL, api } from '../lib/api'
import type { Budget, Health } from '../lib/types'

const POLL_MS = 30_000
const WAKE_HINT_AFTER_MS = 2_500 // an awake API answers /health well within this
const WAKE_RETRY_MS = 5_000
const WAKE_WINDOW_MS = 90_000 // free instances take ~30-60 s to start
const CAN_SLEEP = !/\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(API_URL)

export function useBackendStatus() {
  const [health, setHealth] = useState<Health | null>(null)
  const [budget, setBudget] = useState<Budget | null>(null)
  const [online, setOnline] = useState<boolean | null>(null) // null = still checking / waking
  const [waking, setWaking] = useState(false)
  const failingSince = useRef<number | null>(null)
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const refresh = useCallback(async function check(): Promise<void> {
    const slowTimer = CAN_SLEEP ? setTimeout(() => setWaking(true), WAKE_HINT_AFTER_MS) : null
    try {
      const [h, b] = await Promise.all([api.health(), api.budget()])
      setHealth(h)
      setBudget(b)
      setOnline(true)
      setWaking(false)
      failingSince.current = null
    } catch {
      failingSince.current ??= Date.now()
      if (CAN_SLEEP && Date.now() - failingSince.current < WAKE_WINDOW_MS) {
        setOnline(null)
        setWaking(true)
        if (retryTimer.current) clearTimeout(retryTimer.current)
        retryTimer.current = setTimeout(() => void check(), WAKE_RETRY_MS)
      } else {
        setOnline(false)
        setWaking(false)
      }
    } finally {
      if (slowTimer) clearTimeout(slowTimer)
    }
  }, [])

  useEffect(() => {
    // refresh() is async: its setState calls happen after the fetch resolves, not synchronously.
    // eslint-disable-next-line react/set-state-in-effect
    void refresh()
    const id = setInterval(refresh, POLL_MS)
    return () => {
      clearInterval(id)
      if (retryTimer.current) clearTimeout(retryTimer.current)
    }
  }, [refresh])

  return { health, budget, online, waking: waking && online !== true, refresh }
}
