//! Starts the packaged search engine, tells the webview which port it listens on, writes its
//! output to a log file, and reports when it dies.
//!
//! In a release build the engine is the PyInstaller folder under `<resources>/engine/`.
//! In `tauri dev` nothing is started: run `python -m engine.api` yourself (port 8765), or set
//! `INSTAFIND_ENGINE` to a built engine to test the real start-up path.

use std::collections::VecDeque;
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};

const DEV_PORT: u16 = 8765;
const START_TIMEOUT: Duration = Duration::from_secs(60);
/// Long enough to finish the step it is on and save the index.
const STOP_TIMEOUT: Duration = Duration::from_secs(8);
const LOG_LIMIT: u64 = 1_000_000;
const TAIL_LINES: usize = 12;

#[derive(Clone, Serialize)]
#[serde(tag = "status", rename_all = "lowercase")]
pub enum EngineState {
    Starting,
    Ready { port: u16 },
    /// Not started by the app (dev mode): the engine is run by hand.
    External { port: u16 },
    Failed { message: String, log: Option<String> },
}

#[derive(Default)]
struct Inner {
    state: Option<EngineState>,
    child: Option<Child>,
    tail: VecDeque<String>,
}

#[derive(Clone)]
pub struct Engine {
    inner: Arc<Mutex<Inner>>,
    quitting: Arc<AtomicBool>,
    /// Bumped on every start, so threads of an old process cannot change the new state.
    generation: Arc<AtomicU64>,
}

impl Engine {
    pub fn new() -> Self {
        Engine {
            inner: Arc::new(Mutex::new(Inner::default())),
            quitting: Arc::new(AtomicBool::new(false)),
            generation: Arc::new(AtomicU64::new(0)),
        }
    }

    pub fn state(&self) -> EngineState {
        let inner = self.inner.lock().unwrap();
        inner.state.clone().unwrap_or(EngineState::Starting)
    }

    fn set_state(&self, app: &AppHandle, generation: u64, state: EngineState) {
        if self.generation.load(Ordering::SeqCst) != generation {
            return;
        }
        self.inner.lock().unwrap().state = Some(state.clone());
        let _ = app.emit("engine-state", state);
    }

    /// Stop the engine for good (app is quitting). Closing its stdin asks it to save and exit;
    /// killing it right away would lose the vectors of everything indexed since the last save.
    pub fn stop(&self) {
        self.quitting.store(true, Ordering::SeqCst);
        let Some(mut child) = self.inner.lock().unwrap().child.take() else {
            return;
        };
        drop(child.stdin.take());
        let asked = Instant::now();
        while asked.elapsed() < STOP_TIMEOUT {
            if !matches!(child.try_wait(), Ok(None)) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = child.kill();
        let _ = child.wait();
    }

    fn kill(&self) {
        if let Some(mut child) = self.inner.lock().unwrap().child.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }

    /// Start (or restart) the engine.
    pub fn start(&self, app: &AppHandle) {
        let generation = self.generation.fetch_add(1, Ordering::SeqCst) + 1;
        self.kill(); // after the bump, so the old process's exit is ignored
        self.inner.lock().unwrap().tail.clear();

        let Some(exe) = engine_exe(app) else {
            self.set_state(app, generation, EngineState::External { port: DEV_PORT });
            return;
        };
        self.set_state(app, generation, EngineState::Starting);
        if let Err(message) = self.spawn(app, generation, &exe) {
            let log = log_path(app).map(|p| p.display().to_string());
            self.set_state(app, generation, EngineState::Failed { message, log });
        }
    }

    fn spawn(&self, app: &AppHandle, generation: u64, exe: &Path) -> Result<(), String> {
        let data_dir = app
            .path()
            .app_data_dir()
            .map_err(|e| format!("no app data folder: {e}"))?;
        let models_dir = models_dir(app, &data_dir);
        fs::create_dir_all(&data_dir).map_err(|e| format!("cannot create {data_dir:?}: {e}"))?;

        let log = Arc::new(Mutex::new(open_log(app)));
        write_log(&log, &format!("starting {}", exe.display()));

        let mut cmd = Command::new(exe);
        cmd.arg("--port")
            .arg("0") // let the OS pick a free port; the engine prints it
            .arg("--data-dir")
            .arg(&data_dir)
            .arg("--models-dir")
            .arg(&models_dir)
            .arg("--exit-on-stdin-close")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no console flash
        }
        let mut child = cmd.spawn().map_err(|e| format!("cannot start {}: {e}", exe.display()))?;
        let stdout = child.stdout.take().expect("piped");
        let stderr = child.stderr.take().expect("piped");
        self.inner.lock().unwrap().child = Some(child);

        // stderr: log and keep the last lines for the error message.
        {
            let (engine, log) = (self.clone(), log.clone());
            thread::spawn(move || {
                for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                    engine.remember(&log, &line);
                }
            });
        }
        // stdout: find the port, then keep logging. EOF means the process is gone.
        {
            let (engine, log, app) = (self.clone(), log.clone(), app.clone());
            thread::spawn(move || {
                for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                    engine.remember(&log, &line);
                    if let Some(port) = parse_port(&line) {
                        engine.set_state(&app, generation, EngineState::Ready { port });
                    }
                }
                engine.on_exit(&app, generation, &log);
            });
        }
        // Give up if it never reports a port.
        {
            let (engine, log) = (self.clone(), log);
            thread::spawn(move || {
                let started = Instant::now();
                while started.elapsed() < START_TIMEOUT {
                    thread::sleep(Duration::from_millis(500));
                    if engine.generation.load(Ordering::SeqCst) != generation {
                        return;
                    }
                    if !matches!(engine.state(), EngineState::Starting) {
                        return;
                    }
                }
                engine.remember(&log, "engine did not report a port within 60 s");
                engine.kill();
            });
        }
        Ok(())
    }

    fn remember(&self, log: &Arc<Mutex<Option<File>>>, line: &str) {
        write_log(log, line);
        let mut inner = self.inner.lock().unwrap();
        if inner.tail.len() == TAIL_LINES {
            inner.tail.pop_front();
        }
        inner.tail.push_back(line.to_string());
    }

    fn on_exit(&self, app: &AppHandle, generation: u64, log: &Arc<Mutex<Option<File>>>) {
        let child = self.inner.lock().unwrap().child.take();
        let code = child
            .and_then(|mut c| c.wait().ok())
            .map(|s| s.to_string())
            .unwrap_or_else(|| "unknown".into());
        if self.quitting.load(Ordering::SeqCst)
            || self.generation.load(Ordering::SeqCst) != generation
        {
            return; // we stopped it on purpose
        }
        write_log(log, &format!("engine exited: {code}"));
        let last = self.inner.lock().unwrap().tail.back().cloned();
        let message = match last {
            Some(line) => format!("engine stopped ({code}): {line}"),
            None => format!("engine stopped ({code})"),
        };
        let log = log_path(app).map(|p| p.display().to_string());
        self.set_state(app, generation, EngineState::Failed { message, log });
    }
}

/// The engine program to run, or None when the app should not start one (dev mode).
fn engine_exe(app: &AppHandle) -> Option<PathBuf> {
    if let Some(path) = std::env::var_os("INSTAFIND_ENGINE") {
        return Some(PathBuf::from(path));
    }
    if cfg!(debug_assertions) {
        return None;
    }
    let name = if cfg!(windows) { "instafind-engine.exe" } else { "instafind-engine" };
    app.path().resource_dir().ok().map(|dir| dir.join("engine").join(name))
}

/// Models ship in the bundle when present; otherwise they live next to the index.
fn models_dir(app: &AppHandle, data_dir: &Path) -> PathBuf {
    if let Some(path) = std::env::var_os("INSTAFIND_MODELS") {
        return PathBuf::from(path);
    }
    if let Ok(res) = app.path().resource_dir() {
        let bundled = res.join("models");
        if bundled.is_dir() {
            return bundled;
        }
    }
    data_dir.join("models")
}

fn parse_port(line: &str) -> Option<u16> {
    let rest = line.split("http://127.0.0.1:").nth(1)?;
    let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
    digits.parse().ok()
}

fn log_path(app: &AppHandle) -> Option<PathBuf> {
    app.path().app_log_dir().ok().map(|dir| dir.join("engine.log"))
}

/// Opens the log for appending. Past 1 MB the old log moves to `engine.log.1`.
fn open_log(app: &AppHandle) -> Option<File> {
    let path = log_path(app)?;
    fs::create_dir_all(path.parent()?).ok()?;
    if fs::metadata(&path).map(|m| m.len() > LOG_LIMIT).unwrap_or(false) {
        let _ = fs::rename(&path, path.with_extension("log.1"));
    }
    OpenOptions::new().create(true).append(true).open(path).ok()
}

fn write_log(log: &Arc<Mutex<Option<File>>>, line: &str) {
    if let Some(file) = log.lock().unwrap().as_mut() {
        let secs = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        let _ = writeln!(file, "[{secs}] {line}");
    }
}

#[tauri::command]
pub fn engine_state(engine: tauri::State<'_, Engine>) -> EngineState {
    engine.state()
}

#[tauri::command]
pub fn restart_engine(app: AppHandle, engine: tauri::State<'_, Engine>) {
    engine.start(&app);
}
