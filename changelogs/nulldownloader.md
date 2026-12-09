# Null Downloader changelog (was Desktop Downloader)

Current version: `0.25.0`. The app is in `nulldownloader/` (was `downloader/`); its version is `version` in `nulldownloader/package.json`. Newest entries first.

## 0.25.0 (2026-12-09)

**A password is asked for only when a server asks for one.**

- **No keyring password prompt.** Chromium inside the app looked for the desktop keyring (GNOME Keyring or KWallet) when the first download started, and the download waited until the window was answered, and on some desktops that popped up a window asking for a keyring password. The startup switches now include `password-store=basic`, so Chromium never asks the keyring for anything. Nothing is stored less safely: the app keeps no saved passwords or cookies on disk. The switch list is shared, an exact copy, by Null Browser, Null Downloader and Null Reader, so all three changed together.
- **A server's own sign-in request never opens a dialog.** Every request now answers Chromium's sign-in question (an HTTP 401 with `WWW-Authenticate: Basic`) itself, with no password, so the file goes to **Needs a sign-in** like any other refused file. The only place to give a password is still **Add sign-in…** on that row, opened by you, and what you paste goes only to that file's own site. The smoke test's private file now sends a Basic challenge.

## 0.24.0 (2026-12-09)

**HLS streams** (media plan C). This is a release: a new kind of link and two new file kinds in the quarantine.

- **A stream list** (an `.m3u8` answer that starts with `#EXTM3U` and has HLS tags, `src/hls.js`, 2 MB at most) is recognised after the first fetch, whatever its name or content type. A plain music `.m3u` (no `#EXT-X-TARGETDURATION` or `#EXT-X-STREAM-INF`) is still an ordinary file.
- **A master list** (several versions) becomes a **Stream** row; **Choose format** lists the versions smallest first (`360p, 800 kb/s`, `720p, 2.5 Mb/s`), at most 24. A version whose sound comes from a separate list says "picture only; the sound is separate", and the sound lists are offered as their own choices (`Sound: English`): the app does not remux the two into one file. There is no credit box for a stream.
- **A media list** (one version) is downloaded part by part, in order, into one file in the RAM folder (or on disk after **Stage on disk**), each part through the usual fetcher with its retries. The row shows "part 3 of 120" and an estimated total. Paused, stopped or failed, it carries on after the last whole part (kept in `queue.json`: `hlsSeg`, `hlsBytes`, `hlsCount`); if the list changed or the partial file is gone it starts again. The file is named after the stream (`ep1 (720p).ts`; a list called `index`, `master`, `playlist` and the like takes its folder's name) and gets `.ts`, `.mp4` (with an `EXT-X-MAP` init part) or `.aac`, then goes through the usual quarantine and release.
- **Only open streams.** Any `EXT-X-KEY` or `EXT-X-SESSION-KEY` other than `METHOD=NONE` (AES-128, SAMPLE-AES, FairPlay, Widevine, PlayReady…) is refused with "this stream is encrypted … never removes DRM". A live list (no `#EXT-X-ENDLIST`) is refused, and so are lists whose parts are byte ranges of one file, parts on plain http from an https list, more than 20,000 parts, and a list or part that asks for a sign-in.
- **Quarantine** (`src/quarantine.js`): new kinds **MPEG-TS** (`video/mp2t`: every 188-byte packet starts with 0x47 and the size adds up) and **AAC** (`audio/aac`: an ADTS frame, after any ID3 timestamp tags). They are matched by content type only, never by the `.ts` name, so a TypeScript file is not taken for a video. A file that starts with ID3 tags and then AAC frames is now named AAC instead of MP3.
- The smoke test downloads a three-part stream chosen from a master list, and checks that a live list is refused. The Windows exe has the same code. Null Downloader Mobile does not have HLS yet.

## 0.23.0 (2026-12-08)

**Internet Archive, Wikimedia Commons and PeerTube** (media plan B2). This is a release: three new site readers. They work like the Project Gutenberg and LibriVox ones: a pasted link is looked up through the site's own public API, the row shows what was found, **Choose format** picks one, and the chosen files are queued right after the row with fixed names and go through the usual quarantine and release. **Save a credit file** writes the title, author, source and licence beside the first file on release.

- **Internet Archive** (`src/archive.js`). An item page (`https://archive.org/details/<item>`) is read from its metadata record (`/metadata/<item>`, 8 MB at most). Its files are grouped by format (`512Kb MPEG4`, `VBR MP3`, `Text PDF` and so on, originals marked), smallest group first, at most 24 groups of 500 files. A group of several files is queued file by file, each resuming on its own. Metadata, torrents, thumbnails, OCR and scan internals, private files and file names that climb out of the item are left out. **Lending library items are refused** (the Internet Archive lends them only in its own reader), as are collections (open one of their items) and dark items. A direct `/download/...` link still downloads as a file.
- **Wikimedia Commons** (`src/commons.js`). A file page (`https://commons.wikimedia.org/wiki/File:...`, also the mobile site and `index.php?title=File:...`) is read through the Commons API (`prop=imageinfo`, 1 MB at most). It offers a smaller copy (1280 px wide, for pictures larger than that) and the original file, only from upload.wikimedia.org. The author, licence and credit line come from the file's own metadata. When the licence asks for credit, the credit-file box starts ticked.
- **PeerTube** (`src/peertube.js`). A video link on any PeerTube server (`/w/<id>` or `/videos/watch/<id>`) is read through that server's API (`/api/v1/videos/<id>`, 2 MB at most). It offers one file per resolution, smallest first, preferring the plain web-video files and then the stream's files. **The owner's choice is respected:** a video with downloads turned off is refused, as is a live stream; a private video says it needs a sign-in. A plain-http file from an https server is left out. If a link of the same shape turns out not to be a PeerTube video, it is read as a normal page or file.
- The saved queue keeps the new rows (`src/store.js`, cleaned like new input); `src/sites.js` now builds every library's queue entries and credit text in one place.
- **Terms.** The readers follow the sites' published rules as known when this was written: the Internet Archive's terms allow downloading its public items, but not lending items; everything on Commons is freely licensed and many licences ask for credit; on PeerTube each video's owner decides whether downloads are allowed (`downloadEnabled`). These pages, like the APIs themselves, could not be reached from the build session, so the readers follow the documented formats and still need checking against the live sites.
- The Windows exe gets the same readers (they are plain JavaScript with no platform-specific parts). Null Downloader Mobile 0.25.0 has the same (`Media.kt`).

## 0.22.0 (2026-12-08)

**Open in Null Reader.** This is a release: a new button and a new check.

- A released, clean book or document (EPUB, FictionBook, ODT, DOCX, RTF, MOBI, AZW3, CBZ, PDF, text, Markdown: `src/reader.js`) gets **Open in Null Reader** next to **Open**. It asks Null Reader through `nullreader:` (Null Reader 0.8.0 and its **Add to menu**), and Null Reader asks before it opens it. The button is off until Null Reader has taken its links (the same check as **Open in Null Browser**, now one function for both schemes: `~/.config/mimeapps.list` on Linux, `getApplicationNameForProtocol` on Windows).
- It is not behind **Links**: it opens a file on this computer, it does not reach the internet.
- **Test fix.** The smoke test read the "3 added" notice as soon as the three items showed, but the notice is set just after they are queued, so on a fast runner it was still empty (this failed the main build of 0.21.0 once). It now waits for the notice.

## 0.21.0 (2026-12-08)

**Update Null apps… can fetch the Windows exes from any system, and lists Node Controller Desktop on Linux too.** This is a release: a new update platform and a changed list.

- The box has a third button, **Windows apps** (`?update=windows`): the newest testing exe of Node Controller Desktop Win, Null Browser Win, Null Downloader Win and Null Reader Win, so a Linux or Android machine can fetch the files for a Windows PC. A Windows exe leaves it out, since **Desktop apps** already means the exes there.
- **Desktop apps** on Linux now includes Node Controller Desktop (`desktop-vX.Y.Z`), which only the Windows list had.
- Null Downloader Mobile 0.24.0 has the same (it can also offer the exes).

## 0.20.0 (2026-12-08)

**Add to menu says the right thing on Windows.** The hover text on the ⋮ menu's **Add to menu** / **Remove from menu** spoke of "this AppImage", "your home folder" and "your applications menu" on Windows too. On the Windows exe it now says "this exe", "your user folder" and "the Start menu". The Linux text is unchanged. This is a release: the launcher status now carries `win` on Windows and the page picks the wording from it (`launcherTitle`).

- **Test fix.** The smoke test checked that a file lost with the RAM folder was back in the queue by sampling its state just after the restart; a small file could already be fetched and checked by then, so the test failed on a fast runner. It now waits for the file to be ready again and checks that the server was asked for it again.

## 0.19.0 (2026-12-08)

**Works like Null Downloader Mobile.** The page now follows the phone app's workflow, as closely as a desktop allows. This is a release: the page's behaviour changed (its JavaScript), not the downloading, the checks or the hand-off. The Windows exe gets the same page.

- **Shared menu and boxes** (`ui/chrome.js`, `ui/chrome.css`), the desktop counterpart of the Android apps' `Chrome.kt`. They build the **⋮** menu from a list of items (some stay open after a click, some need a real click), and they make the pop-up boxes: questions, tick lists and forms. Null Reader and Null Browser will take exact copies (`FILE_COPIES` in `ci/check_repo.py`).
- **Menu in the phone's order:** Pause all, Clear finished, Update Null apps…, Links, Line, then the desktop-only items Save to: *folder*… and Add to menu. **Line** is a switch that moves Auto → Slow → Fast with each click, as on the phone, instead of a drop-down. **Update Null apps…** asks in a box (Android apps / Desktop apps / Cancel). **Links: On (one link)** says what it allows.
- **Boxes, not forms in the row.** **Choose files**, **Choose episodes** and **Choose format** (Project Gutenberg, LibriVox) open a box with ticks and **Add ticked** / **Add all N** (episodes: **Add newest N**, at most 10) / **Cancel**. **Add sign-in…** (Cookie or Authorization), **Verify SHA-256…**, **Analyze…** (with **Keys…** for the Anthropic and Gemini keys) and **Answers** are boxes too. **Remove all** asks for confirmation in a box.
- **One status line** in place of the line card: "One file at a time, in the order of the queue.", the slow line, the last speed, and where released files go.
- **Followed feeds** show as a card as soon as you follow one (the **Feeds** button is gone), each with **Check now** and **Unfollow** and when it was last checked.
- **Rows read like the phone's:** the name, then the state in words ("Checked: PDF, ready to release", "Held: …", "A program (…): released only on a second click") with the host, size and speed, the bar only while downloading, the reason, the SHA-256 and the buttons. The labels match the phone: **Release now** on the second click (with "Click again to release it to *folder*."), **Discard** for a checked file, **Open in browser** on a web page. Desktop-only buttons stay (**Show in folder**, **Open in Null Browser**, **Stage on disk**, **Open feed**).
- **Add to queue?** names the app the links came from in its title ("from another app", "from the command line"), or beside each link when they came from different places, lists the first 10, and has **Add** / **Ignore**.
- A notice is cleared by clicking it, as on the phone.
- **Not carried over:** **Wi-Fi only** (a desktop app cannot reliably tell Wi-Fi from a wired or metered line).

## 0.18.0 (2026-12-05)

**Null Downloader Win takes links from Null Browser Win** (a named pipe, with Null Browser 0.27.0, in the same pull request). The Linux build is unchanged. This is a release: the hand-off server gained a Windows branch.

- On Windows `startServer` listens on the per-user pipe `\\.\pipe\null-downloader-<16 hex of the user name's SHA-256>` instead of `hand.sock`, and writes a random 256-bit token to `hand.token` in its fixed temp folder (removed when it closes). The same one-line JSON messages, the **Add to queue?** card, the in-memory sign-in and the `flags` answer work as on Linux.
- **Checks.** A `hello` with a nonce is answered with an HMAC-SHA-256 of the nonce under the token, so the browser can tell it is the real downloader before it sends a sign-in. Every other message must carry the token, or it is refused (`not allowed`). Another Windows user should not be able to connect to the pipe at all (the default access list of a pipe, which is not tested here); the token is the second guard.
- The Windows build no longer skips the hand-off server (0.17.0 did).

## 0.17.0 (2026-12-05)

**Null Downloader Win: a Windows build (portable exe, x64, `NullDownloaderWin-X.Y.Z.exe`).** The Linux build is unchanged except where noted. This is a release: the file checks, the release step and the update lookup gained Windows branches. It follows the AppImage: a change to the AppImage build is made to the exe too, wherever the platform allows.

- **Weaker than Linux, said plainly.** There is no `/dev/shm`, so the fixed per-user folder `null-downloader-u` (partial and checked files) is in the Windows temp folder, **on disk**. It is kept across restarts while it holds partial or checked files, as on Linux, and so can survive a reboot there (the owner accepted this). The page's "no RAM folder" note is not shown on Windows. For files that never touch the disk before Release, use the Linux build.
- **Windows file names** (`safeFileName`): reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9`, `LPT1` to `LPT9`, with or without an extension) get a leading `_`, and trailing dots and spaces are dropped. Other systems keep their names.
- **Programs by name.** On Windows a file named like something Windows runs (`.exe`, `.msi`, `.bat`, `.cmd`, `.com`, `.scr`, `.ps1`, `.vbs`, `.js`, `.wsf`, `.hta`, `.lnk`, `.jar`, `.dll`, `.reg` and the like, `WIN_PROGRAM_EXTS`) is a **program** even when its bytes look like text, so it needs the second click. A program by its first bytes was already one everywhere.
- **Internet-zone mark.** Each released file gets the `Zone.Identifier` stream (`ZoneId=3`), so SmartScreen and Office treat it as downloaded from the internet. A failure (a drive that is not NTFS) is ignored.
- **Antivirus and locks.** A freshly written file is often held for a moment by the antivirus; reading it back, linking it into the folder and removing the temporary copy are tried again (up to 8 times, 250 ms apart) on `EBUSY`, `EPERM` and `EACCES`. Where a drive cannot make a hard link (FAT, exFAT), the file is copied instead without overwriting anything.
- **Add to menu** (`src/winlauncher.js`, only when running the packaged exe): copies the exe to `%LOCALAPPDATA%\Programs\Null Downloader\`, makes a Start menu and a Desktop shortcut and registers `nulldl:` and `dsdl:` links for the current user (`app.setAsDefaultProtocolClient`, pointing at the installed copy). **Remove from menu** takes it all away. Nothing is written until the button is pressed.
- **Update Null apps…** on Windows offers the newest testing **exe** of Node Controller Desktop Win, Null Browser Win, Null Downloader Win and Null Reader Win (only newer than what is installed, for this app); elsewhere it offers the AppImages, and **Android** is the same everywhere.
- **Open in Null Browser** is on when Windows has a handler for `nullbrowser:` (`app.getApplicationNameForProtocol`).
- **No Null Browser hand-off yet** in this release (a named pipe came in 0.18.0).
- **Package.** `npm run dist:win` builds the exe with the same fuses (`build/afterPack.js`); `npm run check-package:win` reads them through the `@electron/fuses` API and checks the archive. The `nulldownloader` workflow builds it on `windows-latest`, runs the unit tests there and on `main` publishes the pre-release `nulldownloader-win-vX.Y.Z`. Not signed, so SmartScreen will warn.
- **Saved file flushed on Windows.** The copy is now flushed to disk through a read-write handle (Windows refuses the flush on a read-only one); nothing changes on Linux.
- **Not yet checked on a real Windows machine:** the smoke test is Linux only, so the start, the temp folder, the zone mark and the shortcuts have unit tests and a CI build, nothing more.
- **Tests.** Windows names, program extensions, the retries, the no-overwrite placing, the zone mark, the per-platform update pick and the Windows launcher. The Linux-only tests (AppImage launcher, Unix socket, file modes, `user-dirs.dirs`) are skipped or guarded on Windows.

## 0.16.0 (2026-12-05)

The desktop app catches up with Null Downloader Mobile 0.10.0 to 0.22.0, and gives Null Browser 0.25.0 what it needs to hand downloading over.

- **Disguised files are reported** (`src/offenders.js`). Two held files in two minutes from one host that are named like one thing and are another flag the host: the notice says so, and the host name is kept in memory until Null Browser asks.
- **One socket.** `hand.sock` also answers `{"v":1,"op":"flags"}` with `{"ok":true,"hosts":[...]}`: host names only, given once and then forgotten. Link messages are unchanged; an older Null Browser never asks.
- **Links gate** (`src/gate.js`, an exact copy of Null Browser's). **Open in browser** and **Open in Null Browser** work only after **Links** is turned on in the ⋮ menu, and it turns itself off after that one link or after a minute. The menu button needs a real click.
- **The clipboard is cleared after a paste** into the link box or any sign-in or key field. **Copy extract** still clears its text after 60 seconds.
- **Line starts Off** (Fast; was Auto). Auto and Slow are still in the menu, and a saved choice is kept.

## 0.15.0 (2026-12-04)

**Downloads keep running minimized or with the screen off.** While any download is waiting, fetching or being checked (and the queue is not stopped), the app asks the system not to suspend (`powerSaveBlocker`, `prevent-app-suspension`; the screen may still turn off) and releases it when the queue is idle. The window no longer throttles its page when hidden or minimized (`backgroundThrottling: false`), so the list is up to date when it is shown again. The fetching itself runs in the main process and was never throttled by minimizing.

## 0.14.0 (2026-12-04)

**Update Null apps… skips what is current.** For the desktop list, Null Downloader compares its own version (`app.getVersion()`) with the newest testing build and does not offer itself when it is current; rows for an older installed one say "installed X". A page can only know its own version: the other desktop apps are separate AppImages that this app cannot query, so they are always offered. When nothing is newer the answer says "Everything installed is up to date". The Android list is unchanged here (it offers everything; the Android app does the installed check).

## 0.13.0 (2026-12-04)

**Same top as the Android apps.** A title line (the name and a small version, nothing else), an input row, and a right-justified **⋮** menu that opens as a layer under it and holds the other controls; a button in it closes it (Escape or a click outside does too). The link box is the input row; Line, Pause all, Feeds, Update Null apps…, Clear finished and Add to menu are in the menu. **Release all** and **Remove all** sit in a row above the queue. A sign-in that came with a link from Null Browser is now stored before the download starts (it could be missed when the file started first).

## 0.12.0 (2026-12-04)

**Release all and Remove all** in the top bar. **Release all** saves every ready file that has no warning, in queue order; held files and programs stay in quarantine and are counted. **Remove all** (click twice) takes every download off the list in queue order, cancelling running and waiting ones and deleting unreleased files from quarantine; saved files stay.

## 0.11.0 (2026-12-04)

The desktop app catches up with Null Downloader Mobile 0.13.0 to 0.19.0.

- **Expected-digest check** (`src/expect.js`). GitHub release downloads carry the SHA-256 GitHub publishes for each file ("SHA-256 published" on the row); after the download the app compares it with what it fetched. A match is noted in the file's reason and keeps its verdict; a mismatch holds the file. A ready file also has **Verify SHA-256…**: paste a digest (bare, `sha256:…` or a `sha256sum` line) and the held file is checked again and compared. The expected digest is kept in `queue.json`.
- **Update Null apps…** in the top bar: **Android apps** or **Desktop apps** looks up the newest testing (pre-release) build of each Null app on GitHub and lists them to tick. Nothing downloads until ticked, and nothing is installed.
- **Clean copies of MP3, WAV, WebM and MP4** files as well as pictures (64 MB at most): tags, extra blocks and data after the end are left out and the result is checked again. An MP4 keeps its size (removed boxes become `free` boxes).
- **Copy extract** in the Analyze panel copies the whole extract; the clipboard is cleared after 60 seconds if it still holds it.
- **Links waiting in the Add to queue? card survive a restart** (kept in `queue.json`, never with a sign-in).
- **Quiet hand-off:** a link sent by Null Browser 0.24.2 waits in the card without bringing this window to the front.

## 0.10.0 (2026-12-02)

Hidden code in a held file: look inside, a clean copy of a picture, and a second opinion from Claude or Gemini. Release downloads from GitHub are marked Stable or Testing.

- **Look inside** (on a file held in quarantine). Finds what is hidden in it: data after the end of a picture, a picture's text, comment and extension blocks, web page code (`<script>` and the like), `#!` scripts and Linux or Windows programs, each with its byte range. The readable text of those parts is pulled out (48 KB at most). Nothing is sent anywhere.
- **Make clean copy** (PNG, JPG, GIF and WebP). Rebuilds the picture from its own image parts only, without decoding it: PNG keeps its image chunks, JPG its tables, frame and scan (EXIF and comments dropped), GIF its frames, WebP its image chunks; anything after the picture's end is left out. The copy is checked again like any download and added after the original, ready to release, named `name (cleaned).ext`. The original stays held.
- **Analyze…** sends the extract, not the file, to **Claude** (Anthropic's API, `claude-opus-5-5`, with the refusal fallback on) and/or **Gemini** (Google's API; the model is a field you can change, `gemini-2.5-pro` to start, since Google renames its models), only when you press **Send**. The request carries the file's name, type, size, why it was held, the parts found and the extract, inside a prompt that tells the model the extract is untrusted data and never to follow instructions in it. The answer is shown as plain text. **API keys** are pasted when needed, kept in memory only, never written, and forgotten with **Forget keys** or when the app closes. Answers are not saved either.
- **GitHub: Stable and Testing.** Each release download is marked **Stable** or **Testing** from GitHub's own release flag (a pre-release is Testing), and the newest of each app is listed for each. (`channels/stable.json` lists node tool scripts, which this list leaves out.)
- **Tests.** Hidden parts found in PNG, JPG, GIF and WebP pictures, clean copies rebuilt and re-checked, a damaged picture refused, the extract capped, the exact requests to both services, and their answers, refusals and errors read as plain text.

## 0.9.0 (2026-12-02)

GitHub release downloads.

- **GitHub release downloads (`src/github.js`).** Type `github/owner` (for example `github/kd8pgk`), `github/owner/repo`, or paste a `https://github.com/owner` or `https://github.com/owner/repo` link, and **Add**. It is looked up in the queue like any download (on a slow line too), through GitHub's public API without a sign-in: the owner's own repositories (forks left out, the 20 most recently changed) and each one's releases. The answer becomes a list to choose from, like a web page's links: the newest version of each app first, then older versions, each shown with its repository, release tag and size, at most 200. **Manuals and scripts are left out**: PDF, e-book, document, text and web files, and anything named a manual, guide, handbook or readme; Python, shell, JavaScript, PowerShell, batch and other script files. Drafts are never listed, and only files GitHub serves from that repository's own release downloads are kept. Picked files download one at a time and go through the same quarantine.
- GitHub allows 60 anonymous lookups an hour; an owner with many repositories takes one per repository, so the app says so when GitHub refuses. A name that is not a GitHub user, organization or repository fails with a note.
- **Tests.** The short forms and links understood (and GitHub pages that are not), the repository list, which files are kept and in what order, and a list kept in the saved queue.

## 0.8.0 (2026-12-01)

**Desktop Downloader is now Null Downloader, throughout.**

- **What you see:** the window title and logo, the start page, the messages, the applications-menu entry, and the AppImage, now `NullDownloader-X.Y.Z.AppImage`.
- **The names underneath:**

  | Was | Now |
  |---|---|
  | Repository folder `downloader/` | `nulldownloader/` |
  | Changelog `changelogs/downloader.md` | `changelogs/nulldownloader.md` |
  | Workflow and release tags `downloader-vX.Y.Z` | `nulldownloader-vX.Y.Z` |
  | Package `desktop-downloader` | `null-downloader` |
  | App id `io.github.kd8pgk.desktopdownloader` | `io.github.kd8pgk.nulldownloader` |
  | Executable, `.desktop` file, icon and window class `desktopdownloader` | `nulldownloader` |
  | Installed copy `~/.local/share/desktop-downloader/DesktopDownloader.AppImage` | `~/.local/share/null-downloader/NullDownloader.AppImage` |
  | RAM folder `/dev/shm/desktop-downloader-<uid>/` (and the hand-off socket in it) | `/dev/shm/null-downloader-<uid>/` |
  | Data folder `~/.config/Desktop Downloader/` | `~/.config/Null Downloader/` |
  | Link scheme `dsdl:` | `nulldl:` |

- **Moved for you, once:**
  - At the first start, the old data folder (queue, followed feeds, disk staging) is renamed to the new one, and so is the old RAM folder, so partial downloads carry on.
  - Nothing is moved if a folder with the new name already exists, and a folder that is a link or belongs to someone else is never touched.
- **Old links keep working.** `dsdl:` links are still accepted. **Add to menu** registers both `nulldl:` and `dsdl:` and puts the new entry in place of an old `desktopdownloader.desktop` in `mimeapps.list`, keeping any other handler. It also removes the old Desktop Downloader menu entry, desktop launcher, icon and installed copy. **Remove from menu** removes both old and new.
- **With Null Browser:**
  - Null Browser 0.24.0 says **Send link to Null Downloader** and finds the new socket. Its fallback link is `nulldl:`.
  - Null Browser 0.22.0 looks only for the old socket. A link it sends still arrives through its `dsdl:` fallback, but without a sign-in.

## 0.7.0 (2026-12-01)

**Project Gutenberg and LibriVox.** Two public-domain libraries, read from their own catalogues.

- **Project Gutenberg.** A book link (`gutenberg.org/ebooks/<number>`) becomes a **book** row.
  - **One lookup:** the app fetches only that book's catalogue record (`/ebooks/<number>.rdf`), never the web page. It lists title, author, language, the rights line and the formats with their sizes, smallest first: EPUB without images, EPUB 3 with images, Kindle (KF8), the older Kindle format, plain text and HTML. Only files on gutenberg.org are listed.
  - **File name:** `Author - Title.epub` (or `.azw3`, `.mobi`, `.txt`, `.html`).
  - **Being a good guest:** a direct file link still downloads as a file, and nothing is fetched that you did not pick. After more than 10 Gutenberg books in one run, a notice passes on Project Gutenberg's request that larger collections come from a mirror or its offline catalogue.
- **LibriVox.** A book page (`librivox.org/<book-name>/`) is read once to find its LibriVox number, then the catalogue API (`/api/feed/audiobooks/?id=…&format=json&extended=1`) gives title, author, running time, readers and files. The row offers:
  - **Chapter by chapter** (picked first): one MP3 per chapter, named `Author - Title - 01 - Chapter title.mp3`, each resuming on its own.
  - **Whole book**: one ZIP of MP3s.

  Only files on archive.org, where LibriVox keeps them, are listed. A LibriVox RSS link still works as a feed (0.6.0).
- **Credit file (ticked).** **Save a credit file** writes `… - credit.txt` beside the released book:
  - **Project Gutenberg:** title, author, eBook number, source, language, rights, and a note about copyright outside the USA and the Project Gutenberg licence.
  - **LibriVox:** title, author, readers and the public-domain statement.

  For chapters it goes with the first chapter. The text is written by the app from the catalogue, never downloaded, and saved without overwriting.
- **Books in quarantine.** An EPUB (a ZIP whose first entry says `application/epub+zip`) is labelled **EPUB**, and a Kindle book (`BOOKMOBI`) **Kindle**. A program named like a book, document, song, video or archive (`.epub`, `.mp3`, `.zip` and so on) is now **held**, not only offered as a program.
- **Services that forbid downloading** (YouTube, Netflix, Spotify, Disney+, Prime Video, Hulu, Max, TikTok, Twitch) are declined with a note, whether typed, dropped or handed over by another app.
  - For YouTube the note points to the legal route for your own videos: the Download button in YouTube Studio, or Google Takeout.
  - YouTube Studio's own download links (`googlevideo.com`) are not blocked.
- **Not checked against the live sites.** This build's readers follow Project Gutenberg's documented RDF layout and LibriVox's documented API. The sites could not be reached from where it was built, so their current responses and policies are still to be checked.
- **Tests.**
  - Unit tests for link matching, the not-allowed list, both catalogue formats (from samples written to the documented layouts), names, credit files, the saved book row, and EPUB, Kindle and disguised-program checks.
  - The smoke test maps both sites to a local stand-in. It declines a YouTube link, downloads a Gutenberg EPUB with its credit file, and downloads a LibriVox book chapter by chapter, with one chapter resuming after a drop.

## 0.6.0 (2026-12-01)

**Podcasts and RSS feeds.**

- **A feed link is read as a feed.** When a link answers with an RSS 2.0 or Atom feed (up to 5 MB), the row says **feed** and lists its episodes that have a file. This is recognised by the feed's own first element, whatever type the server gives it.
  - **What is listed:** the newest 500 episodes, newest first, with date, size and length.
  - **What is left out:** only `http`/`https` enclosures are taken. `javascript:`, `file:`, `data:` and links with a password are dropped, and a repeated episode is listed once.
  - **The feed is read as text.** Nothing in it runs, and custom XML entities are never expanded.
- **Choose episodes…** gives **Newest**, **Newest 5**, **Tick all**, **Tick none** and **Queue ticked**. Ticked episodes join the queue right after the feed, oldest first, and download one at a time like any file.
- **Tidy names.** An episode is saved as `Show - YYYY-MM-DD - Title.ext`. The extension comes from the link, or from the file type when the link has none.
- **Follow.**
  - **Following a feed** adds its new episodes to the queue when the app starts and every 6 hours. What is already listed when you follow is not downloaded unless you tick it.
  - **Limits:** a check queues at most 20 new episodes (the newest), and waits until nothing else is downloading, keeping one file at a time. A check that takes over 2 minutes stops and tries again later.
  - **Public feeds only:** a feed that asks for a sign-in can't be followed, and the panel says so.
  - **Quarantine:** new episodes still wait in quarantine for you to release.
- **Feeds panel.** The **Feeds** button lists the feeds you follow, with when each was last checked and any problem, plus **Check now**, **Check all now** and **Unfollow**.
  - The list is kept in `feeds.json` in the data folder: private (0600), written atomically, and cleaned when read back. A damaged file is set aside.
  - It holds only each feed's address, title, which episodes were already seen, and when it was checked.
- **Pages that link their feed** (`<link rel="alternate" type="application/rss+xml">` or Atom) show **Open feed: *title*** on the page row.
- **Download the feed itself** saves the feed file instead, like **Download the page itself**.
- **Tests.**
  - Unit tests for RSS and Atom (CDATA, entities, relative links, dates and durations, duplicates, the 500 cap, refused links, and an entity bomb that stays unexpanded), episode names, which episodes are new, the 20-per-check cap, when a feed is due, and the saved list.
  - The smoke test opens a show page's feed, ticks two episodes and releases one under its tidy name, follows the feed, publishes a new episode and checks it is queued, then restarts and checks that the start-up check queues nothing already seen.

## 0.5.0 (2026-12-01)

**Hand-off with Null Browser (0.22.0 and later).**

- **A private hand-off socket.** While it runs, the app listens on `hand.sock` in its RAM folder (`/dev/shm/desktop-downloader-<uid>/`, folder 0700, socket 0600). It is a local Unix socket, not a network port, so only programs running as you can reach it, and it is removed on quit.
  - Each connection may send one JSON line, at most 256 KB, within 5 seconds: `{"v":1,"from":"Null Browser","links":[{"url":…,"cookie":…}]}`.
  - Only `http`/`https` links are taken, at most 50 at once. A cookie is kept only if it is one line of at most 8 KB.
  - Anything else gets a refusal and reaches nothing.
  - The socket is only opened when the app's RAM folder has its usual fixed name.
- **Links from Null Browser wait like any other.** They appear in the **Add to queue?** card, marked **with sign-in** when Null Browser sent the site's cookie. The window shows that a sign-in came with a link, never the cookie itself.
  - On **Add** the cookie becomes that file's pasted sign-in: in memory only, never written to `queue.json`, sent only to the link's own site, and forgotten when the file is done or the app closes.
  - On **Ignore** it is dropped with the link.
- **Open in Null Browser** now works for a file that asks for a sign-in, once Null Browser 0.22.0 or later is in your menu (it registers `nullbrowser:` links). It opens the link there; sign in, then right-click the file's link and send it back with its sign-in. The app checks every 5 seconds whether Null Browser takes links, so the button turns on without a restart.
- **Tests.**
  - Unit tests for the message cleaning and limits, and the socket's permissions, one answer per connection, and removal on close.
  - The smoke test hands over a link with a cookie through the socket, checks the window never sees the cookie, adds it, downloads the private file with it, and turns **Open in Null Browser** on.

## 0.4.0 (2026-12-01)

**Hand-off: links from other apps, and Add to menu.**

- **Links from other apps.** The app now takes links on its command line (`DesktopDownloader <link> …`), and as `dsdl:` links (`dsdl:https://…`, `dsdl://https://…`, or with the link percent-encoded). If it is already running, a second start hands its links to the running copy and exits, so they join the same queue.
  - Only `http`/`https` links are taken. Anything else, including a `dsdl:` link that does not wrap one, is dropped. At most 50 links wait at once.
- **Nothing is added until you say so.** Links from outside appear in an **Add to queue?** card, each with its host and full address. **Add** queues them all; **Ignore** drops them all. A page or another program can offer a link, but only you can queue it.
- **Add to menu** (shown only when running from an AppImage), the same way as Node Controller Desktop and Null Browser:
  - The AppImage is copied to `~/.local/share/desktop-downloader/`.
  - `~/.local/share/applications/desktopdownloader.desktop` is written, with `Exec=… %u` and `MimeType=x-scheme-handler/dsdl;`.
  - The icon goes under `~/.local/share/icons/hicolor/256x256/apps/`, and the same launcher goes in the Desktop folder (from `user-dirs.dirs`).
  - `x-scheme-handler/dsdl` in `~/.config/mimeapps.list` is pointed at Desktop Downloader. Your other entries there stay as they are, and an app that already had `dsdl:` stays listed after it as a fallback.
  - The app starts no other program to do this.
- **Remove from menu** takes all of that away and gives `dsdl:` back to whatever had it before. The AppImage you ran is never touched.
- **Tests.**
  - Unit tests for the menu entry (and refusing a path it cannot quote safely), `mimeapps.list` handling (ours first, others kept, removed cleanly, idempotent), install and remove in a scratch home, and reading links from arguments.
  - The smoke test starts the app with a `dsdl:` link, starts a second copy with three more arguments (one of them a `file:` link that is dropped), ignores them, accepts another, and adds and removes the menu entry in a scratch home.

## 0.3.0 (2026-12-01)

**Page links and sign-in.**

- **A link to a web page** (an HTML answer up to 2 MB) is no longer saved as a file. The app reads the page once, as text: no script, style or picture of it is run or loaded. The row says **page** and how many file links it found. **Choose files…** lists them (up to 200), with **Tick all**, **Tick none** and **Queue ticked**. The ticked files join the queue right after the page, in the page's order, and download one at a time like any other. **Download the page itself** saves the page as a file instead.
  - **What counts as a file:** links with a file extension (archives, disk images, packages, programs, documents, audio, video, pictures, signatures and checksums), links marked `download`, and pictures, video, audio and embeds on the page. `<base href>` is followed. Page-like links (no extension, `.html`, `.php` and similar) are counted as "other links" and left out, so a file with no extension (such as `SHA256SUMS`) is left out too. `javascript:`, `mailto:`, `file:` and links with a password are never listed.
  - **The list comes from the app's own reading of the page.** What gets queued is taken from that stored list, never from text the window sends. The list is kept across restarts and cleaned again when read back.
- **Sign-in.** A file that answers 401 or 403 shows **sign-in** with three ways on:
  - **Open in browser** opens the link in your default browser (only an `http`/`https` link) so you can sign in there.
  - **Open in Null Browser** is shown but greyed out until Null Browser can take a link from another app.
  - **Add sign-in…** takes a Cookie or Authorization value for that one file (a password field; a pasted `Cookie:` or `Authorization:` prefix is dropped; one line, up to 8 KB) and retries.
- **The pasted sign-in** is kept in memory only, never written to `queue.json` or anywhere else, and forgotten when the file is done, cancelled or removed, on **Forget sign-in**, or when the app closes. After a restart the file asks again.
  - It is sent only to the link's own site (scheme, host and port). If a redirect leads to another site, the app drops the request and asks that site afresh without the sign-in, rather than letting it follow.
  - A sign-in the site refuses is forgotten at once.
- **Tests.** Unit tests for the page reader (base links, entities, comments and scripts ignored, odd schemes refused, the 200 cap), for a sign-in kept on its own site and dropped across a redirect, and for page items surviving a restart. The smoke test reads a page, ticks two of its three files and downloads them, saves the page itself, and signs in to two private files, one of which redirects to another site that must not see the cookie. It checks that the saved queue holds no sign-in.

## 0.2.0 (2026-12-01)

**The queue is kept across restarts, and a file too big for RAM can be staged on disk.**

- **Kept across restarts.** The queue (links, order, states, bytes received, validators, hashes and verdicts), the paused-all flag, the Line setting and a folder chosen with **Folder…** are saved in `queue.json` in the app's data folder (`~/.config/Desktop Downloader/`, private, 0600). It is written atomically (a temporary file, synced, then renamed) at most every 2 s while the queue changes, and once more on quit. A sign-in, cookie or header is never written; nothing of that kind exists yet, and the file format leaves no place for one.
- **Picks up where it stopped.** Closing the app no longer removes the RAM folder while it holds partial or checked files. At the next start each partial file resumes from its last byte on disk (`Range` with `If-Range`), and a checked file waiting for release is still there. The file that was downloading goes back in line first; a queue that was paused stays paused. The notice says how many items were picked up.
- **After a reboot.** The RAM folder is gone, so each partial file starts again from the beginning and a checked file downloads again; the notice says how many. A file caught in the middle of its check goes back to being a finished download and is checked again. Files no item points at are removed.
- **Damaged queue file.** A `queue.json` that cannot be read is set aside as `queue.json.bad-<time>` and the app starts with an empty queue, saying so. What is read back is cleaned like new input: only `http`/`https` links, known states, whole numbers, absolute folders, names cleaned again.
- **Needs room.** A file larger than the free room in RAM (less the 64 MB reserve) stops with **needs room** instead of failing. **Stage on disk** moves what has arrived into a private folder on disk (`~/.config/Desktop Downloader/staging/`, 0700) and continues there; it is still checked in a quarantine there before release, and survives a reboot. **Retry** tries RAM again. A staged file says **staged on disk**.
- **The RAM folder** is removed on quit once nothing waits in it.
- **Tests.** Unit tests for saving, loading, cleaning, the damaged-file case and matching the saved queue to the files that survived; the smoke test now closes and reopens the app mid-download (it resumes from the exact byte), clears the RAM folder between runs as a reboot would (the files start again), and stages a file on disk when RAM is short.

## 0.1.0 (2026-12-01)

**First build: a download queue for slow lines, with a RAM quarantine.** A separate Linux desktop app (Electron, AppImage), independent of Null Browser.

- **Add links.** Paste or drop one or more links (separated by spaces or lines). Only `http` and `https` links are taken; links with a user name or password are refused. A bare name gets `https://`. Up to 500 items.
- **One file at a time, in order.** Move a waiting file up or down, pause or resume one file, **Pause all** / **Resume all**, cancel, retry, remove, **Clear finished**.
- **Resumes after a drop.** A cut line, a stall (no bytes for 60 s) or a busy answer (5xx, 408, 429) is retried with the same backoff as Null Browser's slow line (2 s doubling to 32 s); after five failures in a row it keeps trying every 5 minutes and never gives up on its own. It picks up from the last byte with `Range` and `If-Range`; a file that changed on the server (new ETag) or a wrong `Content-Range` starts over rather than mixing versions. A 4xx answer fails the item with the reason; 401/403 is marked **sign-in** (signing in comes in a later version).
- **Slow line.** The same meter as Null Browser (median speed under 16 KB/s or a first byte after 3 s means slow; 48 KB/s means fast again) decides, or the **Line** switch sets Slow or Fast. On a slow line each file is fetched in 256 KB pieces, so a drop loses at most one piece. A server that does not do ranges is fetched whole. The line card shows the state and speed; each row shows bytes, speed and time left.
- **RAM folder.** Files download into `/dev/shm/desktop-downloader-<uid>/dlq/` (private, 0700; a folder that is a link, or someone else's, is never used) and never into the JavaScript memory, so large files work. A file larger than the free room in RAM (less a 64 MB reserve) is refused before the first byte. The folder is removed when the app closes; this build does not yet keep the queue across restarts.
- **Quarantine.** A finished file moves to `quarantine/` in the RAM folder and is checked there with Null Browser's checks (first bytes, structure, hidden code, SHA-256), for any file type:
  - **Ready:** a known type (PDF, audio, video, picture) that is what its name says, or any other file (labelled ZIP, gzip, text and so on from its first bytes).
  - **Program:** a Linux, Windows or Mac program, a script (`#!`) or a desktop launcher. Allowed, but **Release program** needs a second click.
  - **Held:** a file whose first bytes do not match its name (a program dressed as a PDF, for example), a PDF that runs code, a damaged file, or the EICAR antivirus test file. **Release anyway** needs a second click.
  - Files over 512 MB are checked at their start only, and say so.
- **Release.** Saves to Downloads (from `user-dirs.dirs`) or a folder chosen with **Folder…**. The hash is checked again before and after the copy, the name is cleaned (no `../`, hidden characters or leading dot), an existing file is never overwritten (`name-2.ext`), and the file is never executable. **Open** (only for a file that was not held or a program) and **Show in folder** afterwards. **Delete** removes a file from quarantine.
- **Quiet when idle.** Chromium's background services are off, with the same switches and disabled features as Null Browser (no component or dictionary downloads, no network-time, DNS-over-HTTPS or optimization-guide queries, no pings), and the spell checker is off, so the app opens no connection until you add a link.
- **Locked down** like the other two apps: sandboxed window, no devtools, no Node in the page, every permission denied, no navigation or new windows, no cookies sent, GPU acceleration off (no driver caches), debugging switches refused in the AppImage, one copy at a time, no listening port, no updater, telemetry or crash reporter.
- **Copied code stays exact.** The slow-line meter and backoff, the quarantine checks, the refused-switch list and the Downloads-folder lookup are copies of Null Browser's; `ci/check_repo.py` fails if a copy drifts from the original.
- **Tests.** Unit tests for the fetch engine (against a local server that drops, stalls, swaps its ETag, sends a wrong range and redirects badly), the queue, the quarantine verdicts and release; a smoke test that drives the window; and `check-package` for the AppImage.
