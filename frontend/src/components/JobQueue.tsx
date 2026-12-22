import { useEffect, useRef, useState } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import { formatError } from '../i18n/translations'
import { jobEventsUrl } from '../api'

export type JobMeta = {
  job_id: string
  title: string
  url: string
  bitrate: string
  clean_title: boolean
  selected_youtube_video_id: string | null
  thumbnail_url?: string | null
}

export type JobState = 'pending' | 'downloading' | 'converting' | 'done' | 'error' | 'retrying'

export interface JobFinishedInfo {
  job_id: string
  title: string
  url: string
  state: JobState
  result?: {
    filename: string
    title: string | null
    cover_url: string | null
    download_dir?: string
  }
  error?: {
    code: string
    message: string
  }
}

interface Props {
  jobs: JobMeta[]
  onJobFinished: (info: JobFinishedInfo) => void
  onDownloadRequested?: (jobId: string, filename: string, downloadDir?: string) => void
  // Filter state from parent
  filterState?: 'all' | 'error'
  // Current job states for filtering
  jobStates?: Record<string, JobState>
  // Ask the parent to switch the queue filter / re-launch an errored job
  onFilterChange?: (f: 'all' | 'error') => void
  onRetryJob?: (job: JobMeta) => void
}

/**
 * Live single-video job queue. Each row subscribes to the job's SSE stream
 * (replays from the start on reconnect, so the state always converges) and
 * reports terminal results back to the parent exactly once.
 */
export function JobQueue({
  jobs,
  onJobFinished,
  onDownloadRequested,
  filterState,
  jobStates,
  onFilterChange,
  onRetryJob,
}: Props) {
  const { t } = useI18n()

  // Filter jobs based on filterState
  const filteredJobs = filterState === 'error'
    ? jobs.filter((job) => jobStates?.[job.job_id] === 'error')
    : jobs

  // Count jobs by state for the summary bar
  const counts = jobs.reduce(
    (acc, job) => {
      const state = jobStates?.[job.job_id] || 'pending' // assume pending if not tracked
      if (state === 'done') acc.done += 1
      else if (state === 'error') acc.error += 1
      else if (state === 'downloading') acc.downloading += 1
      else if (state === 'converting') acc.converting += 1
      else if (state === 'pending') acc.pending += 1
      return acc
    },
    { total: jobs.length, done: 0, error: 0, pending: 0, downloading: 0, converting: 0 }
  )

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <div className="mb-3 flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
          <span>
            {t('total')}: <b className="text-slate-200">{counts.total}</b>
          </span>
          <span>
            {t('completed')}: <b className="text-green-300">{counts.done}</b>
          </span>
          <span>
            {t('processing')}: <b className="text-blue-300">{counts.downloading + counts.converting}</b>
          </span>
          <span>
            {t('waiting')}: <b className="text-slate-200">{counts.pending}</b>
          </span>
          <button
            type="button"
            onClick={() => onFilterChange?.(filterState === 'error' ? 'all' : 'error')}
            className={`cursor-pointer rounded-md px-2 py-0.5 font-medium transition ${
              filterState === 'error' ? 'bg-red-600 text-white' : 'hover:bg-slate-700'
            }`}
          >
            {t('failed')}: <b className="tabular-nums text-red-300">{counts.error}</b>
          </button>
        </div>

        {counts.error > 0 && (
          <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onFilterChange?.('error')}
            className="rounded-md border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700"
          >
            {t('show_errors')}
          </button>
          <button
            type="button"
            onClick={() => {
              // Re-launch only the errored jobs (always, regardless of filter)
              filteredJobs.forEach((job) => onRetryJob?.(job))
            }}
            className="rounded-md bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
          >
            {t('retry_errors')}
          </button>
          </div>
        )}

        {filterState === 'error' && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                // Notify parent to change filter
                onJobFinished({
                  job_id: 'filter_change',
                  title: 'Filter change',
                  url: '',
                  state: 'pending',
                  result: undefined,
                  error: undefined,
                })
              }}
              className="rounded-md border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700"
            >
              {t('show_all')}
            </button>
          </div>
        )}
      </div>

      <h2 className="mb-3 text-sm font-semibold text-slate-300">{t('queue')}</h2>
      {filteredJobs.length === 0 ? (
        <p className="text-sm text-slate-500">{filterState === 'error' ? t('no_errors') : t('queue_empty')}</p>
      ) : (
        <ul className="space-y-2">
          {filteredJobs.map((job) => (
            <JobRow key={job.job_id} meta={job} onFinished={onJobFinished} onDownloadRequested={onDownloadRequested} onRetry={onRetryJob} />
          ))}
        </ul>
      )}
    </section>
  )
}

type JobResult = { filename: string; title: string | null; cover_url: string | null; download_dir?: string }
type JobError = { code: string; message: string }

interface JobRowProps {
  meta: JobMeta
  onFinished: (info: JobFinishedInfo) => void
  onDownloadRequested?: (jobId: string, filename: string, downloadDir?: string) => void
  onRetry?: (job: JobMeta) => void
}

function JobRow({ meta, onFinished, onDownloadRequested, onRetry }: JobRowProps) {
  const { t, lang } = useI18n()
  const [state, setState] = useState<JobState>('pending')
  const [progress, setProgress] = useState(0)
  const [result, setResult] = useState<JobResult | null>(null)
  const [error, setError] = useState<JobError | null>(null)
  const [internalResult, setInternalResult] = useState<{
    download_dir?: string
  }>({})

  const finishedRef = useRef(false)
  const onFinishedRef = useRef(onFinished)
  const onDownloadRef = useRef(onDownloadRequested)
  onFinishedRef.current = onFinished
  onDownloadRef.current = onDownloadRequested
  const tRef = useRef(t)
  tRef.current = t

  useEffect(() => {
    const es = new EventSource(jobEventsUrl(meta.job_id))

    const finish = (s: JobState, r: JobResult | null, e: JobError | null, extra?: { download_dir?: string }) => {
      if (finishedRef.current) return
      finishedRef.current = true
      setState(s)
      if (r) {
        setResult(r)
        setInternalResult(extra ?? {})
      }
      if (e) setError(e)
      onFinishedRef.current({
        job_id: meta.job_id,
        title: meta.title,
        url: meta.url,
        state: s,
        result: r ? { ...r, download_dir: r.download_dir || extra?.download_dir } : undefined,
        error: e ?? undefined,
      })
      es.close()
    }

    es.addEventListener('state', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data) as { state: string }
      if (data.state === 'downloading' || data.state === 'converting') {
        setState(data.state as JobState)
      }
    })
    es.addEventListener('progress', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data) as { percent: number }
      setProgress(data.percent)
    })
    es.addEventListener('done', (ev) => {
      const data = JSON.parse((ev as MessageEvent).data) as Record<string, unknown>
      finish('done', {
        filename: typeof data.filename === 'string' ? data.filename : '',
        title: (data.title as string | null) ?? meta.title,
        cover_url: (data.cover_url as string | null) ?? null,
        download_dir: typeof data.download_dir === 'string' ? data.download_dir : undefined,
      }, null, typeof data.download_dir === 'string' ? { download_dir: data.download_dir as string } : {})
    })
    es.addEventListener('error', (ev) => {
      if (finishedRef.current) return
      const raw = (ev as MessageEvent).data
      if (typeof raw === 'string' && raw) {
        // Server-sent error event (JSON payload: { code, message })
        const data = JSON.parse(raw) as { code?: string; message?: string }
        finish('error', null, { code: data.code ?? 'unknown', message: data.message ?? data.code ?? '' })
      } else if (es.readyState === EventSource.CLOSED) {
        // Native connection failure (backend unreachable)
        finish('error', null, { code: 'network', message: tRef.current('err_network_backend') })
      }
    })

    return () => {
      es.close()
    }
  }, [meta.job_id])

  // Handle download click - show toast and trigger actual download
  const handleDownloadClick = () => {
    if (result?.filename && onDownloadRequested) {
      onDownloadRequested(meta.job_id, result.filename, result.download_dir || internalResult.download_dir)
    }
  }

  const coverSrc = result?.cover_url || meta.thumbnail_url || undefined
  return (
    <li className="rounded-lg border border-slate-700 bg-slate-900/40 px-3 py-2">
      <div className="flex items-center gap-3">
        {coverSrc ? (
          <img src={coverSrc} alt="" className="h-10 w-10 flex-shrink-0 rounded object-cover" />
        ) : (
          <div className="h-10 w-10 flex-shrink-0 rounded bg-slate-700" />
        )}
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm">{result?.title || meta.title}</p>
          {state === 'error' && error ? (
            <div className="flex items-center justify-between gap-2">
              <p className="truncate text-xs text-red-400" title={error.message}>
                {formatError(lang, error.code, error.message)}
              </p>
              {onRetry && (
                <button
                  type="button"
                  onClick={() => onRetry(meta)}
                  className="flex-shrink-0 rounded-md bg-amber-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-amber-500"
                >
                  {t('retry')}
                </button>
              )}
            </div>
          ) : (
            <StateBadge state={state} />
          )}
          {state === 'done' && result?.filename && (
            <p className="mt-0.5 truncate text-xs text-slate-500" title={result.filename}>
              {t('track_file_hint')} {result.filename}
            </p>
          )}
          {state === 'done' && result?.filename && onDownloadRequested && (
            <button
              type="button"
              onClick={handleDownloadClick}
              className="rounded-md bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-500"
            >
              {t('download')}
            </button>
          )}
        </div>
      </div>
      {(state === 'downloading' || state === 'converting') && progress > 0 && (
        <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-slate-700">
          <div className="h-full bg-blue-500" style={{ width: `${progress}%` }} />
        </div>
      )}
    </li>
  )
}

function StateBadge({ state }: { state: JobState }) {
  const { t } = useI18n()
  const map: Record<JobState, [string, string]> = {
    pending: [t('state_pending'), 'bg-slate-700 text-slate-300'],
    downloading: [t('state_downloading'), 'bg-blue-900/50 text-blue-300'],
    converting: [t('state_converting'), 'bg-amber-900/50 text-amber-300'],
    done: [t('state_done'), 'bg-green-900/50 text-green-300'],
    error: [t('state_error'), 'bg-red-900/50 text-red-300'],
    retrying: [t('state_retrying'), 'bg-amber-900/50 text-amber-300'],
  }
  const [label, cls] = map[state]
  return <span className={`mt-0.5 inline-block rounded px-1.5 py-0.5 text-xs ${cls}`}>{label}</span>
}