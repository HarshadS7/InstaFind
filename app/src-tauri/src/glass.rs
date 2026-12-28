//! The blurred desktop behind the window.
//!
//! Windows' ready-made "acrylic" window effect is always cut to its own 8 px corners. This draws
//! the same blur on a composition layer below the webview, cut to any corner radius.

use std::cell::RefCell;

use tauri::{PhysicalSize, WebviewWindow};
use windows::System::DispatcherQueueController;
use windows::UI::Composition::Desktop::DesktopWindowTarget;
use windows::UI::Composition::{Compositor, SpriteVisual};
use windows::Win32::Graphics::Dwm::{DWMWA_USE_HOSTBACKDROPBRUSH, DwmSetWindowAttribute};
use windows::Win32::System::WinRT::Composition::ICompositorDesktopInterop;
use windows::Win32::System::WinRT::{
    CreateDispatcherQueueController, DQTAT_COM_NONE, DQTYPE_THREAD_CURRENT, DispatcherQueueOptions,
};
use windows::core::{BOOL, Interface, Result};
use windows_numerics::Vector2;

/// In CSS pixels. Keep it equal to `--window-radius` in `App.css`.
const CORNER_RADIUS: f64 = 28.0;

struct Glass {
    layer: SpriteVisual,
    compositor: Compositor,
    // Held only to keep them alive: the layer disappears without them.
    _target: DesktopWindowTarget,
    _queue: DispatcherQueueController,
}

thread_local! {
    /// Composition objects belong to the thread that made them, which is the window's thread.
    static GLASS: RefCell<Option<Glass>> = const { RefCell::new(None) };
}

impl Glass {
    fn new(window: &WebviewWindow) -> Result<Self> {
        let hwnd = window.hwnd().map_err(|_| windows::core::Error::from_thread())?;
        let options = DispatcherQueueOptions {
            dwSize: size_of::<DispatcherQueueOptions>() as u32,
            threadType: DQTYPE_THREAD_CURRENT,
            apartmentType: DQTAT_COM_NONE,
        };
        let allow = BOOL::from(true);
        // SAFETY: `hwnd` is a live window of this thread, and `allow` outlives the call.
        unsafe {
            DwmSetWindowAttribute(
                hwnd,
                DWMWA_USE_HOSTBACKDROPBRUSH,
                (&raw const allow).cast(),
                size_of::<BOOL>() as u32,
            )?;
        }
        // SAFETY: plain call with a filled-in options struct.
        let queue = unsafe { CreateDispatcherQueueController(options)? };
        let compositor = Compositor::new()?;
        let interop: ICompositorDesktopInterop = compositor.cast()?;
        // SAFETY: as above; `false` puts the layer below the webview.
        let target = unsafe { interop.CreateDesktopWindowTarget(hwnd, false)? };
        let layer = compositor.CreateSpriteVisual()?;
        layer.SetRelativeSizeAdjustment(Vector2 { X: 1.0, Y: 1.0 })?;
        layer.SetBrush(&compositor.CreateHostBackdropBrush()?)?;
        target.SetRoot(&layer)?;
        Ok(Glass { layer, compositor, _target: target, _queue: queue })
    }

    fn cut(&self, size: PhysicalSize<u32>, scale: f64) -> Result<()> {
        let radius = (CORNER_RADIUS * scale) as f32;
        let r = Vector2 { X: radius, Y: radius };
        let (width, height) = (size.width as f32, size.height as f32);
        let clip = self
            .compositor
            .CreateRectangleClipWithSidesAndRadius(0.0, 0.0, width, height, r, r, r, r)?;
        self.layer.SetClip(&clip)
    }
}

/// Put the glass behind `window`. Call on the window's thread.
pub fn apply(window: &WebviewWindow) -> Result<()> {
    let glass = Glass::new(window)?;
    GLASS.set(Some(glass));
    if let (Ok(size), Ok(scale)) = (window.inner_size(), window.scale_factor()) {
        resize(size, scale);
    }
    Ok(())
}

/// Cut the glass to the window's new size.
pub fn resize(size: PhysicalSize<u32>, scale: f64) {
    GLASS.with_borrow(|glass| {
        if let Some(glass) = glass {
            let _ = glass.cut(size, scale); // only the look of the corners is at stake
        }
    });
}
