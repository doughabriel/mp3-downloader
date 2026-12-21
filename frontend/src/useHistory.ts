import { useCallback, useSyncExternalStore } from 'react'

export interface HistoryItem {
  title: string
  cover: string | null
  downloaded_at: string // ISO date
  url: string
  job_id?: string
}

const KEY = 'mp3downloader.history'
const MAX = 30

// ---------------------------------------------------------------------------
// The history is a single shared store (module level) so that every hook
// call site — App (adding on download) and HistoryPanel (rendering + clear)
// — observes the same live state, persisted to localStorage. A plain
// per-instance useState would keep the panel empty until a full reload.
// ---------------------------------------------------------------------------

function read(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.slice(0, MAX)
  } catch {
    return []
  }
}

let cached: HistoryItem[] = []
let initialized = false
const listeners = new Set<() => void>()

function ensureInitialized(): void {
  if (initialized) return
  initialized = true
  try {
    cached = read()
  } catch {
    cached = []
  }
}

function persist(): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(cached))
  } catch {
    /* storage unavailable */
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => {
    listeners.delete(listener)
  }
}

function getSnapshot(): HistoryItem[] {
  ensureInitialized()
  return cached
}

function emit(): void {
  for (const listener of listeners) listener()
}

export function useHistory() {
  const items = useSyncExternalStore(subscribe, getSnapshot, getSnapshot)

  const add = useCallback((item: HistoryItem) => {
    ensureInitialized()
    cached = [item, ...cached].slice(0, MAX)
    persist()
    emit()
  }, [])

  const clear = useCallback(() => {
    ensureInitialized()
    cached = []
    try {
      localStorage.removeItem(KEY)
    } catch {
      /* storage unavailable */
    }
    emit()
  }, [])

  return { items, add, clear }
}
