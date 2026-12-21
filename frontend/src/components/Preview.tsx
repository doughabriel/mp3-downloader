import { useI18n } from '../i18n/I18nProvider'
import type { Preview } from '../api'

interface Props {
  preview: Preview | null
  analyzing: boolean
  error: string | null
  onAlternativeSelect?: (videoId: string) => void
  selectedVideoId?: string | null
  initialPreview?: Preview | null
}

export function Preview({ preview, analyzing, error, onAlternativeSelect, selectedVideoId, initialPreview }: Props) {
  const { t } = useI18n()

  const isSpotify = preview?.is_spotify

  // Determine if the "main" card (the big one) is currently selected
  // For Spotify, we want to show the initial preview as the main card when no alternative is selected
  const mainPreview = selectedVideoId ? preview : initialPreview ?? preview
  const isMainActive = mainPreview?.video_id && selectedVideoId === mainPreview.video_id

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">{t('preview_title')}</h2>

      {analyzing && (
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-blue-500" />
          {t('converting')}
        </div>
      )}

      {!analyzing && error && (
        <p className="rounded-md bg-red-900/40 px-3 py-2 text-sm text-red-300">{error}</p>
      )}

      {!analyzing && !error && preview && (
        <div
          className={`flex items-start gap-4 rounded-lg p-2 transition ${
            isSpotify && isMainActive ? 'ring-2 ring-blue-500 bg-blue-900/10' : ''
          } ${isSpotify && mainPreview?.video_id ? 'cursor-pointer hover:bg-slate-700/30' : ''}`}
          onClick={() => isSpotify && mainPreview?.video_id && onAlternativeSelect?.(mainPreview.video_id)}
        >
          {mainPreview?.thumbnail_url && (
            <img
              src={mainPreview.thumbnail_url}
              alt={mainPreview.title ?? 'video'}
              className="h-24 w-40 flex-shrink-0 rounded-lg object-cover"
            />
          )}
          <div className="min-w-0 flex-1">
            <div className="flex items-start justify-between gap-2">
              <p className="truncate text-base font-medium">{mainPreview?.title ?? '—'}</p>
              {isSpotify && isMainActive && (
                 <span className="flex-shrink-0 rounded-full bg-blue-500 px-2 py-0.5 text-[10px] font-bold text-white uppercase tracking-wider">
                   {t('spotify_selected')}
                 </span>
              )}
            </div>
            {mainPreview?.channel && (
              <p className="mt-1 text-sm text-slate-400">
                <span className="text-slate-500">{t('channel')}:</span>{' '}
                {mainPreview.channel}
              </p>
            )}
            {isSpotify && mainPreview?.source_url && (
              <p className="mt-1 text-xs text-slate-400">
                <span className="text-slate-500">{t('source')}:</span>{' '}
                {t('spotify_source')}
              </p>
            )}
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-slate-700 px-2 py-0.5 text-xs text-slate-300">
                {t(mainPreview?.kind === 'playlist' ? 'type_playlist' : 'type_video')}
              </span>
              {mainPreview?.duration_seconds != null && (
                <span className="text-xs text-slate-400">
                  {t('duration')}: {formatDuration(mainPreview.duration_seconds)}
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Alternative selections for Spotify — more compact list */}
      {isSpotify && preview.youtube_alternatives && preview.youtube_alternatives.length > 0 && (
        <div className="mt-4 border-t border-slate-700/50 pt-4">
          <h3 className="mb-2 text-xs font-medium text-slate-400">{t('spotify_select_alternative')}</h3>
          <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
            {preview.youtube_alternatives.map((alt) => {
              const isActive = selectedVideoId === alt.video_id
              return (
                <div
                  key={alt.video_id}
                  role="button"
                  tabIndex={0}
                  className={`flex cursor-pointer items-center gap-2.5 rounded-lg border p-1.5 transition ${
                    isActive
                      ? 'border-blue-500 bg-blue-900/20 ring-1 ring-blue-500/30'
                      : 'border-slate-700 bg-slate-800/40 hover:border-slate-600 hover:bg-slate-700/20'
                  }`}
                  onClick={() => alt.video_id && onAlternativeSelect?.(alt.video_id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      alt.video_id && onAlternativeSelect?.(alt.video_id)
                    }
                  }}
                >
                  {alt.thumbnail_url && (
                    <img
                      src={alt.thumbnail_url}
                      alt={alt.title ?? 'alt'}
                      className="h-9 w-16 flex-shrink-0 rounded object-cover"
                    />
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[11px] font-medium text-slate-200">
                      {alt.title ?? '—'}
                    </p>
                    <div className="mt-0.5 flex items-center justify-between gap-2">
                      <span className="truncate text-[10px] text-slate-500">{alt.channel || '—'}</span>
                      {isActive && (
                        <span className="text-[10px] font-bold text-blue-400 uppercase tracking-tighter">
                          {t('spotify_selected')}
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {!analyzing && !error && !preview && (
        <p className="text-sm text-slate-500">{t('queue_empty')}</p>
      )}
    </section>
  )
}

export function formatDuration(s: number): string {
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const parts: string[] = []
  if (h) parts.push(`${h}h`)
  if (m || h) parts.push(`${m}m`)
  parts.push(`${sec}s`)
  return parts.join(' ')
}