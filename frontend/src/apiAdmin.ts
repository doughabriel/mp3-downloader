// Phase 4 admin API client.

import { getApiBase } from './apiBase'

export async function adminStatus(): Promise<{
  admin_enabled: boolean
  configured: boolean
  mode: string
  cookies_enabled: boolean
  cookies_summary: string
}> {
  const res = await fetch(`${getApiBase()}/api/admin/status`)
  return res.json()
}

export async function adminLogin(pin: string): Promise<{ ok: boolean; token: string | null; error_code?: string }> {
  const res = await fetch(`${getApiBase()}/api/admin/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ pin }),
  })
  return res.json()
}

export async function ytdlpStatus(token: string): Promise<{
  version: string
  auto_update: boolean
  check_hours: number
  due_for_check: boolean
}> {
  const res = await fetch(`${getApiBase()}/api/admin/ytdlp/status`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  return res.json()
}

export async function ytdlpUpdate(token: string): Promise<{
  ok: boolean
  previous_version: string
  current_version: string
  detail: string
}> {
  const res = await fetch(`${getApiBase()}/api/admin/ytdlp/update`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  })
  return res.json()
}

export async function fetchLogs(
  token: string,
  lines = 400,
  query = '',
): Promise<{ ok: boolean; lines: string[]; error_code?: string }> {
  const q = query ? `?lines=${lines}&q=${encodeURIComponent(query)}` : `?lines=${lines}`
  const res = await fetch(`${getApiBase()}/api/admin/logs${q}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  return res.json()
}
