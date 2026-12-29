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
  type Preview as PreviewData,
} from './api'
import { ApiError } from './api'
import { getApiBase } from './apiBase'
import { useHistory, type HistoryItem } from './useHistory'
import { formatError } from './i18n/translations'
import { useI18n } from './i18n/I18nProvider'

type PlaylistJobRef = { job_id: string; title: string }

// Sample shown in the import tutorial; downloadable/copyable so beginners can
// see the exact expected format ("Artist - Title", optionally "| 3:42").
const SAMPLE_TRACKS = 'Kanye West - Runaway | 5:14\nYeat - Talk\n'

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
      if (!preview) return
      setBusy(true)
      try {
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
    [preview, url, bitrate, cleanTitle],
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
        ? ((preview?.playlist_items?.length ?? 0) > 0 && selected.size > 0)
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
                    <div className="rounded-xl border border-amber-900/50 bg-amber-900/20 p-4 text-center">
                      <p className="text-sm text-amber-300">
                        {t('spotify_truncated_warning', {
                          count: preview.playlist_count ?? 0,
                          limit: 100
                        })}
                      </p>
                      <button
                        type="button"
                        onClick={() => setShowTutorial(true)}
                        className="mt-2 flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-4 py-2 text-xs font-medium text-amber-200 hover:bg-amber-800/20"
                      >
                        {t('spotify_tutorial_title')}
                      </button>
                    </div>
                  )}

                  {/* CSV/TXT import and YouTube link buttons */}
                  {preview.is_spotify && (
                    <div className="flex flex-col gap-2 mt-4">
                      <div className="flex flex-col gap-1">
                        <button
                          type="button"
                          onClick={() => {
                            // File picker -> start a playlist job from the imported CSV.
                            // The backend parses it and matches each track on YouTube.
                            const input = document.createElement('input')
                            input.type = 'file'
                            input.accept = '.csv,.json'
                            input.onchange = async (e) => {
                              const target = e.target as HTMLInputElement
                              const file = target.files?.[0]
                              if (!file) return
                              setBusy(true)
                              setPreviewError(null)
                              try {
                                const text = await file.text()
                                const res = await convertPlaylistManual(
                                  url, bitrate, cleanTitle, text,
                                  preview.playlist_title ?? preview.title ?? '',
                                )
                                if (res.ok) {
                                  setPlaylistJobs((prev) => [
                                    { job_id: res.job_id, title: preview.playlist_title ?? preview.title ?? file.name },
                                    ...prev,
                                  ])
                                  setPreview(null)
                                } else {
                                  setPreviewError(formatError(lang, res.error_code, res.error_message))
                                }
                              } catch (err) {
                                setPreviewError(err instanceof ApiError ? formatError(lang, err.code, err.message) : String(err))
                              } finally {
                                setBusy(false)
                              }
                            }
                            input.click()
                          }}
                          className="flex items-center justify-center rounded-lg border border-indigo-700/60 bg-indigo-900/15 px-4 py-2 text-sm font-medium text-indigo-200 hover:bg-indigo-800/20"
                        >
                          {t('spotify_import_csv')}
                        </button>
                        <button
                          type="button"
                          onClick={() => setShowTutorial(true)}
                          className="flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-4 py-2 text-xs font-medium text-amber-200 hover:bg-amber-800/20"
                        >
                          {t('spotify_tutorial_title')}
                        </button>
                      </div>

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
                        className="flex items-center justify-center rounded-lg border border-blue-700/60 bg-blue-900/15 px-4 py-2 text-sm font-medium text-blue-200 hover:bg-blue-800/20"
                      >
                        {t('spotify_youtube_search')}
                      </button>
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

                  {/* Option A */}
                  <div className="space-y-2">
                    <h3 className="text-lg font-semibold text-amber-300">
                      {t('spotify_tutorial_step1_title')}
                    </h3>
                    <ul className="list-disc list-inside space-y-1 text-sm text-slate-300">
                      <li>
                        <a href="https://exportify.net" target="_blank" rel="noopener noreferrer">
                          Exportify
                        </a>
                      </li>
                      <li>{t('spotify_tutorial_step1_item2')}</li>
                      <li>{t('spotify_tutorial_step1_item3')}</li>
                      <li>{t('spotify_tutorial_step1_item4')}</li>
                    </ul>
                  </div>

                  {/* Option B */}
                  <div className="space-y-2">
                    <h3 className="text-lg font-semibold text-amber-300">
                      {t('spotify_tutorial_step2_title')}
                    </h3>
                    <ul className="list-disc list-inside space-y-1 text-sm text-slate-300">
                      <li>{t('spotify_tutorial_step2_item1')}</li>
                      <li>{t('spotify_tutorial_step2_item2')}</li>
                      <li>{t('spotify_tutorial_step2_item3')}</li>
                    </ul>
                  </div>

                  {/* What happens next */}
                  <div className="space-y-2">
                    <h3 className="text-lg font-semibold text-amber-300">
                      {t('spotify_tutorial_step3_title')}
                    </h3>
                    <ul className="list-disc list-inside space-y-1 text-sm text-slate-300">
                      <li>{t('spotify_tutorial_step3_item1')}</li>
                    </ul>
                  </div>

                  {/* Sample file */}
                  <div className="space-y-2">
                    <h3 className="text-lg font-semibold text-amber-300">
                      {t('spotify_tutorial_sample_title')}
                    </h3>
                    <div className="flex flex-col gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          const blob = new Blob([SAMPLE_TRACKS], { type: 'text/plain' })
                          const blobUrl = URL.createObjectURL(blob)
                          const a = document.createElement('a')
                          a.href = blobUrl
                          a.download = 'sample-tracks.txt'
                          document.body.appendChild(a)
                          a.click()
                          document.body.removeChild(a)
                          URL.revokeObjectURL(blobUrl)
                        }}
                        className="flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-4 py-2 text-sm font-medium text-amber-200 hover:bg-amber-800/20"
                      >
                        {t('spotify_tutorial_download_sample')}
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(SAMPLE_TRACKS).then(() => {
                            showToast(t('sample_copied'));
                          }).catch(() => {
                            showToast(t('sample_copy_failed'));
                          });
                        }}
                        className="flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-4 py-2 text-sm font-medium text-amber-200 hover:bg-amber-800/20"
                      >
                        {t('spotify_tutorial_copy_sample')}
                      </button>
                    </div>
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