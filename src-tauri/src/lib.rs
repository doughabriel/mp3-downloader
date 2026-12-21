#![cfg_attr(mobile, tauri::mobile_entry_point)]

use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};

/// The Python backend process (when this app spawned it), registered by
/// `main.rs` right after spawn so the exit hook can terminate it.
static CHILD: OnceLock<Mutex<Option<std::process::Child>>> = OnceLock::new();
/// Set during the exit hook so the startup polling loop in `main.rs`
/// bails out early and the process can exit without waiting for it.
static SHUTTING_DOWN: AtomicBool = AtomicBool::new(false);

/// Register the spawned backend child so it can be terminated on exit.
pub fn register_backend_child(child: std::process::Child) {
    let slot = CHILD.get_or_init(|| Mutex::new(None));
    let mut guard = slot.lock().unwrap();
    *guard = Some(child);
}

/// Terminate the backend process tree on exit.
///
/// `Child::kill()` only kills the uvicorn process; its ffmpeg/yt-dlp
/// children would be orphaned and keep the port / temp files busy.
/// On Windows, killing the process tree with `taskkill /T` is safe even
/// when uvicorn has already exited on its own (taskkill simply reports an error).
pub fn shutdown_backend() {
    if let Some(slot) = CHILD.get() {
        let guard = slot.lock().unwrap();
        if let Some(child) = guard.as_ref() {
            let _ = Command::new("taskkill")
                .args(["/PID", &child.id().to_string(), "/T", "/F"])
                .spawn();
        }
    }
}

/// Early-exit signal for the startup polling loop.
pub fn is_shutting_down() -> bool {
    SHUTTING_DOWN.load(Ordering::Relaxed)
}

/// Tauri command to pick a folder using the native dialog
#[tauri::command]
async fn pick_folder(app: tauri::AppHandle) -> Result<String, String> {
    use tauri_plugin_dialog::DialogExt;
    let dialog = app.dialog();

    let (tx, rx) = tokio::sync::oneshot::channel();

    dialog
        .file()
        .set_title("Seleziona cartella di destinazione")
        .pick_folder(move |folder| {
            let _ = tx.send(folder.map(|p| p.to_string()));
        });

    match rx.await {
        Ok(Some(path)) => Ok(path),
        Ok(None) => Err("Nessuna cartella selezionata".to_string()),
        Err(_) => Err("Errore nella selezione cartella".to_string()),
    }
}

pub fn run(port: u16) {
    // Inject the chosen backend port into the webview *before* the frontend
    // runs. The static build of the frontend reads `window.__MP3_BACKEND_PORT__`
    // (falling back to 8000), which is how a busy 8000 never breaks the app.
    let init_script = format!("window.__MP3_BACKEND_PORT__ = {};", port);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .append_invoke_initialization_script(init_script)
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![pick_folder])
        .build(tauri::generate_context!())
        .expect("error while building tauri application");

    app.run(|_app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            SHUTTING_DOWN.store(true, Ordering::Relaxed);
            shutdown_backend();
        }
    });
}
