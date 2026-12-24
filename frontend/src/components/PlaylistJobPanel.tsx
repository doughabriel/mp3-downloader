import { useEffect, useState } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import { formatError } from '../i18n/translations'
import {
  jobEventsUrl,
  playlistZipUrl,
  playlistTrackUrl,
  retryFailedTracks,
  type TrackState,
} from '../api'

interface Props {
  jobId: string
  playlistTitle: string
  onToast?: (msg: string) => void
  onComplete: (state: 'done' | 'error', title: string) => void
  /** Optional initial track list for manual fallback mode */
  initialTracks?: TrackState[]
  /** Whether to show the manual track input area */
  showManualInput: boolean
  onManualInputClose: () => void
  onTracksPasted: (tracks: TrackState[]) => void
}

// ---------------------------------------------------------------------------
// A running (or finished) playlist conversion. Subscribes to the SSE stream
// and keeps the live set of tracks + global progress. Per-track errors are
// shown on their own row; the job as a whole still finishes.
// ---------------------------------------------------------------------------

export function PlaylistJobPanel({ jobId, playlistTitle, onToast, onComplete }: Props) {
  const { t, lang } = useI18n()
  const [tracks, setTracks] = useState<Record<string, TrackState>>({})
  const [jobState, setJobState] = useState<'preparing' | 'running' | 'done' | 'error'>('preparing')
  const [error, setError] = useState<{ code: string; message: string } | null>(null)
  const [globalPercent, setGlobalPercent] = useState(0)
  const [trackFilter, setTrackFilter] = useState<'all' | 'completed' | 'in_progress' | 'error'>('all')
  const [retrying, setRetrying] = useState(false)
  const [subKey, setSubKey] = useState(0)

  useEffect(() => {
    const es = new EventSource(jobEventsUrl(jobId))
    let closed = false
    // Ogni run dell'effetto ha il proprio flag di "finito": un run obsoleto
    // (subKey cambiato nel frattempo) non può chiudere il run attuale.
    let isFinished = false
    const runSubKey = subKey
    let gatePassed = subKey === 0

    const onTrack = (ev: MessageEvent) => {
      const data = JSON.parse(ev.data) as TrackState
      setTracks((prev) => ({ ...prev, [data.track_id]: data }))
    }

    es.addEventListener('track', onTrack)
    es.addEventListener('progress', (ev) => {
      const { percent } = JSON.parse((ev as MessageEvent).data) as { percent: number }
      setGlobalPercent(percent)
    })
    es.addEventListener('retry_start', () => {
      gatePassed = true
      setJobState('running')
    })
    es.addEventListener('state', (ev) => {
      const { state } = JSON.parse((ev as MessageEvent).data) as { state: string }
      setJobState(state as typeof jobState)
      if (gatePassed && runSubKey === subKey && !isFinished && state === 'done') finish('done')
      if (gatePassed && runSubKey === subKey && !isFinished && state === 'error') finish('error')
    })
    es.addEventListener('done', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data)
      if (data.error) setError({ code: data.error.code, message: data.error.message })
      if (gatePassed && runSubKey === subKey && !isFinished) finish('done')
    })
    es.addEventListener('error', (ev) => {
      const data = (ev as MessageEvent).data
      if (data) {
        const parsed = JSON.parse(data) as { code?: string; message?: string }
        if (parsed.code && parsed.code !== 'error') {
          setError({ code: parsed.code, message: parsed.message ?? parsed.code })
        }
        if (gatePassed && runSubKey === subKey && !isFinished) finish('error')
      } else if (es.readyState === EventSource.CLOSED && runSubKey === subKey && !isFinished) {
        finish('error')
      }
    })

    function finish(finalState: 'done' | 'error') {
      if (isFinished || closed || runSubKey !== subKey) return
      isFinished = true
      setJobState((cur) => (cur === 'preparing' || cur === 'running' ? finalState : cur))
      es.close()
      onComplete(finalState, playlistTitle)
    }

    return () => {
      closed = true
      es.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId, subKey])

  const list = Object.values(tracks).sort((a, b) => a.index - b.index)
  const total = list.length
  const completed = list.filter((tr) => tr.state === 'done').length
  const failed = list.filter((tr) => tr.state === 'error').length
  const inProgress = total - completed - failed
  const shown = trackFilter === 'error'
    ? list.filter((tr) => tr.state === 'error')
    : trackFilter === 'completed'
    ? list.filter((tr) => tr.state === 'done')
    : trackFilter === 'in_progress'
    ? list.filter((tr) => tr.state === 'pending' || tr.state === 'downloading' || tr.state === 'converting')
    : list

  const doRetry = async () => {
    if (retrying) return
    setRetrying(true)
    try {
      const result = await retryFailedTracks(jobId)
      setTrackFilter('all')
      setJobState('running')
      setError(null)
      setGlobalPercent(0)
      setSubKey((k) => k + 1) // resubscribe: the stream replays history + new events
      onToast?.(t('retry_started', { n: result.retried }))
    } catch (err) {
      // Error will be caught by SSE and shown in panel
    } finally {
      setRetrying(false)
    }
  }

  const zipReady = jobState === 'done' && completed > 0
  const allFailed = jobState === 'error' && failed === total && total > 0

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="truncate text-sm font-semibold text-slate-300">
          {playlistTitle}
        </h2>
        <span
          className={`rounded-full px-2 py-0.5 text-xs ${
            jobState === 'done'
              ? 'bg-green-900/50 text-green-300'
              : jobState === 'error'
                ? 'bg-red-900/50 text-red-300'
                : 'bg-blue-900/50 text-blue-300'
          }`}
        >
          {jobState === 'done'
            ? t('completed')
            : jobState === 'error'
              ? t('failed')
              : t('processing')}
        </span>
      </div>

      {/* global progress */}
      <div className="mb-3">
        <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
          <span>{t('global_progress')}</span>
          <span className="tabular-nums">{globalPercent}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-slate-700">
          <div
            className="h-full rounded-full bg-blue-500 transition-all duration-300"
            style={{ width: `${globalPercent}%` }}
          />
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-400">
          <button
            type="button"
            onClick={() => setTrackFilter('all')}
            className={`rounded-md px-2 py-0.5 font-medium transition ${
              trackFilter === 'all'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:bg-slate-700 hover:text-slate-200'
            }`}
          >
            {t('all')}: <b className="tabular-nums text-slate-200">{total}</b>
          </button>
          <button
            type="button"
            onClick={() => setTrackFilter('completed')}
            className={`rounded-md px-2 py-0.5 font-medium transition ${
              trackFilter === 'completed'
                ? 'bg-green-600 text-white'
                : 'text-slate-400 hover:bg-slate-700 hover:text-slate-200'
            }`}
          >
            {t('completed')}: <b className="tabular-nums text-green-300">{completed}</b>
          </button>
          <button
            type="button"
            onClick={() => setTrackFilter('in_progress')}
            className={`rounded-md px-2 py-0.5 font-medium transition ${
              trackFilter === 'in_progress'
                ? 'bg-blue-600 text-white'
                : 'text-slate-400 hover:bg-slate-700 hover:text-slate-200'
            }`}
          >
            {t('processing')}: <b className="tabular-nums text-slate-200">{inProgress}</b>
          </button>
          <button
            type="button"
            disabled={failed === 0}
            onClick={() => setTrackFilter('error')}
            className={`rounded-md px-2 py-0.5 font-medium transition ${
              trackFilter === 'error'
                ? 'bg-red-600 text-white'
                : failed > 0
                  ? 'text-red-300 hover:bg-red-900/40 hover:text-red-200'
                  : 'text-slate-500'
            } disabled:cursor-not-allowed disabled:opacity-50`}
          >
            {t('failed')}: <b className="tabular-nums text-red-300">{failed}</b>
          </button>
          {failed > 0 && (
            <button
              type="button"
              onClick={doRetry}
              disabled={retrying || jobState === 'running'}
              className="ml-auto rounded-md bg-amber-600 px-2.5 py-0.5 font-semibold text-white transition hover:bg-amber-500 disabled:opacity-50"
            >
              {retrying ? '…' : t('retry_errors')}
            </button>
          )}
        </div>
      </div>

      {allFailed && (
        <p className="mb-2 rounded-md bg-red-900/40 px-3 py-2 text-sm text-red-300">
          {t('err_all_failed')}
        </p>
      )}
      {jobState === 'error' && !allFailed && error && (
        <p className="mb-2 rounded-md bg-red-900/40 px-3 py-2 text-sm text-red-300">
          {formatError(lang, error.code, error.message)}
        </p>
      )}

      {/* per-track rows */}
      <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
        {shown.length === 0 ? (
          <li className="px-1 py-2 text-xs text-slate-500">
            {trackFilter === 'error' ? t('no_errors') : t('no_tracks')}
          </li>
        ) : (
          shown.map((tr) => (
          <li
            key={tr.track_id}
            className={`flex items-center gap-3 rounded-lg border px-2 py-1.5 ${
              tr.state === 'error'
                ? 'border-red-900/60 bg-red-950/20'
                : tr.state === 'done'
                  ? 'border-slate-700 bg-slate-900/40'
                  : 'border-slate-700 bg-slate-900/40'
            }`}
          >
            <span className="w-6 flex-shrink-0 text-right text-xs tabular-nums text-slate-500">
              {tr.index}
            </span>
            {tr.thumbnail_url && (
              <img
                src={tr.thumbnail_url}
                alt=""
                loading="lazy"
                className="h-9 w-14 flex-shrink-0 rounded object-cover"
              />
            )}
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm">{tr.title || '—'}</p>
              {tr.state === 'error' ? (
                <p className="truncate text-xs text-red-400" title={tr.error_message ?? undefined}>
                  {formatError(lang, tr.error_code, tr.error_message)}
                </p>
              ) : (
                <StateBadge state={tr.state} t={t} />
              )}
              {tr.state === 'downloading' && tr.progress > 0 && (
                <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-slate-700">
                  <div
                    className="h-full bg-blue-500"
                    style={{ width: `${tr.progress}%` }}
                  />
                </div>
              )}
            </div>
            {tr.state === 'done' && tr.filename && (
              <a
                href={playlistTrackUrl(jobId, tr.track_id)}
                className="rounded-md bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-500"
              >
                {t('download_single')}
              </a>
            )}
          </li>
        ))
        )}
      </ul>

      {/* ZIP download (primary, recommended) */}
      {zipReady && (
        <a
          href={playlistZipUrl(jobId)}
          onClick={() => {
            const done = list.filter((tr) => tr.state === 'done').length
            const excluded = list.filter((tr) => tr.state === 'error').length
            onToast?.(t('download_zip_confirm', { name: playlistTitle, completed: done, excluded }))
          }}
          className="mt-3 block w-full rounded-lg bg-blue-600 px-4 py-2.5 text-center text-sm font-semibold text-white hover:bg-blue-500"
        >
          {t('download_zip')}
        </a>
      )}
      {zipReady && (
        <p className="mt-1 text-center text-xs text-slate-500">{t('download_zip_hint')}</p>
      )}
    </section>
  )
}

function StateBadge({
  state,
  t,
}: {
  state: TrackState['state']
  t: (k: string) => string
}) {
  const map: Record<TrackState['state'], [string, string]> = {
    pending: [t('state_pending'), 'bg-slate-700 text-slate-300'],
    downloading: [t('state_downloading'), 'bg-blue-900/50 text-blue-300'],
    converting: [t('state_converting'), 'bg-amber-900/50 text-amber-300'],
    done: [t('state_done'), 'bg-green-900/50 text-green-300'],
    error: [t('state_error'), 'bg-red-900/50 text-red-300'],
  }
  const [label, cls] = map[state]
  return (
    <span className={`mt-0.5 inline-block rounded px-1.5 py-0.5 text-xs ${cls}`}>
      {label}
    </span>
  )
}
