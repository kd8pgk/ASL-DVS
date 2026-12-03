# Null Downloader Mobile changelog

Current version: `0.9.0`. The app is in `nulldownloader-android/`; its version is `appVersion` in `nulldownloader-android/app/build.gradle.kts`. Newest entries first.

## 0.9.0 (2026-12-03)

Wikimedia Commons files and Internet Archive items, as in the desktop app (0.11.0 and 0.12.0). A release.

- **A Commons file page** (`https://commons.wikimedia.org/wiki/File:<name>`) is read through Commons' file API (`Commons.kt`). Only the file's own details are asked for: its title, artist, licence and the original file's address, size and type. It shows as **Book** with one format, **Original file**, from `upload.wikimedia.org` only. A file whose address points anywhere else is not offered. The file keeps its Commons name, and a **Save a credit file** box (off by default) writes the title, artist, licence and source beside it on release.
- **An Internet Archive item page** (`https://archive.org/details/<identifier>`) is read through the Archive's item metadata (`Archive.kt`). Its original files are listed as a web page's file links are, with format and size; derivatives and the Archive's own metadata files are left out. Pick the files you want with **Choose files**. The item's licence, as its metadata states it, is shown with the list (or "not stated").
- **Identifying User-Agent.** Requests to Commons and `upload.wikimedia.org` send `NullDownloaderMobile (https://github.com/kd8pgk/ASL-DVS)`, as Wikimedia's API policy asks; other sites are unchanged.
- **Not checked against the live sites.** The readers follow Commons' file API and the Archive's item metadata layout. The build machine could not reach either site, so both are still to be confirmed on a phone that can.
- **Tests.** Matching both kinds of page and refusing others, the Commons answer (artist HTML cleaned, licence, the original file, a file on another host refused), the Archive listing (derivatives left out, encoded download addresses), refused answers, the credit text, and which requests carry the User-Agent.

## 0.8.0 (2026-12-02)

Project Gutenberg and LibriVox books, as in the desktop app (its book support, 0.7.0). A release.

- **Project Gutenberg** (`Gutenberg.kt`). A book link (`https://www.gutenberg.org/ebooks/<n>`) is read from its catalogue record only (`/ebooks/<n>.rdf`). Files are offered only from gutenberg.org, smallest first: EPUB without images, EPUB 3, EPUB, Kindle KF8, Kindle, plain text (UTF-8), HTML. Nothing is fetched until you choose a format.
- **LibriVox** (`LibriVox.kt`). A book page (`https://librivox.org/<book>/`) is read once for its catalogue number, then its API. Files are offered only from archive.org: **Chapter by chapter** (one MP3 per chapter, each named with its number and title) or **Whole book** (one ZIP of MP3s). Chapters are listed in order; a chapter with a file on another site is left out.
- **Choose a format.** A book appears in the queue as **Book**. **Choose a format** shows the formats with their sizes, and a **Save a credit file** box (off by default). **Queue** adds the chosen format right after the book, named by author and title. Nothing from the book is fetched until it is queued.
- **Credit file.** When it is ticked, the credit (title, author, licence, source, and for LibriVox the readers) is kept with the file and saved beside it on Downloads as `<name> - credit.txt` when the file is released. The credit is kept across restarts with the queue.
- **Being a good guest.** After 10 Project Gutenberg books in one run, a notice passes on Project Gutenberg's request that larger collections come from a mirror or its offline catalogue.
- **Restarts.** A book waiting for its format is read again after a restart, as pages and feeds are.
- **Not checked against the live sites.** The readers follow Project Gutenberg's documented RDF layout and LibriVox's documented API. They could not be reached from where this was built, so the current responses are still to be checked on a phone.
- **Tests.** Matching both sites, Gutenberg's entities and format choice, the LibriVox catalogue (order, dropped hosts, file names), credit text, refused answers, and a book lookup that becomes a queueable book or a failure.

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
