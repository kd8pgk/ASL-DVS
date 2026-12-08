# Null Reader Mobile changelog

Current version: `0.11.0`. The app is in `nullreader-android/`; its version is `appVersion` in `nullreader-android/app/build.gradle.kts`. Newest entries first.

## 0.11.0 (2026-12-08)

**Contents and Find**, as on desktop Null Reader 0.9.0 (`Outline.kt`, `OutlineTest.kt`).

- **Contents** (⋮ menu) lists the headings, indented by level, with the percent; tapping one goes there. **Find** asks for two letters or more and lists up to 200 matches with a snippet; tapping one goes there. Nothing is saved.
- They work on text, e-books and a PDF in **Reflow**. In **Pages** Android's `PdfRenderer` gives no text or outline, so the menu says to switch to Reflow (no library, as before).

## 0.10.0 (2026-12-04)

Saving bookmarks goes through one shared `SafeFile.kt`, an exact copy of Null Downloader Mobile's, and `Bytes.kt` (the byte readers and SHA-256 that `Zip.kt`, `Mobi.kt`, `Huffcdic.kt` and bookmarks each had their own of) and `ClosedProvider.kt` are shared the same way; behaviour is unchanged.

## 0.9.0 (2026-12-04)

**The clipboard is cleared after every use.** Pasting into any field (bookmark names and the like) clears it at once (`WipeEditText`, `ClipWipe.kt`, an exact copy of Null Downloader Mobile's).

## 0.8.0 (2026-12-04)

**Harder to fake a tap on the menu** (`Chrome.kt`, still identical in the three apps). The ⋮ button, the menu and its items ignore touches while another window is drawn over them (`filterTouchesWhenObscured`), which stops an overlay app from tapping for the user.

## 0.7.0 (2026-12-04)

- **The ⋮ menu is a layer over the page** (a pop-up window under the ⋮ button): it never moves the page, one tap on ⋮ opens it and the next closes it, as does a tap outside or Back. Toggles stay open and update in place; actions close it first.
- The menu follows the light theme when it is opened.

## 0.6.0 (2026-12-04)

The top of the screen is now the same in all three Null Android apps: a title line (the app name and a small version number, nothing else), then an input row with a right-justified **⋮** menu holding the tools and options. `Chrome.kt` (title line, ⋮ button, dropdown) is kept identical in the three apps apart from the package line (`KT_COPIES`).

- **Title line** "Null Reader" with the version.
- **Row 2**: **Open**, a one-line file info, **Prev**, **Next**, then ⋮.
- **⋮ menu** holds Bookmark, Bookmarks, As written / Formatted / Reflow / Pages, text smaller and larger, Theme and Awake. Items that need a book open are greyed until one is.
- Still asks for no permission.

## 0.5.3 (2026-12-03)

Fixes the app stopping at start-up on some phones (seen on Android 12). A release.

- **Cause and fix.** The scroll listener was attached before the place line under the list existed, and Android 12 calls a new scroll listener at once, so the app failed with "lateinit property placeView has not been initialized" before the main screen. The listener is now attached after every view is built. Found with the start-up error screen added in 0.5.1.

## 0.5.2 (2026-12-03)

The start-up error text can be selected and copied. A release.

- **Selectable error.** The "Null Reader could not start" screen now lets the trace be selected (long-press) and copied so it can be pasted into a report. Nothing else in the app changes.

## 0.5.1 (2026-12-03)

Start-up guard, after a report that the app stops on launch (Android 12). A release.

- **Start-up steps no longer end the app.** The font, the cache sweep and the bookmarks read each fall back (Serif font, nothing swept, no bookmarks plus a notice) instead of throwing out of `onCreate`.
- **If start-up still fails, the app shows why.** A plain screen says "Null Reader could not start" with the error's trace (nothing is written or sent), so the cause can be read off the phone and reported.

## 0.5.0 (2026-12-02)

PDF **Reflow**, done by an optional companion app. A release.

- **Reflow button.** On a PDF the button that says **As written** for text now says **Reflow** (and **Pages** to go back). Reflow shows the PDF's text in Readex Pro Light like a book: printed lines joined into paragraphs, larger lines as headings, running heads and page numbers dropped, a word hyphenated at a line end put back together, as in Null Reader's Reflow. A bookmark made in either view is the same place (a page and a position on it), so it opens in both.
- **A separate, optional app does the work: Null Reader Reflow** (`nullreader-reflow-android/`, its own release `nullreader-reflow-android-vX.Y.Z`). It carries pdf.js and a WebView with no network; Null Reader itself still asks for no permissions and has no pdf.js. Without the helper the button explains what to install and PDFs stay on Pages.
- **How they talk (`Reflow.kt`, `PdfProvider.kt`, `Signer.kt`).**
  - The helper is used only when it is installed **and** signed with the key this build expects (`Signer.REFLOW_CERT`, checked with the package manager before every use); the helper answers only this app, checking this app's signing key in turn.
  - The PDF goes to the helper as a one-time read-only stream from `PdfProvider` (an unexported provider, with a grant for that one launch). The text comes back the same way, one JSON line per paragraph, read here with the same limits as anything else (500000 blocks, 20000 characters each, places that never go backwards, anything else dropped). The helper deletes its copies as soon as they are read.
  - Answers are shown as plain text, never as markup.
- **Messages.** A PDF with no text (scanned pictures) says so and stays on Pages; so do a PDF too long to reflow, an old Android System WebView (the helper says which version it needs) and any other failure.
- **Tests.** Parsing each line (headings and paragraphs, levels, bad types, missing, negative or fractional places, over-long text), reading a whole answer in order, the error messages and the peer's key. The helper has its own tests and an end-to-end check of its page in headless Chromium.

## 0.4.0 (2026-12-02)

Open with, Huffman Kindle books and reading comforts. A release.

- **Open with.** Choose Null Reader from the share sheet or a file manager's "Open with" for text, Markdown, PDF, EPUB, FictionBook, ODT, DOCX, RTF, MOBI/AZW and CBZ files (`Incoming.kt`). Only a `content:` address is accepted (never `file:` or a web address), it is read once exactly like a picked file, and no access to it is kept (no persisted grant, no recent-files list). A second "Open with" while the app is open replaces the open book.
- **Huffman-compressed Kindle books** (HUFF/CDIC, `Huffcdic.kt`) now open. The tables are checked (tags, sizes, code lengths, at most about a million phrases, nesting at most 24 deep) and the unpacked text is capped like the others. The desktop app reads them too from 0.4.2.
- **Prev and Next** turn a screenful (90%) up or down, for text, e-books and PDF alike.
- **Light and Dark** switch the colours for this run (not saved), and **Awake: on** keeps the screen on while you read (also not saved).
- **Tests.** The accepted Intent shapes; a Huffman book built in the test with plain, compressed and special phrases; damaged tables and missing records.

## 0.3.0 (2026-12-02)

Phase 3: PDF, **Pages only**, with Android's own `PdfRenderer` (no library). A release.

- **Pages.** A PDF is shown as printed, page under page, drawn at the screen's width as you scroll (a small cache of drawn pages, sized from the phone's memory, so long PDFs stay light). **A−** and **A+** zoom the pages 100% to 200% (swipe sideways to pan when zoomed). A page is drawn on white. **As written** is off for a PDF.
- **Nothing is kept.** `PdfRenderer` needs a file, so the PDF is copied once into the app's private cache folder (never held in memory, 128 MB at most, its SHA-256 worked out as it is copied), opened, and **deleted at once**, the open file staying readable; anything a crash left is swept at the next start. The PDF is never opened by another app.
- **Places match desktop:** a place is a page and a position on it, 10000 units a page (`PdfPlace.kt`), so a bookmark on page 12 is the same number as in Null Reader. A bookmark made here is labelled "Page 12", and "% read" is the place over pages × 10000.
- **Refused:** a PDF with a password says so and is not opened; one with no pages, or that cannot be read, says so.
- **No PDF scripts, forms or links:** `PdfRenderer` draws only the pages, so a PDF's own JavaScript never runs and its links are not followed.
- **Not in this version:** Reflow (the desktop app's reading view) needs the page's text, which `PdfRenderer` does not give. It would take pdf.js in a locked-down WebView, and **the owner is asked again before that is added**.
- **Tests.** The place arithmetic (round trips, page heights, zoom limits, spotting a PDF in the first 1024 bytes). The drawing itself needs Android and is covered by the build and by hand.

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
