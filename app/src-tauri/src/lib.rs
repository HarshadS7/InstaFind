//! Native shell for InstaFind. All behaviour (tray, hotkey, window) lives in `src/shell.ts`;
//! this file only registers the plugins that TypeScript needs and starts the engine.

mod engine;

use tauri::Manager;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let mut builder = tauri::Builder::default()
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
                None,
            ));
    }

    let engine = engine::Engine::new();
    let for_exit = engine.clone();

    builder
        .manage(engine)
        .invoke_handler(tauri::generate_handler![engine::engine_state, engine::restart_engine])
        .setup(|app| {
            let engine = app.state::<engine::Engine>();
            engine.start(app.handle());
            // Menu-bar style app on macOS: no Dock icon, no app switcher entry.
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building InstaFind")
        .run(move |_app, event| {
            if let tauri::RunEvent::Exit = event {
                for_exit.stop();
            }
        });
}
