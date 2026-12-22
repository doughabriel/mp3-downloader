// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::env;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::Duration;

const CREATE_NO_WINDOW: u32 = 0x08000000;

/// Writable app-data dir for startup logs + backend runtime data (temp, logs,
/// downloads). Lives in %APPDATA% so it works even in a per-machine install
/// and yt-dlp can self-update without touching the (possibly read-only)
/// install dir.
fn data_dir() -> PathBuf {
    let appdata = env::var("APPDATA").unwrap_or_default();
    let dir = Path::new(&appdata).join("mp3-downloader");
    let _ = std::fs::create_dir_all(&dir);
    dir
}

/// Root of the bundled runtime. Tauri places `bundle.resources` next to the
/// .exe (NSIS install dir in prod, target/<profile> in dev), giving:
///   <root>/python/python.exe   portable CPython + site-packages (yt-dlp, uvicorn, pip)
///   <root>/backend/app/...     the FastAPI backend source
///   <root>/bin/ffmpeg.exe      static ffmpeg build
fn resource_root() -> PathBuf {
    if let Ok(root) = env::var("YTDLP_RESOURCE_ROOT") {
        return PathBuf::from(root);
    }
    env::current_exe()
        .ok()
        .and_then(|exe| exe.parent().map(|p| p.to_path_buf()))
        .unwrap_or_default()
}

/// Prefer 8000; otherwise the next free port up to 8100.
/// shortcut: check-then-bind race vs uvicorn, acceptable — a lost port
/// surfaces as a bind error in backend.log, never as silent wrong behavior.
fn pick_backend_port() -> u16 {
    for port in 8000..8100 {
        if TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return port;
        }
    }
    8000
}

fn is_port_listening(port: u16) -> bool {
    match thread::spawn(move || TcpStream::connect(("127.0.0.1", port)))
        .join()
    {
        Ok(Ok(_)) => true,
        _ => false,
    }
}

fn append_logs(log_dir: &Path, content: &str) {
    let _ = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(log_dir.join("tauri_startup.log"))
        .and_then(|mut f| f.write_all(content.as_bytes()));
}

/// Stream a captured pipe into backend.log on a detached thread.
fn log_pipe(stream: impl Read + Send + 'static, tag: &str, log_dir: &Path) {
    let log_dir = log_dir.to_path_buf();
    let tag = tag.to_string();
    thread::spawn(move || {
        for line in BufReader::new(stream).lines() {
            if let Ok(line) = line {
                let _ = std::fs::OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(log_dir.join("backend.log"))
                    .and_then(|mut f| f.write_all(format!("{} {}\n", tag, line).as_bytes()));
            }
        }
    });
}

/// Spawn the bundled backend with CREATE_NO_WINDOW; stdout/stderr -> backend.log.
fn start_backend(root: &Path, port: u16, data_dir: &Path, log_dir: &Path) {
    let python_exe = root.join("python").join("python.exe");
    let backend_dir = root.join("backend");
    let ffmpeg = root.join("bin").join("ffmpeg.exe");

    if !python_exe.exists() || !backend_dir.exists() {
        append_logs(
            log_dir,
            &format!(
                "Bundled runtime missing: python={:?} backend={:?}\n",
                python_exe, backend_dir
            ),
        );
        return;
    }

    let port_str = port.to_string();
    let args = [
        "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", &port_str,
    ];
    append_logs(
        log_dir,
        &format!(
            "=== Backend Startup ===\nRoot: {:?}\nPython: {:?}\nFFMPEG: {:?} (present: {})\nPort: {}\n",
            root, python_exe, ffmpeg, ffmpeg.exists(), port
        ),
    );

    let mut cmd = Command::new(&python_exe);
    cmd.creation_flags(CREATE_NO_WINDOW);
    cmd.current_dir(&backend_dir);
    cmd.env("APP_MODE", "desktop");
    // Set PYTHONHOME to the portable Python directory so it can find its own DLLs and stdlib
    cmd.env("PYTHONHOME", root.join("python"));
    // Runtime data in the writable data dir, never in the install dir.
    cmd.env("TEMP_DIR", data_dir.join("temp"));
    cmd.env("LOG_DIR", data_dir.join("logs"));
    cmd.env("LOCAL_DOWNLOAD_DIR", data_dir.join("downloads"));
    if ffmpeg.exists() {
        cmd.env("FFMPEG_PATH", &ffmpeg);
    }
    cmd.args(args);
    cmd.stdout(Stdio::piped());
    cmd.stderr(Stdio::piped());

    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => {
            append_logs(log_dir, &format!("Failed to spawn Python backend: {}\n", e));
            return;
        }
    };

    if let Some(stdout) = child.stdout.take() {
        log_pipe(stdout, "[stdout]", log_dir);
    }
    if let Some(stderr) = child.stderr.take() {
        log_pipe(stderr, "[stderr]", log_dir);
    }

    app_lib::register_backend_child(child);
}

fn main() {
    let port = pick_backend_port();
    let root = resource_root();
    let dd = data_dir();
    let log_dir = dd.clone();
    append_logs(
        &log_dir,
        &format!(
            "=== Tauri App Startup ===\nResource root: {:?}\nChosen port: {}\n",
            root, port
        ),
    );

    // Detached: start the backend and poll the port; the exit hook in lib.rs
    // kills the tree (taskkill /T) so no orphans survive app close.
    thread::spawn(move || {
        if is_port_listening(port) {
            append_logs(&log_dir, "Port already in use — reusing an existing backend on it\n");
            return;
        }
        start_backend(&root, port, &dd, &log_dir);
        for i in 0..15 {
            thread::sleep(Duration::from_secs(2));
            if is_port_listening(port) {
                append_logs(&log_dir, &format!("Backend started on port {}\n", port));
                return;
            }
            if i % 3 == 0 {
                append_logs(&log_dir, &format!("Waiting for backend... ({}/30s)\n", (i + 1) * 2));
            }
        }
        append_logs(&log_dir, "Backend startup FAILED: port not listening after 30s\n");
    });

    app_lib::run(port);
}
