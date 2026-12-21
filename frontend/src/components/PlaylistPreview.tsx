import { useState, useMemo } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import type { PlaylistItem } from '../api'
import { formatDuration } from './Preview'

// Frontend mirror of backend clean_title patterns (subset for common cases)
const PROMO_PATTERNS = [
  /\s*[|/]\s*(?:videoclip|video|music\s?video|clip)\s+(?:oficial|ufficiale|official|original)\b/gi,
  /\s*[|/]\s*(?:videoclip|video|music\s?video|clip)\s*$/gi,
  /\s*[|/]\s*(?:official|ufficiale|oficial|original)\s*$/gi,
  /\(official (?:video|audio|lyrics|lyric|music video)\)/gi,
  /\[official (?:video|audio|lyrics|lyric|music video)\]/gi,
  /\(video ufficiale\)/gi,
  /\[audio ufficiale\]/gi,
  /\(lyrics\)/gi,
  /\[lyrics\]/gi,
  /\(official\)/gi,
  /\[official\]/gi,
  /\(music video\)/gi,
  /\[music video\]/gi,
  /\(clip\)/gi,
  /\[clip\]/gi,
  /\(live\)/gi,
  /\[live\]/gi,
  /\(remix\)/gi,
  /\[remix\]/gi,
  /\(remastered\)/gi,
  /\[remastered\]/gi,
  /\(explicit\)/gi,
  /\[explicit\]/gi,
  /\((?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\)/gi,
  /\[(?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\]/gi,
]

function cleanTitleFrontend(title: string, enabled: boolean): string {
  if (!enabled || !title) return title || ''
  let t = title.trim()
  for (const pat of PROMO_PATTERNS) {
    t = t.replace(pat, '')
  }
  // Collapse whitespace, trim dangling separators
  t = t.replace(/[ \t]+/g, ' ').trim()
  t = t.replace(/^[-–—:|]+ */, '')
  t = t.replace(/ *[-–—:|]+$/, '').trim()
  return t
}

interface Props {
  title: string
  items: PlaylistItem[]
  cover: string | null
  channel: string | null
  /** Selected track indexes (1-based). */
  selected: Set<number>
  onToggle: (index: number) => void
  onToggleAll: (select: boolean) => void
  /** Convert "only selected" vs "all" */
  scope: 'selected' | 'all'
  onScopeChange: (s: 'selected' | 'all') => void
  /** Whether to clean titles in the preview */
  cleanTitle: boolean
}

export function PlaylistPreview({
  title,
  items,
  cover,
  channel,
  selected,
  onToggle,
  onToggleAll,
  scope,
  onScopeChange,
  cleanTitle,
}: Props) {
  const { t } = useI18n()

  // Clean titles for display when the option is enabled
  const displayedItems = useMemo(() =>
    cleanTitle ? items.map(it => ({ ...it, title: cleanTitleFrontend(it.title || '', true) })) : items,
    [items, cleanTitle]
  )

  // Pagination in chunks of 60 to stay smooth with 100+ items.
  const [visibleCount, setVisibleCount] = useState(60)
  const shown = displayedItems.slice(0, visibleCount)

  const radio = (value: 'selected' | 'all') => (
    <label className="flex cursor-pointer items-center gap-2 text-sm">
      <input
        type="radio"
        name="playlist-scope"
        checked={scope === value}
        onChange={() => onScopeChange(value)}
        className="accent-blue-600"
      />
      {t(value === 'selected' ? 'selected_only' : 'all_tracks')}
    </label>
  )

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <div className="mb-3 flex items-center gap-3">
        {cover && (
          <img src={cover} alt="" className="h-16 w-16 rounded object-cover" />
        )}
        <div className="min-w-0 flex-1">
          <p className="truncate text-base font-medium">{title}</p>
          {channel && (
            <p className="text-xs text-slate-400">
              {t('channel')}: {channel}
            </p>
          )}
          <p className="mt-1 text-xs text-slate-500">
            {t('playlist_items_count', { n: items.length })} ·{' '}
            {t('selected_count', { n: selected.size, total: items.length })}
          </p>
        </div>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => onToggleAll(true)}
          className="rounded-md border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700"
        >
          {t('select_all')}
        </button>
        <button
          type="button"
          onClick={() => onToggleAll(false)}
          className="rounded-md border border-slate-600 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-700"
        >
          {t('deselect_all')}
        </button>
        <div className="ml-auto flex gap-3">
          {radio('selected')}
          {radio('all')}
        </div>
      </div>

      <ul className="max-h-96 space-y-1 overflow-y-auto pr-1">
        {shown.map((it) => {
          const checked = selected.has(it.index)
          return (
            <li
              key={it.index}
              className={`flex items-center gap-3 rounded-lg px-2 py-1.5 ${
                checked ? 'bg-blue-900/30' : 'hover:bg-slate-700/40'
              }`}
            >
              <input
                type="checkbox"
                checked={checked}
                onChange={() => onToggle(it.index)}
                aria-label={`Track ${it.index}`}
                className="h-4 w-4 flex-shrink-0 rounded border-slate-500 bg-slate-700 accent-blue-600"
              />
              {it.thumbnail_url && (
                <img
                  src={it.thumbnail_url}
                  alt=""
                  loading="lazy"
                  className="h-10 w-16 flex-shrink-0 rounded object-cover"
                />
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm">
                  <span className="mr-1 text-xs text-slate-500">{it.index}.</span>
                  {it.title || '—'}
                </p>
                {it.channel && (
                  <p className="truncate text-xs text-slate-500">{it.channel}</p>
                )}
              </div>
              {it.duration_seconds != null && (
                <span className="text-xs tabular-nums text-slate-400">
                  {formatDuration(it.duration_seconds)}
                </span>
              )}
            </li>
          )
        })}
      </ul>

      {items.length > visibleCount && (
        <button
          type="button"
          onClick={() => setVisibleCount((v) => v + 60)}
          className="mt-2 w-full rounded-lg border border-slate-600 py-2 text-xs text-slate-300 hover:bg-slate-700"
        >
          Mostra altre tracce…
        </button>
      )}
    </section>
  )
}
