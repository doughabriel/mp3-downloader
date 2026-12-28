import { useState } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import { formatError } from '../i18n/translations'
import { convertPlaylistManual, ApiError, type Preview } from '../api'

interface Props {
  sourceUrl: string
  preview: Preview
  bitrate: string
  cleanTitle: boolean
  /** Called when the user submits the pasted tracks and a job is started. */
  onConverted: (jobId: string, title: string, trackCount: number) => void
  /** Optional: function to open the import tutorial modal. When omitted, the
   *  tutorial button is hidden (component stays usable without a host modal). */
  showTutorial?: () => void
}

// ---------------------------------------------------------------------------
// Auto-opened panel for the Spotify "0 tracks / WAF blocked" case.
// The user pastes the track list ("Artist - Title | 3:42", CSV or JSON);
// the backend parses it, matches each track on YouTube, and starts the job.
// ---------------------------------------------------------------------------

export function ManualTrackInput({ sourceUrl, preview, bitrate, cleanTitle, onConverted, showTutorial }: Props) {
  const { t, lang } = useI18n()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const title = preview.playlist_title ?? preview.title ?? ''
  const titleAvailable = preview.title_available !== false

  const submit = async () => {
    if (!text.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      const res = await convertPlaylistManual(sourceUrl, bitrate, cleanTitle, text, title)
      if (res.ok) {
        onConverted(res.job_id, title, res.tracks)
      } else {
        setError(formatError(lang, res.error_code, res.error_message))
      }
    } catch (e) {
      setError(e instanceof ApiError ? formatError(lang, e.code, e.message) : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-xl border border-amber-700/60 bg-amber-900/15 p-4">
      <div className="mb-2 flex items-center gap-2">
        <h2 className="text-sm font-semibold text-amber-300">{t('spotify_manual_title')}</h2>
        <span className="rounded-full bg-amber-900/50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-200">
          {preview.playlist_id ?? ''}
        </span>
      </div>

      {!titleAvailable && (
        <p className="mb-2 rounded-md bg-red-900/30 px-3 py-2 text-xs text-red-300">
          {t('spotify_manual_warning')}
        </p>
      )}
      <p className="text-xs text-amber-200/80">{t('spotify_manual_hint')}</p>

      <label className="mt-3 block text-xs font-medium text-slate-400">{t('spotify_manual_label')}</label>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={t('spotify_manual_placeholder')}
        rows={6}
        spellCheck={false}
        className="mt-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 font-mono text-sm placeholder:text-slate-500 focus:border-blue-500 focus:outline-none"
      />

      <div className="mt-2 flex flex-col gap-1">
        <button
          type="button"
          onClick={() => {
            // Show file input for CSV/TXT import
            const input = document.createElement('input')
            input.type = 'file'
            input.accept = '.csv,.txt'
            input.onchange = async (e) => {
              const target = e.target as HTMLInputElement
              const file = target.files?.[0]
              if (file) {
                const text = await file.text()
                setText(text)
              }
            }
            input.click()
          }}
          className="flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-800/20"
        >
          {t('spotify_import_csv_txt')}
        </button>
        {showTutorial && (
          <button
            type="button"
            onClick={showTutorial}
            className="flex items-center justify-center rounded-lg border border-amber-700/60 bg-amber-900/15 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-800/20"
          >
            {t('spotify_tutorial_title')}
          </button>
        )}
      </div>

      {error && (
        <p className="mt-2 rounded-md bg-red-900/40 px-3 py-2 text-xs text-red-300">{error}</p>
      )}

      <button
        type="button"
        onClick={submit}
        disabled={busy || !text.trim()}
        className="mt-3 w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {busy ? t('spotify_manual_converting') : t('spotify_manual_convert')}
      </button>
    </section>
  )
}
