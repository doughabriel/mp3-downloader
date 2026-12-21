import { useI18n } from '../i18n/I18nProvider'

export const BITRATES = [
  { kbps: '128', mb_per_min: 0.95 },
  { kbps: '192', mb_per_min: 1.44 },
  { kbps: '256', mb_per_min: 1.92 },
  { kbps: '320', mb_per_min: 2.4 },
] as const

interface Props {
  bitrate: string
  onBitrateChange: (b: string) => void
  cleanTitle: boolean
  onCleanTitleChange: (v: boolean) => void
  onConvert: () => void
  canConvert: boolean
  isConverting: boolean
  durationSeconds?: number | null
}

/** Stima il peso del file MP3 in MB */
function estimateMB(bitrate: string, durationSeconds: number): string {
  const bit = BITRATES.find(b => b.kbps === bitrate)
  if (!bit || durationSeconds <= 0) return '—'
  const mb = (durationSeconds / 60) * bit.mb_per_min
  return `~${mb.toFixed(1)} MB`
}

export function ConvertOptions({
  bitrate,
  onBitrateChange,
  cleanTitle,
  onCleanTitleChange,
  onConvert,
  canConvert,
  isConverting,
  durationSeconds,
}: Props) {
  const { t } = useI18n()

  return (
    <section className="rounded-2xl border border-slate-700 bg-slate-800/60 p-6">
      <h2 className="mb-4 text-sm font-semibold text-slate-300 capitalize">{t('audio_quality')}</h2>

      <div className="mb-6">
        <label className="mb-2 block text-xs font-medium text-slate-400">{t('bitrate')}</label>
        <div className="flex flex-col gap-2 sm:flex-row sm:gap-3">
          {BITRATES.map((b) => {
            const sizeLabel = durationSeconds ? estimateMB(b.kbps, durationSeconds) : '—'
            return (
              <button
                key={b.kbps}
                type="button"
                role="radio"
                aria-checked={bitrate === b.kbps}
                onClick={() => onBitrateChange(b.kbps)}
                className={`flex-1 min-w-24 rounded-lg border px-3 py-2 text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                  bitrate === b.kbps
                    ? 'border-blue-500 bg-blue-600 text-white'
                    : 'border-slate-600 bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span>{b.kbps} kbps</span>
                  <span className="text-xs text-slate-400">{sizeLabel}</span>
                </div>
                <span className="text-xs block mt-1">{t(`bitrate_${b.kbps}`)}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="mb-6">
        <label className="mb-2 block text-xs font-medium text-slate-400">
          {t('clean_title_label')}
        </label>
        <div className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={cleanTitle}
            onChange={(e) => onCleanTitleChange(e.target.checked)}
            className="h-4 w-4 rounded border-slate-600 bg-slate-700 accent-blue-600"
          />
          <span>
            <span className="block text-sm font-medium">{t('clean_title_label')}</span>
            <span className="block text-xs text-slate-500">{t('clean_title_hint')}</span>
          </span>
        </div>
      </div>

      <button
        type="button"
        onClick={onConvert}
        disabled={!canConvert}
        className="w-full rounded-lg bg-green-600 px-6 py-3 text-sm font-semibold text-white hover:bg-green-500 disabled:cursor-not-allowed disabled:opacity-50 shadow-sm"
      >
        {canConvert ? (isConverting ? t('convert_starting') : t('convert')) : t('err_no_tracks_selected')}
      </button>
    </section>
  )
}