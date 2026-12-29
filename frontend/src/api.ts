// ---------------------------------------------------------------------------
// Minimal API client. All calls target the backend on the configured port.
// In development the Vite server (5173) calls the FastAPI backend (8000);
// in production they are usually co-served.
// ---------------------------------------------------------------------------

import { getApiBase } from './apiBase'

export interface PlaylistItem {
  index: number
  video_id?: string | null
  title?: string | null
  channel?: string | null
  duration_seconds?: number | null
  thumbnail_url?: string | null
  url?: string | null
}

export interface YoutubeAlternative {
  index: number
  video_id?: string | null
  title?: string | null
  channel?: string | null
  duration_seconds?: number | null
  thumbnail_url?: string | null
  url?: string | null
}

export interface Preview {
  kind: string
  video_id?: string | null
  playlist_id?: string | null
  title?: string | null
  channel?: string | null
  duration_seconds?: number | null
  thumbnail_url?: string | null
  description?: string | null
  is_short?: boolean
  // Spotify-related fields
  is_spotify?: boolean
  source_url?: string | null
  youtube_alternatives?: YoutubeAlternative[] | null
  spotify_metadata?: string | null
  spotify_note?: string | null
  manual_input_required?: boolean
  /** False when the real playlist name couldn't be recovered (oEmbed/og blocked). */
  title_available?: boolean
  // Playlist-only fields
  playlist_title?: string | null
  playlist_count?: number | null
  playlist_items?: PlaylistItem[] | null
  // Spotify-specific fields for large playlists
  spotify_truncated?: boolean
  spotify_fallback_reason?: string | null
}

export interface ConvertResult {
  job_id: string
  filename: string
  title: string
  channel: string | null
  bitrate_kbps: string
  duration_seconds: number | null
  has_cover: boolean
  has_album: boolean
  cover_url: string | null
  url?: string | null
}

export interface TrackState {
  track_id: string
  video_id?: string | null
  index: number
  title?: string | null
  channel?: string | null
  duration_seconds?: number | null
  thumbnail_url?: string | null
  url?: string | null
  state: 'pending' | 'downloading' | 'converting' | 'done' | 'error'
  progress: number
  error_code?: string | null
  error_message?: string | null
  filename?: string | null
  has_cover?: boolean
}

export class ApiError extends Error {
  code: string
  constructor(code: string, message: string) {
    super(message)
    this.code = code
  }
}

async function post<T>(path: string, body: unknown, timeoutMs = 0): Promise<T> {
  const url = `${getApiBase()}${path}`
  const ctrl = timeoutMs ? new AbortController() : undefined
  const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null
  let res: Response
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: ctrl?.signal,
    })
  } catch (e) {
    if (ctrl?.signal.aborted) {
      throw new ApiError('timeout', `L'operazione non ha risposto entro ${Math.round(timeoutMs / 1000)}s. Riprova.`)
    }
    // Network error - backend likely not running
    throw new ApiError('network', `Errore di rete chiamando ${url}. Dettaglio: ${(e as Error).message}`)
  } finally {
    if (timer) clearTimeout(timer)
  }
  let data: unknown
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    const rawDetail = (data as { detail?: unknown })?.detail
    // FastAPI 422 validation errors return detail as an ARRAY of {loc,msg,type};
    // 4xx server errors return a plain string. Normalize both to a readable message.
    let msg: string
    if (Array.isArray(rawDetail)) {
      const first = rawDetail[0] as { msg?: string; loc?: (string | number)[] } | undefined
      const loc = first?.loc ? ` (${first.loc.join('.')})` : ''
      msg = `HTTP ${res.status}${loc}: ${first?.msg ?? 'Errore di validazione'}`
    } else {
      msg = (typeof rawDetail === 'string' && rawDetail) ? rawDetail : `HTTP ${res.status} chiamando ${url}`
    }
    // Segnala l'errore al backend per il logging (modalità desktop)
    try {
      await fetch(`${getApiBase()}/api/frontend/error`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url,
          method: 'POST',
          status: res.status,
          message: msg,
        }),
      })
    } catch (logErr) {
      // Non bloccare l'UI se il logging fallisce
      console.warn('Impossibile segnalare errore al backend: ' + (logErr as Error).message)
    }
    throw new ApiError('http_' + res.status, msg)
  }
  return data as T
}

export async function analyze(url: string): Promise<{ ok: true; preview: Preview } | { ok: false; error_code: string; error_message: string }> {
  // 90s abort: the backend caps analyze() at 60s, so this only fires on a
  // stuck backend and guarantees the UI never stays on "Analyzing" forever.
  return post('/api/analyze', { url }, 90_000)
}

export async function convert(
  url: string,
  bitrateKbps: string,
  cleanTitle: boolean,
  downloadDir?: string,
  youtubeVideoId?: string,
): Promise<{ ok: true; job_id: string } | { ok: false; error_code: string; error_message: string }> {
  return post('/api/convert', { url, bitrate_kbps: bitrateKbps, clean_title: cleanTitle, download_dir: downloadDir, youtube_video_id: youtubeVideoId })
}

export async function convertPlaylist(
  url: string,
  bitrateKbps: string,
  cleanTitle: boolean,
  trackIndexes: number[] | null,
): Promise<{ ok: true; job_id: string; tracks: number } | { ok: false; error_code: string; error_message: string }> {
  return post('/api/playlist/convert', {
    url,
    bitrate_kbps: bitrateKbps,
    clean_title: cleanTitle,
    track_indexes: trackIndexes,
  })
}

// Start a playlist job from user-pasted tracks (Spotify fallback).
// The backend parses the text, matches each track on YouTube, then queues the job.
export async function convertPlaylistManual(
  sourceUrl: string,
  bitrateKbps: string,
  cleanTitle: boolean,
  manualTracks: string,
  playlistTitle?: string,
): Promise<{ ok: true; job_id: string; tracks: number; preview: Preview } | { ok: false; error_code: string; error_message: string }> {
  return post('/api/playlist/convert-manual', {
    source_url: sourceUrl,
    playlist_title: playlistTitle,
    bitrate_kbps: bitrateKbps,
    clean_title: cleanTitle,
    manual_tracks: manualTracks,
  })
}

// Explicit frontend error log: always console.error, and push to the backend
// /api/frontend/error for the cmd log (best-effort if the fetch fails).
export async function reportFrontendError(context: string, detail: unknown): Promise<void> {
  console.error(`[frontend] ${context}:`, detail)
  try {
    await fetch(`${getApiBase()}/api/frontend/error`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        url: context,
        method: 'report',
        status: 'blocked',
        message: typeof detail === 'string' ? detail : JSON.stringify(detail).slice(0, 2000),
      }),
    })
  } catch (e) {
    console.error(`[frontend] could not report ${context} to backend:`, (e as Error).message)
  }
}

export function jobEventsUrl(jobId: string): string {
  return `${getApiBase()}/api/jobs/${jobId}/events`
}

export function downloadUrl(jobId: string): string {
  return `${getApiBase()}/api/download/${jobId}`
}

export function playlistZipUrl(jobId: string): string {
  return `${getApiBase()}/api/playlist/${jobId}/zip`
}

export async function retryFailedTracks(jobId: string): Promise<{ ok: boolean; retried: number }> {
  return post(`/api/playlist/${jobId}/retry`, {})
}

export function playlistTrackUrl(jobId: string, trackId: string): string {
  return `${getApiBase()}/api/playlist/${jobId}/track/${trackId}`
}
