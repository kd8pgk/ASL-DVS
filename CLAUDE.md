# CLAUDE.md

## Scope: Pi Zero 2 W fork first

- Current work is on the **Pi Zero 2 W (pi02w) fork**.
- **Never change the full build** (`sysmon_v*.py`, `asl_dvs_dashboard_v*.py`
  without `_pi02w_`) unless the request explicitly names the full build. A
  change made to a pi02w file is not to be copied to the full build on its own.
- The common tools (instmon, wifimon, 44helper, the installer, the watchdog,
  the uninstaller) serve both builds. When a pi02w change needs one of them,
  say so before changing it.

## App groups

- All the apps work together, but they fall into groups (the owner's division,
  2026-12-26). Split work along these lines:
  - **Node control:** Node Controller, SysMon, Node Monitor.
  - **Talk:** Node Talker, Last Heard. A light node may have only this group.
  - **Record and text:** Node Recorder, Pi-Piper, with Pibrary for storage. Each
    must also work alone; the usual set-up is this group plus Node Talker or
    Last Heard.
- A link to a tool in another group is an extra. When that tool is missing or
  stopped, the feature uses another source or says what it needs; the rest of
  the tool keeps working.
- **Node Recorder records; Pi-Piper does the text** (the owner's choice,
  2026-12-26). New speech-to-text and transcript work goes into Pi-Piper. Node
  Recorder's own was removed in 0.27.0; what it left on a node is listed on its
  **Old text files** card and deleted only when the user presses Remove.

## Archived: Node Talker for AMP

- **`amp_nodetalker_v*.py` is archived (2026-11-13).** No development until the
  owner says so: no new version, no fixes, no shared-look or shared-login
  changes, and it is left out of work that covers "every tool".
- Its file, changelog, tests and stable-channel entry stay as they are. If a
  shared function it copies (`shared/confio.py`) has to change, say so and ask
  before touching the AMP file.

## Naming: "Node Controller"

- **System names stay.** Paths, file names, service and unit names, markers and
  keys keep `asl_dvs` / `ASL-DVS` (for example `/etc/asl_dvs`,
  `asl_dvs_launch.py`, `#ASL-DVS-VIDEO-OFF#`, `ASL-DVS_User_Manual.pdf`, the
  repo name and its URLs).
- **Text docs** (manuals, guides): write "Node Controller" where the text says
  "ASL-DVS". Titles and headers drop "ASL-DVS"; a header that would be left empty
  says "Node Controller".
- **Code:** when a file gets a new version, drop "ASL-DVS" from its titles and
  headers only (page title, logo/header bar, tab and section titles, console
  banner). Other text in the code, and data it writes, stays as it is.
- **Exception:** SysMon's **ASL-DVS** tab keeps its name, in the code and in
  the docs (the tab button, its Edit-page checkbox, "Hide from ASL-DVS tab",
  and the manual's references to that tab).

## Repo conventions

- **Comment-stripped copies only.** Scripts in the repo carry no comments or
  docstrings. Keep the shebang, a Python `coding` line, and each `.sh` title
  line (`# name.sh  vX.Y (date)`), which instmon reads the version from. Text
  inside strings (page HTML/JS, units and files the tools write) is data and
  stays as it is.
- **A changelog per tool** in `changelogs/<tool>.md`. Every new version adds
  an entry at the top and updates the "Current file" line.
- **Every change gets a new version.** A release renames the file
  (`<tool>_vX_Y_Z_YYYYMMDD.py`) and updates the README file list. A cosmetic
  build (`N`, below) keeps the file name and only moves `VERSION` /
  `APP_VERSION` / `SCRIPT_VERSION` to the next four-part number. A pi02w
  version ends in `-pi02w`.
- **Versions are `X.Y.Z` or `X.Y.Z.N`.** `Z` is a release: any change in
  behaviour (for example `5.31.0`, `9.3.74-pi02w`). `N` is a cosmetic fix
  only: text, wording, colors or layout, with no change in what the code does
  (`9.3.74.1-pi02w`). Page JavaScript logic is behaviour, so it is a release.
  A release drops `N` (`9.3.74.2` -> `9.3.75`). Cosmetic builds never go to
  stable. A tool still on an old four-part number from before this rule
  (`9.3.71.18-pi02w`) moves to the next release (`9.3.72-pi02w`). A tool on
  two parts adds `.0` (`5.30` -> `5.31.0`). No letter suffix (such as `x`).
- **`bootstrap.sh` keeps its file name.** The one-line install in the README
  points at it, so it is never renamed. A change moves the version in its title
  line and adds an entry to `changelogs/bootstrap.md`.
- **Tools stay compatible across versions.** Each tool goes to stable on its
  own schedule, so a node can run any mix of stable and testing versions. A
  tool that uses something only a newer version of another tool provides
  works without it when it is missing.
- **Shared code** lives in `shared/confio.py`. Each function named in its
  `USED_BY` is copied unchanged into every tool listed there (a tool's own
  wrapper may call it); `ci/check_repo.py` fails a tool whose copy differs.
  Change the reference first, then copy it into every listed tool.
- **Copies between two tools** that use their own globals (and so cannot live
  in `shared/confio.py`) are listed in `PY_COPIES` in `ci/check_repo.py`:
  Node Recorder keeps exact copies of the Node Talker functions named there.
  Change Node Talker's first, then the copy, in the same pull request; a
  function that has to differ on purpose comes off the list.
- **Login sessions follow one model** (`sess_*` and `lock_*` in
  `shared/confio.py`; each tool moves onto them in its own release). Two
  tiers: **standard** (12 h idle, no hard cap) and **strict** (2 h idle, 12 h
  hard cap). Strict: Terminal Monitor, 44helper and instmon. Everything else is
  standard. The cookie is refreshed about hourly while in use, tokens are kept
  only as hashes, a root password change ends every session, and **any logout
  button ends every session** (there is no second "log out everywhere"
  button). An alive probe (for example SysMon's console) never extends a
  session. Failed logins wait 5 s doubling to 300 s after 5 mistakes. Node
  Controller keeps the names `_SESSION_COOKIE_NAME`, `_require_auth` and
  `/api/login` that SysMon's Security tab looks for, and Node Controller and
  SysMon keep reading the shared `auth_session.json` in its current layout
  while nodes can run mixed versions.
- **The shared launcher** (`/usr/local/bin/asl_dvs_launch.py`) is written by
  several files. Its text must stay identical in all of them.
- **Popups stay on screen** (the owner's rule, 2026-12-13). A menu, popup or
  box is measured and kept inside the window (8 px from the edges), opens up or
  to the left near an edge, and scrolls when still too tall; each app's smoke
  or page test checks it at its smallest window. Node Controller Desktop has it
  since 0.16.0; every other app and tool gets it in its next release.
- **Install cards have a Reset button** (the owner's rule, 2026-12-26). Every
  install card in the suite gets a **Reset** button for a failed or stopped
  install. It asks first, removes what that install left behind and sets the
  steps back to Not run; it never touches a working install or the user's own
  files. There is no separate round for this: whenever a component is worked
  on, look for an install card in it and add the button in that release.
  Pi-Piper has it since 0.15.0.
- **Login focus** (the owner's rule, 2026-12-23). Whenever a login screen
  shows, the cursor goes to its password box. Each app with a login takes
  `login_focus_inject` from `shared/confio.py` (and its `USED_BY` entry) in
  its next release, the full build included; Last Heard has it since 0.83.0.
  Node Talker for AMP stays archived.
- **Manuals** (the user manual, the dialplan guide and the install manuals in
  `docs/`) are updated only when the request says so. A code change alone does
  not update them.
- **Manual font: Readex Pro.** The next time a manual or guide in `docs/src/` is
  rewritten or updated, switch its body font (`--sans`) from Inter to Readex
  Pro, embedded with `@font-face` from the same woff2 data the tools' pages
  embed (weights 400 and 700), so the PDF does not depend on the fonts of the
  machine that builds it. Keep the monospace font. Rebuild the PDF with its
  `build.mjs` and check the pages by eye.

## Android app (`android/`)

- **Node Talker Mobile** (was Node Talker for Android) is a Kotlin/Gradle
  project in `android/`. Its file, package, tag and APK names keep
  `nodetalker` / `NodeTalker`. The tool-file rules (one file per version,
  renamed each version) do not apply to it.
- **Version** is `appVersion` (`X.Y.Z`) in `android/app/build.gradle.kts`;
  `versionCode` is worked out from it. Any change under `android/` raises it
  and adds an entry at the top of `changelogs/nodetalker_android.md` with
  its "Current version" line updated (`ci/check_repo.py` checks this). No
  cosmetic fourth part.
- **The app's version mirrors Node Talker's.** When the APK is released,
  `appVersion` takes Node Talker's current `X.Y.Z` (drop a cosmetic `.N`).
  They need not match perfectly: an app-only change takes Node Talker's next
  number, and Node Talker's next release takes that number or a later one.
  The version must still be newer than on `main`, so a number is never
  reused. `versionCode` is `X*1000000 + Y*1000 + Z`; never change that
  formula back.
- **Kotlin and Gradle files carry no comments**, like the scripts.
- **No libraries** beyond the Kotlin standard library unless a phase needs
  one.
- **Package name** `io.github.kd8pgk.nodetalker` never changes (the Play
  Store ties the app to it).
- The `android` workflow builds and lints every change; on `main` it
  publishes the APK as a pre-release `android-vX.Y.Z`. From 0.3.2 it is a
  release build (not debuggable, no `-debug` in the name). Every build,
  published or not, is signed with the shared key in
  `android/app/debug.keystore` (public), so each one installs over the last.
  Signing with a private release key (added in 0.10.27) was rolled back in
  0.10.39 on 2026-11-11 and is not to be brought back until the owner asks.
- The app is not on the stable/testing channels: those update node tools.
- **After an Android build is merged, always post its APK download link**:
  `https://github.com/kd8pgk/ASL-DVS/releases/download/android-vX.Y.Z/NodeTalker-X.Y.Z.apk`
  (check the release exists first).

## Desktop app (`desktop/`)

- **Node Controller Desktop** is an Electron client in `desktop/`, written in
  JavaScript (not Python). It only shows the pages that nodes serve (see Layout);
  it holds no node tool and no Python. Linux
  AppImage and a Windows portable exe (`NodeControllerWin-X.Y.Z.exe`, since
  0.14.0, built by `npm run dist:win`). **The two always ship together: a
  change to the AppImage build is made to the Windows exe too, wherever the
  platform allows** (the owner's rule, 2026-12-05). What cannot carry over
  (the AppImage start script, the `.desktop` launcher) stays Linux-only and is
  said so in the changelog. **Add to menu on Windows** (0.15.0,
  `src/winlauncher.js`): copies the exe to
  `%LOCALAPPDATA%\Programs\Node Controller\`, makes a Start menu and a
  Desktop shortcut with `shell.writeShortcutLink`, **Remove from menu** takes
  them away; no registry, no `child_process`. Not yet checked on a real Windows
  machine beyond CI. It is not on the stable/testing channels.
- **Crash reset.** The app writes `running.json` in its data folder at start and
  removes it on a normal quit; if it is there at the next start the last run
  did not exit cleanly and the layout is not restored (nodes, saved splits,
  certificates and learned schemes are kept). One copy runs at a time.
- **Reset and dead pages (0.21.0, `resetPages`/`lose`/`wcOf` in `src/main.js`,
  `src/health.js`).** The **Reset** button (Ctrl+Shift+R) asks, then rebuilds
  every page and clears connections and cache, or restarts the app; nodes,
  slots, saved splits, log-ins and certificates are kept. Reach a page's
  `webContents` only through `wcOf(e)`: setting device emulation on a crashed
  page crashes the whole app, and a view whose page closed itself has no
  `webContents`. `test/recover.js` (part of `npm run smoke`) holds this.
- **Audit (0.22.0, `test/audit.js`, part of `npm run smoke`).** Every fix of
  the audit has a check there; keep them. Addresses go through `cleanHost`
  (`src/node.js`). A failed page loads again when `src/status.js` sees its tool
  answer again (`retryBack`), never a crashed page or a certificate question.
  Reload pages with `restartPages`, which also brings back a page that is never
  idle; close only those whose target changed (`sameTargets`). A file that cannot
  be read is set aside as `.damaged`, never written over.
- **No `prompt()` in pages.** Electron has none, and the lockdown forbids running
  scripts in a node's page (`executeJavaScript` is banned in `src/` by
  `test/policy.test.js`), so the app only says to use a web browser. A tool that
  needs text asks for it in a box of its own page.
- **Power (0.16.0, `src/power.js`).** A **⏻ Power** button at the foot of the
  sidebar: Close Node Controller, Log out, Restart computer, Shut down
  computer, each confirmed. The app closes cleanly first (`cleanExit`: layout
  saved, `running.json` removed; also on signals, `powerMonitor` `shutdown`
  and Windows `session-end`) and writes the marker back if the system says no.
  Linux asks logind over the system bus with its own small D-Bus client (no
  library, no `child_process`): only `/run/dbus/system_bus_socket`, only
  `Session.Terminate` (session `auto`), `Reboot(true)` and `PowerOff(true)`;
  `route.js` and `power.js` are the only files that open sockets. Windows has
  Close Node Controller only (the owner's choice, 2026-12-13).
- **Schemes.** The tools on one node do not all use the same scheme (Node
  Controller is plain http; Node Talker, SysMon, Node Monitor and others are
  https with a self-signed certificate each), so each page has its own scheme,
  learned by retrying the other one when a page fails like a wrong scheme, and
  a node can trust several certificates.
- **Version** is `version` in `desktop/package.json` (`X.Y.Z`, no cosmetic
  fourth part). Any change under `desktop/` raises it and adds an entry at the
  top of `changelogs/nodecontroller_desktop.md` with its "Current version"
  line updated (`ci/check_repo.py` checks this).
- **No comments** in the `.js`, `.css` or `.html` files of `desktop/` (checked
  by `ci/check_repo.py`), like the scripts.
- **No runtime libraries.** `package.json` has no `dependencies`; only
  `electron`, `electron-builder` and `@electron/fuses` as dev dependencies.
- **Electron stays on 44.x.** Electron 45.4.1 crashed the whole app (a
  segfault inside Electron) when SysMon opened on a Debian machine; 44.11.5
  does not (0.11.6). Move to 45 or later only after SysMon, Node Talker and
  Node Monitor open on a Debian test machine with that version.
- **Packed at normal compression** (since 0.11.9): about 123 MB, but it
  starts about seven times faster than at maximum compression.
- **Launcher** (since 0.12.0). Only when the user clicks **Add to menu** (shown
  when the app runs from an AppImage), the app copies the AppImage to
  `~/.local/share/node-controller/`, writes
  `~/.local/share/applications/nodecontroller.desktop`, the icon under
  `~/.local/share/icons/hicolor/256x256/apps/` and the same launcher in the
  Desktop folder (read from `user-dirs.dirs`; the app runs no other program,
  and the policy test still forbids `child_process`). **Remove from menu** takes
  them all away. The window
  class and `desktopName` are `nodecontroller`, so docks group the window with
  the entry (X11 and Wayland). The AppImage's own desktop entry carries no
  `--no-sandbox` (`appImage.executableArgs` is empty). The icon is
  `desktop/build/icon.png` (512 px) and `desktop/ui/icon.png` (256 px).
- **The lockdown is the contract.** Pages get only the audio-only microphone,
  speaker choice and clipboard writes, and only from their node; they may
  request only their own node; Last Heard is the one tile that may use the
  public internet, never private addresses unless a saved node. No devtools,
  remote debugging, telemetry or crash reporter, and **updates only when the user
  presses Update** (see below): nothing is checked or downloaded on its own; the Chromium sandbox
  stays on (where the AppImage's start script turns it off because the system
  blocks unprivileged user namespaces, the app still starts, as the owner
  chose, and writes a WARNING line to `diagnostics.log`, since 0.12.1); the packaged app refuses debugging switches. The file protocol
  fuse stays on: with it off the app cannot read its page from its archive and
  shows a blank window (0.7.0). `desktop/test/policy.test.js`
  and `desktop/test/package.js` hold this: a change that weakens it fails them,
  and a change that strengthens it updates them in the same pull request.
  `check-package` must see the packaged window report `shell-ready`: running
  from the source does not prove the AppImage works.
- **Update (0.23.0, `src/updater.js`; the owner's rule of 2026-12-27, which
  replaced "no updater" for this app only).** The **Update** button took the
  place of Import and Export. One press looks up the newest `desktop-vX.Y.Z`
  (Windows `desktop-win-vX.Y.Z`) tag, and if it is newer gets that release's
  file, checks its size, first bytes and the SHA-256 GitHub lists, puts it in
  place of the running AppImage or exe (and of the menu copy when there is one)
  and asks for a restart. No newer version: nothing is downloaded or changed.
  Its one `net.request` (the other one in `src/` is the log-in, below) sends no cookies and may ask
  only this repository on `api.github.com` and `github.com` and GitHub's two file
  hosts, redirects included. A stopped download goes on from its part in
  `<data folder>/update/`. On Windows an open old exe is renamed or kept, and
  cleared at the next start (`leftovers.json`). `test/updater.test.js` and
  `test/update.js` (part of `npm run smoke`, with a fake GitHub) hold this. The
  release file names and tags are what the button looks for, so they never change.
- **Saved log-ins (0.24.0, `src/logins.js`, `src/keyring.js`; the owner's go of 2026-12-28).**
  A **Log in** button in the header, shown when the page in front needs a log-in, sends the node's
  root password to its running pages one at a time, asking each first whether it is already in
  (five tools share one cookie). 44helper, Install Monitor and Terminal Monitor (the strict tools)
  are never part of it. **Remember** is off by default and keeps the password in `logins.json`
  (0600, never in `nodes.json`) through `safeStorage`'s async calls. **On Linux keep it only when the
  encrypted text starts with `v11`:** `v10` means a fixed password anyone can read, and
  Electron's own "available" and backend name are not to be trusted for this. The password goes
  only to `PATHS` on the node's own hosts (`allowLoginRequest`), with the node's pins, redirects
  refused; a plain http page only after an https page of that host with a trusted certificate answered
  in the same press; the away address only over https; never into a log or back to the window.
  One wrong answer stops the round, so no tool is locked out. A tool that joins the list needs its
  log-in state in `STATE_PATHS`/`stateOf`. A locked keyring holds up every page (the cookies are
  encrypted with it), so `watchKeyring` says so. `test/login.js` (part of `npm run smoke`, with a
  stand-in keyring put in by the test) and `test/policy.test.js` hold this.
- **Layout.** The sidebar is 15% of the window width, never under 176 px
  (since 0.11.8/0.11.10; it was 3 of 15 units), the pages take the rest, and
  the header is a thin fixed bar (44 px, since 0.11.7). The window opens inside
  the screen's work area (at most 1280 by 800, maximized on a smaller screen)
  and can shrink to 900 by 560. The pages are Node Controller, Node Talker, SysMon, Node Monitor, Last Heard
  (the node's `lastheard_v*.py`, port 8992, since 0.17.0), Node
  Recorder, WifiMon, 44helper, Install Monitor and Terminal Monitor, and the
  Last Heard tiles (public last-heard pages); Pi-Piper and Pibrary open in the app (since 0.18.0). There are no title bar tabs: the sidebar lists
  every page of every node as a single page by default, hides a page whose
  tool is stopped (unless it is open), keeps a node's open pages listed when its
  list is hidden (since 0.19.0; a page in a slot is listed only there), and keeps Install Monitor at the bottom,
  always shown and never hideable, with Add node, Update and the menu button below it and
  the version and Power last (since 0.20.0; the lists above scroll, so these are always in view). Every page opens as a single page first. The sidebar has three slots, Left, Right and Lower, each a
  stacked list of pages (any page in any slot, one selected per slot); the
  slots decide what the page area shows: one slot is one page, Left and Right
  are 6 and 6, adding Lower puts a full-width third under them, a quarter to a half of the height, set by
  dragging the line above it (since 0.20.0; half at first, kept in the layout and in a saved split).
  A node page in a slot is shown without its own title bar, and has it again when shown alone
  (since 0.20.0, `src/titlebar.js`: one CSS rule per page, added by the app; the bar stays while it holds
  something needed, such as Node Talker's Log In). A slot page needs one top `<header>` for this; a unit
  test checks the tools here.
  Never more than three panes (no quarters). Clicking a page in a slot selects
  it and shows all the slots with focus on it; a page in no slot shows alone.
  44helper, Install Monitor, Terminal Monitor, Pi-Piper and Pibrary are always
  single pages. Pages that are not on screen are idle (slowed and muted),
  except Node Talker, Pi-Piper and Pibrary, which are never idle; pages on screen never are. Last Heard opens as
  a new single page. A page in a small pane is scaled to fit it (the pane's
  size against 800 by 500, 50% to 100%), per pane, with its own size set by −,
  + and Ctrl+0 (device emulation, not page zoom, which Chromium shares across
  a host name).
- **Title and look.** The window, its page and its logo say "Node Controller
  Desktop" (see Naming above); node page names stay as the nodes serve them.
  The shell uses the shared Node Control look: the Readex Pro files in
  `desktop/ui/fonts/` (the same woff2 data the tools embed) and the shared
  variables in `desktop/ui/style.css`; `ci/check_repo.py` checks the shared
  lines. The data folder keeps the name `Node Controller`.
- **Copies.** `desktopDirFrom`, `execQuote`, `readText`, `writeAtomic`,
  `unsafeSwitches` and `isPrivateHost` are exact copies from `nullbrowser/src/` (`JS_COPIES`). The
  rest of its policy lists stay its own: unlike Null Browser it refuses
  `proxy-server` (the owner's choice).
- **Run before pushing:** `npm test`, `xvfb-run -a npm run smoke` and, after
  `npm run dist`, `xvfb-run -a npm run check-package` in `desktop/`, plus
  `python3 ci/check_repo.py --base origin/main`. The `desktop` workflow builds
  and tests every change and, on `main`, publishes the AppImage as a
  pre-release `desktop-vX.Y.Z` (unsigned).
- **After a desktop build is merged, post its AppImage link** (check the
  release exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/desktop-vX.Y.Z/NodeController-X.Y.Z.AppImage`

## Null Browser (`nullbrowser/`)

- **Null Browser** is a separate private browser in `nullbrowser/`, an Electron
  app in JavaScript, unrelated to the nodes. Its promise is that it keeps
  nothing; changes must not weaken any of these:
  - The page session is in memory only (a non-persistent partition), and so is
    the toolbar's. Chromium's working folder, and `HOME`, `XDG_*` and `TMPDIR`,
    point into a RAM folder (`/dev/shm/null-browser-<uid>-<pid>-<random>`)
    that is removed on quit, by a detached shell command that waits for the
    browser to end (Chromium writes after the last JavaScript runs), and at the
    next start if a crash left it. The smoke test checks that nothing is left
    there, and that a browsing session adds or changes nothing in the real home
    folder. Run from source, a warm-up run first builds Chromium's own font
    index, which, like the GPU process, can start before the app's own code
    moves `HOME`; that is why GPU acceleration is off. The packaged AppImage
    does not need the warm-up: its launcher (below) sets the folders before
    Chromium starts at all.
  - No log file, crash reporter, telemetry, updater, history or saved setting.
  - The ✕ button (0.14.0, `wipeAll` in `src/main.js`) clears everything the
    run kept (pages, storage, cache, sign-ins, allowed sites, trusted
    certificates, queues, watchdog counts, downloads in the RAM folder). It
    keeps bookmarks and `quarantine/`, and the toolbar settings.
  - **Downloading moved to Null Downloader (0.25.0).** Null Browser downloads
    nothing itself; the download list, queue, checks and the PDF/audio/video
    **Open?** flow (`download.js`, `downloads.js`, `files.js`) are gone, as on
    Null Browser Mobile 0.16.0. A file the page offers (`will-download`) is
    cancelled and asks **Send NAME from HOST to Null Downloader?** in the bar
    under the toolbar (`offerDownload`, `src/offer.js`): **Send** hands the plain
    link over (no sign-in), **Cancel** drops it; one question at a time, and a
    file the page makes itself (`blob:`, `data:`) is refused with a notice. PDF,
    audio and video pages are still turned into offers by a
    `Content-Disposition: attachment` header. The menu has **Send page to Null
    Downloader** and **Media on this page** (0.29.0, `src/media.js`: the sound,
    video and stream links the tab played, in memory per tab, emptied on a new
    page; sent as plain links, by number from the browser's own list). Nothing starts at launch: no downloads question, and View
    starts at the full page.
  - Two written exceptions now: the **Screenshot** (0.13.0) and the **Add to
    menu** launcher (0.18.0). Each writes outside the RAM folder only after a
    deliberate user action, and nothing else does.
  - **Real home (0.17.1).** The AppImage launcher points `HOME` at the RAM
    folder before the app starts, so the app never uses `HOME` or
    `os.homedir()` for the real home: it takes `NULLBROWSER_REAL_HOME` (set by
    the launcher, and by `main.js` for a source run, `R.realHome`). Screenshots
    and the launcher use it. A restart (the JIT button)
    goes through `$APPIMAGE` or the launcher script, with the RAM folder, `HOME`
    and `TMPDIR` of the old run taken out of its environment.
  - **View (0.20.0, `src/view.js`, `src/viewmain.js`).** Never asked at start
    (0.25.0): it starts at the full page. Five levels (pictures
    only, +text, +links, +the page's own layout and media without scripts,
    full page) set by four tiered tick boxes. Below the full page the
    response's own security policy and report headers are replaced
    (`pageHeaders`): no page script ever runs, and in the picture levels the
    page is replaced in place by a gallery whose only script carries a
    per-run nonce. Pictures are fetched by the main process (`nbimg://f/`,
    no cookies, no referer, first-bytes check, size caps). What a page
    reports is cleaned by `sanitizeItems`; the gallery escapes everything.
  - **Block list (0.19.0, `src/blocklist.js`, `src/popups.js`,
    `src/popguard.js`, frame preload `src/blockfront.js`).** In memory only,
    for one run: host rules (`onBeforeRequest`, `window.open`, the leave
    prompt) and element rules (CSS from a list built once and given to each
    frame once per load). Nothing is written or exported (Export was
    deliberately left out until the session list proves itself). The list
    survives the ✕ button like bookmarks. What a page reports about its own
    elements is untrusted: `sanitizeItem` cleans it and rules are made only
    from the browser's own stored list, never from a string a page sends. A
    page's own site cannot be blocked from the panel.
  - **Tabs (0.21.0, `src/tabs.js`, `createTab`/`activate`/`closeTab` in
    `src/main.js`).** Opened only from a right-click menu the main process
    builds from Electron's `context-menu` params (never from a string a page
    sends): **Open link in new tab**, **Open link in background tab** (links),
    **Open image in new tab** (http/https images). Entries exist only for
    `http`/`https` addresses that are not on the block list, and show the
    host. No Copy, no page menu. Up to 8 tabs (`MAX_TABS`); the strip sits
    under the toolbar and shows from two tabs on. A background tab follows
    the **Line** row (0.23.0): with Images Off or slow mode it fetches no
    pictures, fonts or pings until it is opened. Each tab is its own
    `WebContentsView` on the same non-persistent session with every guard of
    the first one (`createTab`); `st.view` is the active tab's view, and
    `error`, `pendingCert`, `pendingLeave` and `blockedSite` are saved per tab.
    Every new tab opens in the background (0.21.2) and loads there; the page you were on stays in front. An image tab is served
    by the main process (`nbimg://f/`, no cookies, no referer, first-bytes
    check, size caps, own token map `st.tabImages`); the address bar shows the
    picture's address. Closing a tab, or leaving a site in one, clears that
    site's storage unless another tab holds the same site (`othersHoldSite`)
    or it is allowed. The watchdog samples every tab; **✕** closes all tabs
    but one. Page leaving prompts and pop-up handling act on the active tab; a
    background tab may not leave its site. Ctrl+W closes, Ctrl+Tab and
    Ctrl+Shift+Tab switch. Nothing about tabs is saved.
  - **Add to menu (0.18.0, `src/launcher.js`).** Same as Node Controller
    Desktop's launcher, shown only when running from an AppImage: copies the
    AppImage to `~/.local/share/null-browser/`, writes
    `~/.local/share/applications/nullbrowser.desktop`, the icon under
    `~/.local/share/icons/hicolor/256x256/apps/` and the same entry in the
    Desktop folder (from the real home's `user-dirs.dirs`). **Remove from menu**
    takes them all away. Nothing is written until the button is pressed; it
    refuses a home folder that is a RAM folder. Since 0.22.0 it also registers
    `nullbrowser:` links (`Exec=… %u`, `MimeType=x-scheme-handler/nullbrowser;`,
    and that scheme in `~/.config/mimeapps.list`, keeping any other handler
    after it); **Remove from menu** gives it back.
  - **Hand-off with Null Downloader (0.22.0, renamed in 0.24.0, `src/handoff.js`).** The
    right-click menu on a link adds **Send link to Null Downloader** and
    **Send link with *host* sign-in…**, and on a picture **Send image to Null
    Downloader** (0.30.0: that picture's own address only, plain, no sign-in) (that site's cookies from the in-memory
    session, one line, 8 KB at most), sent over the downloader's socket
    (`/dev/shm/null-downloader-<uid>/hand.sock`, then the old
    `desktop-downloader-<uid>` one), never written; the same socket answers one
    more question, `{"v":1,"op":"flags"}`, with the hosts Null Downloader saw send
    disguised files (host names only, given once; asked when the window gets
    focus, `pollFlags`), which are cleared like a watchdog hit; the message carries `quiet: true`
  (0.24.2) so a Null Downloader 0.11.0 or later does not come to the front; with no
    downloader running a link without a sign-in goes out as a `nulldl:` link and a
    sign-in is never sent. A link given at start or by a second start
    (`nullbrowser:` or plain http/https) only shows an **Open / Ignore** bar;
    nothing from outside loads without the user.
  - One written exception (0.13.0): the **Screenshot** button writes a PDF to
    the Downloads folder, and only when you press Save. It is made in
    `quarantine/` inside the RAM folder and checked there first
    (`src/shot.js`: `%PDF-`/`%%EOF`, a page, a size limit, the recorded hash).
    No other code path may write outside the RAM folder.
  - No downloads (see above). Camera, microphone,
    location, notifications and every device are denied. Only http and https pages; subresources also ws, wss, data and
    blob.
  - https first (public http is upgraded; "Open anyway (not secure)" when a site
    has none). Certificate errors are refused; only hosts on a private network
    may be trusted, and only until it closes.
  - Third-party cookies are accepted and dropped: never stored, never sent;
    in a frame from another site `document.cookie` reads empty and
    `cookieStore` is gone (0.23.0, `src/nocookie.js`).
    Script pop-ups are accepted and dropped (a hidden, muted window whose
    requests are all cancelled, closed after 3 s); a clicked new-tab link opens
    in the same page (tabs open only from the right-click menu, below). **Allow for this site** (until it closes) lets that
    site's pop-ups open for real and keeps its third-party cookies, in memory,
    for sign-ins.
  - A site's own cookies and storage (local storage, IndexedDB, service
    workers, cache) do not outlive your visit to it either: navigating to a
    different site's address or a link to one clears the site being left
    (0.23.0, `src/siteclear.js`: every origin of the site that loaded a page
    or frame, the bare site and `www.`, every cookie of its domain, and what
    frames from other sites stored under it), the moment the new page starts
    loading. Staying
    on one site, redirects included, is unaffected. **Allow for this site**
    exempts it from this too, for as long as it stays allowed.
  - A watchdog (`src/watchdog.js`) clears a site the same way, with a notice
    naming it and why, when it crashes the page twice in a minute, is reported
    by Null Downloader for disguised files (0.25.0: the count lives in
    Null Downloader's `offenders.js`), keeps opening pop-ups after the pop-up
    cap three times in thirty seconds, has its page contact fifteen
    different hosts in ten seconds, or pins the page's process above 60% of
    a CPU core for three five-second samples running while nothing is
    clicked or typed. It only clears and tells you; the page stays open. An
    allowed site is exempt, same as the leaving-a-site clear above.
  - A page cannot hold you: its request to stay (`beforeunload`) is always
    ignored, and a page that does not answer within 2 seconds when you leave
    it (stuck in a print dialog, for example) has its process ended and the
    navigation goes on.
  - The clipboard is off until you turn it on (0.10.0; a deliberate gate since
    0.25.0, `src/gate.js`, an exact copy of Null Downloader's, like `Gate.kt`
    on Mobile). `src/noclip.js`, a frame preload on the page session
    (`nodeIntegrationInSubFrames` so it runs in every frame), always locks
    `execCommand` copy/cut/paste and the Clipboard API (`navigator.clipboard`
    stays refused even when the clipboard is on), and drops the
    copy/cut/paste events unless the gate is on and the event is a real user
    one (`isTrusted`; it asks the main process with `nb-clip-armed`). The ⋮
    menu's **Clipboard** button turns it on: copy or cut, then paste; it turns
    itself off after the paste, after a minute, when tapped again or on ✕, and
    the clipboard is cleared each time it turns off. `clipKey` drops
    Ctrl+C/X/V, Ctrl+Insert, Shift+Insert and Shift+Delete in pages, allowed
    pop-ups and the toolbar only while it is off; the toolbar also always drops
    drop and middle-click. There is no page context menu and no Copy entry;
    the only right-click menu is the browser's own tab menu (below).
  - **Links gate (0.25.0, `src/gate.js`, like `Gate.kt` on Mobile).** A link
    the page follows, a script's jump (`will-navigate`) and a link that opens a
    new window do nothing and say so, until the ⋮ menu's **Links** is on. It
    turns off after one link (on a link to another site, when you answer
    **Go**; **Stay** keeps it on), after a minute, when tapped again or on ✕.
    Free: typed addresses, back, forward, reload, bookmarks, redirects, `#anchor`
    jumps, and the right-click menu's own entries (open in a tab, send to Null
    Downloader). The menu buttons need a real click (`isTrusted`). A line under
    the toolbar says what is on; its **Turn off** button ends both.
  - Slow line (0.11.0, `src/slow.js`, `src/vieworder.js`): Slow
    (Auto/On/Off, starts Off since 0.25.0), Images (On/Off, starts On),
    Save-Data and Read ahead (both off by default), now flat toggles in the ⋮
    menu like Mobile's (the **Line** bar is gone); nothing is saved. In slow mode image requests are
    held and fetched one at a time by the main process (`net.request`, with
    range resume) in viewing order from the frame preload's position report,
    then served from memory on the `nbimg:` scheme (added to each page's
    `img-src`); fonts, pings, prefetch and media preload are skipped.
  - Minimal info, never faked (0.12.0): the user agent is plain Chromium
    with the short version (`chromiumUserAgent`); one language
    (`firstLanguage`); detailed client hints and `Accept-CH`/`Critical-CH`
    dropped; the Referer across sites cut to the origin and dropped from
    https to http (`minimalRequestHeaders`); `src/lessinfo.js` removes
    `navigator.connection`, `deviceMemory`, `hardwareConcurrency` and
    `getBattery` and gives only low-entropy UA data. Screen, time zone and
    fonts are not touched: changing them would be faking.
  - JavaScript JIT off (0.21.1: `--no-opt --no-maglev --no-sparkplug --regexp-interpret-all --wasm-jitless`, not `--jitless`, which removes WebAssembly) and GPU acceleration off (no graphics
    driver caches on disk). The user agent is plain Chromium; nothing else is
    disguised. It is private, not anonymous.
  - The packaged app refuses debugging and certificate switches.
  - **No keyring prompt (0.30.0).** `SWITCHES` carries `password-store=basic`
    (copied exactly into Null Downloader and Null Reader), so Chromium never asks
    the desktop keyring for a password; Null Downloader also answers a server's
    Basic sign-in request with nothing (`req.on('login')`), so the only password
    box is its own **Add sign-in…**, after a 401/403.
- **Windows build (0.26.0, `NullBrowserWin-X.Y.Z.exe`, `npm run dist:win`).**
  A portable exe that follows the AppImage (the owner's rule, 2026-12-05). The
  working folder is in the Windows temp folder **on disk**, not RAM, removed on
  quit by a hidden PowerShell (`rammaidAfterExit`); `USERPROFILE`, `APPDATA`,
  `LOCALAPPDATA`, `TEMP` and `TMP` are pointed into it and the real values kept
  for a restart (`winOriginals`). **Add to menu** (`src/winlauncher.js`) copies
  the exe to `%LOCALAPPDATA%\Programs\Null Browser\`, makes a Start menu and a
  Desktop shortcut and registers `nullbrowser:` with
  `app.setAsDefaultProtocolClient`; no `child_process`. **Hand-off on Windows
  (0.27.0, `src/handoff.js`):** Null Downloader's named pipe
  `\\.\pipe\null-downloader-<16 hex of SHA-256 of the user name>`; the browser
  reads the token in `%TEMP%\null-downloader-u\hand.token` (the real `%TEMP%`
  from before the redirect), sends a `hello` nonce, checks the HMAC proof, and
  only then sends the link (and a sign-in) with the token. Not yet checked on
  a real Windows machine beyond CI.
- **Look.** The toolbar and its pages use the shared Node Control look: the
  Readex Pro files in `nullbrowser/ui/fonts/` (the same woff2 data the tools
  embed) and the shared variables in `nullbrowser/ui/style.css`, which
  `ci/check_repo.py` checks as it does the desktop app's.
- **Version** is `version` in `nullbrowser/package.json` (`X.Y.Z`); any change
  under `nullbrowser/` raises it and adds an entry at the top of
  `changelogs/nullbrowser.md` with its "Current version" line updated
  (`ci/check_repo.py` checks this). No comments in its `.js`, `.css` or `.html`
  files; no runtime libraries (only `electron`, `electron-builder` and
  `@electron/fuses` as dev dependencies).
- **Electron:** the newest supported release that passes the Debian check (44.x
  today, like the desktop app). It reaches any website, so every Electron
  security release means a rebuild.
- **Run before pushing:** `npm test`, `xvfb-run -a npm run smoke` and, after
  `npm run dist`, `xvfb-run -a npm run check-package` in `nullbrowser/`, plus
  `python3 ci/check_repo.py --base origin/main`. The `nullbrowser` workflow
  builds and tests every change and, on `main`, publishes the AppImage as a
  pre-release `nullbrowser-vX.Y.Z` (unsigned).
- **After a Null Browser build is merged, post its AppImage link** (check the
  release exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nullbrowser-vX.Y.Z/NullBrowser-X.Y.Z.AppImage`
- **Bookmarks.** The ⋮ menu's **Bookmarks** (since 0.28.0; it was a star button) opens a panel of bookmarks, with **Import…**
  for a bookmarks export (the `.html` file Chrome, Firefox, Edge and Safari
  write, in the Netscape bookmark format). Only `http://` and `https://`
  links are read in; everything else in the file is skipped. The imported
  list lives only in memory, capped at 500, and is gone once Null Browser
  closes; nothing is written to disk.
- **Faster JavaScript.** The ⋮ menu's **JIT: Off**/**JIT: On** asks
  first, then restarts Null Browser as a whole new process with the JIT
  compiler on or off for that run only; nothing is written to disk to
  remember the choice, so the next start is JIT off again.
- **Packaged (0.5.0).** `npm run dist` builds a Linux AppImage
  (`electron-builder`, normal compression, the same fuses as the desktop app).
  `build/afterPack.js` renames the real binary to `nullbrowser-bin` and puts a
  shell launcher in its place (`nullbrowser`): the launcher picks a RAM
  folder, creates it with the same layout `ram.js` would, and sets `HOME`,
  `XDG_*` and `TMPDIR` to point into it **before** the real binary (and so
  Chromium) ever starts, closing the font-index gap a source run still has.
  `main.js` adopts that folder (`NULLBROWSER_PRELAUNCH_DIR`) instead of
  making its own. `check-package` (`test/package.js`) builds on the desktop
  app's packaged checks (fuses, the asar file list, refused debugging
  switches, no listening port) and adds its own: the real home folder stays
  empty from the very first start, with no warm-up needed, and the RAM
  folder the launcher made is removed on quit like any other. The icon is
  `nullbrowser/build/icon.png` (512 px) and `nullbrowser/ui/icon.png`
  (256 px). Not on the stable/testing channels, like the desktop app.
- **Naming: litterbug and rammaid.** A function whose job is to take
  something in and let nothing come back out of it (a pop-up window that
  fetches nothing and is destroyed, a request cancelled with no response) is
  named `litterbug*` (`litterbugSink`, `litterbugClose`,
  `litterbugRequest`, `litterbugIds`, `LITTERBUG_MS`, `MAX_LITTERBUGS`,
  `LITTERBUG_OPTIONS`). A function whose job is to remove files from the RAM
  folder is named `rammaid*` (`rammaidRemove`, `rammaidSweep`,
  `rammaidAfterExit`, `rammaidFile` for one downloaded file, and the
  top-level `rammaid()` that runs them at quit).
  Keep using these names for anything new of the same kind, in `nullbrowser/`
  only; nothing in `desktop/` is renamed.

## Null Downloader (`nulldownloader/`)

- **Null Downloader** (named Desktop Downloader until 0.7.0) is a separate
  download manager in `nulldownloader/`, an Electron app in JavaScript, independent
  of Null Browser (nothing shared at run time). Linux AppImage and, since 0.17.0,
  a Windows portable exe (see below). Not on the stable/testing channels.
- **Naming (0.8.0).** Renamed throughout: folder `nulldownloader/`,
  `changelogs/nulldownloader.md`, workflow and tags `nulldownloader-vX.Y.Z`,
  package `null-downloader`, app id `io.github.kd8pgk.nulldownloader`,
  executable, `.desktop` file, icon and window class `nulldownloader`, installed
  copy `~/.local/share/null-downloader/`, RAM folder `null-downloader-<uid>`,
  data folder `~/.config/Null Downloader/`, scheme `nulldl:`. Kept for old
  installs: the first start renames the old data and RAM folders
  (`moveLegacyDir` in `src/ram.js`, never over an existing folder), `dsdl:` stays
  accepted and registered, **Add to menu** removes the old `desktopdownloader`
  entries, and Null Browser 0.24.0 tries the old socket after the new one. The
  old names are `LEGACY_*` in `src/ram.js` and `src/launcher.js`.
- **One file at a time**, in the order of the queue (`src/queue.js`). Files are
  fetched by `src/fetch.js` straight into a file (never held in memory), resumed
  with `Range` + `If-Range`, retried without giving up while the line is down,
  and fetched in 256 KB pieces on a slow line.
- **RAM folder and quarantine.** Partial files (`dlq/`) and finished files
  (`quarantine/`) live in a fixed per-user RAM folder,
  `/dev/shm/null-downloader-<uid>/` (0700, never a link or another user's
  folder; `src/ram.js`). Every file is checked there (`src/quarantine.js`) and
  reaches the chosen folder only when the user presses Release
  (`src/release.js`: hash checked before and after, no overwrite, never
  executable). Any file type is allowed: a program needs a second click, a file
  whose first bytes do not match its name is held and needs a second click.
- **Kept across restarts (0.2.0, `src/store.js`).** The queue is saved in
  `queue.json` in the data folder (0600, atomic, at most every 2 s and on quit)
  and cleaned like new input when read back; a damaged file is set aside. No
  sign-in, cookie or header is ever written there. The RAM folder is kept on quit
  while it holds partial or checked files and removed once nothing waits in it;
  after a reboot the lost files start again. A file too big for RAM stops as
  **needs room**; **Stage on disk** continues it in
  `~/.config/Null Downloader/staging/` (0700), with the same quarantine.
- **Page links and sign-in (0.3.0, `src/page.js`).** An HTML answer is read
  as text (never run) and its file links listed; what is queued comes only from
  that stored list, never from a string the window sends. A 401/403 file offers
  **Open in browser** (`shell.openExternal`, http/https only), a greyed **Open
  in Null Browser**, and **Add sign-in…**: a Cookie or Authorization value held
  in memory only (`secrets` in `src/main.js`), never in `queue.json`, sent only
  to the link's own origin (a redirect to another origin is re-requested without
  it) and dropped when the file is done or the app closes.
- **Null Browser hand-off (0.5.0, `src/handoff.js`).** A Unix socket
  `hand.sock` in the fixed RAM folder (socket 0600) takes one JSON line per
  connection from Null Browser; links wait in the **Add to queue?** card and a
  cookie that came with one becomes that file's in-memory sign-in on **Add**.
  The window never sees the cookie. **Open in Null Browser** is on once
  `x-scheme-handler/nullbrowser` is registered. It is not a network port.
- **Flags, Links gate, clipboard wipe (0.16.0, `src/offenders.js`,
  `src/gate.js`).** `hand.sock` also answers `{"v":1,"op":"flags"}` with
  `{"ok":true,"hosts":[...]}`: the hosts that sent disguised files (two held
  files named like one thing and another, from one host, in two minutes), host
  names only, given once and forgotten (Null Browser 0.25.0 asks when its window
  gets focus and clears those sites). **Open in browser** and **Open in Null
  Browser** work only after **Links** is on in the ⋮ menu, and it turns itself
  off after one use or a minute (`gate.js` is an exact copy of Null Browser's).
  A paste into the link box or any sign-in or key field clears the clipboard (Null Reader 0.7.0 does the same for its Pibrary and bookmark fields).
  Line starts Off (Fast).
- **Hand-off and launcher (0.4.0, `src/launcher.js`).** Links come from the
  command line, a second start (`requestSingleInstanceLock` data) or a `nulldl:`
  (or old `dsdl:`)
  link, and always wait in an **Add to queue?** card; nothing from outside is
  queued without the user. **Add to menu** (AppImage only) works like the desktop
  app's launcher, adds `MimeType=x-scheme-handler/nulldl;x-scheme-handler/dsdl;`
  and points both schemes in `~/.config/mimeapps.list` at the app (keeping any
  other handler after it); **Remove from menu** undoes all of it. No
  `child_process`.
- **Podcasts and feeds (0.6.0, `src/feed.js`, `src/feeds.js`).** An RSS or
  Atom answer (5 MB at most, recognised by its root element) lists its
  episodes (newest 500); ticked ones are queued with `fixedName`
  `Show - YYYY-MM-DD - Title.ext`. **Follow** keeps the feed in `feeds.json`
  (0600, atomic; address, title, seen keys, last check, nothing else) and
  queues new episodes at start and every 6 hours, at most 20 per check, only
  when no download is running (**Check now** runs at once). Feeds are read as
  text; entities are never expanded. Legal sources only: no extractor for a
  service whose terms forbid downloading (YouTube and the like), and no DRM.
- **Libraries (0.7.0, `src/gutenberg.js`, `src/librivox.js`, `src/sites.js`).**
  A Project Gutenberg book link is read from its catalogue record only
  (`/ebooks/<n>.rdf`, files on gutenberg.org only); a LibriVox book page is read
  once for its number, then its API (files on archive.org only). Formats are
  offered smallest first; LibriVox chapter by chapter first. Nothing is fetched
  that the user did not pick, there is no Follow or bulk download for Gutenberg
  (its rules ask robots to use mirrors), and after 10 Gutenberg books a run the
  app says so. The ticked credit file is written by the app on release, never
  downloaded. `NOT_ALLOWED` in `src/sites.js` declines services whose terms
  forbid downloading; a new site reader is added only after its terms are
  checked. The readers follow the documented formats and still need checking
  against the live sites (they could not be reached from the build session).
- **GitHub release downloads (0.9.0, `src/github.js`).** `github/owner`,
  `github/owner/repo` or a `https://github.com/owner[/repo]` link is looked up
  through the public API (no sign-in; the owner's own repositories, forks left
  out, 20 most recent) and listed like a page's links: the newest version of
  each app first, then older ones, at most 200, only that repository's own
  release downloads. Manuals (PDF, documents, text, web pages, names with
  manual/guide/handbook/readme) and scripts (`.py`, `.sh`, `.js`, `.ps1` and
  the like) are left out (the owner's choice). Null Downloader Mobile 0.6.0
  has the same (`GitHub.kt`).
- **Open in Null Reader (0.22.0, `src/reader.js`).** A released, clean book or
  document gets this button next to **Open**; it opens `nullreader:<path>` and Null
  Reader asks before it opens it. Off until Null Reader has taken its links (the
  same `schemeHandled` check as **Open in Null Browser**); not behind **Links**
  (it reaches no network).
- **Hidden code and a second opinion (0.10.0, `src/suspect.js`,
  `src/analyze.js`).** On a held file, **Look inside** finds the hidden parts
  (data after a picture's end, a picture's text blocks, web page code, `#!`
  scripts, programs) and extracts their readable text (48 KB at most);
  **Make clean copy** rebuilds a PNG/JPG/GIF/WebP from its own image parts
  without decoding it, re-checks it and adds it ready to release (the original
  stays held); **Analyze…** sends only the extract to Claude (`claude-opus-5-5`,
  fallback on) and/or Gemini, only on **Send**, with keys pasted and held in
  memory only (the owner's choice), answers shown as plain text and not saved.
  GitHub downloads are marked Stable/Testing from the release's pre-release
  flag. Null Downloader Mobile 0.7.0 has the same (`Suspect.kt`, `Analyze.kt`).
- **Copies of Null Browser code stay exact.** The slow-line meter and backoff
  (`src/slow.js`), the refused
  switches and the Downloads lookup (`src/policy.js`) and `ramBase` are copied
  from `nullbrowser/src/`; `JS_COPIES` in `ci/check_repo.py` fails a copy that
  differs. Change the Null Browser original and the copy in the same pull
  request. The `rammaid*`/`litterbug*` names stay in `nullbrowser/` only. The
  quarantine checks (`src/quarantine.js`) are Null Downloader's alone since Null
  Browser stopped downloading (0.25.0); `src/gate.js` is an exact copy of Null
  Browser's (`JS_COPIES`).
- **Windows build (0.17.0, `NullDownloaderWin-X.Y.Z.exe`, `npm run dist:win`).**
  A portable exe that follows the AppImage (the owner's rule, 2026-12-05). The
  fixed folder is `null-downloader-u` in the Windows temp folder **on disk**,
  kept across restarts and possibly reboots (the owner accepted this). Windows
  file names (`safeFileName`), programs by extension (`WIN_PROGRAM_EXTS`), the
  `Zone.Identifier` mark on released files, antivirus retries and a copy where a
  hard link is impossible are Windows-only branches in `src/quarantine.js` and
  `src/release.js`. **Add to menu** (`src/winlauncher.js`) registers `nulldl:`
  and `dsdl:` with `app.setAsDefaultProtocolClient`. **Update Null apps…** offers
  the Windows exes on Windows. **Hand-off on Windows (0.18.0,
  `src/handoff.js`):** a per-user named pipe instead of `hand.sock`, a random
  token in `hand.token` in the fixed folder, a `hello`/HMAC proof before any
  sign-in is sent, and the token in every message. Not yet checked on a real
  Windows machine beyond CI.
- **Plan** (phases): 1 queue, fetch, quarantine (0.1.0); 2 the queue kept across
  restarts and staging on disk when RAM is short (0.2.0); 3 page links and
  sign-in (0.3.0); 4 Add to menu, a link scheme (`dsdl:`, now `nulldl:`) and command-line
  hand-off (0.4.0); 5 the Null Browser hand-off over a socket in the RAM
  folder, with Null Browser 0.22.0 (0.5.0). Media plan (legal sources only):
  A podcasts and RSS (0.6.0); B Project Gutenberg and LibriVox with a ticked
  credit file (0.7.0); B2 Internet Archive, Wikimedia Commons and PeerTube (0.23.0,
  `src/archive.js`, `src/commons.js`, `src/peertube.js`: lending items refused,
  a PeerTube video's `downloadEnabled` respected); C HLS for
  open streams with DRM refused (0.24.0, `src/hls.js`: any `EXT-X-KEY` or
  `EXT-X-SESSION-KEY` other than `METHOD=NONE`, live lists and byte ranges
  refused; parts fetched in order into one file, resumed after the last
  whole part; no remuxing, so a version whose sound is separate is offered
  with its sound as a second choice); D Null Browser offers media from
  allowed sites (Null Browser 0.29.0, `src/media.js`: the ⋮ menu's **Media on
  this page** sends the ticked sound, video and stream links a tab played, as
  plain links; services in `NOT_ALLOWED`, a copy of Null Downloader's, never
  listed).
- **Lockdown**, like the other two apps: sandbox on, no devtools, no Node in
  the page, permissions denied, no navigation, no cookies sent except one the
  user pastes for one file, GPU acceleration
  off, debugging switches refused when packaged, no listening port (only the
  user-only hand-off Unix socket), no updater,
  telemetry or crash reporter.
- **Version** is `version` in `nulldownloader/package.json` (`X.Y.Z`); any change
  under `nulldownloader/` raises it and adds an entry at the top of
  `changelogs/nulldownloader.md` with its "Current version" line updated. No
  comments in its `.js`, `.css` or `.html` files; no runtime libraries (only
  `electron`, `electron-builder` and `@electron/fuses`); Electron 44.x; the
  shared look in `nulldownloader/ui/style.css`.
- **Run before pushing:** `npm test`, `xvfb-run -a npm run smoke` and, after
  `npm run dist`, `xvfb-run -a npm run check-package` in `nulldownloader/`, plus
  `python3 ci/check_repo.py --base origin/main`. The `nulldownloader` workflow
  publishes the AppImage on `main` as a pre-release `nulldownloader-vX.Y.Z`
  (releases up to 0.7.0 are `downloader-vX.Y.Z`, `DesktopDownloader-X.Y.Z.AppImage`).
- **After a build is merged, post its AppImage link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nulldownloader-vX.Y.Z/NullDownloader-X.Y.Z.AppImage`

## Null Reader (`nullreader/`)

- **Null Reader** is a private reader in `nullreader/`, an Electron app in
  JavaScript, separate from the other apps (nothing shared at run time).
  Linux AppImage and, since 0.5.0, a Windows portable exe
  (`NullReaderWin-X.Y.Z.exe`, `npm run dist:win`); the exe follows the AppImage
  (owner's rule, 2026-12-05), and on Windows the working folder is in the temp
  folder on disk, not RAM. Not on the stable/testing channels.
- **Runs in RAM.** Like Null Browser: the packaged launcher (`build/afterPack.js`)
  makes `/dev/shm/null-reader-<uid>-<pid>-<random>` (0700) and points `HOME`,
  `XDG_*` and `TMPDIR` into it before the real binary starts; it is removed on
  quit and swept at the next start (`src/ram.js`). The real home and config
  folders come from `NULLREADER_REAL_HOME` / `NULLREADER_REAL_CONFIG`. The file
  chooser is kept in-process (`xdg-portal-required-version=999`) so its
  recent-files list stays in the RAM folder.
- **Bookmarks are the only thing written** (`src/bookmarks.js`):
  `<config>/null-reader/bookmarks.json`, 0600 in a 0700 folder, atomic, only on
  add, rename or remove. An entry holds the file's base name, its SHA-256, size,
  a character offset, a percent and a label; **never a folder path** (the owner
  chose "leak less"). A moved file is matched again by its hash. No recent files,
  last position or settings are ever saved.
- **Formats.** Text (`src/text.js`) is formatted by default: Readex Pro Light
  (300, `ui/fonts/readex-pro-300*.woff2` from the OFL Readex Pro release, with
  `OFL.txt`), a space between paragraphs, wrapped lines joined, headings, verse
  and breaks recognised; **As written** keeps the lines. Markdown
  (`src/markdown.js`) is built as plain text runs, never HTML. Logs, CSV and code
  stay line for line in the monospace font. Every block carries its offset in
  the text, so a bookmark works in either view.
- **Pibrary (0.2.0, `src/pibrary.js`).** Reads the Books tab (Pibrary 0.18.0)
  and lists PDFs. Only private, 44.x, `.local`-style or plain node addresses;
  the client checks `/api/health` is a Pibrary before it sends the password.
  The address is saved in `bookmarks.json` (`pibrary`); the password and cookie
  live in memory only. Books are fetched into memory. The reading place is synced
  to Pibrary's `/api/positions` (`book:<rel>:<size>`; the owner chose this),
  which Pibrary keeps only for a USB library. Only the main process makes these
  requests, only to the connected origin; the page stays blocked from the
  network. Disconnect forgets the login here and does not call `/api/logout`.
- **E-books (0.3.0).** Own readers, no libraries: `src/zip.js` (in memory,
  capped, encrypted and zip64 refused), `src/xml.js` (tolerant XML/HTML, never
  reads DOCTYPE entities), `src/html.js` (HTML to blocks), `src/ebook.js` (EPUB,
  FB2, ODT, DOCX, CBZ), `src/rtf.js`, `src/mobi.js` (PalmDOC and HUFF/CDIC),
  `src/formats.js` (sniffs and dispatches), `src/blocks.js` (blocks, offsets into
  a plain text, pictures as checked `data:` URIs). DRM is refused, never removed.
  `test/bookmaker.js` builds the fixture books.
- **Contents and Find (0.9.0, `ui/outline.js`).** The ⋮ menu's **Contents** (Ctrl+T)
  lists the headings of what is on screen (a PDF in Pages: pdf.js's own outline);
  **Find** (Ctrl+F) lists up to 200 matches of two letters or more (a PDF in Pages:
  its text read page by page). Run in the page, kept nowhere: no search history,
  no index. Null Reader Mobile 0.11.0 has the same (`Outline.kt`) except in
  Pages, where `PdfRenderer` gives neither, so it says to use Reflow.
- **Plan:** 1 text, Markdown, bookmarks, RAM (0.1.0); 1b Pibrary (0.2.0); 2 its own readers for
  EPUB, FictionBook, ODT, DOCX, RTF, MOBI and CBZ (0.3.0); 3 PDF
  with **pdf.js bundled** (0.4.0; the owner approved this one library, vendored,
  used only by Null Reader, with a Reflow mode in Readex Pro). No DjVu, CBR or
  CB7; DRM is refused.
- **PDF (0.4.0).** pdf.js 6.5.438 in `ui/vendor/pdfjs/`, pinned by
  `MANIFEST.json` (SHA-256 of every file, checked by `test/pdf.test.js`); to
  update it, replace the files from the npm package and rewrite the manifest in
  the same pull request. No QuickJS, sandbox or plain-JS fallbacks. It runs in
  the page with `isEvalSupported: false`, `enableXfa: false`, no annotation
  layer and no PDF scripts; its fonts, CMaps and wasm come from the main process
  (`pdf-asset`, file names only, three folders), never by fetch, so the page
  policy has no `connect-src`. Reflow is `ui/reflow.js` (also loaded by the unit
  tests). PDF places are page-based (`PDF_UNIT` 10000 per page); a Pibrary PDF's
  place uses the key `book:@pdf/<rel>:<size>`.
- **Add to menu and `nullreader:` links (0.8.0, `src/launcher.js`,
  `src/winlauncher.js`, `src/offer.js`).** Same as the other apps' launcher
  (AppImage or portable exe only, nothing written until the button is pressed):
  the copy, the menu entry, the icon, the Desktop entry and `nullreader:` in
  `~/.config/mimeapps.list` (Windows `setAsDefaultProtocolClient`). The entry lists
  the book types for **Open with** and **takes no file type as default**. A
  `nullreader:` link carries one absolute path and only shows **Open / Ignore**;
  network paths are refused and the page sees only the file name. A written
  exception to "bookmarks are the only thing written", after a click.
- **Lockdown**, like the other apps: every page request cancelled (only
  `file:` loads; the main process talks only to the connected Pibrary), sandbox on, no Node in the page, no devtools, permissions
  denied, no navigation or new windows, GPU acceleration off, debugging
  switches refused when packaged, no updater, telemetry, crash reporter or log.
- **Copies:** `DISABLED_FEATURES`, `SWITCHES`, `UNSAFE_SWITCHES`,
  `unsafeSwitches`, `ramBase`, `ownerTag`, `prelaunchDir` and `alive` are exact
  copies from `nullbrowser/src/`, and so are `desktopDirFrom`, `execQuote`, `readText`
  and `writeAtomic` in `src/launcher.js`, and `removeRamDir` from `nulldownloader/src/`
  (`JS_COPIES`). The `rammaid*` names stay in `nullbrowser/` only.
- **Version** is `version` in `nullreader/package.json` (`X.Y.Z`); any change
  under `nullreader/` raises it and adds an entry at the top of
  `changelogs/nullreader.md` with its "Current version" line updated. No
  comments in its `.js`, `.css` or `.html` files; no runtime libraries (only
  `electron`, `electron-builder` and `@electron/fuses`) except the vendored
  pdf.js; Electron
  44.x; the shared look in `nullreader/ui/style.css`.
- **Run before pushing:** `npm test`, `xvfb-run -a npm run smoke` and, after
  `npm run dist`, `xvfb-run -a npm run check-package` in `nullreader/`, plus
  `python3 ci/check_repo.py --base origin/main`. The `nullreader` workflow
  publishes the AppImage on `main` as a pre-release `nullreader-vX.Y.Z`.
- **After a build is merged, post its AppImage link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nullreader-vX.Y.Z/NullReader-X.Y.Z.AppImage`

## Attack lab (`attacklab/`)

- **A test server that attacks the two Null Browsers with harmless
  stand-ins**, never real malware: files with the wrong magic bytes (an `MZ`
  or ELF header, a shell script, HTML, the EICAR test string) dressed as PDFs,
  songs and videos, a polyglot PDF, a `../` file name, oversize and endless
  files, redirect loops, a self-signed https port, pop-up floods, permission
  grabs, dangerous link schemes, a ClickFix copy trick, a fake lock screen,
  alert loops, a memory bomb, a CPU busy loop, storage that tries to
  survive a restart, a "Leave site?" trap, a print-dialog loop and files a
  page builds itself. The server decides each verdict from what reaches it
  (`/results`); tests it cannot see from its side are marked by hand or by
  the runner.
- **slowlab** (`attacklab/slowlab.js`, `--rate` KB/s, default 5 for 56k):
  a throttled comic page, a cut-off panel, scrolling, fonts and prefetch,
  text only and read-ahead; `node attacklab/run-slow.js` runs it against the
  desktop build.
- **fplab** (`attacklab/fplab.js`): open `/t/fingerprint` over the lab's
  https port; it records the headers and script values that reach it and
  fails on anything beyond the minimum. `node attacklab/run-fp.js` runs it
  against the desktop build.
- `node attacklab/server.js --port 8088 --host 0.0.0.0` serves it to a phone
  on the same network (Null Browser Mobile); `node attacklab/run-desktop.js`
  drives the desktop Null Browser from source with Playwright and prints the
  verdicts. Node built-ins only, no comments, like the apps. Not run in CI
  yet.

## Null Browser Mobile (`nullbrowser-android/`)

- **Null Browser Mobile** is a separate, scoped-down Android sibling of Null
  Browser, in its own top-level folder (not inside `android/`, which is Node
  Talker Mobile's), built on Android's `WebView` rather than embedding
  Chromium directly the way the desktop build does. It is a deliberately
  smaller promise, stated plainly rather than claimed as parity: it keeps
  what an app can control through WebView's own APIs, and drops what it
  can't, instead of reaching for an unsupported workaround.
  - **Layout (0.12.0, 0.13.0, `Chrome.kt`).** All three Android apps share one
    top: a title line (name and small version, nothing else), an input row, and
    a right-justified **⋮** menu that is a layer over the page (it never moves
    it), opened and closed by tapping ⋮, with toggles that keep it open.
    `Chrome.kt` is an exact copy in the three apps (`KT_COPIES`). Slow starts
    Off and Images On; Null Downloader Mobile's Line starts Off.
  - **Send from the page (0.15.0).** Press and hold on an image or link offers
    **Send to Null Downloader** (`holdOnPage` in `BrowserActivity.kt`, via
    `HandOff.send`); it is the only page menu, with no Copy.
  - **Deliberate action (0.14.0, `Gate.kt`, `NoClip.kt`).** The clipboard and
    links are off until the user turns them on from the menu, and each turns
    itself off after one use (the clipboard after the paste; a link after one is
    followed, a **Stay** answer keeps it on) or after 60 s, and on ✕. Free:
    typed addresses, back, forward, reload, bookmarks, redirects and `#anchor`
    jumps. `navigator.clipboard` stays refused even while the clipboard is on.
    The menu ignores touches while another window covers it, and the two
    switches need a real touch (not an accessibility click) unless TalkBack
    touch exploration is on (0.18.0). Null Downloader Mobile gates **Open in
    browser** the same way; Null Reader
    Mobile has no tappable links. New features that reach out on a tap follow
    this policy.
  - **Clipboard cleared after every use (all Null apps).** Null Browser Mobile
    clears it when the clipboard switch turns off; Null Downloader Mobile and
    Null Reader Mobile clear it after any paste into their own fields
    (`WipeEditText` in `ClipWipe.kt`, an exact copy in the two apps); Null
    Downloader's **Copy extract** clears its text after 60 s.
  - One screen, one `WebView`: an address bar, back/forward/reload, a blank
    start page, no tabs, no history, no saved settings. Everything (cookies,
    storage, cache, the private downloads folder) is cleared when the app
    closes (`BrowserActivity.onDestroy`).
  - Third-party cookies dropped (`CookieManager.setAcceptThirdPartyCookies`).
    Every permission request (camera, microphone, location and the rest) is
    denied without asking.
  - The clipboard is off (0.3.0, `NoClip.kt`): no copy/paste menu in the
    page (`NoClipWebView`) or the address bar (`NoClipEditText`), clipboard
    keys and the keyboard's cut/copy/paste commands dropped, the same page
    script injected on page start and finish, and anything that still lands
    on the clipboard while the app is in front is cleared. A keyboard app's
    own clipboard history cannot be told apart from typing.
  - Slow line (0.4.0, `Slow.kt`, `SlowLine.kt`): the same **Line** row as
    the desktop build. In slow mode `blockNetworkImage` holds the page's
    pictures; the app fetches them itself in viewing order (layout read with
    `evaluateJavascript`), with range resume, and puts each in place as a
    `data:` image; the block lifts when the queue is done. Fonts, prefetch and
    pings are answered empty from `shouldInterceptRequest`.
  - Minimal info (0.5.0, `LessInfo.kt`): the user agent drops the phone's
    model and build and shortens the Chrome version; the same page script
    as the desktop build removes the line, memory, core and battery
    readouts. Languages, Referer and hint headers cannot be set in WebView
    without AndroidX.
  - The ✕ button (0.6.0, `wipeAll` in `BrowserActivity.kt`) clears the
    run the way the desktop one does, and keeps `quarantine/`, which closing
    the app still clears.
  - One written exception (0.6.0): the **Screenshot** button writes a PDF to
    Downloads, and only when you press Save. It is made in `quarantine/`
    inside the app's cache and checked first (`ShotCheck.kt`: `%PDF-`/`%%EOF`,
    a page, a size limit, the recorded hash). Android 8 and 9 use the old
    storage permission (`maxSdkVersion="28"`) for this only.
  - https tried first; a certificate error is refused outright, with no
    trust-for-session yet. The app downloads nothing itself (0.16.0): a
    page's file or a pressed-and-held link or image is sent to Null Downloader
    Mobile, which opens if it is not running and asks before it downloads
    anything. A script pop-up without a real tap on the
    page is refused outright, with a notice; a tapped link that would open a
    new window loads in the same page instead.
  - **Pop-ups and block list (0.7.0, `BlockList.kt`, `PopGuard.kt`,
    `PopSheet.kt`, `PopScripts.kt`).** The same idea as the desktop block list
    (in memory for one run; host rules in `shouldInterceptRequest`, the
    new-window handler and the jump check; element rules as injected CSS),
    plus a log of where pop-ups pointed. A pop-up without a tap is taken into
    a script-less temporary window that loads nothing, its address recorded,
    and destroyed after 3 s (at most 3). The in-page scripts are generated
    from the desktop `src/popups.js`; what a page reports is untrusted and
    cleaned by `PopItems`. The **Line** button is now **Tools**.
  - **View (0.8.0, `ViewTier.kt`, `HtmlScan.kt`, `Gallery.kt`,
    `ViewGuard.kt`).** Full page at each start with no question (0.13.0); five
    levels set by four tiered boxes as on desktop, from the menu. Below the full page the page's scripts never run:
    in the picture levels `shouldInterceptRequest` answers the page's own
    address with a gallery built from HTML the app fetched itself and read with
    its own scanner (no computed styles, so no CSS backgrounds), under a strict
    policy header; pictures come from the app's fetcher on the fake host
    `nbpic.invalid` (no cookies, first-bytes check, size caps). The layout level
    turns JavaScript off in the page view.
  - **No downloads here (0.16.0).** The Downloads sheet, list, probes, checks
    and queue (0.9.0 to 0.15.0: `DlChecks.kt`, `DlList.kt`, `DlGuard.kt`,
    `DlSheet.kt`, `DlScripts.kt`) and the PDF/audio/video "Open?" flow
    (`Sniff.kt`, `DownloadProvider.kt`) were removed. A file the page offers
    asks **Send** (to Null Downloader), the menu has **Send page to Null
    Downloader**, and pressing and holding an image or link offers it
    (`HandOff.kt`). The screenshot is still saved to Downloads, after the Save
    question.
  - **What WebView does not give an app a supported way to control, and so
    is not attempted:** disabling the JIT compiler, passing Chromium
    command-line switches (closing the ones the desktop build closes, such
    as the DNS-over-HTTPS probe or the spell-check dictionary fetch), or
    reading a separately sandboxed renderer process's own CPU usage (the
    watchdog's CPU-while-idle signal). The desktop build's RAM-folder
    machinery (the packaged launcher, `rammaid*`) does not apply either:
    every Android app already gets its own OS-sandboxed private storage, so
    there is no shared `$HOME` for it to leak into in the first place.
  - **Leave prompt, per-site clear, watchdog, Allow this site and bookmarks
    (0.10.0, `Watchdog.kt`, `SiteKeeper.kt`, `Bookmarks.kt`,
    `BookmarkSheet.kt`).** Cross-site taps and page jumps ask **Go / Stay**; the
    site being left has its cookies and stored data cleared (not the cache, which
    WebView cannot scope), unless allowed; the watchdog keeps two of the
    desktop signals (the pop-up cap, request fan-out); the disguised-files
    signal now comes from Null Downloader Mobile (0.17.0, `Flags.kt`: the
    browser asks for the flagged sites when it comes to the front and clears
    them) and
    clears the site; bookmarks are imported from a browser export and kept in
    memory only. The crash and idle-CPU signals are not here (a crash recreates
    the screen and clears everything; WebView cannot report the page process's
    CPU).
- **Hand-off to Null Downloader Mobile (0.11.0, `HandOff.kt`).** The
  menu's **Send page**, a page's offered file (after a **Send** question) and a
  press-and-hold on an image or link send plain links as an explicit
  `ACTION_SEND` to `io.github.kd8pgk.nulldownloader` (`<queries>` in the
  manifest): plain http/https links only, no password, at most 50. **Send with
  *host* sign-in…** (press and hold, after a question) adds that site's cookies,
  only when Null Downloader's signing certificate matches (`Signer.kt`,
  shared with Null Downloader Mobile), to its `HandOffActivity` with
  `startActivityForResult`, which checks the sender's key in turn. The keys
  are the public test keys in the repository; the owner chose to allow it.
- **No libraries beyond the Kotlin standard library** (and JUnit for tests),
  like Node Talker Mobile.
- **Version** is `appVersion` (`X.Y.Z`) in
  `nullbrowser-android/app/build.gradle.kts`; any change under
  `nullbrowser-android/` raises it and adds an entry at the top of
  `changelogs/nullbrowser_android.md` with its "Current version" line updated
  (`ci/check_repo.py` checks this, the same `check_android_app` helper Node
  Talker Mobile uses). No comments in its Kotlin or Gradle files, like Node
  Talker Mobile.
- **Package name** `io.github.kd8pgk.nullbrowser`; its own `debug.keystore`
  (not shared with Node Talker Mobile's), committed the same way, so test
  builds install over each other but never over Node Talker Mobile.
- The `nullbrowser-android` workflow builds, tests and lints every change
  and, on `main`, publishes the APK as a pre-release
  `nullbrowser-android-vX.Y.Z` (not on the stable/testing channels, like the
  other apps in this section).
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nullbrowser-android-vX.Y.Z/NullBrowserMobile-X.Y.Z.apk`

## Null Downloader Mobile (`nulldownloader-android/`)

- **Null Downloader Mobile** is the Android sibling of Null Downloader, in its
  own top-level folder, Kotlin/Gradle like Null Browser Mobile. Package
  `io.github.kd8pgk.nulldownloader` (never changes), its own
  `app/debug.keystore` (committed, not shared with the other apps). Not on the
  stable/testing channels.
- **One file at a time** from a queue (`DownloadQueue.kt`), fetched by
  `Fetcher.kt` straight into a file, resumed with `Range` + `If-Range`, at most
  5 redirects (never https to http), retried with backoff, 256 KB pieces on a
  slow line. **Wi-Fi only** is on by default (`NetWatch.kt` sets the queue's
  hold). Shared and `nulldl:`/`dsdl:` links always wait in an **Add to queue?**
  card. `Links.notAllowed` declines the same services as desktop.
- **Quarantine** in the app's private `noBackupFilesDir/work/{dlq,quarantine}`
  (`Downloader.kt`, `Verdict.kt`); **Release** copies to Downloads (MediaStore
  with `IS_PENDING` on 10+, the storage permission on 8 and 9) with the hash
  checked before and after (`Saver.kt`). A program or a held file needs a
  second tap; **Open** only for a clean file; the app never asks for
  `REQUEST_INSTALL_PACKAGES`.
- **Background:** a user-initiated data transfer job on Android 14+
  (`DownloadJobService`), a `dataSync` foreground service before
  (`DownloadService`), both driven by `KeepAlive.kt` with the progress
  notification in `Notes.kt`. While attached, `Hold.kt` keeps a leased partial
  wake lock and Wi-Fi lock (0.22.0) so a transfer survives screen off. Desktop
  (0.15.0) holds `powerSaveBlocker` `prevent-app-suspension` while anything is
  waiting, fetching or checking.
- **Kept across restarts (0.2.0, `Store.kt`).** `queue.json` in
  `noBackupFilesDir`, atomic, at most every 2 s and when the app leaves the
  screen; read back through the same checks as new input (`QueueStore.decode`),
  a damaged file set aside as `queue.json.damaged`. No sign-in, cookie or
  header is ever written there. At start `Downloader.reconcile` resumes partial
  files, keeps checked ones and removes files no download owns.
- **Page links and sign-in (0.3.0, `Page.kt`).** An HTML answer (2 MB at
  most) is read as text, never run, and its file links listed; what is queued
  comes only from that stored list. A 401/403 file offers **Add sign-in…**:
  a Cookie or Authorization value held in memory only (`Signins`), never in
  `queue.json`, sent only to the link's own origin, forgotten when the file is
  done, refused, or the app closes; the dialog is `FLAG_SECURE`.
- **Podcasts and feeds (0.5.0, `Feed.kt`, `Feeds.kt`, `FeedWatch.kt`).** An
  RSS or Atom answer (5 MB at most) lists its episodes (newest 500); picked
  ones are queued with `fixedName` `Show - YYYY-MM-DD - Title.ext`. **Follow**
  keeps the feed in `feeds.json` (address, title, seen keys, last check, note;
  nothing else) and queues new episodes at start, every 6 hours while running
  and from a periodic `FeedJobService` on Wi-Fi, at most 20 per check. Feeds are
  read as text; entities are never expanded. Legal sources only, as on desktop.
- **GitHub release downloads (0.6.0, `GitHub.kt`).** The same as Null
  Downloader 0.9.0: `github/owner` lists the owner's release downloads, manuals
  and scripts left out.
- **Hidden code (0.7.0, `Suspect.kt`, `Analyze.kt`).** As Null Downloader
  0.10.0: Look inside, Make clean copy, and Analyze… with Claude or Gemini
  (keys in memory only, dialogs `FLAG_SECURE`). Since 0.13.0 Look inside and
  Make clean copy also cover MP3, WAV, WebM and MP4 (64 MB at most): only the
  audio frames, the WAV `fmt `/`data`/`fact` blocks, WebM Info/Tracks/Clusters
  and MP4 `ftyp`/`moov`/`mdat`/fragment boxes are kept (MP4 removed boxes become
  same-size `free` boxes); the desktop app has the same since 0.11.0 (`src/suspect.js`).
- **Update Null apps (0.18.0, `GitHub.lookupUpdate`).** The ⋮ menu's **Update
  Null apps…** asks for **Android**, **Desktop** or **Windows** (desktop 0.21.0,
  Mobile 0.24.0; a Windows exe leaves the Windows entry out, since Desktop already is
  it) and queues a lookup of the
  exact link `https://github.com/kd8pgk/ASL-DVS?update=android|desktop|windows`; the
  answer is the newest testing (pre-release) APK of each Null Android app or
  AppImage of each Null desktop app (`UPDATE_ANDROID`, `UPDATE_DESKTOP`; add a
  new Null app there), listed in the usual page picker. Nothing downloads until
  ticked; nothing is installed by the app. **Only newer builds are offered**
  (Mobile 0.21.0, desktop 0.14.0): Android reads each Null app's installed
  `versionName` through `PackageManager` (`<queries>` in the manifest lists the
  four package names; add a new Null app there too, `UPDATE_PACKAGES`) and
  skips a current one, showing "installed X" / "not installed" on the rest;
  desktop knows only its own version (`app.getVersion()`), the other AppImages
  cannot be queried. All current: "Everything installed is up to date".
- **Expected digest (0.19.0, `Expect.kt`).** `Item.expect` is a SHA-256 the
  publisher gave: GitHub's per-file `digest` (`GitHubAsset.digest`, carried by
  `PageFile.digest` into `Engine.pick`) or one pasted with **Verify SHA-256…**
  (`Engine.verify`, which re-checks the held file first). A match keeps the
  verdict and says so in the reason; a mismatch makes the file `held`. A file
  with no expected digest is unchanged (the app's own hash only proves the copy
  was not damaged). `expect` is kept in `queue.json`; it is public, not a secret.
- **Desktop top (Null Downloader 0.13.0, Null Reader 0.4.3, Null Browser 0.24.3; Null Browser's menu since 0.28.0).** The three desktop apps use the Android top: a title line (name and small version from `app.getVersion()`), an input row and a right-justified **⋮** menu (`#menubtn`, `#menu`) that holds the rest; the smoke tests open it with `openMenu`. Null Browser's toolbar is 74 px (`TOOLBAR` in `src/main.js` and the `74` in `ui/style.css` and `ui/app.js` go together). Null Browser's **✕** (clear everything) sits at the end of the address field in the input row, never in the menu, so it is always reachable; its menu holds Slow, Images, Save-Data, Read ahead, Screenshot, Screenshot includes toolbar, Bookmarks, Send page, Media on this page, View, Pop-ups, Clipboard, Links, RAM folder, Add to menu and JIT; there is no Home button.
- **Desktop works like Mobile (Null Downloader 0.19.0, Null Reader 0.6.0, Null Browser 0.28.0).** The owner prefers the phone apps' workflow: the desktop apps follow it as closely as a desktop allows. `ui/chrome.js` and `ui/chrome.css` (the desktop `Chrome.kt`) build the **⋮** menu from a list of items (switches that change with each click, not drop-downs; `keep` stays open, `deliberate` needs a real click) and the pop-up boxes (`box`, `confirm`, `ticks`, `choose`, `field`). Pickers, sign-in, verify, analyze and confirmations are boxes, never forms that open inside a row. Null Downloader is the reference; the other two keep exact copies (`FILE_COPIES`). Desktop-only features stay (tabs, Pibrary, Save to, Show in folder, Add to menu, JIT).
- **Release all / Remove all (0.20.0, desktop 0.12.0).** Release all saves only ready files with a clean verdict, in queue order; anything with a warning stays held. Remove all cancels and removes every item in queue order (a confirm first) and never touches files already released.
- **Desktop catch-up (Null Downloader 0.11.0).** The desktop app has the same
  expected-digest check (`src/expect.js`), **Update Null apps…**
  (`GH.updatePlatform`, `lookupUpdate` in `src/main.js`), **Copy extract**
  (main-process clipboard write, cleared after 60 s), waiting links kept in
  `queue.json` (no sign-in) and the quiet hand-off. Change one side and the
  other in the same pull request.
- **Disguised files (0.11.0, `Offenders.kt`, `FlagsProvider.kt`; desktop 0.16.0, `src/offenders.js`, the `flags` request on `hand.sock`).** Two held
  files in two minutes that are named like one thing and are another, from one
  host, flag that host: a notice here, and Null Browser Mobile (which asks the
  provider `io.github.kd8pgk.nulldownloader.flags` when it comes to the front)
  clears that site's cookies and storage. The provider answers only a caller
  that is `io.github.kd8pgk.nullbrowser` signed with its expected key, returns
  host names only, and forgets them once read. Held in memory only.
- **Copies:** `Slow.kt`, `MiniJson.kt`, `Signer.kt`, `Gate.kt`, `Chrome.kt` and `Bytes.kt` are exact copies of
  Null Browser Mobile's apart from the package line (`KT_COPIES` in
  `ci/check_repo.py`). Change both in the same pull request. `SafeFile.kt`,
  `ClipWipe.kt`, `Bytes.kt` and `ClosedProvider.kt` are exact copies of Null
  Reader Mobile's (and `ClosedProvider.kt` of Null Reader Reflow's) too.
- **No repeated code between the Null Android apps.** A helper two or more of
  them need (byte readers, SHA-256, atomic file writes, a closed content
  provider, dialog text and button helpers, `dp`) lives once as an exact copy
  listed in `KT_COPIES`, never as a private copy in each file. Run
  `python3 ci/check_repo.py --base origin/main` and look for the same function
  in two apps before adding a helper.
- **Links waiting in the Add to queue? card** are kept in `pending.txt`
  (`Pending.kt`, no sign-in) so a process kill does not lose them.
- **Plan:** 1 queue, fetch, quarantine, release, Wi-Fi only, background
  (0.1.0); 2 the queue kept across restarts (0.2.0); 3 page links and a pasted
  sign-in (in memory only) (0.3.0); 4 hand-off from Null Browser Mobile, the
  card naming the sender, a sign-in only from a key-checked Null Browser
  (`HandOffActivity`) (0.4.0, with Null Browser Mobile 0.11.0); 5 podcasts
  and feeds (0.5.0); 6 Project Gutenberg and LibriVox, as on desktop, with the
  ticked credit file written on release (0.23.0, `Books.kt`); 6b Internet
  Archive, Wikimedia Commons and PeerTube, as desktop 0.23.0 (0.25.0,
  `Media.kt`); 6c HLS for open streams, as desktop 0.24.0 (0.26.0, `Hls.kt`).
- **Version** is `appVersion` (`X.Y.Z`) in
  `nulldownloader-android/app/build.gradle.kts`; any change raises it and adds
  an entry at the top of `changelogs/nulldownloader_android.md` with its
  "Current version" line updated (`check_android_app`). No comments in its
  Kotlin or Gradle files; no libraries beyond the Kotlin standard library (and
  JUnit for tests).
- The `nulldownloader-android` workflow builds, tests and lints every change
  and, on `main`, publishes a pre-release `nulldownloader-android-vX.Y.Z`.
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nulldownloader-android-vX.Y.Z/NullDownloaderMobile-X.Y.Z.apk`

## Null Reader Mobile (`nullreader-android/`)

- **Null Reader Mobile** is the Android sibling of Null Reader, in its own
  top-level folder, Kotlin/Gradle like the other Android apps. Package
  `io.github.kd8pgk.nullreader` (never changes), its own `app/debug.keystore`
  (committed, not shared). Not on the stable/testing channels.
- **Asks for no permission** in phases 1 to 3: no `INTERNET`, no storage. Files
  come through `ACTION_OPEN_DOCUMENT` and are read once into memory; no URI
  grant is kept and no recent-files list exists. "Open with" (0.4.0) takes only
  a `content:` address, read once like a picked file. **There is no Pibrary on the
  phone** (the owner's choice), so the app never needs the network.
- **Bookmarks are the only thing written** (`Bookmarks.kt`): `bookmarks.json` in
  `noBackupFilesDir`, atomic, only on add, rename or remove; base name, SHA-256,
  size, a character offset, a percent and a label, **never a folder path**. The
  text size and the **As written** switch are not saved.
- **Same places as desktop:** a place is an offset into the normalized text, so
  `Prose.kt` and `Markdown.kt` stay faithful ports of `nullreader/src/text.js`
  and `markdown.js` (the hyphen is kept when a line ends in one, for example).
  Change the desktop original and the port in the same pull request.
- **Contents and Find (0.11.0, `Outline.kt`).** As desktop Null Reader 0.9.0; in PDF
  Pages `PdfRenderer` gives no outline or text, so the menu says to use Reflow.
- **Plan** (phases): 1 text, Markdown, bookmarks (0.1.0); 2 e-books (EPUB,
  FictionBook, ODT, DOCX, RTF, MOBI, CBZ), ported to Kotlin with
  `java.util.zip`, with the desktop caps (encrypted and zip64 refused, no DOCTYPE
  entities) and pictures checked by their first bytes (0.2.0); 3 PDF **Pages
  only** with Android's own `PdfRenderer`, no library (0.3.0): the PDF is copied
  into the private cache and deleted as soon as it is open, places are
  `page * 10000 + position` like desktop (`PdfPlace.kt`); 4 open with, Huffman
  Kindle, reading comforts (0.4.0); 5 PDF **Reflow** through the optional
  companion app Null Reader Reflow (0.5.0). Null Reader Mobile itself never
  carries pdf.js and keeps asking for no permissions.
- **Copies:** `MiniJson.kt` is an exact copy of Null Browser Mobile's apart from
  the package line (`KT_COPIES`).
- **Version** is `appVersion` (`X.Y.Z`) in `nullreader-android/app/build.gradle.kts`;
  any change raises it and adds an entry at the top of
  `changelogs/nullreader_android.md` with its "Current version" line updated
  (`check_android_app`). No comments in its Kotlin or Gradle files; no libraries
  beyond the Kotlin standard library (and JUnit for tests).
- The `nullreader-android` workflow builds, tests and lints every change and,
  on `main`, publishes a pre-release `nullreader-android-vX.Y.Z`.
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nullreader-android-vX.Y.Z/NullReaderMobile-X.Y.Z.apk`

## Null Reader Reflow (`nullreader-reflow-android/`)

- **Null Reader Reflow** is an **optional** helper app that gives Null Reader
  Mobile its PDF Reflow, so that Null Reader Mobile needs no extra permission
  and no pdf.js. Package `io.github.kd8pgk.nullreader.reflow` (never changes),
  its own `app/debug.keystore` (committed, not shared). Not on the
  stable/testing channels. Kotlin/Gradle like the other Android apps.
- **The owner approved pdf.js here (2026-12-02):** the one library, vendored in
  `app/src/main/assets/pdfjs/` (the same files and `MANIFEST.json` as
  `nullreader/ui/vendor/pdfjs/`), used only by this app. A test checks every
  file's SHA-256 against the manifest. To update it, replace the files, rewrite
  the manifest and change Null Reader's copy in the same pull request.
- **No permissions at all:** no network, no storage. It keeps nothing: the PDF
  and the text it makes live in its private cache only while the work runs and
  are deleted as they are handed over; a start sweeps anything a crash left.
- **Only Null Reader Mobile may ask.** `ReflowActivity` must be started for
  result by `io.github.kd8pgk.nullreader`, signed with the key in `Signer.kt`,
  with Null Reader's `content://io.github.kd8pgk.nullreader.pdf/book` address;
  anything else is closed without a screen. Null Reader Mobile checks this
  app's key (`Signer.REFLOW_CERT`) before each use. Each app holds the other's
  signing certificate digest; when a keystore is ever replaced both constants
  change in the same pull request. The keys are the public test keys in the
  repository.
- **A closed page.** One WebView loads `https://reflow.invalid/engine.html`;
  `shouldInterceptRequest` answers only the app's own assets (`Routes.kt`) and
  the PDF, everything else is a 404; no file or content access; the page's
  Content-Security-Policy is `default-src 'none'` plus own scripts, worker, wasm
  and data. The one JavaScript bridge (`Native`) takes only checked lines
  (`Lines.kt`).
- **Copies:** `app/src/main/assets/engine/reflow.js` is an exact copy of
  `nullreader/ui/reflow.js` (the desktop reflow rules), and the pdf.js
  `MANIFEST.json` an exact copy of Null Reader's (`FILE_COPIES` in
  `ci/check_repo.py`). Change Null Reader's first, then the copy, in the same
  pull request.
- **Result format:** one JSON object per line, `{"t":"h"|"p","level":n,
  "text":"...","at":n}`, places `page * 10000 + position` as in Null Reader.
  Null Reader Mobile cleans every line (`Reflow.parse`).
- **Version** is `appVersion` (`X.Y.Z`) in
  `nullreader-reflow-android/app/build.gradle.kts`; any change raises it and
  adds an entry at the top of `changelogs/nullreader_reflow_android.md` with
  its "Current version" line updated (`check_android_app`). No comments in its
  Kotlin, Gradle, JavaScript or HTML files; no libraries beyond the Kotlin
  standard library (and JUnit for tests) except the vendored pdf.js.
- **Run before pushing:** the JUnit tests (the `nullreader-reflow-android`
  workflow runs them), `node nullreader-reflow-android/test/engine-check.js`
  with Playwright (not in CI) after any change to `engine.js` or the reflow
  rules, and `python3 ci/check_repo.py --base origin/main`.
- The `nullreader-reflow-android` workflow builds, tests and lints every
  change and, on `main`, publishes a pre-release
  `nullreader-reflow-android-vX.Y.Z`.
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/nullreader-reflow-android-vX.Y.Z/NullReaderReflow-X.Y.Z.apk`

## Last Heard Mobile (`lastheard-android/`)

- **Last Heard Mobile** is a small Android client for Last Heard
  (`lastheard_v*.py`), Kotlin/Gradle in its own top-level folder. Package
  `io.github.kd8pgk.lastheard` (never changes), its own `app/debug.keystore`
  (committed, not shared). Not on the stable/testing channels.
- **It looks and works like Node Talker Mobile:** the same colours, theme,
  splash, node list (Add node; press and hold for Edit, Delete, Forget its
  certificate), node dialog and error screen with Retry and Back. A change to
  that look in Node Talker Mobile is not copied here on its own.
- A node is a name, an address, a port (8992) and HTTPS (on by default). The
  node's own certificate is trusted by its SHA-256 fingerprint, only for the
  node's own origin. Only `http`/`https` links leave the app, to the browser.
  File and content access are off. Only the `INTERNET` permission.
- **Version** is `appVersion` (`X.Y.Z`) in
  `lastheard-android/app/build.gradle.kts`; any change raises it and adds an
  entry at the top of `changelogs/lastheard_android.md` with its "Current
  version" line updated (`check_android_app`). No comments in its Kotlin or
  Gradle files; no libraries beyond the Kotlin standard library (and JUnit for
  tests).
- The `lastheard-android` workflow builds, tests and lints every change and,
  on `main`, publishes a pre-release `lastheard-android-vX.Y.Z`.
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/lastheard-android-vX.Y.Z/LastHeardMobile-X.Y.Z.apk`

## Gateway Mobile (`dmrgate-android/`)

- **Gateway Mobile** is a small Android client for DMR_1701_Gateway
  (`dmrgate_v*.py`), built from Last Heard Mobile, Kotlin/Gradle in its own
  top-level folder. Package `io.github.kd8pgk.dmrgate` (never changes), its own
  `app/debug.keystore` (committed, not shared). Not on the stable/testing
  channels.
- **The gateway's page draws the phone layout,** not the app: it looks for
  `GatewayApp/` in the user agent (`phone` in the page, 0.11.0). Three tabs along
  the bottom, the dashboard's own since 0.41.0: Gateway (On the air now, the
  controls with Transmit off, and one list picked with three buttons: Favorites,
  Last heard, Through this gateway), System and Edit. A new card on
  those tabs is checked at phone size (`PHONE_JS` in `ci/test_dmrgate.py`).
- **Back** asks the page (`window.gatewayBack`): true means that the page used it.
  An older gateway has no such function, and the app goes back by itself.
- No sound, no microphone, only the `INTERNET` permission. A gateway is a name, an
  address, a port (8988) and HTTPS; its certificate is trusted by its SHA-256
  fingerprint, only for its own origin. Only `http`/`https` links leave the app.
- **Copies:** `SplashActivity.kt`, `NodesActivity.kt`, `Node.kt` (its own port and
  settings name, `KT_OWN`), the layouts, colors and XML rules are exact copies of
  Last Heard Mobile's (`KT_COPIES` and `FILE_COPIES` in `ci/check_repo.py`). Change
  both in the same pull request.
- **Version** is `appVersion` (`X.Y.Z`) in `dmrgate-android/app/build.gradle.kts`;
  any change raises it and adds an entry at the top of
  `changelogs/dmrgate_android.md` with its "Current version" line updated
  (`check_android_app`). No comments in its Kotlin or Gradle files; no libraries
  beyond the Kotlin standard library (and JUnit for tests).
- The `dmrgate-android` workflow builds, tests and lints every change and, on
  `main`, publishes a pre-release `dmrgate-android-vX.Y.Z`.
- **After a build is merged, post its APK download link** (check the release
  exists first):
  `https://github.com/kd8pgk/ASL-DVS/releases/download/dmrgate-android-vX.Y.Z/GatewayMobile-X.Y.Z.apk`

## Workflow

- **A request for a go is in bold** (the owner's rule, 2026-12-26). When work
  waits for the owner's go, the line that asks for it is bold, so it is not
  missed.
- **Environment updates wait for the owner.** If the work needs a change to the
  cloud environment (allowed hosts, variables, the setup script, a credential),
  say what is needed and why, and change nothing until the owner confirms.
  Meanwhile carry on with the parts of the work that do not need it.
- After a build is pushed, open the pull request and merge it, without
  asking, once the `checks` workflow passes on it. A failing check is fixed
  in the same pull request.
- **Release channels.** `main` is the testing channel (opt-in on nodes).
  Stable is the default: `channels/stable.json`, written only by the
  `promote-stable` workflow from the rules in `channels/rules.json`. Per tool,
  a release becomes stable once four newer releases of that tool are on `main`
  and it has been there 3 days, or once it has been the newest release for 14
  days. Cosmetic builds don't count. `channels/overrides.json` (changed only
  through a pull request) can hold a release back or hotfix it to stable at
  once. Never edit `channels/stable.json` by hand.

## Before pushing

- `python3 ci/check_repo.py --base origin/main` runs the same checks as the
  `checks` workflow (needs `pyflakes`, `node` and `shellcheck`). It also
  fails on any comment or docstring in a script, and notes page functions that
  are never named and docs that still name a replaced file.
- `python3 -m py_compile` and `pyflakes` on changed Python files.
- `node --check` on page JavaScript after a page change. The page HTML is a
  raw string, so the source text is what is served.
- `bash -n` and `shellcheck -S error` on changed shell scripts.
- `python3 ci/test_ci.py` after any change to a tool or to `ci/`.
- Exercise the changed behaviour (unit test with mocks, or the page in
  headless Chromium) before opening a pull request.

## Testing and audit policy

- **What CI runs.** The `checks` workflow runs on every pull request, on every
  push to `main`, and weekly (the weekly run checks every script, not only
  changed ones), on Python 3.11 and 3.13. A pull request is merged only when
  both legs pass.
- **Every web tool is in the server tests.** Each tool that serves a page is
  listed in `ci/test_servers.py` (`SERVERS`), `ci/test_security.py`
  (`EXPECT`), and, for the pi02w and common tools, `ci/test_install.py`
  (`TOOLS`). A new tool is added to all three in the pull request that adds it.
  A route that answers without a login on purpose goes in `PUBLIC_BY_DESIGN`.
- **Run the suites that cover the change.**
  - Routes, login or server code: `sudo python3 ci/test_servers.py` (also
    with `ASL_TEST_VIA_LAUNCHER=1`, the way services start on a node) and
    `sudo python3 ci/test_security.py`.
  - Node Talker or Node Recorder audio: the three baseline suites and
    `ci/test_talker_stream.py`.
  - `--install` or `--uninstall` code: `ASL_TEST_INSTALL=1 python3
    ci/test_install.py`, as root, only on a disposable machine (it installs
    into the system folders).
  - Zello code in 44helper, SysMon, Node Controller, Node Talker or Node
    Recorder: the matching `ci/test_*_zello.py` file, then `sudo python3
    ci/test_zello_live.py` with `ASL_TEST_ROOT_PASSWORD` (and Playwright for
    its page test), only on a disposable machine. It runs the five tools
    together against a fake Zello node in `ci/fixtures/zello/` (stub
    systemctl, journalctl and asterisk, a fake AMI, bridge and Zello server),
    refuses to run over a real Asterisk or Zello install, and puts
    `/etc/asl_dvs` and `/etc/44helper` back as it found them. A new Zello
    function in any of the five gets a check there in the same pull request.
  - The logged-in checks need `ASL_TEST_ROOT_PASSWORD`. CI sets it; never set
    a root password on a node or a shared machine for a test.
- **The security table is the contract.** `EXPECT` in `ci/test_security.py`
  records each tool's response headers and request guards. A change that
  weakens one fails CI. A change that strengthens one updates the table in the
  same pull request. A known gap is listed in `KNOWN_GAPS` until it is fixed,
  and fixing it removes the entry. None known today.
- **Error replies carry a message.** Every tool answers errors with a
  `message` key. wifimon (`error`) and 44helper (`output`) keep their old key
  beside it while nodes run mixed versions.
- **Promotion waits for green.** `promote-stable` promotes only when the
  `checks` workflow passed on the newest `main` commit (other than a
  `stable.json` update). Never edit `channels/stable.json` by hand.
- **Real node before Stable.** Before lifting a hold or adding a hotfix in
  `channels/overrides.json`, run the release on a Pi Zero 2 W: link and unlink
  each mode, a tunnel restart, a reboot, and read the boot report, the
  Node Talker health verdict and the Node Talker Balancer card (it starts by
  itself and reports each minute). Note the result in the pull
  request.
- **Unused code.** A page function that `check_repo.py` reports as never named
  is removed in that tool's next release (none today).
- **Docs follow the code.** When `check_repo.py` notes that a summary in
  `docs/src/` names a replaced file, recheck that summary against the new
  code (constants, routes, counts) before it is rebuilt, and update its source
  line.
- **Not covered by CI.** Real hardware (Asterisk, DVSwitch, WireGuard, the
  radio path) and the disk-image jobs. They are checked on a node (above), and
  a disk-image change is also tested by hand on spare drives.
