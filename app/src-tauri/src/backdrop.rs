//! A live picture of the screen behind the window, for the glass to show. It is kept only in
//! memory that the page shares, as sending every picture to the page takes far too long.

use std::sync::Mutex;

use serde::Deserialize;
use tauri::{Manager, State, WebviewWindow, webview::PlatformWebview};
use webview2_com::Microsoft::Web::WebView2::Win32::{
    COREWEBVIEW2_SHARED_BUFFER_ACCESS_READ_ONLY, ICoreWebView2_17, ICoreWebView2Environment12,
    ICoreWebView2SharedBuffer,
};
use windows::Win32::Foundation::HWND;
use windows::Win32::Graphics::Gdi::{
    BI_RGB, BITMAPINFO, BITMAPINFOHEADER, BitBlt, CreateCompatibleDC, CreateDIBSection,
    DIB_RGB_COLORS, DeleteDC, DeleteObject, GetDC, ReleaseDC, SRCCOPY, SelectObject,
};
use windows::Win32::UI::WindowsAndMessaging::{GetWindowDisplayAffinity, WDA_EXCLUDEFROMCAPTURE};
use windows::core::{Interface, PCWSTR, Result};

const BYTES_PER_PIXEL: usize = 4;
/// Room for the largest window on a screen at 300%. Windows only provides the part that is used.
const CAPACITY: usize = 40 << 20;

/// A part of the screen in physical pixels.
#[derive(Clone, Copy, PartialEq, Deserialize)]
pub struct Area {
    x: i32,
    y: i32,
    width: u16,
    height: u16,
}

impl Area {
    fn bytes(self) -> usize {
        usize::from(self.width) * usize::from(self.height) * BYTES_PER_PIXEL
    }
}

/// `CAPACITY` bytes that the page can read, holding the latest picture and where it was taken.
struct SharedPicture {
    buffer: ICoreWebView2SharedBuffer,
    memory: *mut u8,
    area: Option<Area>,
}

// SAFETY: `buffer` is only used on the main thread, when a page loads; `memory` is plain memory
// that is valid until `buffer` closes, and is only touched while the mutex around this is held.
unsafe impl Send for SharedPicture {}

impl SharedPicture {
    /// Make the memory and hand it to the page in `webview`.
    fn new(webview: &PlatformWebview) -> Result<Self> {
        let environment: ICoreWebView2Environment12 = webview.environment().cast()?;
        let mut memory = std::ptr::null_mut();
        // SAFETY: plain calls on the main thread, with pointers that outlive them.
        unsafe {
            let page: ICoreWebView2_17 = webview.controller().CoreWebView2()?.cast()?;
            let buffer = environment.CreateSharedBuffer(CAPACITY as u64)?;
            buffer.Buffer(&mut memory)?;
            let access = COREWEBVIEW2_SHARED_BUFFER_ACCESS_READ_ONLY;
            page.PostSharedBufferToScript(&buffer, access, PCWSTR::null())?;
            Ok(Self { buffer, memory, area: None })
        }
    }

    /// Store the picture of `area`. Returns whether it differs from the one before.
    fn store(&mut self, area: Area, pixels: &[u8]) -> bool {
        // SAFETY: `capture_backdrop` checks that `area` fits, and nothing else writes here.
        let memory = unsafe { std::slice::from_raw_parts_mut(self.memory, pixels.len()) };
        if self.area.replace(area) == Some(area) && memory == pixels {
            return false;
        }
        memory.copy_from_slice(pixels);
        true
    }
}

impl Drop for SharedPicture {
    fn drop(&mut self) {
        // SAFETY: frees the memory, which nothing can reach any more.
        let _ = unsafe { self.buffer.Close() };
    }
}

#[derive(Default)]
pub struct Backdrop(Mutex<Option<SharedPicture>>);

/// Give the page the memory for the pictures. It arrives there as a `sharedbufferreceived` event.
#[tauri::command(async)]
pub fn share_backdrop(window: WebviewWindow) -> tauri::Result<()> {
    let app = window.app_handle().clone();
    window.with_webview(move |webview| match SharedPicture::new(&webview) {
        Ok(picture) => {
            let backdrop = app.state::<Backdrop>();
            *backdrop.0.lock().unwrap_or_else(|e| e.into_inner()) = Some(picture);
        }
        Err(error) => eprintln!("no live glass: {error}"), // older WebView2
    })
}

/// Put `area` of the screen in the shared memory as rows of BGRX bytes, top row first. Returns
/// whether it changed. A window that would be in its own picture gets no new one.
#[tauri::command(async)]
pub fn capture_backdrop(
    window: WebviewWindow,
    backdrop: State<Backdrop>,
    area: Area,
) -> std::result::Result<bool, String> {
    if area.bytes() > CAPACITY {
        return Err("the window is too large".into());
    }
    let hwnd = HWND(window.hwnd().map_err(|e| e.to_string())?.0);
    if window.is_visible().unwrap_or(true) && !is_left_out(hwnd) {
        return Ok(false);
    }
    let mut picture = backdrop.0.lock().unwrap_or_else(|e| e.into_inner());
    let picture = picture.as_mut().ok_or("no shared memory")?;
    capture(area, |pixels| picture.store(area, pixels)).map_err(|e| e.to_string())
}

/// Whether Windows leaves the window out of screen captures.
fn is_left_out(window: HWND) -> bool {
    let mut affinity = 0;
    // SAFETY: only reads a property of the app's own window into `affinity`.
    let read = unsafe { GetWindowDisplayAffinity(window, &mut affinity) };
    read.is_ok() && affinity == WDA_EXCLUDEFROMCAPTURE.0
}

/// Take a picture of `area` and pass its pixels to `use_pixels`.
fn capture<T>(area: Area, use_pixels: impl FnOnce(&[u8]) -> T) -> Result<T> {
    let (width, height) = (i32::from(area.width), i32::from(area.height));
    let info = BITMAPINFO {
        bmiHeader: BITMAPINFOHEADER {
            biSize: size_of::<BITMAPINFOHEADER>() as u32,
            biWidth: width,
            biHeight: -height, // negative: top row first
            biPlanes: 1,
            biBitCount: 8 * BYTES_PER_PIXEL as u16,
            biCompression: BI_RGB.0,
            ..Default::default()
        },
        ..Default::default()
    };
    let mut bits = std::ptr::null_mut();
    // SAFETY: every handle is made here and released below. `bits` points at width * height
    // pixels that live until the bitmap is deleted, after they have been used.
    unsafe {
        let screen = GetDC(None);
        let memory = CreateCompatibleDC(Some(screen));
        let result = CreateDIBSection(Some(screen), &info, DIB_RGB_COLORS, &mut bits, None, 0)
            .and_then(|bitmap| {
                let previous = SelectObject(memory, bitmap.into());
                let copied = BitBlt(memory, 0, 0, width, height, Some(screen), area.x, area.y, SRCCOPY);
                let result = copied.map(|()| {
                    use_pixels(std::slice::from_raw_parts(bits.cast::<u8>(), area.bytes()))
                });
                SelectObject(memory, previous);
                let _ = DeleteObject(bitmap.into());
                result
            });
        let _ = DeleteDC(memory);
        ReleaseDC(None, screen);
        result
    }
}
