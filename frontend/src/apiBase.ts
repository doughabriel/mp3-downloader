// Single source for the backend base URL. In the Tauri app the Rust shell
// injects the actually-chosen port via `window.__MP3_BACKEND_PORT__` (see
// src-tauri/src/lib.rs); in dev / a browser we fall back to 8000.
// In development, Vite proxies to 8000, so we can call 8000 directly.
export const getApiBase = () => {
  const injectedPort = (window as any).__MP3_BACKEND_PORT__ as number | undefined
  return injectedPort ? `http://127.0.0.1:${injectedPort}` : 'http://127.0.0.1:8000'
}
