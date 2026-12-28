//! A still picture of the desktop, for the glass edge to bend. It is only ever held in memory.

use tauri::ipc::Response;
use windows::Win32::Graphics::Gdi::{
    BI_RGB, BITMAPINFO, BITMAPINFOHEADER, BitBlt, CreateCompatibleDC, CreateDIBSection,
    DIB_RGB_COLORS, DeleteDC, DeleteObject, GetDC, ReleaseDC, SRCCOPY, SelectObject,
};
use windows::core::Result;

const BYTES_PER_PIXEL: usize = 4;

/// The part of the screen at `x`, `y` (physical pixels) as rows of BGRX bytes, top row first.
#[tauri::command(async)]
pub fn capture_backdrop(
    x: i32,
    y: i32,
    width: u16,
    height: u16,
) -> std::result::Result<Response, String> {
    capture(x, y, width.into(), height.into()).map(Response::new).map_err(|e| e.to_string())
}

fn capture(x: i32, y: i32, width: i32, height: i32) -> Result<Vec<u8>> {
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
    // pixels that live until the bitmap is deleted, after they have been copied.
    unsafe {
        let screen = GetDC(None);
        let memory = CreateCompatibleDC(Some(screen));
        let pixels = CreateDIBSection(Some(screen), &info, DIB_RGB_COLORS, &mut bits, None, 0)
            .and_then(|bitmap| {
                let previous = SelectObject(memory, bitmap.into());
                let copied = BitBlt(memory, 0, 0, width, height, Some(screen), x, y, SRCCOPY);
                let pixels = copied.map(|()| {
                    let length = width as usize * height as usize * BYTES_PER_PIXEL;
                    std::slice::from_raw_parts(bits.cast::<u8>(), length).to_vec()
                });
                SelectObject(memory, previous);
                let _ = DeleteObject(bitmap.into());
                pixels
            });
        let _ = DeleteDC(memory);
        ReleaseDC(None, screen);
        pixels
    }
}
