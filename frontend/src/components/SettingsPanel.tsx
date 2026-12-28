import { useEffect, useState, Fragment } from 'react'
import { useI18n } from '../i18n/I18nProvider'
import { getApiBase } from '../apiBase'

/**
 * Returns the default download directory for the current platform.
 * Uses Tauri's native dialog or falls back to a cross-platform approach.
 * Note: The actual default is computed by the backend via DesktopSettings.default_download_dir().
 * This is just a display fallback for the UI when no setting is saved yet.
 */
function getDefaultDownloadDir(): string {
  // The backend API provides default_download_dir in the response
  // This function is only used as a last-resort fallback in the UI
  // We return an empty string and let the backend handle it properly
  // In Tauri desktop mode, the native dialog will pick a proper path
  return ''
}

interface DesktopSettings {
  download_dir: string
  default_bitrate: string
  default_download_dir: string
  store_path: string
  cookies_from_browser: string
  cookies_file: string
  cookies_enabled: boolean
  spotify_sp_dc: string
  spotify_oauth_token: string
}

// Fallback so the panel stays interactive even when the backend is slow or
// unreachable at startup: inputs work, and Save surfaces the network error.
const DEFAULT_SETTINGS: DesktopSettings = {
  download_dir: '',
  default_bitrate: '192',
  default_download_dir: '',
  store_path: '',
  cookies_from_browser: '',
  cookies_file: '',
  cookies_enabled: true,
  spotify_sp_dc: '',
  spotify_oauth_token: '',
}

export function SettingsPanel() {
  const { t } = useI18n()
  const [settings, setSettings] = useState<DesktopSettings>(DEFAULT_SETTINGS)
  const [backendOffline, setBackendOffline] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [saved, setSaved] = useState(false)
  const [selectedFolder, setSelectedFolder] = useState<string>('')
  const [saveMessage, setSaveMessage] = useState<string>('')
  const [isPickingFolder, setIsPickingFolder] = useState(false)
  const [showGuide, setShowGuide] = useState(false)

  // Load settings on mount / when panel becomes visible
  useEffect(() => {
    const loadSettings = async () => {
      try {
        const res = await fetch(`${getApiBase()}/api/desktop/settings`)
        if (res.ok) {
          const data = await res.json()
          setSettings({ ...DEFAULT_SETTINGS, ...data })
          // Use saved download_dir, or fall back to default_download_dir
          setSelectedFolder(data.download_dir || data.default_download_dir || '')
          setBackendOffline(false)
        } else {
          setBackendOffline(true)
        }
      } catch {
        // Backend still starting up or unreachable: keep the defaults so the
        // panel stays interactive; Save will surface the error.
        setBackendOffline(true)
      }
    }
    loadSettings()
  }, [])

  const patch = (p: Partial<DesktopSettings>) => {
    setSettings((s) => ({ ...s, ...p }))
    setDirty(true)
    setSaved(false)
    setSaveMessage('')
    setIsPickingFolder(false)
  }

  const save = async () => {
    const res = await fetch(`${getApiBase()}/api/desktop/settings`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...settings, download_dir: selectedFolder }),
    }).catch(() => null)
    if (!res) {
      setSaveMessage(t('err_network_backend'))
      window.setTimeout(() => setSaveMessage(''), 5000)
      setDirty(false)
      return
    }
    const data = await res.json().catch(() => null)
    if (!data?.ok) {
      setSaveMessage(t('err_unknown'))
      window.setTimeout(() => setSaveMessage(''), 5000)
      setDirty(false)
      return
    }
    // Update local state with the server's response
    setSettings((s) => ({ ...s, ...(data ?? {}) }))
    setBackendOffline(false)
    if (data?.download_dir) {
      setSelectedFolder(data.download_dir)
    }
    setDirty(false)
    setSaved(true)
    // Show save confirmation with the actual path saved
    const savedPath = data?.download_dir || selectedFolder
    setSaveMessage(savedPath ? t('settings_saved_with_path', { path: savedPath }) : t('settings_saved'))
    window.setTimeout(() => {
      setSaved(false)
      setSaveMessage('')
    }, 4500)
  }

  // Open native folder picker via Tauri invoke
  const handleBrowseClick = async () => {
    // Lock: prevent multiple simultaneous folder pickers
    if (isPickingFolder) return
    setIsPickingFolder(true)
    try {
      // Try Tauri's native dialog first (if available)
      const { invoke } = await import('@tauri-apps/api/core')
      const folder = await invoke<string>('pick_folder')
      if (folder) {
        setSelectedFolder(folder)
        patch({ download_dir: folder })
      }
    } catch {
      // Fallback to browser's File System Access API (directory picker)
      try {
        // @ts-ignore - File System Access API
        const handle = await (window as any).showDirectoryPicker({ mode: 'read' })
        const dirHandle = await handle.getDirectoryHandle()
        const folder = await dirHandle.name
        setSelectedFolder(folder)
        patch({ download_dir: folder })
      } catch {
        // Fallback: use the computed default download directory
        const defaultPath = getDefaultDownloadDir()
        setSelectedFolder(defaultPath)
        patch({ download_dir: defaultPath })
      }
    }
  }

  return (
    <section className="p-6 bg-slate-900 rounded-xl">
      <h2 className="text-xl font-bold text-slate-100 mb-6">{t('settings')}</h2>

      {/* Download directory */}
      <div className="mb-4">
        <label className="block text-xs font-medium text-slate-400">
          {t('settings_download_dir')}
        </label>
        <div className="flex items-center gap-2 min-w-0">
          {/* Folder badge display - read only, shows selected folder */}
          <div className="flex-1 min-w-0 rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 text-xs text-slate-300 min-h-[38px] flex items-center overflow-x-auto whitespace-nowrap scrollbar-hidden">
            {selectedFolder ? (
              <span className="font-mono block" title={selectedFolder}>
                {selectedFolder}
              </span>
            ) : (
              <span className="text-slate-500 italic block">
                {settings?.default_download_dir || t('settings_default_dir', { dir: '~/Downloads' })}
              </span>
            )}
          </div>
          {/* Browse button */}
          <button
            type="button"
            onClick={handleBrowseClick}
            className="rounded-md border border-slate-600 bg-slate-700 px-3 py-2 text-xs font-medium text-slate-300 hover:bg-slate-600 transition whitespace-nowrap shrink-0"
          >
            Browse
          </button>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          {t('settings_download_dir_hint')}
        </p>
      </div>

      {/* Cookies section */}
      <div className="mb-4">
        <label className="mb-2 block text-xs font-medium text-slate-400">{t('settings_cookies_title')}</label>
        <div className="mb-2 flex items-center gap-2">
          <input
            type="checkbox"
            checked={!!settings?.cookies_enabled}
            onChange={(e) => patch({ cookies_enabled: e.target.checked })}
            className="h-4 w-4 rounded accent-blue-600"
          />
          <span className="text-sm text-slate-300">{t('settings_cookies_use')}</span>
        </div>
        {settings?.cookies_enabled && (
          <Fragment>
            <label className="block text-xs font-medium text-slate-400">{t('settings_cookies_browser')}</label>
            <select
              value={settings.cookies_from_browser || ''}
              onChange={(e) => patch({ cookies_from_browser: e.target.value, cookies_file: '' })}
              className="mb-2 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-300"
            >
              <option value="">{t('settings_cookies_none')}</option>
              {['chrome', 'edge', 'firefox', 'brave', 'chromium', 'opera', 'vivaldi'].map((b) => (
                <option key={b} value={b}>{b}</option>
              ))}
            </select>
            <label className="block text-xs font-medium text-slate-400">{t('settings_cookies_file')}</label>
            <input
              type="text"
              value={settings.cookies_file || ''}
              onChange={(e) => patch({ cookies_file: e.target.value, cookies_from_browser: '' })}
              placeholder="C:\...\cookies.txt"
              className="mb-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-300 placeholder:text-slate-600"
            />
            <p className="text-xs text-slate-500 mb-4">{t('settings_cookie_note')}</p>
          </Fragment>
        )}
      </div>

      {/* Spotify session cookie - always visible */}
      <div className="mb-4">
        <label className="block text-xs font-medium text-slate-400">{t('settings_spotify_session')}</label>
        <input
          type="password"
          value={settings?.spotify_sp_dc || ''}
          onChange={(e) => patch({ spotify_sp_dc: e.target.value })}
          placeholder="sp_dc cookie value"
          className="mb-1 w-full rounded-lg border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-300 placeholder:text-slate-600"
        />
        <p className="text-xs text-slate-500">{t('settings_spotify_session_hint')}</p>
        <p className="text-xs text-slate-500">{t('spotify_guide_toggle')}</p>
        <div className="mt-3 border border-slate-700 rounded-lg">
          <button
            type="button"
            onClick={() => setShowGuide(!showGuide)}
            className="w-full flex items-center justify-between px-4 py-2 text-left text-xs font-medium text-slate-300 transition hover:bg-slate-800/50"
          >
            <span>{t('spotify_guide_title')}</span>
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
                    const guideText = [
                      t('spotify_guide_title'),
                      t('spotify_guide_step_1'),
                      t('spotify_guide_step_2'),
                      t('spotify_guide_step_3'),
                      t('spotify_guide_step_4'),
                      t('spotify_guide_step_5'),
                      t('spotify_guide_security')
                    ].join('\n');
                    navigator.clipboard.writeText(guideText).then(() => {
                      setSaveMessage(t('spotify_guide_copied'));
                      setTimeout(() => setSaveMessage(''), 5000);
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
      </div>

      {/* Backend status warning — clear feedback instead of inert fields */}
      {backendOffline && (
        <div className="mb-3 p-2 rounded-md bg-amber-900/30 border border-amber-700 text-amber-300 text-xs">
          {t('settings_backend_offline')}
        </div>
      )}

      {/* Save confirmation message */}
      {saveMessage && (
        <div className="mb-3 p-2 rounded-md bg-green-900/30 border border-green-700 text-green-300 text-xs">
          {saveMessage}
        </div>
      )}

      {/* Save button */}
      <button
        onClick={save}
        disabled={!dirty && !saved}
        className="w-full rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50 shadow-sm"
      >
        {saved ? t('settings_saved') : t('settings_save')}
      </button>
    </section>
  )
}