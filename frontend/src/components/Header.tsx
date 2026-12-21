import { useI18n, type Lang } from '../i18n/I18nProvider'

interface Props {
  onSettingsClick?: () => void
}

export function Header({ onSettingsClick }: Props) {
  const { lang, setLang, t, theme, toggleTheme } = useI18n()

  const opts: Lang[] = ['it', 'en']

  return (
    <header className="border-b border-slate-700 bg-slate-950/60 px-6 py-4 sm:px-6">
      <div className="flex items-center justify-between gap-4">
        <div className="flex items-center gap-4 flex-1 min-w-0">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-600 text-lg font-bold text-white flex-shrink-0">
            ♪
          </div>
          <div className="min-w-0">
            <h1 className="text-xl font-semibold leading-tight sm:text-2xl truncate">
              {t('app_name')}
            </h1>
            <p className="hidden text-sm text-slate-400 sm:block truncate">
              {t('app_tagline')}
            </p>
          </div>
        </div>

        {/* Controls: settings button + theme toggle + language selector */}
        <div className="flex items-center gap-3 flex-shrink-0">
          {/* Settings button - top right */}
          {onSettingsClick && (
            <button
              type="button"
              onClick={onSettingsClick}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium transition rounded-full border border-slate-600 bg-slate-800 text-slate-300 hover:bg-slate-700"
              title={t('settings')}
            >
              ⚙️ <span className="hidden sm:inline">{t('settings')}</span>
            </button>
          )}

          {/* Theme toggle */}
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium transition rounded-full border border-slate-600 bg-slate-800 text-slate-300 hover:bg-slate-700"
            title={t('theme_toggle')}
          >
            {theme === 'dark' ? '🌙' : '☀️'}
            <span>{theme === 'dark' ? t('theme_dark') : t('theme_light')}</span>
          </button>

          {/* Language selector - top right, well spaced */}
          <div className="inline-flex overflow-hidden rounded-full border border-slate-600">
            {opts.map((o) => (
              <button
                key={o}
                type="button"
                onClick={() => setLang(o)}
                className={`px-3 py-1.5 text-xs font-medium transition ${
                  lang === o
                    ? 'bg-blue-600 text-white'
                    : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                }`}
              >
                {o.toUpperCase()}
              </button>
            ))}
          </div>
        </div>
      </div>
    </header>
  )
}