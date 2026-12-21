import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import {
  DEFAULT_LANG,
  getDict,
  STORAGE_KEY_LANG,
  type Lang,
} from './translations'

export type { Lang }

export type Theme = 'light' | 'dark'

interface I18nContextValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: (key: string, vars?: Record<string, string | number>) => string
  theme: Theme
  setTheme: (t: Theme) => void
  toggleTheme: () => void
}

const I18nContext = createContext<I18nContextValue | null>(null)

function readStoredLang(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY_LANG)
    if (v === 'it' || v === 'en') return v
  } catch {
    /* storage unavailable */
  }
  return DEFAULT_LANG
}

function readStoredTheme(): Theme {
  try {
    const v = localStorage.getItem('mp3downloader.theme')
    if (v === 'light' || v === 'dark') return v
  } catch {
    /* storage unavailable */
  }
  return 'light' // default to light mode
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(readStoredLang)
  const [theme, setThemeState] = useState<Theme>(readStoredTheme)

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY_LANG, lang)
    } catch {
      /* ignore */
    }
    document.documentElement.lang = lang
  }, [lang])

  useEffect(() => {
    try {
      localStorage.setItem('mp3downloader.theme', theme)
    } catch {
      /* ignore */
    }
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      const dict = getDict(lang)
      let s: string = dict[key] ?? getDict(DEFAULT_LANG)[key] ?? key
      if (vars) {
        for (const [k, v] of Object.entries(vars)) {
          s = s.replace(`{${k}}`, String(v))
        }
      }
      return s
    },
    [lang],
  )

  const setTheme = useCallback((newTheme: Theme) => {
    setThemeState(newTheme)
  }, [])

  const toggleTheme = useCallback(() => {
    setThemeState(prev => prev === 'dark' ? 'light' : 'dark')
  }, [])

  const value = useMemo(() => ({
    lang,
    setLang: setLangState,
    t,
    theme,
    setTheme,
    toggleTheme
  }), [lang, t, theme])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n must be used within I18nProvider')
  return ctx
}
