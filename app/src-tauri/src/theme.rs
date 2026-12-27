//! The colour the user picked in Windows, for the app's gradient and buttons.

/// The system accent colour as `#rrggbb`, or None where there is none to read.
#[tauri::command]
pub fn accent_color() -> Option<String> {
    #[cfg(windows)]
    {
        use windows::UI::ViewManagement::{UIColorType, UISettings};
        let color = UISettings::new().and_then(|s| s.GetColorValue(UIColorType::Accent)).ok()?;
        Some(format!("#{:02x}{:02x}{:02x}", color.R, color.G, color.B))
    }
    #[cfg(not(windows))]
    None
}
