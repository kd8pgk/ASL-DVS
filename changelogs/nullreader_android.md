# Null Reader Mobile changelog

Current version: `0.2.0`. The app is in `nullreader-android/`; its version is `appVersion` in `nullreader-android/app/build.gradle.kts`. Newest entries first.

## 0.2.0 (2026-12-02)

Phase 2: e-books, as in Null Reader 0.3.0. A release: new readers and a new kind of row (pictures).

- **Formats.** EPUB, FictionBook (FB2 and `.fb2.zip`), OpenDocument text (ODT), Word (DOCX), RTF, Kindle (MOBI and AZW3, PalmDOC and uncompressed), and CBZ comics. The format is found from the bytes first and the file name second, like the desktop app. Book size limit 64 MB, text files 32 MB.
- **Own readers, no libraries**, ported from the desktop code so a place in a book is the same number on both: `Zip.kt` (in memory, with `java.util.zip.Inflater`; an entry is capped at 64 MB, 256 MB in all, 20000 entries; encrypted and zip64 archives refused), `Xml.kt` (tolerant XML and HTML; DOCTYPE entities are never read, only the standard named ones), `Html.kt` (HTML to blocks), `Ebook.kt` (EPUB, FB2, ODT, DOCX, CBZ), `Rtf.kt`, `Mobi.kt`, and the block list and offsets in `Blocks.kt`.
- **DRM is refused, never removed:** Adobe rights, and any EPUB encryption other than the two font-obfuscation methods; an encrypted MOBI/AZW says so. Huffman (HUFF/CDIC) MOBI is not read yet, as on desktop.
- **Pictures** are kept as bytes and shown only after their first bytes say JPEG, PNG, GIF or WebP (16 MB each, 96 MB per book here; the desktop app allows 160 MB), decoded at the screen's width as you scroll (a small cache, not the whole book at once). A picture that cannot be shown is replaced by its caption in brackets. Links in a book are shown underlined and never followed. Comics list their pages in natural order (`p2` before `p10`) and **As written** is off for them.
- **Reading** is the same as for text: the title comes from the book, **As written** shows the book's text one line per paragraph, headings, lists, quotes, verse and tables are shown, and bookmarks work on both views.
- **Not in this version:** PDF (planned next, as pages only).
- **Tests.** Zips (stored, deflated, limits, encrypted entries, a cut-short file), EPUB (order, title, pictures checked by their bytes, DRM, font obfuscation, paths that try to leave the book), FB2 (sections, poems, epigraphs, cover, zipped), ODT, DOCX, CBZ, RTF (styles, accents, Unicode, nesting limit), MOBI (plain, PalmDOC, DRM, Huffman), HTML (entities, hidden parts, scripts, links), XML (custom entities not expanded) and the loader choosing a reader.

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
