/**
 * Per-browser user id for the backend's long-term memory (LangGraph Store namespace).
 * Without it every visitor of a public deployment would share the "default" user, so one
 * visitor's remembered currency would change everyone else's briefs.
 */
const KEY = 'talent-scout:user-id'

export function getUserId(): string {
  try {
    let id = localStorage.getItem(KEY)
    if (!id) {
      id = `web-${crypto.randomUUID()}`
      localStorage.setItem(KEY, id)
    }
    return id
  } catch {
    return 'web-anonymous' // storage blocked (private mode): memory is shared by such sessions only
  }
}
