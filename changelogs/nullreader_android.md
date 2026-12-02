# Null Reader Mobile changelog

Current version: `0.1.0`. The app is in `nullreader-android/`; its version is `appVersion` in `nullreader-android/app/build.gradle.kts`. Newest entries first.

## 0.1.0 (2026-12-02)

Phase 1: text, Markdown and bookmarks. The Android sibling of Null Reader (0.4.1).

- **Opens a file you pick** with Android's own file picker. The app asks for no permission (no network, no storage), keeps no access to the file after it is read, and keeps no list of recent files. A file is read once into memory (32 MB at most).
- **Plain text** (`Prose.kt`, a port of the desktop `text.js`) is shown in Readex Pro Light (OFL): hard-wrapped lines are joined into paragraphs that reflow to the screen, hyphenated line ends are put back together, and headings, centred lines, verse and `* * *` breaks are recognised. **As written** keeps the file's own lines. The encoding is found by itself (UTF-8, UTF-16 with a mark, otherwise Windows-1252).
- **Markdown** (`Markdown.kt`, a port of `markdown.js`) shows headings, bold, italic, code, links (shown underlined, never followed), lists and task lists, quotes, fenced and indented code, rules and tables. It is built as text runs, never HTML.
- **Logs, CSV, JSON, code** (by file name) stay line for line in a monospace font.
- **Bookmarks** (`Bookmarks.kt`): **Bookmark** saves the place with a label (the heading before it, or the percent), **Bookmarks** lists this book's and jumps to one; hold an entry to rename or remove it. Kept in `bookmarks.json` in the app's private no-backup folder (atomic write, only when you add, rename or remove). An entry holds the file's base name, a SHA-256 of its contents, its size, your place and a label, **never the folder**, so a moved file is found again by its contents. A damaged file is set aside as `bookmarks.json.damaged`. No recent files, last position or setting is saved: the text size and **As written** start fresh each run.
- **Places match desktop:** a place is a character offset into the normalized text, the same number the desktop app writes, and the "% read" line is that offset over the text's length.
- **Not in this version:** PDF and e-books say so and are not opened; Pibrary is not planned for the phone.
- **Look:** the shared dark Node Control colours; the app has no title bar and no settings.
- **Tests (JUnit).** Names to kinds, binary detection, encodings, line ends, paragraph joining, headings, verse, hyphens, **As written**, inline Markdown, block Markdown, offsets, bookmark cleaning, limits, save and read back, a damaged file, rename and remove, and file opening and refusals.
- **Build:** Kotlin and Gradle like the other Android apps, no libraries, package `io.github.kd8pgk.nullreader`, its own `debug.keystore`. `MiniJson.kt` is an exact copy of Null Browser Mobile's (`KT_COPIES`).
