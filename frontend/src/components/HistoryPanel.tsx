import { useState } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import { useHistory, type HistoryItem } from '../useHistory'

export function HistoryPanel({ onRedownload }: { onRedownload: (item: HistoryItem) => void }) {
  const { t } = useI18n()
  const { items, clear } = useHistory()
  const [confirming, setConfirming] = useState(false)

  const doClear = () => {
    if (confirming) {
      clear()
      setConfirming(false)
    } else {
      setConfirming(true)
      setTimeout(() => setConfirming(false), 3000)
    }
  }

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-300">{t('history')}</h2>
        {items.length > 0 && (
          <button
            type="button"
            onClick={doClear}
            className={`rounded-md px-2 py-1 text-xs font-medium transition ${
              confirming
                ? 'bg-red-600 text-white'
                : 'border border-slate-600 text-slate-300 hover:bg-slate-700'
            }`}
          >
            {confirming ? t('history_clear_confirm') : t('history_clear')}
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="text-sm text-slate-500">{t('history_empty')}</p>
      ) : (
        <ul className="divide-y divide-slate-700">
          {items.map((it, i) => (
            <li key={i} className="flex items-center gap-3 py-2">
              {it.cover ? (
                <img
                  src={it.cover}
                  alt=""
                  className="h-12 w-20 flex-shrink-0 rounded object-cover"
                />
              ) : (
                <div className="h-12 w-20 flex-shrink-0 rounded bg-slate-700" />
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm">{it.title}</p>
                <p className="text-xs text-slate-500">
                  {new Date(it.downloaded_at).toLocaleString()}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onRedownload(it)}
                className="rounded-md border border-slate-600 px-2 py-1 text-xs text-slate-300 hover:bg-slate-700"
              >
                {t('retry')}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
