# Null Downloader Mobile changelog

Current version: `0.26.0`. The app is in `nulldownloader-android/`; its version is `appVersion` in `nulldownloader-android/app/build.gradle.kts`. Newest entries first.

## 0.26.0 (2026-12-09)

**HLS streams** (media plan C), as on the desktop app (Null Downloader 0.24.0), in `Hls.kt`. Only open streams: DRM is refused, never removed.

- **A stream list is recognised by its content** (`#EXTM3U` with `#EXT-X-STREAM-INF` or `#EXT-X-TARGETDURATION`; a music `.m3u` is not a stream). A list of versions becomes a **Stream** row: **Choose format** offers each version smallest first (`720p, 2.5 Mb/s`; "picture only; the sound is separate" when its sound is a separate list) and each separate sound, and the chosen one is queued after the row as `Name (720p)`. There is no credit file for a stream.
- **Refused:** any `EXT-X-KEY` or `EXT-X-SESSION-KEY` other than `METHOD=NONE`, live lists (no `EXT-X-ENDLIST`), byte ranges, parts on plain http under an https list or that are not web links, a sign-in, and more than 20000 parts.
- **Fetched in order into one file**: each part (and the `EXT-X-MAP` start, if any) goes through the usual fetcher into a `.seg` file and is added to the `.part` file; the row says "part i of n". A stop, a failed part or a restart resumes after the last whole part (`hls`, `hlsSeg`, `hlsBytes` and `hlsCount` are kept in `queue.json`); a changed list starts again. No remuxing: the file is `.ts`, `.aac` or `.mp4` as the stream sent it.
- **Quarantine** knows MPEG-TS (`video/mp2t`, by type only, since `.ts` is also TypeScript: every 188-byte packet must start with `0x47`) and AAC (ADTS frames, after any ID3 tags).

## 0.25.0 (2026-12-09)

**Internet Archive, Wikimedia Commons and PeerTube** (media plan B2), as on the desktop app (Null Downloader 0.23.0), in `Media.kt`. They work like the Project Gutenberg and LibriVox readers: a pasted or shared link is looked up through the site's own public API, the row shows what was found, **Choose format** picks one, and the chosen files are queued right after the row with fixed names and go through the usual quarantine and release. **Save a credit file** writes the title, author, source and licence beside the first file on release.

- **Internet Archive.** An item page (`https://archive.org/details/<item>`) is read from its metadata record (`/metadata/<item>`, 8 MB at most). Its files are grouped by format (originals marked), smallest group first, at most 24 groups of 500 files; a group of several files is queued file by file, each resuming on its own. Metadata, torrents, thumbnails, OCR and scan internals, private files and file names that climb out of the item are left out. **Lending library items are refused**, as are collections and dark items. A direct `/download/...` link still downloads as a file.
- **Wikimedia Commons.** A file page (`/wiki/File:...`, the mobile site, or `index.php?title=File:...`) is read through the Commons API (1 MB at most). It offers a smaller copy (1280 px wide, for pictures larger than that) and the original file, only from upload.wikimedia.org. The author, licence and credit line come from the file's own metadata; when the licence asks for credit, the credit-file box starts ticked.
- **PeerTube.** A video link on any PeerTube server (`/w/<id>` or `/videos/watch/<id>`) is read through that server's API (2 MB at most, redirects only within that server). It offers one file per resolution, smallest first. **The owner's choice is respected:** a video with downloads turned off is refused, as is a live stream; a private video says it needs a sign-in. A plain-http file from an https server is left out. If a link of the same shape turns out not to be a PeerTube video, it downloads as a normal page or file (`Item.noSite`, not saved).
- `BookFormat` can now hold several files (`BookFile`), and `Books.entries` and `Books.credit` build every site's queue entries and credit text in one place; the credit goes on the first file that is actually queued.
- **Terms.** As on desktop: the readers follow the sites' published rules as known when this was written (Internet Archive public items yes, lending items no; Commons freely licensed, often asking for credit; PeerTube per-video `downloadEnabled`). The sites could not be reached from the build session, so the readers follow the documented formats and still need checking against the live sites.
- Unit tests (`MediaTest.kt`) use the same sample records as the desktop tests.

## 0.24.0 (2026-12-08)

**Update Null apps… can fetch the Windows exes, and lists Node Controller Desktop.** As Null Downloader 0.21.0.

- The ⋮ menu's **Update Null apps…** now shows a list: **Android apps**, **Desktop apps (Linux)** and **Windows apps** (`?update=windows`: Node Controller Desktop Win, Null Browser Win, Null Downloader Win, Null Reader Win). The old two-button box had no room for a third choice.
- **Desktop apps** now includes Node Controller Desktop (`desktop-vX.Y.Z`).
- The unit tests cover the Windows list and the new family.

## 0.23.0 (2026-12-08)

**Project Gutenberg and LibriVox**, as on the desktop app (Null Downloader 0.7.0), in `Books.kt`.

- **A Project Gutenberg book link** (`https://www.gutenberg.org/ebooks/1342`) is read from its catalogue record only (`/ebooks/<n>.rdf`, 2 MB at most). The row shows the title, author, language and rights, and **Choose format** lists what the record offers, smallest first: EPUB without images, EPUB 3, EPUB with images, Kindle (KF8 and older), plain text, HTML. Only files on gutenberg.org are offered. A direct file link (`…/1342.epub.noimages`) still downloads as a file.
- **A LibriVox book page** (`https://librivox.org/<book>/`) is read once for the book's number, then its catalogue (the LibriVox API, 2 MB at most). **Choose format** offers the book chapter by chapter (one MP3 per chapter, each resuming on its own, with the total length) or the whole book as one ZIP. Only files on archive.org are offered (at most 500 chapters).
- The chosen format is added right after the book's row with fixed names (`Author - Title.epub`, `Author - Title - 01 - Chapter.mp3`) and goes through the same quarantine and release as any file. Nothing is fetched that you did not pick; there is no Follow or bulk download for Gutenberg, and after 10 Gutenberg books in one run the app says that Project Gutenberg asks for its mirrors to be used for larger collections.
- **Save a credit file** (a tick box in **Choose format**): the app writes `Author - Title - credit.txt` next to the book in Downloads when the book (or its first chapter) is released, with the title, author, source, language and rights (and the readers, for LibriVox). It is written by the app, never downloaded. The credit text is kept with the queue in `queue.json` (it is public, not a secret); a book row itself is looked up again after a restart, like a page or a feed.
- The lookups follow at most 5 redirects, only within the library's own site and never from https to http.

## 0.22.0 (2026-12-04)

**Downloads keep running with the screen off or the app in the background.** While the background service (or, on Android 14 and later, the user-initiated job) is running, the app now holds a partial wake lock and a Wi-Fi lock (`Hold.kt`, new `WAKE_LOCK` permission, a normal permission with no prompt). Before, the foreground notification kept the process alive but the CPU and the Wi-Fi radio could still sleep, so a transfer stalled once the screen went off. The locks are leased for two minutes and renewed once a minute, so a killed app cannot leave them held, and both are released when the queue is idle, stopped or detached. Android's own battery limits still apply: its daily cap on data-sync services pauses the queue with a notice (**Resume all** carries on), and a phone set to restrict this app's battery use can still stop it.

## 0.21.0 (2026-12-04)

**Update Null apps… checks what is installed.** The app reads the installed version of each Null Android app (`PackageManager`; the manifest now has `<queries>` for the four package names, which Android 11 and later need) and compares it with the newest testing build on GitHub. An app that is current (same version or newer) is not offered; the others show "installed X" or "not installed" in their row. When every installed app is current the answer says "Everything installed is up to date". Versions are compared number by number (`GitHub.isNewer`); a version that cannot be read counts as older.

## 0.20.0 (2026-12-04)

**Release all and Remove all** buttons above the queue. **Release all** saves every ready file that has no warning (a clean verdict), one after another in queue order; files with a warning, a program, or a failed save stay in quarantine and are counted in the answer. **Remove all** asks first, then takes every download off the list in queue order: running and waiting ones are cancelled and unreleased files are deleted from quarantine; files already in Downloads stay.

## 0.19.0 (2026-12-04)

**Expected-digest check** (`Expect.kt`). A file can now be checked against a SHA-256 the publisher gave, not just against the hash the app computes itself. GitHub release downloads (the page list and **Update Null apps…**) carry the `digest` GitHub publishes for each file; those rows say "SHA-256 published", and after the download the app compares it with the file it fetched. A match is noted in the file's reason and keeps its verdict; a mismatch holds the file ("SHA-256 does not match the digest it was checked against") so it needs the usual second tap to release. A ready file also has **Verify SHA-256…**: paste a digest (bare, `sha256:…`, a `sha256sum` line; anything with no single 64-hex digest is refused, and the paste is wiped), and the file is checked again and compared. The expected digest is kept in `queue.json` (it is public, not a secret).

## 0.18.0 (2026-12-04)

**Update Null apps…** in the ⋮ menu. Choose **Android apps** or **Desktop apps**: the app asks GitHub (the public releases of `kd8pgk/ASL-DVS`, at most six pages of 50) for the newest **testing** (main branch) build of each Null app and lists them to tick: Null Browser Mobile, Null Downloader Mobile, Null Reader Mobile and Null Reader Reflow (APKs), or Null Browser, Null Downloader and Null Reader (AppImages). Ticked files download through the normal queue and quarantine, and are installed or run by you from Downloads; the app still never asks to install packages. Node Talker Mobile and Node Controller Desktop are not in the list.

## 0.17.0 (2026-12-04)

**Links waiting in the Add to queue? card survive the app being closed** (`Pending.kt`, saved in `pending.txt` with no sign-in, read back through the same checks as new input). Saving files now goes through one shared `SafeFile.kt` (also used for the queue file). Repeated code was folded into shared files (exact copies kept in step by CI): `Bytes.kt` (byte readers and SHA-256), `SafeFile.kt`, `ClosedProvider.kt`, and the dialog helpers in `Chrome.kt`; behaviour is unchanged. More tests: the new MP3, WAV, WebM and MP4 readers are fuzzed with cut-off, damaged and random input.

## 0.16.0 (2026-12-04)

**The clipboard is cleared after every use.** Pasting into any field (link box, keys, sign-in) clears it at once (`WipeEditText`, `ClipWipe.kt`), and **Copy extract** clears its text 60 s later if it is still there.

## 0.15.0 (2026-12-04)

**Copy extract** in **Analyze…**. A button under the preview copies the whole extract (the hidden parts' text, not the file) to the clipboard, only when tapped, so it can be read or checked elsewhere.

## 0.14.0 (2026-12-04)

**Quiet hand-off from Null Browser Mobile.** `HandOffActivity` takes a link from the verified Null Browser with `EXTRA_QUIET` and does not open the main screen; the link waits in the **Add to queue?** card. A sign-in is still taken only from the verified Null Browser.

## 0.13.0 (2026-12-04)

**Look inside and Make clean copy now cover MP3, WAV, WebM and MP4** (`Suspect.kt`), as they did for pictures. Look inside lists the hidden parts: ID3, ID3v1 and APE tags and junk between MP3 frames, extra WAV blocks (LIST, id3, bext and the like), WebM Tags, Attachments, Chapters and Cues, MP4 `udta`, `meta`, `uuid` and unknown boxes, data after the end of the file, and web page code, `#!` scripts and programs anywhere in it.

**Make clean copy** keeps only the audio frames (MP3), `fmt `, `data` and `fact` (WAV, size rewritten), Info, Tracks and Clusters (WebM, Segment size rewritten) and the `ftyp`, `moov`, `mdat` and fragment boxes (MP4, where each removed box is overwritten with an empty `free` box of the same size so nothing moves). The copy is checked again, named `name (cleaned).ext`, and the original stays held. A damaged, unfinished or live (unknown size) file, or one over 64 MB, is refused with a reason.

## 0.12.0 (2026-12-04)

**Harder to fake a tap on the menu** (`Chrome.kt`, still identical in the three apps). The ⋮ button, the menu and its items ignore touches while another window is drawn over them (`filterTouchesWhenObscured`), which stops an overlay app from tapping for the user.

**Links** also needs a real touch, as in Null Browser Mobile (TalkBack users are exempt).

## 0.11.0 (2026-12-04)

**Disguised files are reported.** Two held files in two minutes from one host that are named like one thing and are another (`Offenders.kt`) flag the host: the notice says so, and the host name is kept in memory until Null Browser Mobile asks. `FlagsProvider` (exported, authority `io.github.kd8pgk.nulldownloader.flags`) answers only Null Browser Mobile signed with its expected key, gives host names only, and forgets them once read.

## 0.10.0 (2026-12-04)

Deliberate action: **Open in browser** works only after you turn on **Links** in the ⋮ menu, and it turns itself off after that one link (or after a minute). `Gate.kt` is identical to Null Browser Mobile's apart from the package line (`KT_COPIES`).

## 0.9.0 (2026-12-04)

- **The ⋮ menu is a layer over the page** (a pop-up window under the ⋮ button): it never moves the page, one tap on ⋮ opens it and the next closes it, as does a tap outside or Back. Toggles stay open and update in place; actions close it first.
- **Line starts Off** ("Fast"; was Auto).

## 0.8.0 (2026-12-04)

The top of the screen is now the same in all three Null Android apps: a title line (the app name and a small version number, nothing else), then an input row with a right-justified **⋮** menu holding the tools and options. `Chrome.kt` (title line, ⋮ button, dropdown) is kept identical in the three apps apart from the package line (`KT_COPIES`).

- **Title line** "Null Downloader" with the version; **Pause all** and **Clear finished** left it.
- **Row 2**: the link box and **Add** moved up from the bottom of the page.
- **⋮ menu** holds Pause all / Resume all, Clear finished, Wi-Fi only and Line (Auto/Slow/Fast). The status line stays in the page.

## 0.7.0 (2026-12-02)

The same as Null Downloader 0.10.0: look inside a held file, make a clean copy of a picture, and ask Claude or Gemini about the hidden parts; GitHub downloads marked Stable or Testing.

- **Look inside** (on a file held in quarantine, `Suspect.kt`). Finds what is hidden in it: data after the end of a picture, a picture's text, comment and extension blocks, web page code (`<script>` and the like), `#!` scripts and Linux or Windows programs, each with its byte range. The readable text of those parts is pulled out (48 KB at most). Nothing is sent anywhere.
- **Make clean copy** (PNG, JPG, GIF and WebP). Rebuilds the picture from its own image parts only, without decoding it: PNG keeps its image chunks, JPG its tables, frame and scan (EXIF and comments dropped), GIF its frames, WebP its image chunks; anything after the picture's end is left out. The copy is checked again like any download and added after the original, ready to release, named `name (cleaned).ext`. The original stays held.
- **Analyze…** (`Analyze.kt`) sends the extract, not the file, to **Claude** (Anthropic's API, `claude-opus-5-5`, with the refusal fallback on) and/or **Gemini** (Google's API; the model is a field you can change, `gemini-2.5-pro` to start, since Google renames its models), only when you press **Send**. The request carries the file's name, type, size, why it was held, the parts found and the extract, inside a prompt that tells the model the extract is untrusted data and never to follow instructions in it. The answer is shown as plain text. **API keys** are pasted when needed, kept in memory only, never written, and forgotten with **Forget keys** or when the app closes. Answers are not saved either.
- The analysis and keys dialogs are kept out of screenshots and the recent-apps view; the keyboard is asked not to learn or autofill the keys. **Answers** shows what came back.
- **GitHub: Stable and Testing**, as on desktop.
- **Tests.** The same picture and request tests as desktop, and the real request sent to a local server (body, headers, a refused key and an error).

## 0.6.0 (2026-12-02)

GitHub release downloads, as in Null Downloader 0.9.0.

- **GitHub release downloads (`GitHub.kt`).** Type `github/owner` (for example `github/kd8pgk`), `github/owner/repo`, or paste a `https://github.com/owner` or `https://github.com/owner/repo` link, and **Add**. It is looked up in the queue like any download (on a slow line too), through GitHub's public API without a sign-in: the owner's own repositories (forks left out, the 20 most recently changed) and each one's releases. The answer becomes a list to choose from, like a web page's links: the newest version of each app first, then older versions, each shown with its repository, release tag and size, at most 200. **Manuals and scripts are left out**: PDF, e-book, document, text and web files, and anything named a manual, guide, handbook or readme; Python, shell, JavaScript, PowerShell, batch and other script files. Drafts are never listed, and only files GitHub serves from that repository's own release downloads are kept. Picked files download one at a time and go through the same quarantine.
- GitHub allows 60 anonymous lookups an hour; an owner with many repositories takes one per repository, so the app says so when GitHub refuses. A name that is not a GitHub user, organization or repository fails with a note.
- **Tests.** The short forms and links understood, which files are kept and in what order, an owner looked up repository by repository against a stand-in API (refusals and missing names), the downloader listing a repository instead of fetching its page, and the getter taking only a plain answer (no redirects).

## 0.5.0 (2026-12-02)

Phase 5: podcasts and feeds, as in the desktop app (phase A, 0.6.0).

- **Feeds (`Feed.kt`).** A link that answers with an RSS or Atom feed (5 MB at most, recognised by its root element) is read as text, never run, and entities are never expanded. Its episodes with a file (an enclosure, an Atom enclosure link, or `media:content`) are listed, newest first, up to 500, each link checked like a pasted one. **Choose episodes** ticks from that list (date, title and length shown), with **Add newest 10**; picked episodes are queued right after the feed, oldest first, named `Show - YYYY-MM-DD - Title.ext`. **Download the feed itself** fetches it as a file.
- **Follow (`Feeds.kt`, `FeedWatch.kt`).** **Follow** keeps the feed in `feeds.json` in private storage (atomic; its address, title, the episode keys already seen, the last check and a note, nothing else; at most 100 feeds), read back through the same checks and set aside if damaged. A followed feed is checked when the app starts, every 6 hours while it runs (only when no download is running), with **Check now** or **Check all now**, and by a periodic background job every 6 hours on Wi-Fi, which survives a restart of the phone. New episodes are queued, at most 20 a check (the newest); when the app is not on screen a notification says how many. A followed feed that asks for a sign-in is not checked (only public feeds can be followed). **Unfollow** stops it; episodes already downloaded stay.
- Legal sources only, as on desktop: services whose terms forbid downloading are declined, and nothing removes DRM.
- **Tests.** RSS and Atom parsing (CDATA, entities, relative links, duplicates, links that are not web links), dates and lengths, episode names, which episodes are new, the followed-feeds store and its cleaning, when a feed is due, the 20-a-check limit, and a feed answer through the downloader with an episode keeping its name. The queue test's stand-in runner no longer loses a pause that arrives before it starts.

## 0.4.0 (2026-12-02)

Phase 4: hand-off from Null Browser Mobile (0.11.0).

- Links sent from Null Browser Mobile's **Downloads** sheet arrive like any shared link, in the **Add to queue?** card, which now says where they came from (**from Null Browser**, or **from another app**). The name comes from Android's record of the sending app and is shown only as a label; nothing is queued without **Add**. A page sent whole is read for its file links (phase 3).
- **A link with a sign-in** (Null Browser Mobile's **Send with *host* sign-in…**) comes to a separate hand-off screen (`HandOffActivity`), which takes it only when Android names the sender as Null Browser Mobile and its signing certificate matches the expected key (`Signer.kt`); anything else is refused with a note. The card says **with a sign-in for *host***; on **Add** the cookie becomes that file's in-memory sign-in, exactly as if pasted (never written to `queue.json`, sent only to its own site, forgotten when the file is done, refused or the app closes); on **Ignore** it is dropped. Both test apps are signed with keys kept in the repository, so the check ties the hand-off to these builds rather than proving who built them; the owner chose to allow it.

## 0.3.0 (2026-12-02)

Phase 3: page links and a pasted sign-in, as in the desktop app (0.3.0).

- **Page links (`Page.kt`).** When a link answers with a web page (HTML, up to 2 MB) instead of a file, the page is read as text, never run, and its file links are listed: links to files by their extension or a `download` attribute, and pictures, audio and video the page embeds. Comments, scripts and styles are skipped, `<base>` is followed, and only plain web links without a password are kept. The row says how many were found; **Choose files** lists them (up to 200) with tick boxes and **Add ticked** or **Add all**. What is queued comes only from that stored list, and each link goes through the same checks as a pasted one. **Download the page itself** fetches the page as a file instead. A page is not kept across a restart: it is read again.
- **Sign-in (`Signins` in `Page.kt`).** A file that answers 401 or 403 offers **Add sign-in…**: choose Cookie or Authorization and paste the value from your browser (one line, 8 KB at most; a leading `Cookie:` or `Authorization:` is taken off). It is held in memory only, never written to `queue.json`, sent only to the file's own site (a redirect to another site goes without it), and forgotten when the file is done, removed or cancelled, when the site refuses it, with **Forget sign-in**, or when the app closes. The dialog is kept out of screenshots and the recent-apps view, and the keyboard is asked not to learn or autofill the value.
- **Tests.** The page reader (links found and skipped, `<base>`, entities, the cap), the sign-in checks and their pruning, a page answer through the downloader (listed, then fetched as a file), a refused sign-in being forgotten, and that a page and a sign-in are never saved.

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
