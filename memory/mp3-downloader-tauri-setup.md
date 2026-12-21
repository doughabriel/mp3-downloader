---
name: mp3-downloader-tauri-setup
description: Tauri 2 Windows desktop app setup with auto-start Python backend
metadata:
  type: project
---

## Summary of changes

### 1. `.env` configuration
- Set `APP_MODE=local` (was `web`) to enable personal/desktop mode with cookie support and user-selected download folders.

### 2. Tauri 2 initialization
- Installed `@tauri-apps/cli` via npm
- Ran `npx @tauri-apps/cli init` to create `src-tauri/` directory with `tauri.conf.json`, `Cargo.toml`, and Rust source files
- Updated `tauri.conf.json` with product name "MP3 Downloader" and window settings

### 3. Frontend build
- Built frontend with `npm run build` in `frontend/`
- Copied `frontend/dist/` to project root `dist/` (where Tauri expects `../dist`)

### 4. Auto-start Python backend
- Updated `src-tauri/src/main.rs` to auto-start the Python FastAPI backend on app launch
- Uses PowerShell to launch `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` in the background
- Polls port 8000 to confirm the backend is ready before the UI becomes fully available

### 5. Build output
- `npx @tauri-apps/cli build` completed successfully
- Produced NSIS installer: `src-tauri/target/release/bundle/nsis/MP3 Downloader_0.1.0_x64-setup.exe` (1.95 MiB)
- Produced MSI installer: `src-tauri/target/release/bundle/msi/MP3 Downloader_0.1.0_x64_en-US.msi` (2.94 MiB)
- Runtime executable: `src-tauri/target/release/app.exe` (9.25 MiB)

### Usage
- launching `MP3 Downloader_0.1.0_x64-setup.exe` installs the app
- The first launch auto-starts the Python backend (no need to run `AVVIA.bat`)
- yt-dlp and FFmpeg are picked up from the system PATH or configured via `.env` (`YTDLP_PATH`, `FFMPEG_PATH`)
- Cookie authentication works in `APP_MODE=local` via the Admin panel or by selecting `cookies.txt`