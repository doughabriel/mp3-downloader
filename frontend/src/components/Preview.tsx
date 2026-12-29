import { useState } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import type { Preview } from '../api'

interface Props {
  preview: Preview | null
  analyzing: boolean
  error: string | null
  onAlternativeSelect?: (videoId: string) => void
  selectedVideoId?: string | null
  initialPreview?: Preview | null
  cleanTitle?: boolean
}

// Frontend mirror of backend/app/clean.py (clean_title + sanitize_filename)
// used only to preview the resulting .mp3 name; the backend remains the
// source of truth. Keep patterns in the SAME ORDER as _PROMO_PATTERNS.
export function predictFilename(title: string | null | undefined, clean: boolean): string {
  let t = (title ?? '').trim()
  if (!clean) {
    return t ? `${t}.mp3` : ''
  }  const patterns: RegExp[] = [
    // Year-suffixed bracket tags first ("[Official Video] 2022")
    /\[[^\]]*(?:official|video|audio|lyrics|testo|4k|8k|hd|uhd|live|remaster|explicit|boosted)[^\]]*\]\s*\d{4}/gi,
    /\(official (?:video|audio|lyrics|lyric|music video)\)/gi,
    /\[official (?:video|audio|lyrics|lyric|music video)\]/gi,
    /\(video ufficiale\)/gi,
    /\[audio ufficiale\]/gi,
    /\(lyrics\)/gi,
    /\[lyrics\]/gi,
    /\(official\)/gi,
    /\[official\]/gi,
    // "[video oficial]" / "(Video Oficial)" without a leading pipe/separator
    /\[video\s*(?:oficial|ufficiale|official)\b[^\]]*\]/gi,
    /\(video\s*(?:oficial|ufficiale|official)\b[^)]*\)/gi,
    // Pipe promotional trailers
    /\s*[|/]\s*(?:videoclip|video|music\s?video|clip|audio|lyrics?)\s+(?:oficial|ufficiale|official|original)\b.*$/gi,
    /\s*[|/]\s*(?:videoclip|video|music\s?video|clip|audio|lyrics?)\s*$/gi,
    /\s*[|/]\s*(?:official|ufficiale|oficial|original)\s*$/gi,
    // Targeted emoji removal (keeps ă, ș, ț, à, è, é ...); \uFE0F/\u200D are emoji modifiers
    /[\u{1F600}-\u{1F64F}\u{1F300}-\u{1F5FF}\u{1F680}-\u{1F6FF}\u{2702}-\u{27B0}\u{1F900}-\u{1F9FF}\u{1FA70}-\u{1FAFF}\u{2190}-\u{21FF}\u{2B00}-\u{2BFF}\u{2300}-\u{23FF}\u{2600}-\u{26FF}\uFE0F\u200D]/gu,
    /\((?:video\s?clip|videoclip|music\s?video|audio|versione\s+audio|testo|lyrics|parola|parole|4k|8k|hd|uhd|hdr|sdr|1080p|720p|60fps|fps|live|remix|remastered|explicit|bass\s?boosted)\)/gi,
    /\[(?:video\s?clip|videoclip|music\s?video|audio|versione\s+audio|testo|lyrics|parola|parole|4k|8k|hd|uhd|hdr|sdr|1080p|720p|60fps|fps|live|remix|remastered|explicit|bass\s?boosted)\]/gi,
    /\s*[|/]\s*official video.*$/gi,
    /\bvideo ufficiale\b/gi,
    /\(music video\)/gi,
    /\[music video\]/gi,
    /\(clip\)/gi,
    /\[clip\]/gi,
    /\((?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\)/gi,
    /\[(?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\]/gi,
    /\(live\)/gi,
    /\[live\]/gi,
    /\(remix\)/gi,
    /\[remix\]/gi,
    /\(remastered\)/gi,
    /\[remastered\]/gi,
    /\(explicit\)/gi,
    /\[explicit\]/gi,
  ]
  for (const re of patterns) t = t.replace(re, ' ')
  // Normalize "Artist - Title" duplicates
  if (t.includes(' - ')) {
    const parts = t.split(' - ').map((p) => p.trim()).filter(Boolean)
    if (parts.length >= 2) {
      const [artist, ...rest] = parts
      let song = rest.join(' - ')
      if (song.toLowerCase().startsWith(artist.toLowerCase())) {
        song = song.slice(artist.length).replace(/^[-–—:| ]+/, '').trim()
      }
      if (song) t = `${artist} - ${song}`
    }
  }
  t = t.replace(/[ \t]+/g, ' ').replace(/^[-–—:|]+\s*/, '').replace(/\s*[-–—:|]+$/, '').trim()
  if (!t) t = title ?? ''
  t = t.replace(/[<>:"/\\|?*\u0000-\u001f]/g, ' ').replace(/[ \t]+/g, ' ').replace(/[\s.]+$/, '')
  if (!t) t = 'unknown'
  if (t.length > 150) t = t.slice(0, 150).replace(/[ .]+$/, '')
  return `${t}.mp3`
}

export function Preview({ preview, analyzing, error, onAlternativeSelect, selectedVideoId, initialPreview, cleanTitle = true }: Props) {
  const { t } = useI18n()
  const [copyToast, setCopyToast] = useState<{ message: string; visible: boolean }>({ message: '', visible: false })

  const isSpotify = preview?.is_spotify
  const main = initialPreview ?? preview
  const alternatives = preview?.youtube_alternatives ?? []

  // Track if the guide should be shown
  const [showGuide, setShowGuide] = useState(false)

  // "Main match" is the recommended YouTube hit; alternatives override it.
  const isMainActive = main?.video_id ? selectedVideoId === main.video_id || !selectedVideoId : false
  const selectedAlt = isMainActive ? null : preview?.youtube_alternatives?.find((alt) => alt.video_id === selectedVideoId)

  const activeTitle = selectedAlt
    ? selectedAlt.title
    : main?.title
  const activeChannel = selectedAlt?.channel ?? main?.channel
  const activeDuration = selectedAlt?.duration_seconds ?? main?.duration_seconds

  const restoreMain = () => {
    if (main?.video_id) onAlternativeSelect?.(main.video_id)
  }

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-300">{t('preview_title')}</h2>

      {analyzing && (
        <div className="flex items-center gap-2 text-sm text-slate-400">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-blue-500" />
          {t('analyzing')}
        </div>
      )}

      {!analyzing && error && (
        <p className="rounded-md bg-red-900/40 px-3 py-2 text-sm text-red-300">{error}</p>
      )}

      {!analyzing && !error && preview && (
        <>
          {/* Fixed Match #1 card: always visible, radio-style active state */}
          {main && (
            <div
              role={isSpotify ? 'button' : undefined}
              tabIndex={isSpotify ? 0 : undefined}
              aria-pressed={isSpotify ? isMainActive : undefined}
              className={`mb-3 flex items-start gap-4 rounded-lg border p-3 transition ${
                isSpotify && isMainActive
                  ? 'border-blue-500 bg-blue-900/20 ring-1 ring-blue-500/30'
                  : 'border-slate-700 bg-slate-800/40'
              } ${isSpotify ? 'cursor-pointer hover:border-slate-600' : ''}`}
              onClick={() => {
                if (isSpotify) restoreMain()
              }}
              onKeyDown={(e) => {
                if (!isSpotify) return
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  restoreMain()
                }
              }}
            >
              {main.thumbnail_url && (
                <img
                  src={main.thumbnail_url}
                  alt={main.title ?? 'video'}
                  className="h-24 w-40 flex-shrink-0 rounded-lg object-cover"
                />
              )}
              <div className="min-w-0 flex-1">
                <div className="flex items-start justify-between gap-2">
                  <p className="truncate text-base font-medium">{main.title ?? '—'}</p>
                  {isSpotify && (
                    <span className={`flex-shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                      isMainActive ? 'bg-blue-500 text-white' : 'bg-slate-700 text-slate-300'
                    }`}>
                      {t('spotify_main_recommended')}
                    </span>
                  )}
                </div>
                {main.channel && (
                  <p className="mt-1 text-sm text-slate-400">
                    <span className="text-slate-500">{t('channel')}:</span> {main.channel}
                  </p>
                )}
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-slate-700 px-2 py-0.5 text-xs text-slate-300">{t('type_video')}</span>
                  {main.duration_seconds != null && (
                    <span className="text-xs text-slate-400">
                      {t('duration')}: {formatDuration(main.duration_seconds)}
                    </span>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Explicit restore chip when an alternative is active */}
          {isSpotify && selectedAlt && main?.video_id && (
            <button
              type="button"
              onClick={restoreMain}
              className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-blue-500/50 bg-blue-600/20 px-3 py-1 text-xs font-medium text-blue-300 transition hover:bg-blue-600/30"
            >
              ↩ {t('spotify_restore_main')}
            </button>
          )}

          {/* Alternative selections for Spotify */}
          {isSpotify && alternatives.length > 0 && (
            <div className="border-t border-slate-700/50 pt-3">
              <h3 className="mb-2 text-xs font-medium text-slate-400">{t('spotify_select_alternative')}</h3>
              <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                {alternatives.map((alt) => {
                  const isActive = !isMainActive && selectedVideoId === alt.video_id
                  return (
                    <div
                      key={alt.video_id}
                      role="button"
                      tabIndex={0}
                      aria-pressed={isActive}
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
                        <p className="truncate text-[11px] font-medium text-slate-200 underline hover:text-blue-400">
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

          {/* Compact row (Spotify only): which video will be used + predicted output name */}
          {isSpotify && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-slate-900/50 px-3 py-2 text-xs">
              <div className="min-w-0">
                <span className="text-slate-500">{selectedAlt ? t('spotify_use_this') : t('spotify_using_main')}:</span>{' '}
                <span className="font-medium text-slate-200">{activeTitle ?? '—'}</span>
                {activeChannel && <span className="text-slate-400"> · {activeChannel}</span>}
              </div>
              {activeDuration != null && (
                <span className="text-slate-400">{t('duration')}: {formatDuration(activeDuration)}</span>
              )}
            </div>
          )}
          {cleanTitle && activeTitle && (
            <p className="mt-1.5 truncate px-1 text-[11px] text-slate-500">
              {t('predicted_filename')}{' '}
              <span className="font-mono text-slate-400">{predictFilename(activeTitle, true)}</span>
            </p>
          )}

          {/* Spotify guide link when playlist error occurs */}
          {isSpotify && error && error.includes('spotify') && (
            <div className="mt-3 border border-slate-700 rounded-lg">
              <button
                type="button"
                onClick={() => setShowGuide(!showGuide)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    setShowGuide(!showGuide)
                  }
                }}
                className="w-full flex items-center justify-between px-4 py-2 text-left text-xs font-medium text-slate-300 transition hover:bg-slate-800/50"
              >
                <span>{t('spotify_guide_open')}</span>
                <span className="text-[10px]">{showGuide ? '▲' : '▼'}</span>
              </button>
              {showGuide && (
                <div className="px-4 py-3 text-xs text-slate-300 space-y-2">
                  <p>{t('spotify_guide_step_1')}</p>
                  <p>{t('spotify_guide_step_2')}</p>
                  <p>{t('spotify_guide_step_3')}</p>
                  <p>{t('spotify_guide_step_4')}</p>
                  <p>{t('spotify_guide_step_5')}</p>
                  <p className="mt-2 text-slate-500">{t('spotify_guide_security')}</p>
                  <div className="mt-2 flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        navigator.clipboard.writeText(`
${t('spotify_guide_title')}
${t('spotify_guide_step_1')}
${t('spotify_guide_step_2')}
${t('spotify_guide_step_3')}
${t('spotify_guide_step_4')}
${t('spotify_guide_step_5')}
${t('spotify_guide_security')}`).then(() => {
                          setCopyToast({ message: t('spotify_guide_copied'), visible: true });
                        });
                      }}
                      className="rounded-md px-2 py-0.5 text-xs font-medium bg-blue-600 text-white hover:bg-blue-500"
                    >
                      {t('spotify_guide_copy')}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowGuide(false)}
                      className="rounded-md px-2 py-0.5 text-xs font-medium bg-slate-700 text-slate-300 hover:bg-slate-600"
                    >
                      {t('spotify_guide_close')}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      )}

      {!analyzing && !error && !preview && (
        <p className="text-sm text-slate-500">{t('queue_empty')}</p>
      )}

      {/* Copy feedback toast */}
      {copyToast.visible && (
        <p className="mt-1 text-xs text-slate-400">{copyToast.message}</p>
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