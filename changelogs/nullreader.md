# Null Reader changelog

Current version: `0.10.0`. The app is in `nullreader/`; its version is `version` in `nullreader/package.json`. Newest entries first.

## 0.10.0 (2026-12-09)

- **No keyring password prompt.** Chromium inside the app looked for the desktop keyring (GNOME Keyring or KWallet) when its network first started, and on some desktops that popped up a window asking for a keyring password. The startup switches now include `password-store=basic`, so Chromium never asks the keyring for anything. Nothing is stored less safely: the app keeps no saved passwords or cookies on disk. The switch list is shared, an exact copy, by Null Browser, Null Downloader and Null Reader, so all three changed together.

## 0.9.0 (2026-12-08)

**Contents and Find.** This is a release: new menu items and page logic (`ui/outline.js`). Linux AppImage and Windows exe.

- **Contents** (⋮ menu, Ctrl+T): lists the book's headings (H1 to H4, indented by level, with the percent) from what is on screen, so it covers every format Null Reader reads, and a PDF in **Reflow**. A PDF in **Pages** lists the PDF's own outline (bookmarks) read by pdf.js, or says it has none. Choosing an entry goes there and marks the block for a moment.
- **Find** (⋮ menu, Ctrl+F): case-insensitive search for two letters or more, a snippet for each match (first 200), the place as a percent (a page number in **Pages**). In **Pages** the PDF's text is read page by page the first time, with progress, and kept for the rest of the visit. Nothing is saved: no history of searches, no index on disk.
- Both run in the page on what the main process already sent; nothing new reaches the network or the disk. `test/outline.test.js` and the smoke test (EPUB contents and find, PDF pages find and no outline, Reflow contents) cover them.

## 0.8.0 (2026-12-08)

**Add to menu, and a `nullreader:` link Null Downloader can use.** This is a release: new files and behaviour. Linux AppImage and Windows exe (the exe follows the AppImage).

- **Add to menu** (⋮ menu, AppImage or portable exe only, `src/launcher.js`, `src/winlauncher.js`): copies the AppImage to `~/.local/share/null-reader/`, writes `~/.local/share/applications/nullreader.desktop`, the icon and the same entry on the Desktop, like Null Browser's. The entry lists the book and document types Null Reader reads (EPUB, FictionBook, ODT, DOCX, RTF, MOBI, CBZ, PDF, text and Markdown), so it shows in **Open with**; **it takes no file type as the default**, the user chooses that in the file manager. **Remove from menu** takes everything away. Nothing is written until the button is pressed; a RAM-folder home is refused. On Windows: copy to `%LOCALAPPDATA%\Programs\Null Reader\`, a Start menu and a Desktop shortcut (no file-type registration, which would need the registry). This is a written exception to "bookmarks are the only thing written", after a deliberate click, like the other Null apps.
- **`nullreader:` links** (`src/offer.js`). Add to menu registers the scheme (the entry's `x-scheme-handler/nullreader`, and `~/.config/mimeapps.list`, keeping any other handler after it; Windows `setAsDefaultProtocolClient`). A link carries one absolute file path (plain or percent-encoded, or a `file:///` address); a relative path, a network or `file://host` path, a control character or a long one is refused. It **never opens anything by itself**: the window asks **Open NAME? / Ignore** (only the file name is shown, and the path stays in the main process). Plain files from the file manager, or `open-file` as before, open directly because the user asked.
- Tests: `test/launcher.test.js`, `test/winlauncher.test.js`, `test/offer.test.js` and the smoke test (install, update, remove, the hidden button on a plain run, the question answered Ignore and Open). `desktopDirFrom`, `execQuote`, `readText` and `writeAtomic` are exact copies from Null Browser (`JS_COPIES`).

## 0.7.0 (2026-12-08)

**The clipboard is cleared after a paste into a field**, as in every other Null app (Null Downloader 0.16.0, the Mobile apps). This is a release: a paste hook and a main-process handler were added.

- A real (trusted) paste into any text box or field of the window (the Pibrary address and password, the bookmark name boxes) empties the clipboard right after (`clear-clipboard`), so a password copied from a manager does not stay on the clipboard. The smoke test pastes into the Pibrary password field and checks the clipboard is empty.

## 0.6.0 (2026-12-08)

**Works like Null Reader Mobile.** The page follows the phone app's workflow, as closely as a desktop allows. This is a release: the page's behaviour changed, and the main process gained the Awake switch. Reading, the formats, bookmarks on disk, Pibrary and the lockdown are unchanged. The Windows exe gets the same page.

- **Top row as on the phone:** Open…, the file name, **Prev** and **Next** (one screen back or on, smooth), then **⋮**.
- **Menu as on the phone** (`ui/chrome.js`, `ui/chrome.css`, exact copies of Null Downloader's): Bookmark, Bookmarks, the view switch, Text smaller, Text larger, then Text: Light/Regular/Bold (desktop only, kept), Theme, Awake and Pibrary…. The view switch names what it switches to, as on the phone: **As written** / **Formatted**, or for a PDF **Reflow** / **Pages**. Items that need a book are greyed out until one is open. The drop-downs are gone.
- **Bookmark** asks for a name in a box, with the heading (or the page, or the percent) filled in, as on the phone. **Bookmarks** opens a box: this file's bookmarks and, desktop only, the other files'. Click one to go there; right-click it (or the menu key) for **Rename** or **Remove**, the desktop's long-press. The side panel is gone.
- **Theme: Dark / Light** (new): a paper-coloured page with dark text, as on the phone. Not saved.
- **Awake: off / on** (new): keeps the screen from sleeping while Null Reader is open (Electron's `powerSaveBlocker`, `prevent-display-sleep`). Not saved; it ends when the app closes.
- **Pibrary…** opens in a box instead of a side pane (the phone has no Pibrary). Picking a book closes it. Ctrl+L still opens it, Ctrl+B the bookmarks, Ctrl+D a bookmark.

## 0.5.0 (2026-12-05)

**Null Reader Win: a Windows build (portable exe, x64).** The Linux build is unchanged. This is a release: the working-folder, cleanup and config-folder code gained Windows branches.

- **Weaker than Linux, said plainly.** Windows has no `/dev/shm`, so the working folder is `null-reader-u-<pid>-<random>` in the Windows temp folder, on disk. A detached, hidden PowerShell removes it after the reader exits (retrying), and the next start sweeps any leftover. Deleted files can leave blocks on the disk. The portable exe also unpacks the app into the temp folder before it starts; that is the packaging, not the reader.
- **Profile folders.** At start `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `TEMP` and `TMP` point into the working folder, as `HOME` and `XDG_*` do on Linux.
- **Bookmarks** are the only thing written, now in `%APPDATA%\null-reader\bookmarks.json`, the real roaming folder read before the redirect (`realConfig`). Same contents as on Linux: no folder paths. Windows file modes do not apply; the file is protected by your profile folder.
- **Recent files (accepted by the owner).** Windows' own file-open dialog adds the books you open to the system's Recent list. An app cannot turn that off. Null Reader on Linux keeps its chooser in the RAM folder; here it cannot.
- **Package.** `npm run dist:win` builds `NullReaderWin-X.Y.Z.exe` with the same fuses as the Linux build (`build/afterPack.js`); `npm run check-package:win` checks the fuses and the archive. The `nullreader` workflow builds it on `windows-latest`, runs the unit tests there, and on `main` publishes the pre-release `nullreader-win-vX.Y.Z`. Not signed, so SmartScreen will warn.
- **Not yet checked on a real Windows machine:** the smoke test is Linux only.
- **Tests.** The Windows cleaner command and its environment, and the real config folder on Windows.

## 0.4.3 (2026-12-04)

**Same top as the Android apps.** A title line (the name and a small version, nothing else), an input row, and a right-justified **⋮** menu that opens as a layer under it and holds the other controls; a button in it closes it (Escape or a click outside does too). **Open…**, **Pibrary** and the file name are the input row; View, PDF view, Text weight, A−, A+, Bookmark and Bookmarks are in the menu.

## 0.4.2 (2026-12-02)

Huffman-compressed Kindle books. This is a release: the reader changed.

- **Kindle MOBI and AZW3 with HUFF/CDIC compression** now open (they used to say "does not read yet"). The two tables are checked before use (tags, sizes, code lengths, phrase count, nesting depth) and the unpacked text is capped like the others. A damaged table says the file is damaged.
- **Tests.** A Huffman book built in `test/bookmaker.js`, the decoder on plain, special and compressed phrases, and damaged tables. Null Reader Mobile 0.4.0 has the same reader (`Huffcdic.kt`).

## 0.4.1 (2026-12-01)

RAM-folder removal. This is a release: the check changed.

- **RAM-folder removal** refuses a path that is not absolute, the same code as Null Downloader's (`JS_COPIES`).

## 0.4.0 (2026-12-01)

**PDF (phase 3), with pdf.js bundled.** PDFs open from your files or from the Pibrary PDF shelf, in two views (the **View** switch shows **Pages** and **Reflow** for a PDF).

- **Pages** shows the PDF as printed, page under page, drawn by pdf.js. Only the pages near the screen are drawn (at most 14 kept at a time), so long PDFs stay light. A− / A+ zoom (50% to 300%), Ctrl+0 resets.
- **Reflow** shows the PDF's text in Readex Pro Light like a book: printed lines are joined into paragraphs that fit the window, larger lines become headings, running heads and footers that repeat on most pages and page numbers are dropped, and a word hyphenated at the end of a printed line is put back together. A paragraph carried over a page break stays one paragraph. A scanned PDF with no text says so and stays on Pages.
- **Places are page-based** (a page and a position on it), so a bookmark, the percent read and the place kept on Pibrary work in both views. A bookmark made on Pages is labelled with its page ("Page 12").
- **Pibrary:** the PDF shelf opens now (every book on the shelf opens). A PDF's reading place is kept on Pibrary under `book:@pdf/<path>:<size>`, so Pibrary needs no change.
- **pdf.js 6.5.438** (Mozilla, Apache 2.0) is bundled in `ui/vendor/pdfjs/` (about 5 MB: the library and its worker, the standard fonts, CMaps for CJK text and the JPEG 2000, JBIG2 and colour-profile decoders). `MANIFEST.json` lists every file's SHA-256 and a test fails if one changes or appears. Left out: the PDF script runner (QuickJS), the scripting sandbox and the plain-JavaScript decoder fallbacks.
- **Locked down the same way:**
  - pdf.js runs in the page with no `eval`, no XFA forms, no annotation layer (no links or form fields from the PDF), and never runs a PDF's JavaScript.
  - Its fonts, CMaps and decoders are not fetched by the page: the app hands them over on request, by plain file name, only from those three folders (`pdf-asset`). The page policy gains no `connect-src`.
  - The page still makes no network request.
  - A PDF with a password says so and is not opened.
- **Sizes:** PDFs up to 128 MB; e-books stay at 64 MB and text at 32 MB.
- **Tests:**
  - `test/pdfmaker.js` builds sample PDFs, and Reflow is tested on text that pdf.js extracted from one (`test/fixtures/sample-items.json`).
  - The smoke test draws a page and checks its ink, switches to Reflow (headings, Light weight, no running head), bookmarks page 1, and opens a PDF from the real Pibrary.
  - The packaged test opens a PDF through the bundled pdf.js inside the AppImage.

## 0.3.0 (2026-12-01)

**E-books (phase 2).** Null Reader reads e-book files with its own readers (no libraries), shown in Readex Pro Light like text, with the book's headings, emphasis, lists, quotes, tables and pictures. Bookmarks, both views, the Pibrary shelf and reading places work for them as for text.

- **EPUB 2 and 3.** Chapters in the book's reading order (the spine; parts marked non-linear, such as the navigation page, are left out), a section break between chapters, the book's title from its metadata. Scripts, styles, forms, embedded frames and page-number markers are dropped; a link to a web address is shown (address on hover) but never followed.
- **Kindle MOBI and AZW3** (also `.azw`, `.prc`): PalmDOC-compressed and uncompressed books, with their pictures and page breaks. Books with Huffman (HUFF/CDIC) compression say so and are not opened yet.
- **FictionBook** (`.fb2`, `.fb2.zip`): cover, nested sections, epigraphs, poems (kept line by line), notes.
- **Word** (`.docx`) and **OpenDocument** (`.odt`): headings (by style name, in any language's style ids), bold and italic, lists, quotes, tables and pictures.
- **RTF**: code pages, Unicode, bold and italic, outline headings and lists; embedded pictures and objects are skipped.
- **Comics** (`.cbz`): the pages in natural order (`page2` before `page10`), one under the other, with the title from `ComicInfo.xml`.
- **DRM is refused**, with a plain message: an EPUB with Adobe rights or encrypted content (font obfuscation alone is fine), and a Kindle book with its encryption flag set.
- **Pictures** stay in memory: only JPEG, PNG, GIF and WebP, checked by their first bytes (never SVG), at most 16 MB each and 160 MB a book, shown from `data:` addresses (the page policy allows `img-src data:`; the page still makes no network request).
- **Safety.** Archives are read in memory with limits on files (20,000), size (64 MB a file, 256 MB unpacked in all; a zip bomb stops at its stated size), encrypted entries and zip64 refused, and every unpacked size checked against the archive's own record. The XML reader never reads a DOCTYPE's entities (no outside files, no entity expansion), caps nodes and depth, and copes with broken markup. Books up to 64 MB open; text files stay at 32 MB.
- **Pibrary:** EPUB, Kindle, FictionBook, Word, OpenDocument, RTF and comic books on the Books shelf now open; only PDFs wait for phase 3.
- **As written** shows a book's plain text (not for comics).

## 0.2.0 (2026-12-01)

**Books from your Pibrary.** Null Reader can now read from a Pibrary on your network. Needs Pibrary 0.18.0 for the Books tab; an older Pibrary still lists its PDFs.

- **Pibrary panel** (the Pibrary button, Ctrl+L). Type the address, for example `192.168.1.20:9000` (port 9000 is assumed), and the Pibrary password, then press Connect. The shelf lists Books and PDFs by folder, with a filter, and shows how far you have read each book. Text and Markdown books open now; EPUB, other e-book files and PDFs are listed but greyed until the versions that read them.
- **Only your own network.** The address must be a private address (10.x, 172.16-31.x, 192.168.x, 100.64-127.x, link-local, IPv6 ULA), a 44.x AMPRNet address, a `.local`, `.lan`, `.home.arpa` or `.internal` name, or a plain node name. Null Reader first checks that the address really is a Pibrary (its `/api/health` and its server name) and only then sends the password.
- **What is kept.** The Pibrary address is saved beside your bookmarks in `bookmarks.json` (only after a connection worked; **Forget address** removes it). The password and the login cookie are held in memory only, never written, not even to the RAM folder, and are gone when Null Reader closes or you press **Disconnect** (which only forgets the login here; it does not sign Pibrary out in your browsers). A book is fetched into memory and opened there; nothing is saved to disk.
- **Your place is kept on Pibrary.** While you read a Pibrary book, your place is sent to Pibrary's reading places (`/api/positions`, key `book:<path>:<size>`) at most every 15 seconds, when you open another book and when you quit; opening the book again on any computer continues there. Pibrary keeps reading places only when its library is on a USB drive; on an SD-card library the panel says so and nothing is sent.
- **Bookmarks** work the same for a Pibrary book (by its contents). Going to a bookmark of a book that is not open first looks for it on the connected Pibrary shelf (same size, then the same contents) before asking you to find the file.
- **Network.** The page itself still makes no request at all; only the app's main process talks, and only to the one Pibrary address you connected to, with no redirects followed and a 15-second time-out. Answers are size-capped (book files at 32 MB).
- **Tests:** a stand-in Pibrary for the client, and the smoke test drives the real Pibrary from this repository (connect, wrong password, a public address refused, the shelf, opening a book, the address saved and the password nowhere on disk).

## 0.1.0 (2026-12-01)

**First build: text and Markdown in Readex Pro, bookmarks, run in RAM.** A private reader for Linux (AppImage), built like Null Browser and Desktop Downloader (Electron 44, no runtime libraries, the shared Node Control look).

- **Runs in RAM.** The packaged launcher makes a private folder in `/dev/shm` (`null-reader-<uid>-<pid>-<random>`, 0700) and points `HOME`, `XDG_*` and `TMPDIR` into it before the app starts, so Chromium's working files never reach the disk. The folder is removed on quit, and at the next start if a crash left it. The file chooser runs inside the app (`xdg-portal-required-version=999`), so its recent-files list stays in that folder too, not in your home.
- **Only bookmarks are kept.** `~/.config/null-reader/bookmarks.json` (or under `$XDG_CONFIG_HOME`), 0600 in a 0700 folder, written atomically and only when you add, rename or remove a bookmark. Nothing else is written: no recent files, no last position, no settings. A bookmark holds the file's name, a SHA-256 fingerprint of its contents, its size, the place (a character offset) and its label, **never the folder path**. A file that has been moved or renamed is matched again by its fingerprint when you open it; going to a bookmark of a file that is not open asks you to find it, and refuses a file whose contents differ. A damaged bookmarks file is set aside as `bookmarks.json.damaged`.
- **Text, formatted.** Plain text is shown in **Readex Pro Light** (weight 300, from the same Readex Pro release under the OFL; basic and extended Latin) with a space between paragraphs. Hard-wrapped lines are joined back into paragraphs that reflow to the window; one-paragraph-per-line files, first-line indents and short closing lines are recognised; headings (`CHAPTER IV`, `Prologue`, lines in capitals, Roman numerals) are styled; verse and indented lines keep their own lines; `* * *` and similar lines become a section break. **View: As written** keeps the file's own line breaks.
- **Markdown** (`.md`): headings, paragraphs, lists (nested, numbered, tick boxes), quotes, code blocks, rules and simple tables, with bold, italic, code and links. Built as plain text runs, never as HTML: raw tags are dropped, links are shown (address on hover) but never followed.
- **Kept as is:** logs, CSV, JSON, source code and other such files are shown line for line in the monospace font.
- **Reading:** Light, Regular or Bold, text size A− / A+ (Ctrl+- / Ctrl+=, Ctrl+0 resets), percent read. These last for the run only.
- **Opening:** Open… (Ctrl+O), drop a file on the window, or a file on the command line (a second start hands it to the running window). UTF-8, UTF-16 with a byte-order mark and Windows-1252 are read; files up to 32 MB. A binary file is turned away.
- **Lockdown:** every network request is cancelled (the app only loads its own files), Chromium sandbox on, no Node in the page, no devtools, every permission denied, no navigation or new windows, GPU acceleration off, the background-network switches Null Browser uses, and debugging switches refused when packaged. No updater, telemetry, crash reporter or log file.
- Next: EPUB, FictionBook, ODT, DOCX, RTF, MOBI and CBZ readers of its own, then PDF with a bundled pdf.js (pages, and a Reflow mode in Readex Pro).
