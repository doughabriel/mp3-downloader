import { useCallback, useEffect, useState } from 'react'
import { Header } from './components/Header'
import { LinkInput } from './components/LinkInput'
import { Preview } from './components/Preview'
import { ConvertOptions } from './components/ConvertOptions'
import {
  JobQueue,
  type JobMeta,
  type JobFinishedInfo,
  type JobState,
} from './components/JobQueue'
import { PlaylistPreview } from './components/PlaylistPreview'
import { PlaylistJobPanel } from './components/PlaylistJobPanel'
import { HistoryPanel } from './components/HistoryPanel'
import { SettingsPanel } from './components/SettingsPanel'
import {
  analyze,
  convert,
  convertPlaylist,
  convertPlaylistManual,
  reportFrontendError,
  type Preview as PreviewData,
} from './api'
import { ApiError } from './api'
import { getApiBase } from './apiBase'
import { useHistory, type HistoryItem } from './useHistory'
import { formatError } from './i18n/translations'
import { useI18n } from './i18n/I18nProvider'

type PlaylistJobRef = { job_id: string; title: string }

export default function App() {
  const { t, lang } = useI18n()
  const { add: addHistory } = useHistory()

  // Toast state for download/save notifications
  const [toast, setToast] = useState<{ message: string; visible: boolean }>({ message: '', visible: false })

  const showToast = useCallback((msg: string) => {
    setToast({ message: msg, visible: true })
    setTimeout(() => setToast({ message: '', visible: false }), 5000)
  }, [])

  // Track jobs that need download notifications (maps job_id to download_dir)
  const [downloadableJobs, setDownloadableJobs] = useState<Record<string, string>>({})

  // User's configured download directory (from desktop settings)
  const [userDownloadDir, setUserDownloadDir] = useState<string>('')

  // Selected YouTube video ID for Spotify alternatives
  const [selectedYoutubeVideoId, setSelectedYoutubeVideoId] = useState<string | null>(null)
  // Keep original preview state for Spotify so user can return to #1 match
  const [initialPreview, setInitialPreview] = useState<PreviewData | null>(null)

  // Settings panel visibility
  const [showSettings, setShowSettings] = useState(false)

  // Tutorial modal visibility
  const [showTutorial, setShowTutorial] = useState(false)

  // Close the tutorial modal on Esc
  useEffect(() => {
    if (!showTutorial) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowTutorial(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [showTutorial])

  // ---- link + analysis ----
  const [url, setUrl] = useState('')
  const [preview, setPreview] = useState<PreviewData | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)

  // ---- conversion options ----
  const [bitrate, setBitrate] = useState('192')
  const [cleanTitle, setCleanTitle] = useState(true)

  // Load desktop settings on mount to get userDownloadDir
  useEffect(() => {
    const loadSettings = async () => {
      try {
        const res = await fetch(`${getApiBase()}/api/desktop/settings`)
        if (res.ok) {
          const data = await res.json()
          if (data.download_dir) {
            setUserDownloadDir(data.download_dir)
          }
        }
      } catch {
        // Keep empty string as default
      }
    }
    loadSettings()
  }, [])

  // ---- single-video queue ----
  const [jobs, setJobs] = useState<JobMeta[]>([])
  const [jobFilter, setJobFilter] = useState<'all' | 'error'>('all')
  // Track job states for filtering (job_id -> state)
  const [jobStates, setJobStates] = useState<Record<string, JobState>>({})

  // ---- playlist flow ----
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [scope, setScope] = useState<'selected' | 'all'>('all')
  const [playlistJobs, setPlaylistJobs] = useState<PlaylistJobRef[]>([])
  const [busy, setBusy] = useState(false)

  // Calculate total duration for playlist (used for size estimates)
  const totalDurationSeconds = preview?.kind === 'playlist' && preview.playlist_items?.length
    ? preview.playlist_items.reduce((sum, it) => sum + (it.duration_seconds ?? 0), 0)
    : null

  const resetFlow = useCallback(() => {
    setPreview(null)
    setPreviewError(null)
    setSelected(new Set())
    setSelectedYoutubeVideoId(null)
    setInitialPreview(null)
    setPlaylistJobs([])
  }, [])

  const onAnalyze = useCallback(
    async (value: string) => {
      setBusy(true)
      setAnalyzing(true)
      resetFlow()
      setUrl(value)
      try {
        const res = await analyze(value)
        if (res.ok) {
          setPreview(res.preview)
          // For a single Spotify track, default-select the main YouTube match so
          // the user immediately sees which version is active.
          if (res.preview.kind === 'video' && res.preview.is_spotify && res.preview.video_id) {
            setSelectedYoutubeVideoId(res.preview.video_id)
            setInitialPreview(res.preview)
          }
          if (res.preview.kind === 'playlist' && res.preview.playlist_items) {
            // Default: all tracks selected
            setSelected(
              new Set(res.preview.playlist_items.map((it) => it.index)),
            )
          }
        } else {
          setPreviewError(formatError('it', res.error_code, res.error_message))
        }
      } catch (e) {
        setPreviewError(
          e instanceof ApiError
            ? formatError('it', e.code, e.message)
            : String(e),
        )
      } finally {
        setAnalyzing(false)
        setBusy(false)
      }
    },
    [resetFlow],
  )

  // Convert button click - keep preview state intact during conversion.
  // An explicit override (used by retry) pins the video id + title + thumb
  // that the original job used, instead of reading the live preview state.
  const convertSingle = useCallback(
    async (targetUrl: string, override?: { videoId?: string | null; title?: string; thumb?: string | null }) => {
      setBusy(true)
      try {
        const videoId = override?.videoId !== undefined ? override.videoId : selectedYoutubeVideoId
        // For Spotify tracks with a selected alternative, use the YouTube video URL
        // instead of the original Spotify URL so validation passes
        let convertUrl = targetUrl
        const selectedAlt = preview?.youtube_alternatives?.find((alt) => alt.video_id === videoId)
        const title = override?.title ?? selectedAlt?.title ?? preview?.title ?? targetUrl
        const thumb = override?.thumb ?? selectedAlt?.thumbnail_url ?? preview?.thumbnail_url ?? null
        if (videoId && targetUrl.includes('spotify.com')) {
          convertUrl = `https://www.youtube.com/watch?v=${videoId}`
        }

        const res = await convert(convertUrl, bitrate, cleanTitle, userDownloadDir || undefined, videoId || undefined)
        if (res.ok) {
          setJobs((prev) => [
            {
              job_id: res.job_id,
              // The queue must show the ACTUAL video that will be downloaded:
              // the selected alternative's title/thumb, falling back to the main match.
              title,
              thumbnail_url: thumb,
              url: targetUrl,
              bitrate,
              clean_title: cleanTitle,
              selected_youtube_video_id: videoId || null
            },
            ...prev,
          ])
          setJobStates((prev) => ({ ...prev, [res.job_id]: 'pending' }))
          // Keep preview state intact during conversion
        } else {
          setPreviewError(formatError('it', res.error_code, res.error_message))
        }
      } catch (e) {
        setPreviewError(
          e instanceof ApiError
            ? formatError('it', e.code, e.message)
            : String(e),
        )
      } finally {
        setBusy(false)
      }
    },
    [bitrate, cleanTitle, preview, userDownloadDir, selectedYoutubeVideoId],
  )

  const onAlternativeSelect = useCallback((videoId: string) => {
    setSelectedYoutubeVideoId(videoId)
    // Don't overwrite preview state - keep initialPreview intact
    // The Preview component will use selectedVideoId to show the alternative
  }, [preview])

  const convertSelectedPlaylist = useCallback(
    async (indexes: number[] | null) => {
      if (!preview) {
        void reportFrontendError('convertSelectedPlaylist blocked', {
          reason: 'preview is null/undefined',
          url,
          scope,
          selectedCount: selected.size,
        })
        return
      }
      try {
        setBusy(true)
        const res = await convertPlaylist(
          url,
          bitrate,
          cleanTitle,
          indexes,
        )
        if (res.ok) {
          setPlaylistJobs((prev) => [
            { job_id: res.job_id, title: preview.playlist_title ?? preview.title ?? 'Playlist' },
            ...prev,
          ])
          setPreview(null)
        } else {
          void reportFrontendError('convertSelectedPlaylist error response', {
            url, indexes, error_code: res.error_code, error_message: res.error_message,
          })
          setPreviewError(formatError('it', res.error_code, res.error_message))
        }
      } catch (e) {
        void reportFrontendError('convertSelectedPlaylist throw', e)
        setPreviewError(
          e instanceof ApiError
            ? formatError('it', e.code, e.message)
            : String(e),
        )
      } finally {
        setBusy(false)
      }
    },
    [preview, url, bitrate, cleanTitle, scope, selected],
  )

  const onJobFinished = useCallback(
    (info: JobFinishedInfo) => {
      if (info.state === 'done' && info.result) {
        const item: HistoryItem = {
          title: info.result.title ?? info.title,
          cover: info.result.cover_url,
          downloaded_at: new Date().toISOString(),
          url: info.url,
          job_id: info.job_id,
        }
        addHistory(item)
        // Store download_dir for download button callback
        const downloadDir = info.result.download_dir
        if (downloadDir) {
          setDownloadableJobs((prev) => ({
            ...prev,
            [info.job_id]: downloadDir,
          }))
        }
        // Remove completed job from the queue
        setJobs((prev) => prev.filter((j) => j.job_id !== info.job_id))
        setJobStates((prev) => {
          const next = { ...prev }
          delete next[info.job_id]
          return next
        })
        // Show toast when download completes
        if (info.result?.filename) {
          const dir = info.result.download_dir || userDownloadDir || '…'
          showToast(t('download_completed', { filename: info.result.filename, dir }))
        }
        // Note: notification also happens when user clicks Download, not only at conversion completion
      }
      if (info.state === 'error') {
        // Keep errored jobs in the queue so the "Con errore" filter can find them.
        setJobStates((prev) => ({ ...prev, [info.job_id]: 'error' }))
      }
      // Update state for filtering
      if (info.state !== 'done' && info.state !== 'error') {
        setJobStates((prev) => ({ ...prev, [info.job_id]: info.state }))
      }
    },
    [addHistory, showToast, t, userDownloadDir],
  )

  // Called when a playlist conversion finishes (success or failure)
  const handlePlaylistComplete = useCallback(
    (state: 'done' | 'error', title: string) => {
      if (state === 'done') {
        const dir = userDownloadDir || '…'
        showToast(t('playlist_done', { title, dir }))
      }
    },
    [showToast, t, userDownloadDir],
  )

  // Called when user clicks "Download" on a finished job
  const handleDownloadRequest = useCallback((job_id: string, filename: string, download_dir?: string) => {
    const savedDir = download_dir || downloadableJobs[job_id] || ''
    if (savedDir) {
      showToast(t('download_started', { filename, dir: savedDir }))
    } else {
      showToast(t('download_started', { filename, dir: '...' }))
    }
  }, [downloadableJobs, showToast, t])

  // One-click retry for a single errored job: re-launch the same URL.
  const retryJob = useCallback(
    (job: JobMeta) => {
      // Keep job in queue with "error" state (waiting for retry) instead of removing it
      setJobStates((prev) => ({ ...prev, [job.job_id]: 'error' as JobState }))
      void convertSingle(job.url, {
        videoId: job.selected_youtube_video_id,
        title: job.title,
        thumb: job.thumbnail_url ?? null,
      })
    },
    [convertSingle],
  )
  const onRedownload = useCallback(
    (item: HistoryItem) => {
      void convertSingle(item.url)
    },
    [convertSingle],
  )

  const isPlaylist = preview?.kind === 'playlist'
  // Spotify playlist whose tracks couldn't be extracted (WAF / no cookie / 404).
  // Manual input is now hidden from the main flow.
  const needsManualInput = false

  // Disable conversion if no items are present, but allow manual input if enabled
  const canConvert = preview?.manual_input_required
    ? false
    : (isPlaylist
        ? ((preview?.playlist_items?.length ?? 0) > 0 && selected.size > 0 && playlistJobs.length === 0)
        : !!preview)

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100">
      <Header onSettingsClick={() => setShowSettings(true)} />

      <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <div className="space-y-4">
          <LinkInput value={url} onChange={setUrl} onAnalyze={onAnalyze} busy={busy} />

          {isPlaylist && preview?.playlist_items ? (
            <>
              {needsManualInput && preview ? (
                // Manual input is now disabled in the main flow per user request
                null
              ) : (
                <>
                  <PlaylistPreview
                    title={preview.playlist_title ?? preview.title ?? 'Playlist'}
                    items={preview.playlist_items}
                    cover={preview.thumbnail_url ?? null}
                    channel={preview.channel ?? null}
                    selected={selected}
                    onToggle={(i) =>
                      setSelected((prev) => {
                        const next = new Set(prev)
                        if (next.has(i)) next.delete(i)
                        else next.add(i)
                        return next
                      })
                    }
                    onToggleAll={(select) =>
                      setSelected(
                        select
                          ? new Set(preview.playlist_items!.map((it) => it.index))
                          : new Set(),
                      )
                    }
                    scope={scope}
                    onScopeChange={setScope}
                    cleanTitle={cleanTitle}
                  />

                  <ConvertOptions
                    bitrate={bitrate}
                    onBitrateChange={setBitrate}
                    cleanTitle={cleanTitle}
                    onCleanTitleChange={setCleanTitle}
                    onConvert={() => void convertSelectedPlaylist(scope === 'selected' ? Array.from(selected) : null)}
                    canConvert={canConvert}
                    isConverting={busy}
                    durationSeconds={totalDurationSeconds}
                  />

                  {preview.spotify_note && (
                    <div className="rounded-xl border border-red-900/50 bg-red-950/20 p-4 text-center">
                      <p className="text-sm text-red-300">
                        {preview.spotify_note}
                      </p>
                    </div>
                  )}

                  {/* Spotify-specific warnings for large playlists */}
                  {preview.is_spotify && preview.spotify_truncated && (
                    <div className="rounded-xl border border-blue-500/40 bg-blue-50/80 p-4 text-center">
                      <p className="text-sm text-slate-900">
                        {t('spotify_truncated_warning', {
                          count: preview.playlist_count ?? 0,
                          limit: 100
                        })}
                      </p>
                      <button
                        type="button"
                        onClick={() => setShowTutorial(true)}
                        className="mt-2 flex items-center justify-center rounded-lg border border-blue-600 bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
                      >
                        {t('spotify_tutorial_title')}
                      </button>
                    </div>
                  )}

                  {/* CSV/TXT import and YouTube link buttons */}
                  {preview.is_spotify && (
                    <div className="rounded-xl border border-slate-700 bg-slate-800/60 p-4 mt-4">
                      <div className="flex flex-col gap-2">
                        <div className="flex flex-col gap-1">
                          <button
                            type="button"
                            onClick={() => {
                              // File picker -> start a playlist job from the imported CSV.
                              // The backend parses it and matches each track on YouTube.
                              const input = document.createElement('input')
                              input.type = 'file'
                              input.accept = '.csv'
                              input.onchange = async (e) => {
                                const target = e.target as HTMLInputElement
                                const file = target.files?.[0]
                                if (!file) return
                                setBusy(true)
                                setPreviewError(null)
                                try {
                                  // Parse Exportify CSV to compact "Artist - Title" lines so the
                                  // payload never carries ISRC / URI / audio-feature columns and
                                  // stays far below the backend char limit. Handles BOM, ";" and
                                  // "," delimiters, quoted fields, and Exportify headers.
                                  const stripped = (await file.text()).replace(/^\uFEFF/, '')
                                  const lines = stripped.split(/\r?\n/).filter((l) => l.trim())
                                  if (lines.length < 2) {
                                    throw new Error('File CSV vuoto o senza tracce')
                                  }

                                  const splitCsv = (line: string, delim: string): string[] => {
                                    const out: string[] = []
                                    let cur = ''
                                    let inQ = false
                                    for (let j = 0; j < line.length; j++) {
                                      const ch = line[j]
                                      if (ch === '"') inQ = !inQ
                                      else if (ch === delim && !inQ) { out.push(cur); cur = '' }
                                      else cur += ch
                                    }
                                    out.push(cur)
                                    return out.map((s) => s.trim())
                                  }

                                  const delim = lines[0].includes(';') ? ';' : ','
                                  const cols = splitCsv(lines[0], delim).map((h) => h.toLowerCase())
                                  const titleCol = cols.findIndex((h) => h.includes('track name') || h.includes('title'))
                                  const artistCol = cols.findIndex((h) => h.includes('artist'))
                                  // A real CSV header needs several distinct columns, so a plain
                                  // "Artist - Title" line never mis-parses as a header row.
                                  const hasHeader = cols.length > 1 && titleCol !== -1 && artistCol !== -1 && titleCol !== artistCol

                                  const parsed: string[] = []
                                  const start = hasHeader ? 1 : 0
                                  for (let i = start; i < lines.length; i++) {
                                    const line = lines[i]
                                    let artist = ''
                                    let title = ''
                                    if (hasHeader) {
                                      const f = splitCsv(line, delim)
                                      artist = f[artistCol] || ''
                                      title = f[titleCol] || ''
                                    } else if (line.includes(' - ')) {
                                      const p = line.split(' - ')
                                      artist = p[0].trim()
                                      title = p.slice(1).join(' - ').trim()
                                    } else if (line.includes(' | ')) {
                                      const p = line.split(' | ')
                                      artist = p[p.length - 1].trim()
                                      title = p.slice(0, -1).join(' | ').trim()
                                    } else {
                                      const f = splitCsv(line, delim)
                                      if (f.length >= 2) { artist = f[0]; title = f[1] }
                                    }
                                    if (artist && title) parsed.push(`${artist} - ${title}`)
                                  }

                                  if (parsed.length === 0) {
                                    throw new Error('Nessuna traccia valida trovata nel file CSV')
                                  }

                                  const res = await convertPlaylistManual(
                                    url, bitrate, cleanTitle, parsed.join('\n'),
                                    preview.playlist_title ?? preview.title ?? '',
                                  )
                                  if (res.ok) {
                                    // Update preview with the matched tracks from the backend response
                                    const updatedPreview: PreviewData = {
                                      ...preview,
                                      playlist_items: res.preview?.playlist_items ?? preview.playlist_items,
                                      playlist_count: res.preview?.playlist_count ?? preview.playlist_count,
                                      playlist_title: res.preview?.playlist_title ?? preview.playlist_title,
                                      title: res.preview?.title ?? preview.title,
                                      kind: 'playlist',
                                      is_spotify: true,
                                      spotify_truncated: false,
                                      manual_input_required: false,
                                    }
                                    setPlaylistJobs((prev) => [
                                      { job_id: res.job_id, title: preview.playlist_title ?? preview.title ?? file.name },
                                      ...prev,
                                    ])
                                    setPreview(updatedPreview)
                                    // Select all tracks by default
                                    if (res.preview?.playlist_items) {
                                      setSelected(new Set(res.preview.playlist_items.map((it) => it.index)))
                                    }
                                  } else {
                                    void reportFrontendError('convertPlaylistManual error response', {
                                      error_code: res.error_code, error_message: res.error_message,
                                    })
                                    setPreviewError(formatError(lang, res.error_code, res.error_message))
                                  }
                                } catch (err) {
                                  void reportFrontendError('CSV import error', err)
                                  setPreviewError(err instanceof ApiError ? formatError(lang, err.code, err.message) : String(err))
                                } finally {
                                  setBusy(false)
                                  // Reset file input so the same file can be selected again
                                  target.value = ''
                                }
                              }
                              input.click()
                            }}
                            className="flex items-center justify-center rounded-lg border border-blue-600 bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
                          >
                            {t('spotify_import_csv')}
                          </button>
                        </div>

                        <div className="flex flex-col gap-2">
                          <button
                            type="button"
                            onClick={() => setShowTutorial(true)}
                            className="flex items-center justify-center rounded-lg border border-blue-600 bg-blue-600 px-4 py-2 text-xs font-medium text-white hover:bg-blue-700"
                          >
                            {t('spotify_tutorial_title')}
                          </button>

                          <button
                            type="button"
                            onClick={() => {
                              // Generate YouTube search link for the playlist
                              const searchQuery = preview.playlist_title?.replace(/Spotify playlist/g, '').trim() || preview.playlist_id
                              if (searchQuery) {
                                const youtubeSearchUrl = `https://www.youtube.com/results?search_query=${encodeURIComponent(searchQuery + ' playlist')}`
                                window.open(youtubeSearchUrl, '_blank')
                              }
                            }}
                            disabled={!preview.playlist_title && !preview.playlist_id}
                            className="flex items-center justify-center rounded-lg border border-blue-600 bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
                          >
                            {t('spotify_youtube_search')}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}
            </>
          ) : (
            <>
              <Preview preview={preview} analyzing={analyzing} error={previewError} selectedVideoId={selectedYoutubeVideoId ?? (preview?.kind === 'video' ? preview.video_id : undefined)} onAlternativeSelect={onAlternativeSelect} initialPreview={initialPreview} cleanTitle={cleanTitle} />

              <ConvertOptions
                bitrate={bitrate}
                onBitrateChange={setBitrate}
                cleanTitle={cleanTitle}
                onCleanTitleChange={setCleanTitle}
                onConvert={() => void convertSingle(preview?.video_id ? `https://www.youtube.com/watch?v=${preview.video_id}` : url)}
                canConvert={!!preview}
                isConverting={analyzing || busy}
                durationSeconds={preview?.duration_seconds ?? null}
              />
            </>
          )}

          <JobQueue
            jobs={jobs}
            onJobFinished={onJobFinished}
            onDownloadRequested={handleDownloadRequest}
            filterState={jobFilter}
            jobStates={jobStates}
            onFilterChange={setJobFilter}
            onRetryJob={retryJob}
          />

          {playlistJobs.map((pj) => (
            <PlaylistJobPanel
              key={pj.job_id}
              jobId={pj.job_id}
              playlistTitle={pj.title}
              onToast={showToast}
              onComplete={(state) => handlePlaylistComplete(state, pj.title)}
            />
          ))}

          <HistoryPanel onRedownload={onRedownload} cleanTitle={cleanTitle} />

          {/* Settings panel - conditionally rendered as modal */}
          {showSettings && (
            <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto">
              {/* Backdrop */}
              <div
                className="fixed inset-0 bg-black/50"
                onClick={() => setShowSettings(false)}
              />
              {/* Panel */}
              <div className="relative bg-slate-900 rounded-xl border border-slate-700 max-w-md w-full mx-4 p-6 shadow-xl">
                <button
                  type="button"
                  onClick={() => setShowSettings(false)}
                  className="absolute top-3 right-3 rounded-md p-1.5 text-slate-400 hover:text-white hover:bg-slate-700"
                  title={t('close')}
                >
                  ✕
                </button>
                <SettingsPanel />
              </div>
            </div>
          )}

          {/* Tutorial modal */}
          {showTutorial && (
            <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto">
              {/* Backdrop */}
              <div
                className="fixed inset-0 bg-black/50"
                onClick={() => setShowTutorial(false)}
              />
              {/* Panel */}
              <div className="relative bg-slate-900 rounded-xl border border-slate-700 max-w-md w-full mx-4 p-6 shadow-xl">
                <button
                  type="button"
                  onClick={() => setShowTutorial(false)}
                  className="absolute top-3 right-3 rounded-md p-1.5 text-slate-400 hover:text-white hover:bg-slate-700"
                  title={t('close')}
                >
                  ✕
                </button>
                <div className="space-y-4">
                  <h2 className="text-xl font-bold text-slate-100">
                    {t('spotify_tutorial_title')}
                  </h2>

                  {/* CSV import flow only */}
                  <div className="space-y-4">
                    <h3 className="text-lg font-semibold text-indigo-300">
                      {t('spotify_tutorial_step1_title')}
                    </h3>
                    <ul className="list-disc list-inside space-y-1 text-sm text-slate-300">
                      <li>
                        <a href="https://exportify.net" target="_blank" rel="noopener noreferrer"
                           className="text-blue-600 underline font-medium hover:text-blue-700">
                          Exportify
                        </a>
                      </li>
                      <li>{t('spotify_tutorial_step1_item2')}</li>
                      <li>{t('spotify_tutorial_step1_item3')}</li>
                      <li>{t('spotify_tutorial_step1_item4')}</li>
                    </ul>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Toast notification for download/save completion */}
          {toast.visible && (
            <div className="fixed bottom-4 right-4 z-50 max-w-xs rounded-lg bg-green-900/80 border border-green-700 px-4 py-3 text-sm font-medium text-green-200 shadow-lg animate-slide-up">
              {toast.message}
            </div>
          )}
        </div>
      </main>
    </div>
  )
}