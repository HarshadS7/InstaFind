//! Opens a PDF in the user's default program at a given page, with the matched words highlighted
//! where that program can do it. There is no common way to ask for a page, so `windows` and
//! `macos` list how each program wants it.

mod macos;
mod windows;

use std::fmt::Write;

use tauri::Url;

/// Matched words as they stand on the page, with a few words from either side (contract 4.3).
#[derive(serde::Deserialize)]
pub struct Quote {
    before: String,
    text: String,
    after: String,
}

/// What to show. `quotes` is empty when there is nothing to highlight.
#[derive(serde::Deserialize)]
pub struct Target {
    path: String,
    page: u32,
    quotes: Vec<Quote>,
}

/// False when the default program has no known way to open a page: open the file normally then.
#[tauri::command(async)]
pub fn open_pdf_at(target: Target) -> bool {
    let opened = if cfg!(target_os = "macos") {
        macos::open(&target)
    } else {
        windows::open(&target)
    };
    opened.is_some()
}

impl Target {
    /// Link for Chrome and its relatives. Text fragments highlight every quote, and the words
    /// around it stop the browser from jumping to the same text on an earlier page. The `&` keeps
    /// the page readable for Edge, which does not know text fragments in PDFs.
    fn chromium_url(&self) -> Option<String> {
        let mut fragment = format!("page={}", self.page);
        for (i, quote) in self.quotes.iter().enumerate() {
            fragment += if i == 0 { "&:~:text=" } else { "&text=" };
            if !quote.before.is_empty() {
                fragment += &format!("{}-,", encode(&quote.before));
            }
            fragment += &encode(&quote.text);
            if !quote.after.is_empty() {
                fragment += &format!(",-{}", encode(&quote.after));
            }
        }
        self.url(&fragment)
    }

    /// Link for Firefox and its relatives, which highlight every word after `search`.
    fn firefox_url(&self) -> Option<String> {
        let mut words: Vec<_> = self.quotes.iter().flat_map(|q| q.text.split(' ')).collect();
        words.sort_unstable();
        words.dedup();
        self.url(&self.page_and_search((!words.is_empty()).then(|| words.join(" "))))
    }

    /// `page=5&search=light%20reactions`
    fn page_and_search(&self, search: Option<String>) -> String {
        let search = search.map(|text| format!("&search={}", encode(&text)));
        format!("page={}{}", self.page, search.unwrap_or_default())
    }

    /// The longest run of matched words, for programs that search for one phrase.
    fn phrase(&self) -> Option<&str> {
        self.quotes.first().map(|quote| quote.text.as_str())
    }

    fn url(&self, fragment: &str) -> Option<String> {
        let file = Url::from_file_path(&self.path).ok()?;
        Some(format!("{file}#{fragment}"))
    }
}

/// Percent-encode everything but ASCII letters and digits: `-`, `,` and `&` mean something in a
/// text fragment.
fn encode(text: &str) -> String {
    text.bytes().fold(String::new(), |mut out, byte| {
        if byte.is_ascii_alphanumeric() {
            out.push(byte.into());
        } else {
            let _ = write!(out, "%{byte:02X}"); // writing to a String cannot fail
        }
        out
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const PATH: &str = if cfg!(windows) {
        r"C:\My notes\a #1.pdf"
    } else {
        "/My notes/a #1.pdf"
    };
    const FILE: &str = if cfg!(windows) {
        "file:///C:/My%20notes/a%20%231.pdf"
    } else {
        "file:///My%20notes/a%20%231.pdf"
    };

    fn quote(before: &str, text: &str, after: &str) -> Quote {
        Quote {
            before: before.into(),
            text: text.into(),
            after: after.into(),
        }
    }

    pub fn target(quotes: Vec<Quote>) -> Target {
        Target {
            path: PATH.into(),
            page: 5,
            quotes,
        }
    }

    pub fn with_quotes() -> Target {
        target(vec![
            quote("Here the", "light reactions", ". They"),
            quote("", "light", ""),
        ])
    }

    #[test]
    fn links_name_the_page_and_the_quotes() {
        assert_eq!(
            target(vec![]).chromium_url().unwrap(),
            format!("{FILE}#page=5")
        );
        assert_eq!(
            with_quotes().chromium_url().unwrap(),
            format!("{FILE}#page=5&:~:text=Here%20the-,light%20reactions,-%2E%20They&text=light")
        );
        assert_eq!(
            target(vec![]).firefox_url().unwrap(),
            format!("{FILE}#page=5")
        );
        assert_eq!(
            with_quotes().firefox_url().unwrap(),
            format!("{FILE}#page=5&search=light%20reactions")
        );
    }
}
