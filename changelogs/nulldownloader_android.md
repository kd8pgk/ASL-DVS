# Null Downloader Mobile changelog

Current version: `0.2.0`. The app is in `nulldownloader-android/`; its version is `appVersion` in `nulldownloader-android/app/build.gradle.kts`. Newest entries first.

## 0.2.0 (2026-12-02)

Phase 2: the queue is kept across restarts.

- **Saved queue.** The queue is written to `queue.json` in the app's private, never-backed-up storage: atomically (a temporary file, synced, then renamed), at most every 2 seconds while it changes, and at once when the app leaves the screen or the background download ends. It holds each link, its name, state, check result and SHA-256, the saved file's Downloads entry, and what the fetcher needs to resume (bytes received, size, the server's validator, type and file name). No sign-in, cookie or header is ever written there. **Pause all** is kept too. Cancelled downloads are not saved.
- **Read back like new input.** Every saved link goes through the same checks as a pasted one (web links only, no password in the link, services that forbid downloading declined); names are cleaned again, states, verdicts and hashes must be ones the app writes, numbers are bounded, a saved Downloads entry must be a `content://` address, and repeated numbers are renumbered. What fails is left out, with a note saying how many. A file that cannot be read at all is set aside as `queue.json.damaged` and the queue starts empty, with a note.
- **Files carry on.** Partial files stay in `work/dlq` and resume where they stopped (the length on disk is what counts, with `If-Range` as before); a download that was running or being checked when the app stopped starts again from its partial file; a checked file still in quarantine stays ready to release; a ready file whose checked copy is missing downloads again. Files on disk that no saved download owns are removed at start.
- **Shared code.** `MiniJson.kt` (the small JSON reader) is an exact copy of Null Browser Mobile's apart from the package line, added to the `KT_COPIES` check.
- **Tests.** The store round trip, the cleaning of what is read back, a damaged file set aside, the atomic write, and the start-up sorting of partial and checked files.

## 0.1.0 (2026-12-02)

Phase 1: the Android sibling of Null Downloader. One file at a time, from a queue, checked in quarantine before it reaches Downloads.

- **The queue.** Paste a link, or share one to **Null Downloader** from another app (or open a `nulldl:` / `dsdl:` link). Shared and opened links always wait in an **Add to queue?** card; nothing from outside is queued without you. Files download one at a time, in the order of the queue, with **Pause**, **Resume**, **Cancel**, **Up**/**Down**, **Pause all** and **Clear finished**.
- **The fetcher** writes straight to a file (never held in memory), resumes with `Range` and `If-Range`, follows at most 5 redirects (never from https to http, never to a link with a password), retries a busy server or a dropped line with backoff, and on a slow line fetches in 256 KB pieces. The **Line** button sets Auto, Slow or Fast; the slow-line meter (`Slow.kt`) is an exact copy of Null Browser Mobile's.
- **Wi-Fi only** is on by default: on mobile data the queue waits, and carries on when Wi-Fi is back. With no network it waits too.
- **Quarantine.** Partial and finished files live in the app's own private storage (`work/dlq`, `work/quarantine`, never backed up). Each file is checked there: its first bytes against its name, the structure of PDFs, pictures, audio and video, hidden code (the same checks as Null Browser Mobile's `DlChecks.kt`, an exact copy), and the EICAR test string. A program (an APK, a Linux, Windows or Mac program, a script) needs a second tap to release; a file whose bytes do not match its name is held and needs a second tap. The SHA-256 is shown.
- **Release** copies the file to Downloads (MediaStore on Android 10 and later; the storage permission on 8 and 9), with the hash checked before and after the copy. **Open** hands a clean file to your own app; a program is never opened from here, and the app cannot install anything.
- **Sign-in.** A 401 or 403 stops that file as **Needs a sign-in** with **Open in browser**; sending a sign-in with a file comes in a later phase.
- **Not allowed:** services whose terms forbid downloading (YouTube, Netflix, Spotify and the like) are declined with a note, as on desktop.
- **In the background** the download keeps going with a progress notification (with **Pause all**): a user-started data transfer job on Android 14 and later, a data-sync foreground service before that.
- **Nothing is kept** across a restart in this phase: the queue and its files are cleared when the app starts.
- **Tests.** Unit tests for links, the quarantine verdicts, the queue, the fetcher (against a local server: resume, a changed file, a wrong part, slow pieces, busy answers, a stalled line, redirects, no room, stopping) and the downloader. The screen, the notification and saving are compiled and linted by CI but not yet run on a phone.
