//! PDF programs on macOS, known by their bundle identifier.

use std::process::{Command, Stdio};

use super::Target;

/// Prints the identifier and the executable of the program that opens the given file.
const DEFAULT_PROGRAM: &str = r#"
ObjC.import("AppKit");
function run([path]) {
  const app = $.NSWorkspace.sharedWorkspace.URLForApplicationToOpenURL($.NSURL.fileURLWithPath(path));
  const bundle = $.NSBundle.bundleWithURL(app);
  return bundle.bundleIdentifier.js + "\n" + bundle.executablePath.js;
}"#;

/// Acrobat takes the same options as on Windows, through its script commands.
const ACROBAT: &str = r#"
on run {path, page, program}
  using terms from application "Adobe Acrobat"
    tell application id program
      activate
      open (POSIX file path) options ("page=" & page)
    end tell
  end using terms from
end run"#;

/// Preview and PDF Expert can only be told through their "Go to Page" shortcut, which needs the
/// user's permission under Accessibility. It types only while that program is in front.
const GO_TO_PAGE: &str = r#"
on run {path, page, program}
  do shell script "open -b " & quoted form of program & " " & quoted form of path
  tell application "System Events"
    repeat 50 times
      if bundle identifier of first process whose frontmost is true is program then exit repeat
      delay 0.1
    end repeat
    delay 0.4
    if bundle identifier of first process whose frontmost is true is not program then return
    keystroke "g" using {option down, command down}
    delay 0.2
    keystroke page
    keystroke return
  end tell
end run"#;

enum Plan {
    /// Start the program itself: `open` would drop the page from a file link.
    Run(String),
    /// Hand a link of the program's own kind to `open`.
    Link(String),
    Script(&'static str),
}

/// None when the default program is not in the list, or could not be asked.
pub fn open(target: &Target) -> Option<()> {
    let found = script(&["-l", "JavaScript", "-e", DEFAULT_PROGRAM, &target.path])?;
    let (program, executable) = found.trim().split_once('\n')?;
    match plan(program, target)? {
        Plan::Run(url) => {
            Command::new(executable)
                .arg(url)
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .spawn()
                .ok()?;
        }
        Plan::Link(url) => {
            Command::new("/usr/bin/open")
                .arg(url)
                .status()
                .ok()?
                .success()
                .then_some(())?;
        }
        Plan::Script(source) => {
            script(&[
                "-e",
                source,
                &target.path,
                &target.page.to_string(),
                program,
            ])?;
        }
    }
    Some(())
}

fn plan(program: &str, target: &Target) -> Option<Plan> {
    Some(match program {
        "com.google.Chrome"
        | "com.microsoft.edgemac"
        | "com.brave.Browser"
        | "com.vivaldi.Vivaldi"
        | "com.operasoftware.Opera"
        | "org.chromium.Chromium" => Plan::Run(target.chromium_url()?),
        "org.mozilla.firefox" => Plan::Run(target.firefox_url()?),
        "net.sourceforge.skim-app.skim" => {
            let options = target.page_and_search(target.phrase().map(String::from));
            Plan::Link(target.url(&options)?.replacen("file:", "skim:", 1))
        }
        "com.adobe.Reader" | "com.adobe.Acrobat.Pro" => Plan::Script(ACROBAT),
        "com.apple.Preview" | "com.readdle.PDFExpert-Mac" => Plan::Script(GO_TO_PAGE),
        _ => return None,
    })
}

/// Output of `osascript`, or None if the script failed.
fn script(args: &[&str]) -> Option<String> {
    let output = Command::new("/usr/bin/osascript")
        .args(args)
        .output()
        .ok()?;
    output
        .status
        .success()
        .then(|| String::from_utf8_lossy(&output.stdout).into_owned())
}

#[cfg(test)]
mod tests {
    use super::super::tests::with_quotes;
    use super::*;

    #[test]
    fn skim_gets_its_own_kind_of_link() {
        let Some(Plan::Link(url)) = plan("net.sourceforge.skim-app.skim", &with_quotes()) else {
            panic!("Skim opens links");
        };
        assert!(url.starts_with("skim:///"));
        assert!(url.ends_with("#page=5&search=light%20reactions"));
    }

    #[test]
    fn other_programs_are_left_to_macos() {
        assert!(plan("com.apple.Safari", &with_quotes()).is_none());
    }
}
