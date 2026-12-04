# Null Android apps: on-device check

Run once per release of Null Browser Mobile, Null Downloader Mobile and Null Reader Mobile, on at least two phones: one on Android 10 or later and one on Android 8 or 9. Tick each line; write down the phone, the Android version, the WebView version (Settings, Apps, Android System WebView) and each app's version (shown small in its title line).

Use the attack lab for hostile pages: `node attacklab/server.js --port 8088 --host 0.0.0.0`, then open `http://<computer-address>:8088` on the phone.

## Menu (all three apps)

- [ ] Tapping ⋮ opens the menu over the page; tapping ⋮ again closes it. The page does not move.
- [ ] Toggles in the menu keep it open.
- [ ] With a screen-overlay app drawn over the menu, taps on ⋮ and on menu items are ignored.
- [ ] Rotating the phone with the menu open does not crash or leave it stuck.

## Clipboard (Null Browser Mobile)

- [ ] With the Clipboard switch off, paste does nothing in the address bar and in a page field, from the long-press menu and from a keyboard's paste key.
- [ ] Turn the switch on, copy some text, paste once: the paste works and the switch turns itself off.
- [ ] The clipboard is empty afterwards (paste somewhere else).
- [ ] The switch turns itself off after 60 s unused, and on ✕.
- [ ] Pasting from the page's own selection menu counts as the use (this relies on the menu item's name, so check it on every WebView version).
- [ ] `navigator.clipboard.readText()` and `writeText()` are refused even while the switch is on (attack lab: ClickFix).
- [ ] With TalkBack touch exploration on, the switch works; with it off, an accessibility click on the switch is refused.

## Links (Null Browser Mobile)

- [ ] With the Links switch off, tapping a link to another site does nothing but a notice.
- [ ] Turn it on: one tap follows the link, then it turns itself off. **Stay** keeps it on.
- [ ] `#anchor` jumps, typed addresses, back, forward, reload, bookmarks and redirects work with it off.
- [ ] A page that jumps by script to another site is blocked or asks first (attack lab: redirect and jump tests).

## Hand-off to Null Downloader Mobile

- [ ] Press and hold on an image or link, choose **Send to Null Downloader**: "Sent to Null Downloader" shows over the page and the browser stays in front.
- [ ] Open Null Downloader afterwards: the **Add to queue?** card lists the link; nothing downloads before **Add**.
- [ ] Do the same with Null Downloader closed, running, and force-stopped just after sending: the link is still waiting (it is saved, without any sign-in).
- [ ] **Send page to Null Downloader** from the menu works the same.
- [ ] A page's offered file asks **Send** first.
- [ ] **Send with sign-in** asks first; the file downloads with the sign-in; no cookie appears in the queue after restarting the app.
- [ ] With an older Null Downloader installed (before 0.14.0), sending still works and opens it.

## Disguised files

- [ ] Download two files from one host that are named as one type and are another (attack lab). Null Downloader flags the host; bring Null Browser to the front: it clears that site and says why.

## Look inside and Make clean copy (Null Downloader Mobile)

For each of PNG, JPG, GIF, WebP, MP3, WAV, WebM and MP4, use a real file that carries a tag, and one with a script or shell text appended:

- [ ] **Look inside** lists the tag block and the appended data.
- [ ] **Make clean copy** adds `name (cleaned).ext`, marked clean; the original stays held.
- [ ] The cleaned file opens and plays or shows normally in the phone's own player or gallery (players are stricter than the checks).
- [ ] MP4 and WebM still seek and play to the end; MP3 shows its length.
- [ ] A cut-off file, a live WebM and a file over 64 MB are refused with a plain reason.

## Update Null apps (Null Downloader Mobile)

- [ ] ⋮ then **Update Null apps…** asks Android or Desktop.
- [ ] Android lists the newest testing APK of Null Browser, Null Downloader, Null Reader and Null Reader Reflow, each with its version; Desktop lists the three AppImages.
- [ ] An app that is already at the newest version is not listed; the others say "installed X" or "not installed". With every app current the answer says "Everything installed is up to date".
- [ ] Nothing downloads until files are ticked; ticked files download and wait to be released like any other file.
- [ ] With no network, or after GitHub's hourly limit, the item says so plainly.
- [ ] Release an APK to Downloads and install it from there: it installs over the old one.
- [ ] The rows say "SHA-256 published"; after the download the file's note says "SHA-256 matches the digest it was checked against".

## Verify SHA-256 (Null Downloader Mobile)

- [ ] A ready file has **Verify SHA-256…**; pasting its real digest (bare, `sha256:…` or a `sha256sum` line) says it matches.
- [ ] A wrong digest says it does not match and the file becomes held (second tap to release); pasting the right one afterwards clears that.
- [ ] Text with no digest, or two different digests, is refused. The box is empty after closing and the clipboard is cleared.

## Analyze (Null Downloader Mobile)

- [ ] The dialog shows what will be sent; nothing is sent until **Send**.
- [ ] **Copy extract** copies the whole extract; the clipboard is cleared after 60 s.
- [ ] Pasting a key into the key box clears the clipboard.
- [ ] Keys are gone after closing the app.

## Clipboard in Null Downloader Mobile and Null Reader Mobile

- [ ] Paste into the link box, a key box, a sign-in box and (Reader) a bookmark name: the clipboard is empty afterwards.

## Null Reader Mobile

- [ ] Open a text file, an EPUB and a PDF: each opens, the place is kept per bookmark, no storage or network permission is asked.
- [ ] With Null Reader Reflow installed, PDF Reflow works; with it removed, the reader says so and Pages still works.

## Close and wipe

- [ ] Closing Null Browser Mobile clears cookies, storage and cache; ✕ clears them without closing.
- [ ] The Screenshot button asks before it saves, and the saved PDF opens.

Write the result (pass, fail or not tried for each line) in the pull request that releases the build.

## Screen off (Null Downloader Mobile)

- [ ] Queue a large file, turn the screen off for five minutes, then turn it on: the download carried on the whole time (check the progress, not just that it is still listed).
- [ ] The same with the app swiped to the background, on Wi-Fi, and with the phone idle on a table for ten minutes.
