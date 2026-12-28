//! Native shell for InstaFind. All behaviour (tray, hotkey, window) lives in `src/shell.ts`;
//! this file only registers the plugins that TypeScript needs and starts the engine.

#[cfg(windows)]
mod backdrop;
mod engine;
#[cfg(windows)]
mod glass;
mod open_pdf;

#[cfg(desktop)]
use tauri::Emitter;
use tauri::Manager;

/// Passed by the sign-in entry, so that an automatic start stays quietly in the tray.
const AT_SIGN_IN: &str = "--at-sign-in";

#[tauri::command]
fn started_at_sign_in() -> bool {
    std::env::args().any(|arg| arg == AT_SIGN_IN)
}

/// A second launch ends itself and brings up the copy that is already running.
#[cfg(desktop)]
fn show_running_copy(app: &tauri::AppHandle) {
    let _ = app.emit("show", ()); // handled in `src/shell.ts`
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let mut builder = tauri::Builder::default();

    // Must be the first plugin: it decides whether this process goes on at all.
    #[cfg(desktop)]
    {
        builder = builder
            .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show_running_copy(app)));
    }

    builder = builder
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init());

    #[cfg(desktop)]
    {
        builder = builder
            .plugin(tauri_plugin_global_shortcut::Builder::new().build())
            // Off until the user turns it on (onboarding or Settings). On Windows this is the
            // current user's Run key; on macOS a LaunchAgent.
            .plugin(tauri_plugin_autostart::init(
                tauri_plugin_autostart::MacosLauncher::LaunchAgent,
                Some(vec![AT_SIGN_IN]),
            ));
    }

    let engine = engine::Engine::new();
    let for_exit = engine.clone();

    builder
        .manage(engine)
        .invoke_handler(tauri::generate_handler![
            engine::engine_state,
            engine::restart_engine,
            started_at_sign_in,
            open_pdf::open_pdf_at,
            #[cfg(windows)]
            backdrop::capture_backdrop
        ])
        .setup(|app| {
            let engine = app.state::<engine::Engine>();
            engine.start(app.handle());
            #[cfg(windows)]
            if let Some(window) = app.get_webview_window("main")
                && let Err(error) = glass::apply(&window)
            {
                eprintln!("no glass effect: {error}"); // older Windows: see-through without blur
            }
            // Menu-bar style app on macOS: no Dock icon, no app switcher entry.
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);
            Ok(())
        })
        .on_window_event(|_window, _event| {
            #[cfg(windows)]
            if let tauri::WindowEvent::Resized(size) = _event {
                glass::resize(*size, _window.scale_factor().unwrap_or(1.0));
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building InstaFind")
        .run(move |_app, event| {
            if let tauri::RunEvent::Exit = event {
                for_exit.stop();
            }
        });
}
