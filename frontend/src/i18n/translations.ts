// ---------------------------------------------------------------------------
// Centralised i18n — all user-facing strings live here (never inside a
// component). Two languages: Italian (default) and English.
// ---------------------------------------------------------------------------

export type Lang = "it" | "en";

type Dict = Record<string, string>;

const it: Dict = {
  app_name: "YouTube to MP3 Converter",
  app_tagline: "Converti YouTube e playlist in MP3 di alta qualità",
  link_placeholder: "Incolla un link YouTube o playlist qui…",
  analyze: "Analizza",
  analyze_short: "Analizza",
  analyzing: "Analisi in corso…",
  paste_link: "Incolla link",
  paste_clipboard_unavailable:
    "L'accesso agli appunti non è disponibile in questo browser: incolla il link manualmente (Ctrl+V).",
  preview_title: "Anteprima",
  preview_single: "Video singolo",
  preview_playlist: "Playlist",
  channel: "Canale",
  duration: "Durata",
  type_video: "Video",
  type_playlist: "Playlist",
  audio_quality: "Qualità audio",
  bitrate: "Bitrate",
  bitrate_hint: "192 kbps è un buon compromesso tra qualità e dimensione del file.",
  clean_title_label: "Pulisci titolo automaticamente",
  clean_title_hint: "Rimuove diciture promozionali come (Official Video), [4K], (Lyrics) dal titolo e dal nome file.",
  convert: "Converti in MP3",
  convert_starting: "Avvio conversione…",
  converting: "Conversione in corso…",
  queue: "Coda download",
  queue_empty: "Nessuna conversione in corso.",
  state_pending: "In attesa",
  state_downloading: "In download…",
  state_converting: "Conversione MP3…",
  state_done: "Completato",
  state_error: "Errore",
  download: "Scarica",
  track_file: "Apri posizione",
  track_file_hint: "File salvato come:",
  err_invalid_url: "URL non valido",
  err_connection_timeout: "Timeout di connessione",
  err_no_preview: "Nessun'anteprima disponibile. Riprova o incolla il link.",
  err_track_not_found: "Traccia non trovata",
  err_playlist_not_found: "Playlist non trovata",
  err_cancelled: "Operazione annullata",
  err_conversion_failed: "Conversione fallita",
  err_no_tracks_selected: "Nessuna traccia selezionata",
  err_queue_full: "Coda piena",
  err_csv_parse: "Errore nel parsing del file CSV",
  err_csv_empty: "Il file CSV è vuoto",
  err_csv_invalid: "File CSV non valido",
  spotify_login: "Accedi a Spotify",
  spotify_login_link: "https://accounts.spotify.com",
  spotify_tutorial_title: "Come importare una playlist Spotify",
  spotify_tutorial_close: "Chiudi",
  spotify_tutorial_step1_title: "Esporta la tua playlist",
  spotify_tutorial_step1_item1: "Apri Exportify (https://exportify.net) nel browser.",
  spotify_tutorial_step1_item2: "Clicca 'Get Started' e accedi con il tuo account Spotify (Funziona anche con account Free).",
  spotify_tutorial_step1_item3: "Trova la tua playlist e clicca 'Esporta' → scarica un file .csv sul PC.",
  spotify_tutorial_step1_item4: "Torna qui, clicca 'Importa CSV' e seleziona quel file .csv.",
  spotify_tutorial_step2_title: "Cosa succede dopo",
  spotify_tutorial_step2_item1: "L'app cerca ogni brano su YouTube e lo prepara per il download in MP3.",
  spotify_tutorial_step2_item2: "Viene cercato automaticamente su YouTube",
  spotify_tutorial_step3_title: "Risultati",
  spotify_truncated_warning: "Solo {count} di {limit} tracce trovate. Questa è una limitazione della pagina embed di Spotify. Usa l'importazione CSV o la ricerca su YouTube per le playlist complete.",
  spotify_import_csv: "Importa CSV",
  spotify_youtube_search: "Cerca su YouTube",
  spotify_manual_placeholder:
    "Artista - Titolo | 3:42\nAltro Artista - Altro Titolo | 4:00\n(o CSV: Artista,Titolo,Durata / JSON: [{\"title\":\"…\",\"artist\":\"…\",\"duration_ms\":222000}])",
  spotify_manual_label: "Brani (uno per riga)",
  spotify_manual_convert: "Converti i brani manuali",
  spotify_manual_empty: "Incolla almeno un brano nel formato indicato.",
  spotify_manual_converting: "In accodamento…",
  err_no_manual_tracks: "Nessuna traccia valida: controlla il formato dell'inserimento.",
  sample_copied: "Esempio copiato negli appunti",
  sample_copy_failed: "Impossibile copiare l'esempio",
  err_invalid_spotify_url: "URL Spotify non valido",
  err_spotify_not_supported: "Spotify non supportato",
  // UI for PlaylistPreview.tsx
  settings: "Impostazioni",
  playlist_items_count: "{n} tracce",
  selected_count: "{n} selezionate su {total}",
  select_all: "Seleziona tutto",
  deselect_all: "Deseleziona tutto",
  selected_only: "Solo selezionate",
  all_tracks: "Tutte le tracce",
  history: "Cronologia",
  history_clear: "Svuota cronologia",
  history_clear_confirm: "Svuota tutto?",
  history_empty: "Nessun file scaricato",
  // Bitrate labels
  bitrate_128: "128 kbps",
  bitrate_192: "192 kbps",
  bitrate_256: "256 kbps",
  bitrate_320: "320 kbps",
};

const en: Dict = {
  app_name: "YouTube to MP3 Converter",
  app_tagline: "Convert YouTube videos and playlists into high-quality MP3",
  link_placeholder: "Paste a YouTube video or playlist link here…",
  analyze: "Analyze",
  analyze_short: "Analyze",
  analyzing: "Analyzing",
  paste_link: "Paste Link",
  paste_clipboard_unavailable:
    "Clipboard access is not available in this browser: paste the link manually (Ctrl+V).",
  preview_title: "Preview",
  preview_single: "Single video",
  preview_playlist: "Playlist",
  channel: "Channel",
  duration: "Duration",
  type_video: "Video",
  type_playlist: "Playlist",
  audio_quality: "Audio quality",
  bitrate: "Bitrate",
  bitrate_hint: "192 kbps is a good compromise between quality and file size.",
  clean_title_label: "Clean title automatically",
  clean_title_hint: "Removes promotional words like (Official Video), [4K], (Lyrics) from the title and the file name.",
  convert: "Convert to MP3",
  convert_starting: "Starting conversion…",
  converting: "Converting…",
  queue: "Download queue",
  queue_empty: "No conversion in progress.",
  state_pending: "Waiting",
  state_downloading: "Downloading…",
  state_converting: "Converting MP3…",
  state_done: "Completed",
  state_error: "Error",
  download: "Download",
  track_file: "Open location",
  track_file_hint: "File saved as:",
  err_invalid_url: "Invalid URL",
  err_connection_timeout: "Connection timeout",
  err_no_preview: "No preview available. Try again or paste the link.",
  err_track_not_found: "Track not found",
  err_playlist_not_found: "Playlist not found",
  err_cancelled: "Cancelled",
  err_conversion_failed: "Conversion failed",
  err_no_tracks_selected: "No tracks selected",
  err_queue_full: "Queue full",
  err_csv_parse: "CSV parse error",
  err_csv_empty: "CSV file is empty",
  err_csv_invalid: "Invalid CSV file",
  spotify_login: "Log in to Spotify",
  spotify_login_link: "https://accounts.spotify.com",
  spotify_tutorial_title: "How to import a Spotify playlist",
  spotify_tutorial_close: "Close",
  spotify_tutorial_step1_title: "Export your playlist",
  spotify_tutorial_step1_item1: "Open Exportify (https://exportify.net) in the browser.",
  spotify_tutorial_step1_item2: "Click 'Get Started' and log in with your Spotify account (Works with Free accounts too).",
  spotify_tutorial_step1_item3: "Find your playlist and click 'Export' → download a .csv file to your PC.",
  spotify_tutorial_step1_item4: "Come back here, click 'Import CSV' and select that .csv file.",
  spotify_tutorial_step2_title: "What happens next",
  spotify_tutorial_step2_item1: "The app searches each track on YouTube and prepares it for MP3 download.",
  spotify_tutorial_step2_item2: "YouTube search is performed automatically",
  spotify_tutorial_step3_title: "Results",
  spotify_truncated_warning: "Only {count} of {limit} tracks found. This is a limitation of the Spotify embed page. Use CSV import or YouTube search for full playlists.",
  spotify_import_csv: "Import CSV",
  spotify_youtube_search: "Search on YouTube",
  spotify_manual_placeholder:
    "Artist - Title | 3:42\nOther Artist - Other Title | 4:00\n(o CSV: Artist,Title,Duration / JSON: [{\"title\":\"…\",\"artist\":\"…\",\"duration_ms\":222000}])",
  spotify_manual_label: "Tracks (one per line)",
  spotify_manual_convert: "Convert tracks manually",
  spotify_manual_empty: "Paste at least one track in the indicated format.",
  spotify_manual_converting: "Queuing…",
  err_no_manual_tracks: "No valid tracks: check the input format.",
  sample_copied: "Example copied to clipboard",
  sample_copy_failed: "Failed to copy example",
  err_invalid_spotify_url: "Invalid Spotify URL",
  err_spotify_not_supported: "Spotify not supported",
  // UI for PlaylistPreview.tsx
  settings: "Settings",
  playlist_items_count: "{n} tracks",
  selected_count: "{n} selected of {total}",
  select_all: "Select all",
  deselect_all: "Deselect all",
  selected_only: "Selected only",
  all_tracks: "All tracks",
  history: "History",
  history_clear: "Clear history",
  history_clear_confirm: "Clear all?",
  history_empty: "No downloaded files",
  // Bitrate labels
  bitrate_128: "128 kbps",
  bitrate_192: "192 kbps",
  bitrate_256: "256 kbps",
  bitrate_320: "320 kbps",
};

export const translations: Record<Lang, Dict> = { it, en };

export const DEFAULT_LANG: Lang = "it";
export const STORAGE_KEY_LANG = "mp3downloader.lang";

export function getDict(lang: Lang): Dict {
  return translations[lang] ?? translations[DEFAULT_LANG];
}

/**
 * Compose the user-facing text for a backend error: the translated label
 * (when one exists for the code) plus the real detail coming from the
 * backend (yt-dlp / FFmpeg message), so the user always sees WHY it failed.
 */
export function formatError(lang: Lang, code: string | null | undefined, detail?: string | null): string {
  if (!code) return detail ?? "—";
  const key = `err_${code}`;
  const base = getDict(lang)[key] ?? getDict(DEFAULT_LANG)[key];
  const hasDetail = !!detail && detail !== code && detail.trim() !== "";
  if (!base) return hasDetail ? (detail as string) : code;
  if (!hasDetail) return base;
  return `${base} (${detail})`;
}