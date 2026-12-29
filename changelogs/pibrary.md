# Pibrary changelog

Current file: `pibrary_v0_20_1_20261229.py`. Before 0.14.0 Pibrary was kept outside this repo; its earlier entries are below. Newest entries first.

## 0.20.1 (2026-12-29)

**Faster replies.** Every request the page makes on an open connection was answered about 44 ms late.

- **The cause:** a reply goes out in two pieces, the headers and then the content. The system held the second piece back until the browser had confirmed the first, which takes about 44 ms. The server now sends both at once (`disable_nagle_algorithm`), as Node Talker, Node Recorder and Node Monitor already do.
- Tests: `ci/test_servers.py` now fails for any tool whose replies all wait on an open connection.
- Not yet tried on a real node.

## 0.20.0 (2026-12-27)

**New folder and Rename ask in a box on the page.** They used the browser's own question, which Node Controller Desktop does not have, so the buttons did nothing there.

- **New folder** and **Rename** open a text box in the page. Enter or the button sends it, Cancel or Escape changes nothing.
- **Rename** selects the name without its ending, so typing keeps `.mp3` and the like.
- **Copy link**, when the browser does not allow copying, shows the link in a box, selected, to copy by hand.
- The box stays 8 px inside the window.
- Tests: new `ci/test_text_boxes.py`, the page at 900 by 560, 360 by 640 and 320 by 300.

## 0.19.0 (2026-12-26)

**A recording that is not finished cannot be deleted.** Deleting one moved it to the trash while Node Recorder was still writing it, and emptying the trash then lost it. Moving or renaming one meant it was never converted.

- **Locked** while Node Recorder 0.26.0 is recording, saving, waiting to convert or converting it. Delete, move, rename and replacing it with an upload are refused with the reason, for the file and for a folder that holds it. The other selected items still go.
- **Marked in the list:** recording, saving, waiting to convert or converting. While something is marked, the open tab asks every 15 seconds (`GET /api/lib/busy`, login required) and takes the mark off when it is done.
- **Any file a program is still writing is locked too.** This covers an older Node Recorder while it records, and other tools. With an older Node Recorder, a recording that waits to be converted is not locked.
- **Trash:** a file in the trash that is still being written is kept, both by **Empty trash** and by the 30-day clean-up.
- Node Recorder's list is ignored once that Node Recorder has stopped, so nothing stays locked after a crash.
- When nothing was deleted or moved, the message says only why. Messages with a reason stay up longer, and a click closes them.
- **Login focus.** The cursor goes to the password box whenever the login screen shows (shared `login_focus_inject`).
- **Popups stay on screen.** The View panel, search results, audio queue, folder picker, keyboard help and messages stay 8 px inside the window and scroll when too tall.
- A long library path in the "Uploads to" line wraps, so the page is not wider than a phone.
- Tests: new `ci/test_pibrary_busy.py`, with a real recording from Node Recorder and the page at 1000 by 800, 320 by 480 and 480 by 320.

## 0.18.6 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Log card:**
  - **Download log** (was File) saves the whole log: the log file on the library drive with all its older copies, or the `pibrary.service` journal when there is no log file, so it works without a USB library too. New route `GET /api/log/download` (login required); `/api/log/file` stays.
  - **Copy last 200** (was Copy) copies the last 200 lines that pass the filter, under a header line. The bar's Download is now **Download view** (the lines in this view, as before).
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.18.5 (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/pibrary.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.

## 0.18.4 (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Settings folder moved to `/etc/asl_dvs/pibrary/`** (was `/etc/pibrary/`). Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. Pi-Piper and Node Recorder read `pibrary.conf` through the link. Not moved when `--config` or `PIBRARY_CONFIG_DIR` is given.

## 0.18.3 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Saving settings keeps what it does not know.** The settings file is now updated in place with the shared `ini_update` (`shared/confio.py`): the tool's own keys get their new values and any missing key is added at the end of its section, while comments, other sections and keys this version does not know are left as they were. A key that a newer version wrote is no longer dropped when an older version saves. A file that cannot be read as settings at all is still written fresh. A line break in a value is folded onto one line, so a value can never add a key or a section.
- **`pibrary.conf` is written readable by root only (0600).** Its notify and heartbeat addresses work like passwords. Pi-Piper and Node Recorder, which read it, run as root.

## 0.18.2 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. Same behaviour as before; it is now the shared copy.
- **Launcher** writes go through the shared `launcher_write`, the shared atomic write, as before; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.18.1 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.

## 0.18.0 (2026-12-01)

**A Books shelf, for Null Reader.** This is a release: a new media type, and the page and the server changed.

- **Books tab.** A fourth library folder, `books/`, beside `movies/`, `audio/` and `pdf/` (made at start like the others), for text and e-book files: `.txt`, `.md`, `.markdown`, `.epub`, `.fb2`, `.odt`, `.docx`, `.rtf`, `.mobi`, `.azw3` and `.cbz`. It lists, searches, uploads, renames, moves, trashes, finds duplicates and imports like the other tabs.
- **Opening a book in the browser.** Text and Markdown open in a new tab as plain text. Every other book file is always sent as a download (`Content-Disposition: attachment`, `application/octet-stream`), so an e-book that carries HTML or XML is never shown as a page from Pibrary's own address. Null Reader 0.2.0 reads them all from the shelf.
- **Reading places.** `/api/positions` accepts `book:<path>:<size>` keys beside `movie:` and `audio:`, so Null Reader can keep your place in a book on the node (`t` is the place, `d` the length, in the same units).
- **Import.** A top folder named `ebooks`, `e-books` or `texts` on an import drive goes to Books; `books` now takes both PDFs and books, each to its own tab (before, `books/` was read as PDFs only).
- Nothing else changes.

## 0.17.4 (2026-11-23)

Faster page. This is a release: replies carry a new header and the page logic changed.

- **A busy node is not a slow network.** Every GET reply carries `X-Work-Ms`, the server's own time. The page subtracts it before the slow-link logic judges the link.
- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304 to a matching `If-None-Match`, so a reload does not download it again. JSON replies are unchanged.
- Shared code: `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`.
- Nothing else changes.

## 0.17.3 (2026-11-15)

The login route now refuses a request without the `X-Requested-With: XMLHttpRequest` header, like the other tools (403, with `error` and `message` keys). This is a release: the server's request guard changed. The page's login request already sent the header, so signing in works as before.

## 0.17.2 (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as Node Talker, Node Recorder and instmon). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use.
- **Any Log Out ends every session.** There is no separate "log out everywhere"; the one Log Out button signs out all browsers.
- **A password change ends every session.** When the Pibrary password (or the root password when none is set) changes, every login stops working and the page asks again.
- **Safer cookie.** Only a hash of each session's key is kept (at most 50 sessions); on an https page the cookie name starts with `__Host-` and is Secure.
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s; a login that works clears it.
- **Nothing else changes.** Same password, same login request.

## 0.17.1 (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 0.17.0 (2026-11-13)

Slow link for the Pibrary page, the same idea and the same code as Node Talker 0.10.43, Node Controller 9.3.113-pi02w, Node Recorder 0.17.0 and instmon 2.95.0: less traffic on the node's Wi-Fi. This is a release: server and page behaviour changed. Not yet measured on a node. Playing and downloading media, uploads, the library and the config are not changed.

- **The page is sent gzip-compressed** when the browser accepts it: 221 KB becomes 73 KB. The compressed page is made once and kept. JSON replies of 600 bytes or more are compressed too (level 5).
- **Unchanged replies cost almost nothing.** Every JSON reply to a GET carries an ETag (the same with and without gzip) and answers 304 when it is unchanged; a 304 still renews the login cookie. The page asks that way for the status, the alerts, the keep list and the recent list, and reuses its last reply on a 304. `Cache-Control: no-store`, the security headers and the CSP are unchanged; error replies carry no ETag.
- **One connection for many polls.** The server now speaks HTTP/1.1 keep-alive, but only for JSON and page replies to a GET (and 304s). Every other reply closes the connection as before: media and downloads, uploads, icons, every reply to a POST. An HTTP/1.0 client works as before.
- **Slow link choice (Auto, On, Off)** in the View panel, in the cookie `asl_slow` shared with Node Talker, Node Recorder, Node Controller and instmon. Auto times the keep poll; over about 0.4 s the page polls less often (up to 8 times slower) and recovers when the line does. On is at least 6 times slower, Off is normal. A page nobody touched for two minutes polls half as often again while the line is slow.
- **What slows down.** The log (2 s), keep (5 s), status (5 s, while it is open), alerts (30 s) and recent (60 s) polls, each multiplied by the slow factor. A hidden tab does not poll. While something is playing the factor is held to 4 and the idle rule is not used, so a long film does not slow the stalled-stream check more than that.
- **What does not change.** The local timers (the keep countdown, the sleep timer), the position sync every 5 minutes, and everything on the server side.
- **A light page on a slow link.** With the cookie `on` or a browser that sends `Save-Data: on`, the page is sent without the embedded fonts (48 KB compressed instead of 73 KB; text uses the system font).
- **Compatible.** An older Node Controller or instmon does not write the cookie; this page's own choice works alone. A client that does not send `Accept-Encoding: gzip` gets the same plain replies as before.
- Common tool changed: Pibrary serves both builds. Nothing else is needed on the node.
- Tests: new `ci/test_pibrary_slowlink.py` (26 tests: gzip with and without the header and `q=0`, small and error replies, the security headers kept, keep-alive reused for JSON and 304 and closed for icons, the manifest, a POST and an HTTP/1.0 client, ETag and 304 in every form, a 304 renewing the cookie, the page packed and light, look-alike cookies, the session cookie still read, the poll rules in the page, the local timers left alone, and the shared helper run in Node).

## 0.16.1 (2026-11-04)

- **Error replies carry a `message` key.** Every JSON error reply now has `message` as well as `error`, the same as Node Controller, Node Recorder and Node Talker. The page keeps reading `error`, so nothing changes on screen.
- **Requests without a session always get 401.** A client that is locked out after failed passwords still gets the lockout (429 with Retry-After) when it tries to log in or to confirm a password (password change, staged update, keep). Other requests with no session now get the same 401 "Authentication required" as everyone else, not 429. Before, a locked-out client was refused with a plain-text 429 on every page and API call. Nothing is less protected: a request without a password checks no password.
- **Pibrary is in the server tests.** `ci/test_servers.py` runs the same nine checks on Pibrary as on the other servers. Its config and staging folders are temporary in those tests, and it is given its own password there, so the tests do not depend on the runner's root password. `test_authed.py` does not yet cover Pibrary's own routes.
- This is a release, not a cosmetic build.

## 0.16.0 (2026-11-02)

- **Node Recorder files play in the Audio tab.** Node Recorder saves its recordings as u-law WAV (8 kHz, mono, format tag 7), which is half the size of PCM but which some browsers, Firefox among them, cannot play. When Pibrary plays such a file it decodes it to 16-bit PCM on the way out, so every browser plays it. Seeking works: the player can jump anywhere in a recording. Nothing decoded is written to disk. Put recordings in a folder under `audio/` in the library, for example `audio/recordings/`, and they list with the rest of the Audio tab.
- **Download still gives the original file.** The Download action sends the u-law WAV as recorded, not the decoded copy.
- **Other files are untouched.** PCM WAV files and every other format are served exactly as before. A recording that is still being written (its header not yet finished) plays up to what is on disk.
- This is a release, not a cosmetic build.

## 0.15.0 (2026-10-28)

- **Login is on by default.** On a first start with no saved settings, Pibrary asks for a password. Sign in with the Pibrary password if one is set, otherwise with the node's root password, the same as the other tools. If the node has neither, login stays off and the log says why, so nobody is locked out; set a password and turn on Require login in Config. A node whose saved settings already say login is off keeps that.
- **The login screen follows Node Controller.** It shows the same welcome line and license line as the other tools, and the card title is just "Pibrary". In the light theme the screen is light. The login screen's CSS lines and welcome / license markup are now part of the shared look that the repo check requires, and Pibrary is one of the tools it checks.

## 0.14.0 (2026-10-28)

Pibrary joins the repo as a common tool, in step with the other Node Control tools. It works as 0.13.1 did, apart from the points below. The file is a comment-stripped copy.

- **The look of Node Control.** The text is set in Readex Pro (built into the page, so no internet is needed). Buttons and text use one size scale, and the S / M / L size setting in View still changes the root size. Text boxes and the log stay monospace. The header gains a sub-line under the logo. The page's Content-Security-Policy now allows the built-in font (`font-src 'self' data:`); without that the browser blocks it. Cosmetic only. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.
- **Files are written the same safe way in every tool.** Every write goes through the shared `atomic_write` (kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.
- **The port opens on install and closes on uninstall.** Install checks that Pibrary's port (9000, or the port in its config) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. A port changed later in Config does not touch the firewall. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`.
- **Starts through the shared launcher.** The service runs `/usr/local/bin/asl_dvs_launch.py`, which caps memory use and trims it every few minutes on a small Pi. Install writes the launcher; uninstall removes it only when no other service uses it.
- **Internal.** The PAM check no longer leaves an unused import. No change in behaviour.

## 0.13.1 (2026-10-17)

- Duplicate finder ("Duplicates" next to Trash on each tab): files of equal size, then a quick
  hash of the first and last 1 MB, then a full SHA-256 - so identical content is found whatever
  the name. Runs as a storage job (progress, Cancel; the drive watcher waits meanwhile). Groups
  list the copies oldest first; the oldest is kept and the others are ticked; "Move ticked to the
  trash" (restorable). Copies on extra roots are shown but cannot be ticked.
  GET /api/lib/dupes, POST /api/lib/dupes/scan.

## 0.13.0 (2026-10-17)

- Cover art from folder images (no ffmpeg): cover / folder / front / album / poster .jpg .jpeg
  .png .webp in a folder (or its parent), and for a single file an image with the same name
  (Film.mp4 + Film.jpg). Found during the normal scan; served by GET /api/lib/art (path-checked,
  images only, max 10 MB, cached a day). Shown in grid tiles, folder rows, the mini-player,
  Newest files, the movie player (poster) and on the phone lock screen.

## 0.12.6 (2026-10-17)

- Playback speed 0.75-2x in the movie player and the mini-player (pitch kept; remembered per
  browser for audio and video). Sleep timer: Off / 15 / 30 / 60 min / end of track, fades out
  over 10 s and pauses.
- Played markers: files of 3 min or more that reach the end get "played" (synced like resume
  positions; tombstone-free); badges "played" / "at 12:34", folder rows "3/10 played", a filter
  All / Unplayed / In progress / Played, and Select mode Mark played / Mark unplayed. Continue
  watching skips played files. Limits: 5000 positions on the drive, 2000 per browser.
- View panel: "Remember open cards" (per browser, off by default) and Keyboard shortcuts; "?"
  opens the shortcut help.

## 0.12.5 (2026-10-17)

- Config backup (Config 18): Download backup (JSON; the password hash only when login is on and
  ticked), Check file -> list of changes -> tick library drive / password, type RESTORE. Every
  save also writes <library>/.pibrary/config-backup.json (no password); on a fresh SD card "Look for
  a backup on the USB drives" finds it (read-only probe mount). Restoring login on needs Keep.
- Log file on the library drive (Config 17, on by default, USB library only): .pibrary/logs/
  pibrary.log, 1 MB x 5, written every 10s, at eject, reboot and shutdown; "File" in the log heading.

## 0.12.4 (2026-10-17)

- Safe changes for a remote Pi: turning Require login on, changing / clearing the password and a
  port change (Restart now) show a Keep / Undo banner; without Keep they are undone by themselves
  (2 min; 3 min for the port, which survives the restart and needs Keep from a page on the new
  port). Keep for login / password needs the password. A port that cannot be opened at start goes
  straight back to the old one. GET/POST /api/keep.
- Reboot the Pi (Config 16): type REBOOT; needs login and root; the page reconnects by itself.
- Status "Access" line: how this page is reached (this Pi / local network or VPN / Tailscale range /
  INTERNET warning) and whether the address is an allowed host.

## 0.12.3 (2026-10-17)

- Auto-import (Config 15, needs login + a USB library): a drive with a top-level PIBRARY-IMPORT
  folder is copied in by itself 10s after it is mounted. Movies/ Audio/ PDF/ (also Videos, Music,
  Documents, ...) keep their structure; other files go to <tab>/Imported/<date>/. Never overwrites
  (a different file gets "name (2).ext"), checksum-verified, files already imported are skipped
  (record in <library>/.pibrary/autoimport/<uuid>.json), max 5000 files per run. A Pibrary*.py at
  the top is staged (not installed). The drive is ejected when done.
- Activity LED as the on-site signal: heartbeat while copying, solid when done (safe to unplug),
  fast blink on an error; back to normal when the drive is unplugged. Notification on finish/fail.

## 0.12.2 (2026-10-17)

(remote-Pi release)

- Power: vcgencmd get_throttled every 15s (under-voltage / capped / throttled / temperature, now
  and since boot). Drive health: smartctl (if installed; tries -d sat for USB adapters) every 10
  min for the library and import drives: pass/fail, temperature, hours, reallocated / pending /
  media errors, SSD wear.
- Low space: library drive below 10% or 5 GB (warning) / 2% or 1 GB (problem); SD card below 10%.
  Full-drive upload refusals say how much is free and needed.
- Alerts: one list (power, throttling, drive errors / offline, SMART, space) shown as a banner on
  every tab (Dismiss hides it until it changes), logged once per change; GET /api/alerts.
- Notifications (Config 13): ntfy address + level (everything / warnings / problems) + Send a
  test. Sent: alerts (max once an hour each), resolved problems, starts, update installed/failed.
- Heartbeat (Config 14): pings an address (e.g. healthchecks.io) every N minutes while healthy.
- Status System card shows power, drive health, notification and heartbeat state.

## 0.12.1 (2026-10-17)

- Show / Hide on card headings, hidden on every page load: the Config sections, the Status
  "System" card and the Log. Config: Finish opens by itself on unsaved changes (its heading says
  so while closed); a save error naming an entry opens that section. System only polls while open.
- Log: Copy button (works while hidden; copies the lines that pass the level / text filter).
- Search bar moved from the header to the top of every tab (scrolls with the page; key s).
- Header on one line and smaller: logo, "vX . port N", View and Log Out side by side; the
  subtitle line is gone and the hostname is the logo's tooltip.
- Status: new "Newest files" card (open by default): the 5 most recently added files per tab,
  click to open, "Show all" opens the tab in Flat mode sorted by Recently added. GET /api/lib/recent.

## 0.12.0 (2026-10-17)

(v0.11 upload UX skipped for now)

- Fix: the pinned side tabs could slide under the header when it grew after load (Log Out button
  appearing, text wrapping, fonts, rotation). The rail now follows the header height live.
- Phone layout (< 600px): tabs become a bar at the bottom with icons and labels; mini-player,
  toasts and the queue sit above it; room for the iPhone home bar / notch; bigger tap targets and
  wrapping file rows. Tab side L/R applies to wider screens only.
- Add to home screen: web app manifest, generated PNG icons (192, 512, apple-touch 180) and iOS
  tags; opens full screen on iPhone/iPad. A full Android install needs HTTPS (later).

## 0.10.1 (2026-10-17)

- "Delete folder" button on every folder row of the library drive (no Select mode needed): the
  folder and everything in it go to the trash (restorable for 30 days); empty folders are removed.

## 0.10.0 (2026-10-17)

(v0.9 subtitles skipped for now)

- File management on each media tab (library drive only; needs Allow uploads): New folder,
  Select mode with checkboxes (All / None), Rename (files keep their extension), Move to... with a
  folder picker (no moving a folder into itself, never overwrites), Delete to the trash.
- Trash per tab at <library>/.pibrary/trash: Restore, Delete now, Empty trash; entries older than
  30 days are removed automatically (hourly check). Empty folders are removed directly.
- Empty folders on the library drive now show in Folders mode.
- Uploads go into the folder being viewed (when it is on the library drive).
- Resume positions, the audio queue and the playing item follow renamed / moved files.
- Extra roots and import drives stay read-only. The trash is not copied when switching drives.

## 0.8.4 (2026-10-17)

- Replace library drive: "Replace library with this drive" on other drives in Config entry 5, with
  a copy source (old drive / SD card / nothing). The new drive is mounted at /mnt/pibrary-new and
  filled by the usual resumable copy job; then the old drive is unmounted (lazily if it is dead),
  the new one is mounted at /mnt/pibrary-usb and becomes the library. Resume positions are merged
  across. Any failure rolls back to the old drive; the old drive is never modified and is left
  ejected (not auto-imported) until it is unplugged.
- Format a USB drive as ext4: new list of USB disks in entry 5 with "Format as ext4..." (type
  FORMAT, label default PIBRARY). Whole disk: wipefs, one GPT partition, mkfs.ext4 -m 0 with lazy
  init, then blkid + test mount. Refused for the library drive, system/swap disks and anything
  mounted outside Pibrary; a fingerprint (name, size, serial, model) guards against renamed disks.
  Cancel works until erasing starts.

## 0.8.3 (2026-10-17)

- Resume positions shared by all browsers: GET/POST /api/positions, stored on the USB library drive
  in <library>/.pibrary/positions/positions.json (never on the SD card). Newest timestamp wins;
  Forget / finishing a file is a tombstone (kept 30 days). Max 2000 positions, 200 per request.
- The server keeps changes in memory and writes them at most every 60s, before Eject and Use SD
  card, and on shutdown (SIGTERM from systemctl stop / restart / update).
- Browsers merge on load, every 5 min and when the tab becomes visible; they push changes after
  30s (2s after a pause / Forget) and on page hide. In SD mode or while the drive is offline,
  positions stay in each browser and are pushed once the drive is back.
- Status shows where resume positions are kept.

## 0.8.2 (2026-10-17)

- Drive health: a USB drive that drops off the bus (power dip, loose cable) left a mount whose reads
  failed with EIO while the UI said "online". Now, at startup and every 15s, the library and import
  mounts are checked (mount device still present and the same as lsblk's, a read answers within 5s);
  a dead mount is lazily unmounted (no sync), shown as "error" with the reason, and remounted by
  UUID when the drive answers again. After 3 faults in 10 min auto-remount stops until the drive is
  replugged or Mount is pressed. Mount / Eject / Use SD card reset the budget.
- Copy and purge jobs stop at the first I/O error ("a drive stopped responding") instead of failing
  every remaining file; nothing is switched and nothing unverified is deleted.
- Upload / import / copy-back refusals and the Status, Config and media tabs show the drive error.
- The systemd watchdog starts after the server socket is listening (no false probe error at start).

## 0.8.1 (2026-10-17)

- Cosmetic: the side tab rail is pinned to the margin (position fixed below the header) and no
  longer scrolls with the page; it scrolls on its own only if the window is too short.
- Cosmetic: Save sits at the right edge of entry 13, away from Discard changes.

## 0.8.0 (2026-10-17)

- Audio mini-player: a bar fixed at the bottom of every tab (prev / play / next, seek, title links
  to the folder, Cast, Close). Starting a video pauses the audio and vice versa.
- Queue (saved in this browser, max 1000): clicking a track plays the current view from there;
  per-row Next / +Queue buttons; queue panel with up / down / remove / jump and Clear.
- Shuffle (once, current track first; off restores the order) and repeat off / all / one.
- Media Session: lock-screen / headset play, pause, previous, next, seek, +-10s; position state.
- Resume positions in this browser for audio and video of 3 min or more (saved every 5s, on pause
  and on page hide; cleared near the end; newest 500 kept); auto-resume with a Start over button;
  "Continue" strip of the 5 latest unfinished movies on the Movies tab.
- Keys: space toggles the video on the Movies tab or else the mini-player; n / p step the queue
  (or the movie list); q opens the queue; Esc closes the queue panel.

## 0.7.0 (2026-10-17)

- Navigation: each media tab has a Folders / Flat toggle (remembered). Folders mode shows
  breadcrumbs and folder rows (file count + size); the filter searches the current folder and
  everything below it. Backspace goes up one folder. n/p and audio auto-advance follow the view.
- Global search box in the header: searches Movies, Audio and PDF names and folders (all words
  must match), grouped results; click or Enter opens the file in its folder. Key: s.

## 0.6.1 (2026-10-17)

- Security: Host header allowlist (blocks DNS rebinding): IP literals, localhost, this hostname
  and <hostname>.local always pass; more names via allowed_hosts in the config file only.
- Security: Install of a staged update asks for the password again.
- Fix: "Use this drive" refuses while an upload is running (the upload stayed behind on the SD).
- Fix: leftover .upload-*.part files are swept only at startup / fresh mount (recursively), never
  on a config save (that deleted the temp file of a running upload).
- Fix: an ejected drive is auto-mounted again once it has been unplugged and reconnected.
- Fix: non-object JSON bodies get a 400 instead of a handler traceback; /favicon.ico is a 204.
- Fix: the session cookie is renewed while in use (it expired 12h after login even if active).
- Fix: --port no longer shows a permanent "restart required" banner; FAT/exFAT/NTFS-illegal
  upload names are rejected up front; import lists are cached per tab.

## 0.6.0 (2026-10-16)

- View panel (per browser): dark/light/auto theme, text size, density, list/grid media view.
- Sort direction toggle and a "Recently added" sort (inode change time).
- Toasts for minor messages; log viewer with level/text filters and Download.
- Cast button (browser Remote Playback / AirPlay) in the player where supported.

## 0.5.2 (2026-10-16)

- Audit fixes: lsblk failure no longer unmounts anything (2-scan debounce); failed/cancelled
  "Use this drive" unmounts what it mounted; "Use SD card" refuses while busy and unmounts first;
  "Import only" survives the watcher; migration never overwrites differing files unless opted in;
  optional checksum verify; Delete SD originals verifies SHA-256 (as a job); error payloads keep
  "problems"; import JSON cap 512KB; rollback guard checks /api/health version; 300s stream stall
  timeout with a visible countdown badge and /api/streams.
- SD-write policy: update staging lives on the library drive while mounted, syntax check is in
  memory (no temp files), SD writes (config, password, rollback copy, install) are counted.
- UI: numbered Config flow ending with Save, login-off banner, remembered tab/sort/filter,
  keyboard shortcuts, per-tab size + free-space bar, Download / Copy link.

## 0.5.1 (2026-10-15)

- Import from a second USB drive: once a library drive is set, other drives are mounted
  read-only at /mnt/pibrary-import/<uuid>; each media tab can list and copy files from them
  into the library (atomic, resumable, never modifies the source drive).

## 0.5.0 (2026-10-15)

- USB library drive: detection (lsblk), Use this drive (mount rw by UUID, layout
  <drive>/pibrary/{movies,audio,pdf}), copy-first migration from the SD card with progress,
  cancel and verify, optional delete of verified SD originals, copy back / Use SD card,
  Eject, auto-remount of the saved UUID, offline guard (never writes under an empty mountpoint).

## 0.4.1 (2026-10-15)

- Version bump only, for testing the Software update flow (stage, install, rollback guard).

## 0.4.0 (2026-10-15)

- Config tab "Software update" card (mirrors instmon's upload/stage/install flow): upload a
  Pibrary*.py (raw streamed, 5MB cap), validated (py_compile + Pibrary markers + version),
  staged in <install dir>/staged (newest 3 kept), then Install runs its own --install.
- Rollback guard: a one-shot systemd timer reinstalls the previous version if the port is
  down 60s after an update. Requires login + new allow_update setting (default off).

## 0.3.2 (2026-10-15)

- Player Close button (Movies/Audio): unloads the media, aborts the stream (frees a
  max_streams slot), clears the playing highlight. Esc closes the active player.
- Leaving the Movies tab now closes the video instead of only pausing it.

## 0.3.1 (2026-10-15)

- Fix: upload names are limited to 200 BYTES (was 200 chars; multibyte names hit ENAMETOOLONG/500).
- Fix: changing library_root/extra_roots now clears the scan cache and creates the tab subdirs.
- Fix: audio auto-advance follows the current list order even if the filter/sort changed.

## 0.3.0 (2026-10-15)

- Upload card on each media tab: raw-body XHR streamed to disk in 64KB chunks (no RAM
  buffering), per-tab extension allowlist, overwrite confirm, progress/cancel.
- Atomic writes everywhere: temp file + fsync + os.link/os.replace + directory fsync;
  stale .upload-*.part files swept at startup. New settings: max_upload_mb.
- allow_write now gates uploads (still requires login).

## 0.2.0 (2026-10-15)

- Movies / Audio / PDF tabs: per-tab subdirs (movies/, audio/, pdf/) under library_root,
  on-demand recursive scan (30s in-memory cache), filter/sort, native video/audio players
  (audio auto-advances), PDFs open in the browser reader. Range-capable streaming with a
  max_streams cap and realpath containment.

## 0.1.0 (2026-10-15)

- Left/right margin tab rail (tab_side, L/R checkboxes in Config); Status is the front
  page; Config always last. Pibrary password (scrypt, pibrary.auth, 0600) with root
  password fallback when none is set.

## 0.0.0 (2026-10-15)

- Phase 1 skeleton derived from instmon v2.51.0: HTTP server, root-account
  auth/session/lockout code (verbatim), X-Requested-With CSRF check,
  sd_notify watchdog, --install/--uninstall self-installer, in-memory log.
- Auth is OFF by default and toggled from the Config tab (live, no restart).
- Tabs: Status (placeholder), Config (INI-backed settings).
- Default port 9000. Library root /srv/pibrary/media (unused until Phase 2).
