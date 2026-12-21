import { useState, type FormEvent } from 'react'
import { useI18n } from '../i18n/I18nProvider'

interface Props {
  value: string
  onChange: (v: string) => void
  onAnalyze: (url: string) => void
  busy: boolean
}

export function LinkInput({ value, onChange, onAnalyze, busy }: Props) {
  const { t } = useI18n()
  const [clipboardMsg, setClipboardMsg] = useState<string | null>(null)

  const tryPasteFromClipboard = async () => {
    try {
      const text = await navigator.clipboard.readText()
      if (text.trim()) {
        onChange(text.trim())
        onAnalyze(text.trim())
      }
    } catch {
      setClipboardMsg(t('paste_clipboard_unavailable'))
    }
  }

  const form = (e: FormEvent) => {
    e.preventDefault()
    if (value.trim() && !busy) onAnalyze(value.trim())
  }

  return (
    <div className="space-y-2">
      <form onSubmit={form} className="flex flex-col gap-2 sm:flex-row">
        <input
          value={value}
          onChange={(e) => {
            onChange(e.target.value)
            setClipboardMsg(null)
          }}
          placeholder={t('link_placeholder')}
          disabled={busy}
          aria-label="YouTube URL"
          className="flex-1 rounded-lg border border-slate-600 bg-slate-800 px-3 py-2.5 text-sm placeholder:text-slate-500 focus:border-blue-500 focus:outline-none disabled:opacity-50"
        />
        <div className="flex gap-2">
          <button
            type="button"
            onClick={tryPasteFromClipboard}
            disabled={busy}
            className="rounded-lg border border-slate-600 bg-slate-700 px-3 py-2.5 text-sm font-medium hover:bg-slate-600 disabled:opacity-50"
          >
            {t('paste_link')}
          </button>
          <button
            type="submit"
            disabled={busy || !value.trim()}
            className="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
          >
            {busy ? '…' : t('analyze')}
          </button>
        </div>
      </form>
      {clipboardMsg && <p className="text-xs text-amber-400">{clipboardMsg}</p>}
    </div>
  )
}
