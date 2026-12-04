# Null Browser Mobile changelog

Current version: `0.20.0`. The app is in `nullbrowser-android/`; its version is `appVersion` in `nullbrowser-android/app/build.gradle.kts`. Newest entries first.

## 0.20.0 (2026-12-04)

Shared helpers instead of repeated code, with no change in behaviour: the dialogs' text, button, colour and size helpers now live once in `Chrome.kt`, and the SHA-256 and byte-reading helpers in `Bytes.kt` (an exact copy of the other apps').

## 0.19.0 (2026-12-04)

**Sending a link to Null Downloader no longer leaves the page.** The link goes to Null Downloader without opening it (when its signing key matches), and a short "Sent to Null Downloader" message shows over the page. Approve it in Null Downloader's **Add to queue?** card when you next open it. An older or unverified Null Downloader opens as before.

## 0.18.0 (2026-12-04)

**Harder to fake a tap on the menu** (`Chrome.kt`, still identical in the three apps). The ⋮ button, the menu and its items ignore touches while another window is drawn over them (`filterTouchesWhenObscured`), which stops an overlay app from tapping for the user.

**Clipboard** and **Links** also need a real touch: a click that did not come from a touch (an accessibility action) is ignored, unless Android's touch exploration (TalkBack) is on, so TalkBack users can still turn them on.

## 0.17.0 (2026-12-04)

**The disguised-files watchdog signal moved to Null Downloader Mobile.** When the browser comes to the front it asks Null Downloader (`Flags.kt`; the provider must belong to Null Downloader signed with its expected key) which hosts sent disguised files repeatedly, and clears those sites' cookies and storage like the other watchdog signals (an allowed site is exempt). The browser's own counter and its test are gone.

## 0.16.0 (2026-12-04)

**Downloading moved to Null Downloader Mobile.** Null Browser Mobile no longer downloads anything itself.

- **Removed:** the Downloads sheet, file list, probes, checks and queue (`DlChecks.kt`, `DlList.kt`, `DlGuard.kt`, `DlSheet.kt`, `DlScripts.kt`), the PDF/audio/video **Open?** flow (`Sniff.kt`, `DownloadProvider.kt`, the content provider in the manifest) and their tests.
- **A file the page offers** (a download link or attachment) asks **Send** in the bar under the address row: *Send NAME from HOST to Null Downloader? It opens and asks before it downloads anything.* **Cancel** drops it.
- **Menu: Send page to Null Downloader** replaces the Downloads item; Null Downloader lists the page's files itself.
- **Press and hold** on an image or link still offers it, and now also **with your sign-in…** when the site has cookies in this run (the same question as before).
- If Null Downloader Mobile is not running, sending starts it; it shows its **Add to queue?** card and fetches nothing until the user taps **Add**. If it is not installed, a notice says so.
- The screenshot is unchanged (Save question, then Downloads).
- The disguised-files watchdog signal no longer has a source here; the pop-up cap and request fan-out remain.
- `DlChecks.kt` is no longer a shared copy (`KT_COPIES`); Null Downloader Mobile keeps its own.

## 0.15.0 (2026-12-04)

**Press and hold to send to Null Downloader.** Pressing and holding an image or a link on a page offers **Send to Null Downloader** (the link, the image, or both for a linked picture, named by their host). Plain `http`/`https` addresses only, sent the same way as the Downloads sheet's sends (`HandOff.send`: no sign-in, at most 50, Null Downloader still asks **Add to queue?**). Nothing is offered when Null Downloader Mobile is not installed, and there is no other page menu or Copy entry.

## 0.14.0 (2026-12-04)

Deliberate action: the clipboard and links are off until you turn them on from the menu, and each turns itself off after one use (`Gate.kt`, kept identical in Null Downloader Mobile apart from the package line, `KT_COPIES`).

- **Clipboard** (⋮ menu). Off by default. Tap it, then cut or copy, then paste: the clipboard turns off after the paste (or after a minute, or when you tap it again, or on ✕) and is cleared. While on, the page and address-bar menus, the clipboard keys and the page's own copy, cut and paste events (only real user ones, `isTrusted`) work. `navigator.clipboard` stays refused even while on. The page script now takes its state from a function with a random per-run name (`NoClip.js`). The paste in a page's own selection menu is recognised by the menu item's name or title, which is not checked on a device.
- **Links** (⋮ menu). Off by default: a tapped link, a script's jump or a link that opens a new window does nothing and says so. Tap **Links**, then tap one link: it is followed and Links turns off (also after a minute or when you tap it again). On a link to another site it turns off when you answer **Go**; **Stay** keeps it on. Free: typed addresses, back, forward, reload, bookmarks, redirects and jumps within the page (`#anchor`).
- A line under the address row says what is on; tap it to turn both off.

## 0.13.0 (2026-12-04)

- **The ⋮ menu is a layer over the page** (a pop-up window under the ⋮ button): it never moves the page, one tap on ⋮ opens it and the next closes it, as does a tap outside or Back. Toggles stay open and update in place; actions close it first.
- **No questions at start.** The "How much of each page?" and "Allow downloads this run?" pop-ups are gone. View starts at the full page, downloads start off (the Downloads sheet has **Allow downloads**), and both are set from the menu. ✕ puts downloads back to off.
- **Slow starts Off** (was Auto); Images stay On.

## 0.12.0 (2026-12-04)

The top of the screen is now the same in all three Null Android apps: a title line (the app name and a small version number, nothing else), then an input row with a right-justified **⋮** menu holding the tools and options. `Chrome.kt` (title line, ⋮ button, dropdown) is kept identical in the three apps apart from the package line (`KT_COPIES`).

- **Title line** "Null Browser" with the version.
- **Row 2** keeps back, forward, reload, the address box and ✕ as they were; the **Tools** button and its button strip are gone.
- **⋮ menu** holds Slow, Images, Save-Data, Read ahead, Screenshot, Include toolbar, Bookmarks, Downloads, View and Pop-ups, each toggle showing its state. The "Stop images" status line stays.

## 0.11.0 (2026-12-02)

Hand-off to Null Downloader Mobile.

- **Send to Null Downloader** (`HandOff.kt`). When Null Downloader Mobile is installed, the **Downloads** sheet offers **Send this page to Null Downloader** (it lists the page's file links itself), **Send all N to Null Downloader**, and **Send to Null Downloader** on each file. Downloads do not have to be allowed for **Send this page**. Links go to that one app by name (an explicit share to `io.github.kd8pgk.nulldownloader`), only plain `http`/`https` links without a password, the `#` part taken off, at most 50; Null Downloader always asks **Add to queue?** before anything is fetched.
- **Send with *host* sign-in…** on each file sends that one link with the site's cookies from this run (`CookieManager`, one line, 8 KB at most), after a question that says what goes where. It is sent only when the installed Null Downloader is signed with its expected key (`Signer.kt`, SHA-256 of every signing certificate), to its hand-off screen by name, with `startActivityForResult` so Null Downloader can check in turn that the sender is Null Browser Mobile with its own key. Null Downloader keeps it in memory only and sends it only to that site. **Note:** both test apps are signed with keys kept in the repository, so this check proves the app came from these test builds, not that nobody else built it; the owner chose to allow it on that basis.
- The other sends carry no sign-in.
- The app now declares that it looks for Null Downloader Mobile (`<queries>`), which Android 11 and later need to see whether it is installed.
- **Tests.** Which links are sent (web only, no password, no `#`, at most 50), the sign-in limits, and the key check (every signer must match).

`Signer.kt` is kept identical in both apps apart from the package line (`KT_COPIES`).

## 0.10.0 (2026-11-30)

The rest of what the desktop build does that Android's page view allows: leaving a site asks, a site's data does not outlive your visit, the watchdog, **Allow this site**, and bookmark import.

- **Leaving a site asks.** A link you tap, or a page's own jump, to another site opens **Leave a.test for b.test?** with **Go** and **Stay**; it also says that the site's cookies and storage are cleared. A server redirect (the same journey) does not ask. A jump to a host on your block list is refused without asking, as before. A tapped new-window link asks the same way.
- **A site's data does not outlive your visit to it.** When you go to a different site (by **Go**, or by typing an address) the site being left has its cookies and its stored data (local storage and the like) cleared. Android's page view offers no per-site cache clear, so the cache is not cleared; and a cookie with a path other than `/` may stay. Back and forward between sites do not clear.
- **Allow this site** (Tools → Pop-ups → **Allow <site>**, until the app closes). An allowed site's data is kept when you leave it, the watchdog leaves it alone, and its third-party cookies are accepted (for sign-ins). ✕ takes every allowance away.
- **Watchdog.** A site is cleared, with a notice naming it and why, when it sends two disguised files in two minutes (from the downloads list or the Open question), keeps opening pop-ups after the cap (3 at once) three times in thirty seconds, or has its page contact fifteen different hosts in ten seconds. The page stays open. The desktop build's crash and idle-CPU signals are not here: a crashed page already starts the app afresh with everything cleared, and Android gives an app no way to read the page process's CPU.
- **Bookmarks** (Tools → Bookmarks). **Import…** reads a bookmarks export (the `.html` file Chrome, Firefox, Edge and Safari write) through Android's file picker; only `http` and `https` links are taken, up to 500, each once. Tap **Open**, or **Remove**. The list is kept only until the app closes; nothing is written. ✕ keeps it, as on desktop.
- **Pop-ups accepted-but-starved** was already done in 0.7.0 and is no longer listed as planned.
- **Tests.** Unit tests for the watchdog rules (with a fake clock) and the bookmark reader and list. The leave question, the clearing and the sheets are compiled by CI but not yet run on a phone.

## 0.9.0 (2026-11-30)

**Downloads**, a list of the page's files you can save, as in the desktop build (0.15.0 to 0.20.0).

- **Asked at each start** after the View question: **Allow downloads** or **Not now**. Nothing is saved; the answer lasts until the app closes. Until you allow them nothing is fetched or listed. **Tools → Downloads** opens a full-screen sheet.
- **Files on this page.** PDF, MP3, WAV, WebM, MP4, JPG, PNG, GIF, MPEG and WebP. A link is listed when its path ends in a file type, when its `download` name or `type` names one, or when a query value does (`?file=song.mp3`). A picture inside a link is that link's thumbnail and is not listed. The list shows at most 200 files and says when there are more.
- **Links with no file type** (a CDN address, `/get?id=42`): when you open the sheet each gets one 512-byte check with no cookies and no referer, 4 at a time, 5 seconds each, at most 100 links per scan (a sibling host such as `cdn.` first, then the same host, then loose pictures and media, then other sites). It is listed only if its first bytes are one of the ten types and any `Content-Type` agrees. Opening the sheet therefore contacts the sites behind those links.
- **Download** on a line, or **Download all N files…** after a warning. One file at a time, with no cookies; a 401 or 403 answer offers **Retry with sign-in** for that file, which sends that site's cookies once. **Cancel**, **Remove** and **Clear finished** are in the queue.
- **Checked before saving**, in memory, the same checks as desktop: it must match its type (PDF pages, MP4 boxes, WebM header, MP3 frames, WAV size, JPG markers, PNG chunks, GIF trailer, WebP data, MPEG start codes) and hold no hidden code (no program, script, web page markup or PDF action that runs code); its SHA-256 is checked again before it is written. For JPG, PNG, GIF and WebP the script and program-header search covers only the first and last kilobyte, so chance bytes in compressed data do not refuse a big picture.
- **Saved** to Downloads (the media store from Android 10, a temporary file renamed into place on Android 8 and 9, which ask for storage permission once). An existing file is never replaced. Limits: 100 MB a file and 1 GB a batch (phone memory; desktop allows 512 MB and 2 GB).
- **Known limits.** The page is read from the page view, so links inside frames of other sites are not listed; the sheet lists the main page only. The saved name shown is the one asked for; Android may add a number if it is taken. The PDF, audio and video "Open?" question for a file you tap is unchanged.
- **Tests.** Unit tests for the checks of every type, the false-refusal rule for big pictures, the list builder (hints, tiers, caps), the JSON read from the page and the queue. The fetching, saving and the sheet are compiled by CI but not yet run on a phone.

## 0.8.0 (2026-11-28)

**View**: pictures only, with boxes to turn more of the page back on, as in the desktop build (0.20.0).

- **Asked at each start**: **Pictures only**, **Full page** or **Choose…**. Nothing is saved; the answer lasts until the app closes. If you dismiss the question, pages show in full.
- **Tools → View** opens four tiered boxes: **Text**, **Links**, **The page's own layout, video and audio (still no scripts)** and **Scripts (the full page)**. Ticking one ticks the ones above it; unticking one unticks the ones below it. Changing a box reloads the page.
- **Pictures only, Pictures and text, Pictures, text and links.** The page's scripts never run in these three. Null Browser fetches the page's HTML itself (with the site's cookies, as the page view would), reads it with its own small scanner, and hands the page view a plain gallery in its place: one single column on a dark page, then, when ticked, headings, paragraphs and captions in page order, and links. The address bar, back and reload work as usual, because the gallery answers the page's own address.
- **What is read.** `img`, `srcset`, `picture`, lazy `data-src`, video posters, and text blocks; menus, footers, side bars, forms and hidden elements are skipped; a thumbnail inside a link to a bigger picture is replaced by the bigger one; duplicates and pictures under 120 pixels are dropped.
- **How the pictures are fetched.** By the app itself, as they come into view, with no cookies and no referer; each must start like a JPG, PNG, GIF, WebP or AVIF (SVG and anything else is dropped); at most 400 pictures, 25 MB each and 300 MB in all per page. **Images: Off** still wins. Tap a picture to see it larger; the arrows move to the next one.
- **Page layout and media, no scripts** turns off JavaScript in the page view and loads the real page.
- **A strict policy on the gallery**: no frames, no fonts, no media, scripts only the gallery's own, pictures only from the app itself.
- **Known limits.** Android's page view has no way to read computed styles without running the page, so hidden-by-stylesheet elements and CSS background pictures are not seen in the gallery, which the desktop build does see. A file that is not a page (PDF, audio, video, picture) passes straight to the page view; anything else that is not HTML (an SVG, for example) is refused. The block list's **Find** and **Pick** need scripts, so they do nothing in the layout level.
- **Tests.** Unit tests for the tiers, the picture check, the HTML scanner and the cleaning of what it finds (hidden, navigation, lazy and `picture` pictures, entities, relative and bad addresses) and the gallery page (everything a site gave is escaped). The fetching and the page wiring are compiled by CI but not yet run on a phone.

## 0.7.0 (2026-11-28)

Pop-ups: see where they point and block them for one run, as in the desktop build (0.19.0).

- **Tools → Pop-ups** opens a full-screen sheet. The old **Line** button is now **Tools**, because the row holds more than the line settings.
- **Tried this run.** Every pop-up window a page tried to open and every jump to another site, with the site it came from and the address it pointed at (`dropped`, `blocked`, `went` or `tapped`). Each line has **Block <host>**. A pop-up without a tap used to be refused with no trace of where it pointed; it is now taken into a small window that has no scripts and can load nothing, its address is recorded, and it is destroyed after 3 seconds (at most 3 at once).
- **On this page.** **Find on this page** lists elements fixed over the page that cover a large part of it or sit on a high layer, and frames from other sites, with **Show** (outlines it on the page), **Hide** and **Block <host>**. **Pick** closes the sheet so you can tap the pop-up on the page; the sheet comes back with it listed. A pop-up inside a frame from another site can be listed (by its address) but not picked from inside, because Android's page view gives an app no way into another site's frame.
- **Block list.** Host rules cancel every request to the host and its subdomains (everything except the page itself), refuse a jump to it, and drop a pop-up window aimed at it. Element rules hide matching elements on a site with injected CSS. **Import list…** adds hosts, hosts-file lines, `||host^` and `site##selector` from a text file you pick (up to 5 MB and 20,000 rules). A page's own site cannot be blocked from the sheet.
- **One run only.** The list, the log and the counts are in memory and are gone when the app closes. ✕ clears the log and what the page found, and keeps the list. Nothing is written.
- **Safety.** What a page reports about an element is cleaned and length-limited before it is shown; a rule is only made from that stored list, never from a string a page sends; selectors may not hold braces, semicolons, `@`, `url(` or the whole page (`body`, `html`, `*`).
- **Known limits.** Element rules reach the page and not frames of other sites (use a host rule for those). Android's page view has no way to run a script before the page's own scripts, so a rule shows its effect a moment after the page starts, not before.
- **Tests.** Unit tests for the JSON reader, the block list, the cleaning of what a page reports and the quoting of injected script. The sheet and the page wiring are compiled by CI but not yet run on a phone.

## 0.6.0 (2026-11-26)

A screenshot, saved only when you say so, as in the desktop build (0.13.0).

- **The ✕ button clears everything.** It used to go to the blank page only. Now it wipes this run the way the desktop ✕ does (0.14.0): pages, cookies, storage, cache, form data, history, sign-ins, allowed sites, queued images and downloads, then goes to the blank page. A screenshot waiting in quarantine is kept. Closing the app still clears the quarantine too.
- **Screenshot** (in the **Line** row). Makes a PDF of the whole web page, including the parts above and below the screen, using Android's own print path, with no print dialog shown. Tick **Include toolbar** first (off by default) to make a PDF of the screen as it is now, toolbar included; that option captures what is on screen, not the page's hidden parts.
- **Checked before anything is saved.** The PDF is written to the app's private cache (a `quarantine` folder), then checked: it must start with `%PDF-` and end with `%%EOF`, have a readable page, be under 64 MB, and match the SHA-256 recorded when it was made. A file that fails is deleted and a notice says why.
- **Saved only on Save.** A bar asks before anything is written. Save copies the PDF to your Downloads folder as `Null-Browser-YYYY-MM-DD-HHMMSS.pdf`, with no site name. Android 10 and later use the Downloads collection (MediaStore), which needs no permission. Android 8 and 9 ask for storage permission the first time you save; if you refuse, the screenshot is discarded. Cancel deletes it.
- **Size.** No library is added (framework classes only). The APK size change is measured by the build and recorded in the pull request.
- **Tests.** Unit tests for the checks and the file names. The print and screen-copy paths are compiled by CI but not yet run on a phone.

## 0.5.0 (2026-11-25)

Tell sites less, and never anything false, as in the desktop build (0.12.0).

- **The phone's model and build number are no longer in the user agent.** Android's page view sent them (for example `Pixel 7 Build/UQ1A.240205.004`) on every request. Now only Linux, the Android version and the page-view marker are kept, with the short Chrome version Chrome itself sends. Null Browser's own fetches use the same.
- **Line speed, memory, CPU cores and battery** are no longer readable by page scripts, and a script asking for the detailed browser hints gets only the basic brand, mobile and platform values (the same page script as the desktop build, injected when a page starts and finishes loading).
- **Known limits.** Android's page view gives an app no way to choose the languages it sends, to trim the Referer, or to refuse the detailed hint headers without an extra library, so those follow the page view's own rules (the Referer across sites is the site name only unless the page asks for more).
- **Tests.** The user-agent trim as unit tests.

## 0.4.0 (2026-11-25)

Made for dial-up, as in the desktop build (0.11.0).

- **Slow mode** (the new **Line** button: **Slow: Auto / On / Off**). Auto turns it on when a page takes over 3 seconds to show or images arrive at under about 16 KB/s. Nothing is saved: every start is Auto.
- **Images in viewing order, one at a time.** In slow mode the page view's own image loading is held back while the text and layout arrive; Null Browser then fetches the page's pictures itself, one after another, in the order you read them (on screen top to bottom, then down the page, then above, small images and side ads last), and puts each in place as it lands. Scrolling moves what you are looking at to the front. When the pictures are done, anything left (backgrounds) loads normally. A status row shows the progress and line speed, with **Stop images**.
- **A dropped line costs nothing already received.** Pictures and PDF, audio or video files resume from the byte they stopped at (up to five tries, waiting 2 to 32 seconds).
- **Less to wait for.** In slow mode web fonts, link prefetch and link pings are answered empty, and video and audio are not preloaded.
- **Images: On / Off** for text only, **Save-Data** (off by default; added to page loads and Null Browser's own fetches) and **Read ahead** (off by default: when a page is done, the next page's pictures are fetched into memory so they show at once).
- **Known limits.** Android's page view cannot be told to hold one image and let another go, so in slow mode all picture loading goes through Null Browser's own fetcher; a site whose rules forbid in-page (`data:`) images gets its pictures the normal way once the queue is done. Save-Data cannot be added to the page view's own requests for pictures and scripts.
- **Tests.** Unit tests for the line meter, the viewing order, resuming, the next-page link and the page's picture list.

## 0.3.0 (2026-11-25)

The clipboard is off, as in the desktop build.

- **No copy, cut, paste or share.** Long-pressing text in a page or in the address bar no longer opens the copy and paste menu; the keyboard's own paste, cut and copy commands and a hardware keyboard's Ctrl+C/X/V, Ctrl+Insert, Shift+Insert and Shift+Delete do nothing; pasted images and dropped text are refused. Type addresses by hand.
- **Pages cannot use the clipboard.** The same small script as the desktop build turns off `execCommand` copy, cut and paste, the Clipboard API and the copy, cut and paste events in the page.
- **A backstop.** Android's WebView gives an app no supported way to run that script before a page's own code, or in every frame, without an extra library, so anything a page still manages to put on the clipboard while Null Browser is open is cleared the moment it lands.
- **Known limit.** A keyboard app's own clipboard history (for example Gboard's clipboard suggestions) types the text in like typing, and an app cannot tell the two apart.
- **Tests.** The clipboard keys as a unit test.

## 0.2.0 (2026-11-25)

An audit for errors and efficiency; no new features.

- **The back gesture now goes back a page instead of closing the app.** With Android 16 (the app targets it), the system no longer calls the old back handler for the back gesture, so a swipe back closed the app and, since closing wipes everything, lost the whole session. Back now uses Android's own back-gesture dispatcher (Android 13 and later; the old handler is kept for older phones): it leaves full-screen video first, then goes back through the page history, and only closes the app when there is nothing to go back to.
- **Data is wiped when the app starts, not only when it closes.** Android does not promise to run the close step when you swipe an app away or the phone ends it for memory, so cookies and storage could survive into the next run. They are now cleared at start too.
- **Full-screen video works.** A video's full-screen button used to do nothing; it now fills the screen (system bars hidden), and back leaves it.
- **A typed `http://` address is upgraded to https too.** Before, only links tapped inside a page were; an address typed or retried in the address bar went out as plain http. The "no secure version" page is now matched by host, so it shows reliably instead of a generic error when the address had a trailing slash added.
- **A certificate error on one image or script no longer replaces the whole page** with the "certificate is not valid" screen. That resource is still refused; the screen appears only when the page itself fails.
- **A crashed page recovers.** After the page's process died, the old WebView was left in place and could not be used again; the app now starts over cleanly (and wipes, as on any restart).
- **Files without the right extension open in the right app.** A PDF, song or video served under a name like `download` is given the matching extension, and the viewer is told the type, so Android picks the right app instead of none.
- **Downloads follow redirects** (up to five; never from https down to http) and refuse a file the server already says is over 512 MB before fetching any of it. The content check reads the first 64 bytes reliably even when they arrive in pieces, and it runs off the main thread.
- **Leaks closed.** The throwaway WebView used to catch a tapped new-window link is destroyed after use, the main WebView is destroyed on close, and nothing touches the screen after the app has closed.
- **Smaller costs.** Regular expressions are built once, not on every navigation or keystroke.
- **Tests.** The extension rule as a unit test.

## 0.1.0 (2026-11-25)

A separate, scoped-down Android sibling of the desktop Null Browser, built on Android's WebView rather than Chromium directly, so it keeps what WebView lets an app control and drops what it doesn't.

- **One screen, one WebView.** Address bar, back/forward/reload, a blank start page, no tabs, no history, no saved settings. Everything (cookies, storage, cache, the downloads folder) is cleared when the app closes.
- **Third-party cookies dropped.** `CookieManager.setAcceptThirdPartyCookies(false)`. Camera, microphone, location and every other permission request is denied without asking.
- **https tried first.** A public `http://` address is tried as `https://` first; if that fails, a page offers **Open anyway (not secure)**, remembered only for that host until the app closes. A certificate error is refused outright, with no way past it (no trust-for-session yet).
- **No downloads except a PDF, audio or video file, content-sniffed, handed to your own app after you say Open.** The file is fetched into the app's private cache only after **Open**; its first bytes are checked against what it claims to be, the same checks as the desktop build. Everything else is refused.
- **Pop-ups.** A script opening a pop-up without a real tap is refused outright, with a notice. A link you tap that opens a new window loads in the same page instead.
- **No logging, no telemetry, no library beyond the Kotlin standard library and JUnit for tests** — Node Talker Mobile's own rules, carried over.

**Known gaps against the desktop build, by design, not oversight:** WebView gives an app no way to disable the JIT compiler, pass Chromium command-line switches, or read a separate sandboxed process's CPU usage — so there is no Faster-JavaScript-style toggle, no DNS-over-HTTPS or spell-check-dictionary-fetch hardening, and no CPU-pinned-while-idle watchdog signal. The RAM-folder machinery the desktop build needs (the launcher, `rammaid*`) doesn't apply either: Android already gives every app its own private, sandboxed storage, so there is no shared `$HOME` to leak into in the first place. Bookmarks import, per-site leave-and-clear storage, pop-ups accepted-but-starved instead of refused outright, and the watchdog's other four signals are planned for later versions, not dropped.
