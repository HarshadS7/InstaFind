//! PDF programs on Windows, known by the name of their executable.

use std::path::Path;
use std::process::Command;

use super::Target;

/// None when the default program is not in the list, or did not start.
pub fn open(target: &Target) -> Option<()> {
    let program = default_program()?;
    let name = Path::new(&program).file_stem()?.to_str()?;
    Command::new(&program)
        .args(arguments(name, target)?)
        .spawn()
        .ok()?;
    Some(())
}

fn arguments(program: &str, target: &Target) -> Option<Vec<String>> {
    let path = target.path.clone();
    let page = target.page;
    Some(match program.to_ascii_lowercase().as_str() {
        "chrome" | "msedge" | "brave" | "vivaldi" | "opera" | "chromium" => {
            vec![target.chromium_url()?]
        }
        "firefox" | "librewolf" | "waterfox" | "zen" => vec![target.firefox_url()?],
        // Acrobat has a `search` option too, but it is known to crash some versions.
        "acrobat" | "acrord32" => vec!["/A".into(), format!("page={page}"), path],
        "pdfxedit" | "pxceditor" | "pdfxcview" => {
            let search = target.phrase().map(|text| format!(";search={text}"));
            vec![
                "/A".into(),
                format!("page={page}{}", search.unwrap_or_default()),
                path,
            ]
        }
        name if name.starts_with("foxit") => vec![path, "/A".into(), format!("page={page}")],
        // The portable version has its version number in the name.
        name if name.starts_with("sumatrapdf") => {
            let mut args = vec!["-page".into(), page.to_string()];
            args.extend(
                target
                    .phrase()
                    .into_iter()
                    .flat_map(|text| ["-search".into(), text.into()]),
            );
            args.push(path);
            args
        }
        _ => return None,
    })
}

/// Full path of the program that opens PDFs. None for a Store app, which has no path to start.
#[cfg(windows)]
fn default_program() -> Option<String> {
    use windows::Win32::UI::Shell::{ASSOCF_NONE, ASSOCSTR_EXECUTABLE, AssocQueryStringW};
    use windows::core::{PWSTR, w};

    let mut buffer = [0u16; 1024];
    let mut length = buffer.len() as u32;
    // SAFETY: `length` is the size of `buffer`, and both outlive the call.
    let found = unsafe {
        let out = Some(PWSTR(buffer.as_mut_ptr()));
        AssocQueryStringW(
            ASSOCF_NONE,
            ASSOCSTR_EXECUTABLE,
            w!(".pdf"),
            w!("open"),
            out,
            &mut length,
        )
    };
    found.ok().ok()?;
    let end = buffer.iter().position(|&c| c == 0)?;
    String::from_utf16(&buffer[..end]).ok()
}

#[cfg(not(windows))]
fn default_program() -> Option<String> {
    None
}

#[cfg(test)]
mod tests {
    use super::super::tests::{target, with_quotes};
    use super::*;

    #[test]
    fn every_program_gets_the_page_its_own_way() {
        let path = target(vec![]).path;
        let args = |program| arguments(program, &with_quotes()).unwrap().join("|");
        assert!(args("chrome").contains("#page=5&:~:text="));
        assert!(args("firefox").contains("#page=5&search="));
        assert_eq!(args("Acrobat"), format!("/A|page=5|{path}"));
        assert_eq!(
            args("PDFXEdit"),
            format!("/A|page=5;search=light reactions|{path}")
        );
        assert_eq!(args("FoxitPDFReader"), format!("{path}|/A|page=5"));
        assert_eq!(
            args("SumatraPDF-3.5.2-64"),
            format!("-page|5|-search|light reactions|{path}")
        );
    }

    #[test]
    fn without_quotes_only_the_page_is_asked_for() {
        let target = target(vec![]);
        let args = |program| arguments(program, &target).unwrap().join("|");
        assert_eq!(args("pdfxedit"), format!("/A|page=5|{}", target.path));
        assert_eq!(args("sumatrapdf"), format!("-page|5|{}", target.path));
    }

    #[test]
    fn other_programs_are_left_to_windows() {
        assert!(arguments("notepad", &with_quotes()).is_none());
    }
}
