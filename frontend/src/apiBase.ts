// Single source for the backend base URL. In the Tauri app the Rust shell
// injects the actually-chosen port via `window.__MP3_BACKEND_PORT__` (see
// src-tauri/src/lib.rs); in dev / a browser we fall back to VITE_API_BASE
// or 8000.
const injectedPort = (window as any).__MP3_BACKEND_PORT__ as number | undefined

export const API_BASE =
  import.meta.env.VITE_API_BASE ??
  (injectedPort ? `http://127.0.0.1:${injectedPort}` : 'http://127.0.0.1:8000')
