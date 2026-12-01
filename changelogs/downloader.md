# Desktop Downloader changelog

Current version: `0.1.0`. The app is in `downloader/`; its version is `version` in `downloader/package.json`. Newest entries first.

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
