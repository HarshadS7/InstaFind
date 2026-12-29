# User guide

## Start

1. Install InstaFind and open it. It lives in the system tray. Opening it again shows the search bar.
2. Choose the folders to search. You can change them later in Settings.
3. Press **Alt+Shift+Space** anywhere to open the search bar. You can change this shortcut in Settings.

File names are searchable within seconds. Text inside documents follows, newest files first. The
deeper steps (search by meaning, and reading scans) run while the laptop is plugged in, or after two
minutes without keyboard or mouse input.

## Search

Type what you remember, in your own words.

| You want | Type |
|---|---|
| A page by its content | `why processes wait for each other forever` |
| An exact term | `Theorem 4.2` |
| A figure | `diagram of a resource graph` (say diagram, figure, chart, graph or picture) |
| A file by name | `laser formulas` |

| Key | Does |
|---|---|
| ↑ ↓ | Choose a result |
| Enter | Open it |
| Esc | Close the bar, or go back from a page |
| Ctrl+, | Settings |

Each file is listed once, at its best page. For a PDF, the numbers after **also** are other pages that
match: click one to open it there. If nothing fits well, InstaFind says so instead of guessing.

## Read a PDF

PDFs open inside InstaFind at the right page. Ctrl+F searches within the document, Enter and
Shift+Enter step through the matches, and ← → turn pages. **Open in app** opens the same page in your
normal PDF program. Other files always open in their own program.

What your PDF program can do decides how much carries over:

| Program | Right page | Words highlighted |
|---|---|---|
| Chrome, Brave, Opera, Vivaldi | yes | yes |
| Firefox, SumatraPDF, PDF-XChange, Skim | yes | through the program's own search |
| Edge, Adobe Acrobat, Foxit | yes | no |
| Preview, PDF Expert (Mac) | yes, if you allow InstaFind under Accessibility | no |
| anything else | opens at the start | no |

Scanned pages are never highlighted there, because other programs see only a picture.
Chrome, Edge and Brave on Windows are tested. The others follow their own documentation and still need
a try.

Opening a PDF moves it to the front of the queue, so searches inside it improve within moments.

## Settings

- **Folders**: which folders are searched. Removing one forgets everything in it. Your files are not
  touched.
- **Pause indexing**: stops background work. A PDF you open is still read.
- **Shortcut**: click it, press the new keys, then choose **Keep**. It needs Ctrl, Alt or Win with
  another key, or a function key.

On Windows the window is a pane of glass that follows whatever is behind it, live. That picture is
kept in memory only and never saved. **Settings > Appearance** has ready-made looks, a tint colour
and sliders for tint, blur, colours, corners and the edge. Text turns dark or light by itself to
stay readable; raise "Text protection" if it is still hard to read. The window is solid when
"Transparency effects" is off in Windows.

While "Live glass" is on, Windows leaves InstaFind out of screenshots and screen sharing. Turn it
off to show InstaFind there; the glass then keeps the picture from when the window opened.

Hidden files and system folders such as `AppData` and `node_modules` are left out.

## Good to know

- English only.
- Scanned pages take a few seconds each, so a long scanned book needs a while.
- Figures are found by their caption ("Figure 7.3 …"). In a scanned page the text is searchable, but
  figures are not boxed.
- Photos are found by the text in them, not by what they show.
- Word files have no fixed pages, so page numbers can differ slightly from what Word shows.

## If something is wrong

- **"The search engine stopped"**: press Enter to restart it. The log is `engine.log` in
  `%LOCALAPPDATA%\dev.instafind.app\logs`.
- **The shortcut does nothing**: another program may use it. Settings says so. Click the tray icon
  and record a different one there.
- **A file is missing**: check that its folder is listed in Settings. Password-protected and damaged
  files are found by name only.
