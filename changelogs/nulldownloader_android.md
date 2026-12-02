# Null Downloader Mobile changelog

Current version: `0.1.0`. The app is in `nulldownloader-android/`; its version is `appVersion` in `nulldownloader-android/app/build.gradle.kts`. Newest entries first.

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
