# Node Controller

Web tools for running an AllStarLink (ASL) node with DVSwitch digital voice
on a Raspberry Pi. Each tool is a single Python or shell file. Each tool runs
as its own systemd service and serves its own page in the browser.

By KD8PGK, written with Claude (Anthropic).

## The tools

| Tool | File | Port | What it does |
|---|---|---|---|
| Dashboard | `nodecontrol_v*.py` | 8989 | Node control. Connect ASL and EchoLink nodes, tune DMR, YSF, P25, NXDN, D-STAR, XLX and M17, manage favorites, Phone. |
| SysMon | `sysmon_v*.py` | 9999 | System monitor and health checks for the node, DVSwitch and its config files. |
| instmon | `instmon_v*.py` | 8990 | Installer and manager. Install, update, start and stop the other tools, update from GitHub, Quiet System, disk images, and the manuals and any other PDF to upload, open or download. |
| wifimon | `wifimon_v*.py` | 8991 | WiFi and supply-voltage watchdog. Powers off on sustained low voltage; reboots (or powers off) on a lost network. Hardware watchdog, and alerts by ntfy or webhook. A signal meter for aiming an antenna, and a switch that moves the link to 5 GHz when it is strong enough. |
| 44helper | `44helper_v*.py` | 9997 | 44Net Connect, firewall, router and SvxLink helper; config restore points, presets and a Pi Zero 2 W full config replacement from `configs/pi02w/` (Config tab); boot timeline, logs and saved copies (Boot tab); AllStarLink App Authentication check and fix (Update tab). Bluetooth headset and speaker detect, install, pairing and audio mode (Bluetooth tab). XFCE desktop on an Android phone with xrdp, local network only (Remote Access tab). |
| Node Talker | `nodetalker_v*.py` | 8993 | Listen to an ASL node's audio in the browser and talk with push-to-talk; connect or tune up to 15 ASL, EchoLink, DVSwitch and M17 favorites, on its own or through Node Controller. Was Node Listen (`nodelisten_v*.py`). |
| Node Recorder | `noderecorder_v*.py` | 8995 | Records an ASL node's audio from the private node 1921 (shared with Node Talker, which owns it when installed). Schedule (set on the Connect tab with a favorite picker that reads Node Talker's and Node Controller's favorites), recording to u-law or PCM WAV, then compressed to MP3, Opus or FLAC by lame, sox, shine, opusenc or flac (installable from the Setup tab; the WAV is deleted after a good conversion), stored on USB in preference to the SD card within an MB limit and a status route for the other tools. Callsigns (0.23.0): whisper.cpp on the Pi turns recordings into text, Claude can check it (with the owner's Anthropic API key), and each recording's callsigns, with the times they were heard, are saved as a PDF in Pibrary's PDF tab (the full text optional); an AI button opens the AI website of the user's choice for the text. Forked from Node Talker. |
| Node Talker for AMP | `amp_nodetalker_v*.py` | 8993 | Node Talker for a node that runs the Ampersand AMP server instead of Asterisk. Stands alone; see below. Was Node Listen for AMP. |
| Node Talker Mobile | `android/` (APK under Releases) | - | Optional Android app for Node Talker (was Node Talker for Android): opens only a Node Talker page, remembers its certificate, and runs receive and transmit in the background. Sideload test builds for now. |
| Node Controller Desktop | `desktop/` (AppImage, and a portable Windows exe, under Releases) | - | Optional Linux desktop client (Electron, early test build): your nodes in a list, with every running page of each node listed in the sidebar (Node Controller, Node Talker, SysMon, Node Monitor, Last Heard, Node Recorder, WifiMon, 44helper, Terminal Monitor, Pi-Piper and Pibrary; stopped ones are hidden; Install Monitor is always at the bottom), and a Left, Right and Lower slot in the sidebar where you stack pages to show two or three together (drag a page into a slot; drag the lines between them to size them), saved as named splits. Pages in the slots are shown without their own title bar, to save room. Last Heard opens as its own page. Remembers a node's certificate, falls back from the home address to a LAN or away address, and is locked down to talk only to your nodes. The **Log in** button logs in to every page of a node that uses its root password; the password is kept in this computer's keyring only if you tick **Remember**. The **Update** button gets the newest version and puts it in place of the old one; nothing is checked until you press it. Unsigned AppImage and Windows exe. |
| Null Browser | `nullbrowser/` (AppImage, and a portable Windows exe, under Releases) | - | A separate private browser that keeps nothing: one window, a blank start, up to eight tabs that open only from a right-click on a link or a picture, the session in RAM only (cookies, cache and logins are gone when it closes), its working files in a RAM folder that is removed on quit, no logs, history or saved settings. A PDF, audio or video file is fetched into that RAM folder and handed to your own app only after you say Open; everything else is refused. Every camera, microphone, location and device request is denied. https is tried first; third-party cookies are accepted and then dropped; a script pop-up opens as a hidden window that fetches nothing and closes itself, with "Allow for this site" for a sign-in that needs a real one (and its cookies, until the browser closes); bad certificates are refused (a device on your own network can be trusted until it closes); leaving a site for a different one clears that site's own cookies and storage too, unless it has been allowed. A Screenshot button in the Line row makes a PDF of the page (or of the whole window with its option ticked), checks it, and saves it to your Downloads folder only after you press Save. A star button imports bookmarks from another browser's export, kept only in memory until Null Browser closes. A right-click on a link can send it to Null Downloader, with that site's sign-in if you choose; a link from another app opens only after you say Open. JavaScript JIT and GPU acceleration are off by default; a toolbar switch can turn the JIT on for one run, asking first. The content check before a file is handed on only confirms it really is a PDF, audio or video file, not that it is safe; from there the risk is the same as any browser download, and it is the app that opens it, not Null Browser, that is your last line of defense. Not an anonymity tool: sites and your network still see your address. The Windows exe keeps its working folder in the temp folder on disk (removed on quit), not in RAM, and hands links to Null Downloader through a private named pipe. | Null Browser Mobile | `nullbrowser-android/` (APK under Releases) | - | A scoped-down Android sibling of Null Browser, built on Android's WebView rather than Chromium directly: one screen, one page, no tabs, no history, everything cleared when the app closes. A PDF, audio or video file is fetched into the app's private storage and handed to your own app only after you say Open, content-sniffed first; every other download, and every camera, microphone and location request, is refused. https is tried first; third-party cookies are dropped; a script pop-up without a real tap is refused outright. Does not include the desktop build's JIT toggle, background-network hardening or CPU watchdog signal, since WebView gives an app no control over those; see `changelogs/nullbrowser_android.md` for what that leaves out and what's still planned. A Screenshot button in the Line panel makes a PDF of the page (or of the screen with its option ticked), checks it, and saves it to Downloads only after you press Save. With Null Downloader Mobile installed, the Downloads sheet can send it the page or its files, and one file with that site's sign-in after a question (only to a Null Downloader signed with the expected key). Sideload test builds for now. |
| Null Browser Mobile | `nullbrowser-android/` (APK under Releases) | - | A scoped-down Android sibling of Null Browser, built on Android's WebView rather than Chromium directly: one screen, one page, no tabs, no history, everything cleared when the app closes. A PDF, audio or video file is fetched into the app's private storage and handed to your own app only after you say Open, content-sniffed first; every other download, and every camera, microphone and location request, is refused. https is tried first; third-party cookies are dropped; a script pop-up without a real tap is refused outright. Does not include the desktop build's JIT toggle, background-network hardening or CPU watchdog signal, since WebView gives an app no control over those; see `changelogs/nullbrowser_android.md` for what that leaves out and what's still planned. A Screenshot button in the Line panel makes a PDF of the page (or of the screen with its option ticked), checks it, and saves it to Downloads only after you press Save. With Null Downloader Mobile installed, the Downloads sheet can send it the page or its files, and one file with that site's sign-in after a question (only to a Null Downloader signed with the expected key). Sideload test builds for now. |
| Null Downloader (was Desktop Downloader) | `nulldownloader/` (AppImage, and a portable Windows exe, under Releases) | - | A download manager for slow lines, separate from Null Browser. Paste or drop links; they download one at a time, in order, and resume from where they stopped after a dropped line (Range and If-Range), with a stall timeout and retries that never give up while the line is down. On a slow line (measured, or set with the Line switch) each file is fetched in 256 KB pieces so a drop loses little. Partial files and finished files wait in a private RAM folder (`/dev/shm`) where every file is checked: a file whose first bytes do not match its name (a program dressed as a PDF, for example) is held, a program or script needs a second click, and nothing reaches your Downloads folder until you press Release, saved without overwriting and never executable. Any file type. The queue is kept across restarts: closing the app keeps the partial files in RAM and they resume from the last byte (after a reboot they start again), and a file too big for RAM can be staged in a private folder on disk instead. A link to a web page lists the files it links to, to tick and queue. A file that needs a sign-in can be opened in your browser, or given a pasted cookie for that one file, kept in memory only and sent only to that site. Links can be handed over from other apps (on the command line, or as `nulldl:` links, and the older `dsdl:` ones, once **Add to menu** has registered them); they wait for you to confirm before anything is queued. Null Browser can send it a link, with that site's sign-in if you choose, through a private socket in its RAM folder, and it can open a sign-in page in Null Browser. Podcast and RSS/Atom feeds list their episodes to tick and download under tidy names (`Show - date - title`), and a followed feed's new episodes are queued when the app starts and every 6 hours. Project Gutenberg and LibriVox book links offer their formats (EPUB, Kindle, text; an audiobook chapter by chapter or as one ZIP), with an optional credit file. Services whose terms forbid downloading (YouTube and the like) are declined. Early test build. Type `github/owner` to list that owner's GitHub release downloads, newest first (manuals and scripts left out). A held file can be opened up to see what is hidden in it, a picture rebuilt as a clean copy, and the hidden parts sent to Claude or Gemini for a second opinion with your own API key. The Windows exe keeps its partial and checked files in the temp folder on disk (not RAM), marks released files as downloaded from the internet, treats files Windows runs (`.exe`, `.bat`, `.ps1` and the like) as programs, and takes links from Null Browser through a private named pipe. |
| Null Downloader Mobile | `nulldownloader-android/` (APK under Releases) | - | The Android sibling of Null Downloader: paste a link or share one to it, and files download one at a time from a queue, resumed after a dropped line, in small pieces on a slow line, and only on Wi-Fi unless you turn that off. Each file is checked in the app's private quarantine and reaches Downloads only when you press Release (a program, or a file whose bytes do not match its name, needs a second tap). Keeps going in the background with a progress notification. The queue and its partial files are kept across restarts and pick up where they stopped. A link to a web page lists the page's file links to choose from, and a file that needs a sign-in can take a pasted Cookie or Authorization value, held in memory only. Null Browser Mobile's Downloads sheet can send it a page or its files. A podcast or other RSS/Atom feed lists its episodes to pick, and a followed feed queues new episodes every 6 hours. `github/owner` lists an owner's GitHub release downloads (manuals and scripts left out, marked Stable or Testing). A held file can be opened up, a picture rebuilt as a clean copy, and the hidden parts sent to Claude or Gemini with your own key. Sideload test builds for now. |
| Null Reader | `nullreader/` (AppImage, and a portable Windows exe, under Releases) | - | A private reader for PDF (as printed, or reflowed into Readex Pro with running heads and page numbers taken out, using a bundled pdf.js), e-books (EPUB, Kindle MOBI and AZW3, FictionBook, Word, OpenDocument, RTF and CBZ comics, with their pictures; DRM-locked books are refused), text and Markdown, read by its own code with no libraries. Plain text is shown in Readex Pro Light with a space between paragraphs: hard-wrapped lines are joined into paragraphs that reflow to the window, and headings, verse and section breaks are recognised (**As written** keeps the file's own lines). Markdown is shown with its headings, lists, quotes and code; logs, CSV and code stay line for line in a monospace font. Light, Regular or Bold, and the text size, for the run. It runs in a private RAM folder (`/dev/shm`) that is removed on quit, makes no network requests, and keeps nothing except the bookmarks you make: each holds the file's name, a fingerprint of its contents and your place, never the folder it is in, so a moved file is found again by its contents. It can also read books from a Pibrary on your own network (its Books tab, Pibrary 0.18.0): the address is kept with the bookmarks, the password only in memory, and your place in a Pibrary book is kept on the Pibrary so another device can continue there. Early test build. |
| Null Reader Mobile | `nullreader-android/` (APK under Releases) | - | The Android sibling of Null Reader: open a text, Markdown or e-book file (EPUB, Kindle MOBI and AZW3, FictionBook, Word, OpenDocument, RTF, and CBZ comics, with their pictures; DRM-locked books are refused) from your phone and read it in Readex Pro Light, with hard-wrapped lines joined into paragraphs, headings, verse and section breaks recognised (**As written** keeps the file's own lines); logs and code stay line for line in a monospace font. It asks for no permissions at all (no network, no storage): files come through Android's own file picker and are read once into memory. Keeps nothing except the bookmarks you make, each holding the file's name, a fingerprint of its contents and your place, never the folder, so a moved file is found again by its contents. No Pibrary on the phone. Open it from other apps with Open with or Share. Huffman-compressed Kindle books open too. Prev and Next turn a screenful; Light/Dark and Awake are per run. A PDF is shown as printed, page under page (zoomable, drawn by Android itself), and its bookmarks use the same places as Null Reader's. **Reflow** (text that fits the screen, as in Null Reader) needs the optional helper app Null Reader Reflow; without it PDFs stay on pages. A PDF with a password is not opened. Sideload test builds for now. |
| Null Reader Reflow | `nullreader-reflow-android/` (APK under Releases) | - | An optional helper for Null Reader Mobile: install it and a PDF gets a **Reflow** view (printed lines joined into paragraphs, headings, running heads and page numbers dropped). It carries pdf.js in a WebView with no network, has no permissions, answers only Null Reader Mobile (both apps check each other's signing key), keeps nothing and deletes the PDF and the text as soon as they have been handed over. Needs Android System WebView 120 or newer. Sideload test builds for now. |
| Pibrary | `pibrary_v*.py` | 9000 | Media library dashboard for a Pi Zero 2 W. Browse and play movies and audio, read PDFs and keep books (text, Markdown, EPUB and other e-book files, opened in Null Reader) from a USB or SD library in the browser, with resume positions, a restorable trash, a duplicate finder and drive health. A recording Node Recorder has not finished cannot be deleted, moved or renamed. Password login, on by default. |
| Node Monitor (nodemon) | `nodemon_v*.py` | 7777 | Allmon3-style status page for the node: an Overview of every node and links to the node's other tools, its ASL3 registration, every link on the main public node and on each private node (state, mode, direction, time connected), and what the DVSwitch, M17 and SvxLink gateways are tuned to, each read from the service's own status. Link state is polled from Asterisk's manager interface (AMI). Link commands (every ilink operation) from drop-down menus. Installed by the installer or instmon. |
| Last Heard | `lastheard_v*.py` | 8992 | Live last-heard lists from several networks at once, updating as stations key up: four columns on Overview (AllStar Favorites, STFU, TGIF and YSF to start with), a tab per network with time, callsign, name, talkgroup, duration and via (your favorites' talkgroups, or All), M17, YSF, D-STAR, P25 and NXDN tabs that show, for each favorite reflector, whether its reflector is on the air and the last callsign heard there (read from the reflector's own dashboard), and a Settings tab to pick the networks, their feeds (a live socket.io feed, a JSON address or a web page's table) and callsign filters. HTTPS with the node's certificate, root password login, LAN only; "View without login" lets the lists (not Settings) be watched without it. Last Heard Mobile (`lastheard-android/`) shows it on a phone, and Node Controller Desktop lists it with the node's other pages. |
| Last Heard Mobile | `lastheard-android/` (APK under Releases) | - | Last Heard on your phone, with the look of Node Talker Mobile: a list of your nodes (address, port 8992 and HTTPS by default), tap one to open its Last Heard page. Trusts each node's own certificate by its fingerprint and warns if it changes; callsign and node links open in your browser; Retry when the node can't be reached; Keep the screen on. Needs only the network permission. Sideload test builds for now. |
| DMR_1701_Gateway | `dmrgate_v*.py` | 8988 | Turns a Baofeng DM-1701 with RadioFoundry firmware, plugged into a Pi by USB, into a DMR hotspot that a second DMR handheld talks through, on BrandMeister, TGIF and other DMR networks. It is signed in to all of them; the radio gets the calls of the one you picked or keyed up on last (0.4.1 and later). The Gateway tab shows who is talking and the way the call takes, and tunes: leave the handheld on TG 9 and pick a favorite or type a talkgroup, or key any other talkgroup on the handheld; Disconnect and Transmit off are there too. It warns when the DM-1701 loses the handheld's signal in the middle of a call (0.11.1 and later). The Last Heard tab (0.4.0 and later) shows who is talking on those networks, for your talkgroups or everything, from the networks' public lists; press a talkgroup to connect to it. The calls through this gateway are below it (0.17.0 and later). The System tab has the Pi's readings, services, logs (Copy all takes them in one go), network, SD card and power. The Edit tab (the Radio tab's cards are there since 0.14.0) sets frequency, color code, power, call sign and DMR ID, shows the DM-1701, and builds MMDVM-Host and DMRGateway from its Install card, with each step's output, progress bars, Copy, Reset and a switch for slow internet (0.15.0 and later). It also holds the networks, picked from lists of their names and servers (0.13.0 and later), their hotspot passwords and the favorites, loads the favorites file of a node's Node Talker, and opens the gateway's config files in an editor that keeps your changes (0.8.0 and later). YSF (System Fusion) rooms can be turned on there too, and are heard on the DMR handheld through YSFGateway and DMR2YSF (0.12.0 and later); so can NXDN rooms, through NXDNGateway and DMR2NXDN (0.16.0 and later), P25 rooms, through P25Gateway and DMR2P25 (0.18.0 and later), D-Star reflectors, through DStarGateway and DMR2DSTAR (0.26.0 and later; repeaters too since 0.27.0), and M17 rooms, through M17Gateway and DMR2M17 (0.20.0 and later). The System tab has switches that turn off ASL3, Allmon3, DVSwitch, USRP2M17 and SvxLink on the same Pi (0.21.0 and later). A Credits card names the software and data it uses, with their developers and licenses (0.17.0 and later). It works alone. When Node Controller is on the same Pi, its DMR networks are used and followed (0.3.0 and later). When DVSwitch is on the same Pi, its services are turned off when the hotspot starts, and back on when DMR_1701_Gateway is uninstalled; AllStarLink is left alone. A Pi of its own is the usual place. Install: `sudo python3 dmrgate_v*.py --install`. New: first tried with a real radio in December 2026 |
| Gateway Mobile | `dmrgate-android/` (APK under Releases) | - | DMR_1701_Gateway on your phone, with the look of Node Talker Mobile: a list of your gateways (address, port 8988 and HTTPS by default), tap one to open it. Three tabs along the bottom: **Gateway** (On the air now, and Favorites with Transmit off), **Last Heard** (the list, with Pause) and **Edit** (the same cards as in a web browser). Trusts each gateway's own certificate by its fingerprint and warns if it changes; opens nothing but the gateway's page; Retry when it can't be reached; Keep the screen on. No sound: you talk and listen on the handheld. Needs only the network permission, and DMR_1701_Gateway 0.11.0 for the phone layout. Sideload test builds for now. |
| Pi-Piper TTS | `piper_dashboard_v*.py` | 8765 | Text-to-speech dashboard for a Piper TTS install: pick a voice, run a file or pasted text, stream or save WAV, export 8 kHz audio, and optionally play on the node or store output in a Pibrary drive. Installs its own engine and voices from the Config tab. The Talk tab writes incoming audio as text, with the call sign that keyed up beside the time (from Node Talker or Node Recorder, and from Last Heard when it runs). The Transcripts tab turns Node Recorder's recordings, from this computer or from a Pi, into text and a PDF with the call signs heard, and can clean up the text with Claude (your own API key). On a PC (not a Pi) a Learning tab checks the incoming text against Node Recorder's recordings and tests the noise filters, Settings offers two better speech engines (Whisper small.en and Parakeet), and the Run tab offers Kokoro, a more natural voice for proofreading text files. Stands alone. |
| Terminal Monitor (termon) | `termon_v*.py` | 7878 | LAN-only web terminal and process monitor: top, htop or btop, and a root bash shell in the browser (xterm.js). HTTPS with a self-signed certificate, audit lines in the journal and syslog. The web page runs as an unprivileged user and asks a small root helper for terminals; the shell can run as a normal user with sudo instead of root (Setup card). Installs its own two services with `--install`; not yet managed by instmon or the installer. |
| RouterFlasher | `routerflasher_v*.py` | 5555 | Run on a Debian 13 or Windows 11 PC, not on a node (on Windows: Python 3.10+ and the OpenSSH Client, start it from Terminal opened as administrator, sign in with the access code it prints; on Debian start it with `sudo`, sign in with the access code it prints or the root password, and **Check this PC** offers to `apt install` anything missing). Flashes new firmware (GL.iNet or OpenWrt) onto a GL.iNet GL-AR300M16 router as a checklist of tests: finds the router, looks up and checks the firmware, backs up the flash partitions, then flashes by ssh and sysupgrade or by U-Boot recovery mode, and verifies the result. Listens on 127.0.0.1 only. `sudo python3 routerlab/run.py` runs every step against a test router (network namespaces, busybox, dropbear, a U-Boot page); `routerlab/run.py ui` clicks through the page in Chromium. |
| KindleFlasher | `kindleflasher_v*.py` | 5556 | Run on a Linux PC (Windows 11 is not tested yet), not on a node: `sudo python3 kindleflasher_v*.py`, then sign in with the access code it prints or the root password. Opens an out-of-support Amazon Kindle Keyboard (3rd generation, Wi-Fi only, D00901, serial B008) as a checklist of tests: copies your files, walks the Amazon updates in order to 3.4.3, installs the jailbreak and USBNetwork (pinned hashes), logs in over the USB cable, and copies the system partitions to the PC, each compared with the Kindle. An SSH tab has the steps that get ssh running and a terminal with a root shell on the Kindle. Listens on 127.0.0.1 only. `sudo python3 kindlelab/run.py` clicks through every step against a test Kindle (needs dropbear, Node.js and Playwright). |

Scripts:

- `install_all_v*.sh`: installs or updates the Dashboard, SysMon, wifimon and 44helper, and Node Talker, Last Heard, Node Recorder, Pibrary, Node Monitor and Terminal Monitor when you ask for them, and Pi-Piper TTS (on by default; set `INSTALL_PIPER_DASHBOARD=0` to skip it) (`INSTALL_NODETALKER=1`, `INSTALL_LASTHEARD=1` (7.12.0 and later), `INSTALL_NODERECORDER=1`, `INSTALL_PIBRARY=1`, `INSTALL_NODEMON=1`, `INSTALL_TERMON=1` or `--with-termon`; `--suite` asks for all of them except Terminal Monitor, which is a root shell and always needs its own yes). DMR_1701_Gateway (7.12.0 and later) is never part of the suite, because it needs its own radio: install it with `--tools=dmrgate` or [4]. Once installed it is updated with the rest, and a Pi that has only DMR_1701_Gateway does not get the node tools. On a node with none of these tools installed (7.6.0 and later) the whole suite is the default: one question, Enter for yes, and `--core` keeps it to the Dashboard, SysMon, wifimon and 44helper. From 7.7.0 an interactive run starts with a menu: [1] full first install (the whole suite and the manuals), [2] full upgrade (default on an installed node: installed tools to the newest build, never older, nothing added), [3] full replace (reinstall every tool, complete the suite, refresh the manuals; the reset is required), [4] component install, [5] reset only. It shows the Pi it runs on and installs the Pi Zero 2 W builds on a Pi Zero 2 W. Each run shows its plan as steps [A] back up, [B] install, [C] manuals, [D] reset (stop the tools, clear failed marks and sign-ins), [E] check (file, port and config before each start) and [F] start, and prints the line that repeats it without questions (`--non-interactive --action=first|upgrade|replace|components`, `--tools=`, `--build=pi02w|full`, `--reset`/`--no-reset`, `--no-manuals`). `--reset-only` restarts the services and signs everyone out without installing anything. Without a terminal and without these flags it runs as 7.6.0 did. It also installs instmon when it is missing, and downloads from GitHub any file it can't find on the Pi. `--download-only` fetches the files of tools that are not installed into the library and installs nothing. A service you stopped yourself (Stop in instmon, or disabled) is updated but left stopped.
- `bootstrap.sh`: the one-line install. It downloads the installer (the stable one, or the newest when the stable one is older than 7.6.0 or `ASL_DVS_CHANNEL=testing` is set), checks it and runs it. Its file name never changes, so the line below always works.
- `uninstall_all_v*.sh`: removes the Dashboard, SysMon, wifimon, 44helper, Node Talker, Last Heard, Node Recorder, Pi-Piper TTS, Pibrary, Node Monitor, Terminal Monitor and DMR_1701_Gateway (and the Config getter and putter links), and leaves instmon, configs, recordings and media in place.
- `wifi_menu_v3_1_20261011.sh`: a text menu for WiFi status and switching networks (uses `nmcli`).

Pages that ask for a login use the Pi's root password.

Every page has a Dark / Light switch at the right: in the Edit tab (Dashboard, SysMon), the Config tab (44helper) or the Setup tab (Node Talker), and at the bottom of the page in instmon and wifimon. Pibrary has its own theme under View. The choice is kept per browser and per tool; dark is the default.

## Two builds: full and Pi Zero 2 W

SysMon and the Dashboard come in two builds:

- **Full build:** for a Pi 3, 4 or 5.
- **Pi Zero 2 W fork:** a lighter build for the 512 MB Pi Zero 2 W.
  - **SysMon:** drops the Net, Zello and SVX tabs.
  - **Dashboard:** keeps every tab, including Phone and all digital modes. It searches the AllStar and EchoLink lists from disk instead of memory, and polls less often.

All the other tools are **common**, with one build for every node.

### How files are named and marked

| | Full build | Pi Zero 2 W fork | Common tool |
|---|---|---|---|
| File name | `sysmon_v6_14_7_20261227.py` | `sysmon_pi02w_v6_13_118_20261229.py` | `instmon_v2_134_3_20261230.py` |
| `VERSION` | `6.13.116` | `6.13.101-pi02w` | `2.85.0` |

The `-pi02w` suffix on `VERSION` marks the fork; the installer and instmon
read it from there. File names follow `<tool>_vX_Y_Z_YYYYMMDD.py` and change
only with a release; a cosmetic build keeps its file name and moves `VERSION`.
A version number is never reused: every change gets a new version.

### Which build a node gets

- **The installer** keeps the build that is already installed. On a fresh install it checks the Pi's model: a Pi Zero 2 W gets the fork, and every other Pi gets the full build. To force a build, set `SYSMON_VARIANT` or `DASH_VARIANT` to `pi02w` or `full`.
- **instmon** (v2.38.0 and later) shows a **Pi Zero 2 W build** choice on the GitHub Updates card when it runs on a Pi Zero 2 W:
  - **Pi02w fork (default)**
  - **Full build (override)**

  Full Update installs the chosen build. If the other build is installed, Full Update switches it and lists it as **SWITCH**. On other Pis the choice is hidden and each tool keeps the build it has.

## Installing

Step-by-step manuals (PDF). The source is in `docs/src/install_manuals/`:

- Pi Zero 2 W build: [`docs/ASL-DVS_Pi02w_Install_Manual.pdf`](docs/ASL-DVS_Pi02w_Install_Manual.pdf)
- Full build (Pi 3, 4 or 5): [`docs/ASL-DVS_Full_Build_Install_Manual.pdf`](docs/ASL-DVS_Full_Build_Install_Manual.pdf)

Phone dialplan guide (PDF, 31 pages): dialplan nuts and bolts, stock ASL3 next to the Phone tab's dialplan, the autopatch dead key and how `rpt(node,Pv)` avoids it (Pi02w 9.3.71.10 and full 9.3.73 on). The source is in `docs/src/dialplan_guide/`:
[`docs/ASL-DVS_Pi02w_Phone_Dialplan_Guide.pdf`](docs/ASL-DVS_Pi02w_Phone_Dialplan_Guide.pdf)

Idealized node configuration (PDF, 14 pages): the target ASL3 + DVSwitch + USRP2M17 bridge-node files, port map, services and firewall for a clean build, with no identity data (placeholders only):
[`docs/ASL-DVS_Idealized_Node_Configuration.pdf`](docs/ASL-DVS_Idealized_Node_Configuration.pdf)

User manual (PDF, 130 pages): every tool, tab and button, with SysMon and 44helper in depth, troubleshooting, and port, file and service tables. Pi Zero 2 W edition with full-build notes. The source is in `docs/src/user_manual/`:
[`docs/ASL-DVS_User_Manual.pdf`](docs/ASL-DVS_User_Manual.pdf)

44helper manual (PDF, 51 pages): every 44helper tab and card in detail: the tunnel modes (split, half, full with exceptions, full) side by side, the half-tunnel and exceptions cards with all their checks, every installer step, Update, System Optimization, Config, troubleshooting and a file and routing reference. The source is in `docs/src/44helper_manual/`:
[`docs/ASL-DVS_44helper_Manual.pdf`](docs/ASL-DVS_44helper_Manual.pdf)

Node Talker manual (PDF, 45 pages): the RX and TX chain end to end with the private node 1921 taken apart line by line, receive and transmit audio step by step, every setting with its default and when to change it, getting levels right, the spectrum, meters and Audio check, Connect and the Tune card, Node Talker Mobile (the Android app), troubleshooting by symptom and a file, port and API reference. The source is in `docs/src/nodetalker_manual/`:
[`docs/ASL-DVS_Node_Talker_Manual.pdf`](docs/ASL-DVS_Node_Talker_Manual.pdf)

Last Heard manual (PDF, 10 pages): the Overview tab with Active now, the Favorites column and the network columns, tuning from a favorite or a row, the network tabs, the M17, YSF, D-STAR, P25 and NXDN reflector tabs and where each reads its dashboard, every setting, Last Heard Mobile, troubleshooting, and the files and service.
[`docs/ASL-DVS_Last_Heard_Manual.pdf`](docs/ASL-DVS_Last_Heard_Manual.pdf)

DMR_1701_Gateway manual (PDF, 16 pages): setting up the DM-1701, the Pi and the handheld, picking a talkgroup or room, networks, prefixes and favorites, YSF, NXDN, P25 and M17 rooms, every card on the Edit and System tabs, Gateway Mobile, running it next to a node, troubleshooting, and the files and services. The source is in `docs/src/dmrgate_manual/`:
[`docs/Node_Controller_DMR_1701_Gateway_Manual.pdf`](docs/Node_Controller_DMR_1701_Gateway_Manual.pdf)

DMR_1701_Gateway handoff (PDF, 8 pages): for a developer or an AI agent: how the DM-1701 hotspot and the DMR2YSF, DMR2NXDN, DMR2P25 and DMR2M17 programs fit together, what was changed in them and why, how to build and test them, and what to look at when something fails. The text, the nine changes as patches, a build script and example settings (placeholders only) are in [`docs/handoff/dmr_1701_gateway/`](docs/handoff/dmr_1701_gateway/). What changed since then, the open fault, the bench tools and the next steps are in [`STATUS.md`](docs/handoff/dmr_1701_gateway/STATUS.md) there:
[`docs/Node_Controller_DMR_1701_Gateway_Handoff.pdf`](docs/Node_Controller_DMR_1701_Gateway_Handoff.pdf)

D-Star repeater handoff (PDF, 5 pages): for a developer or an AI agent: how the gateway links to a D-Star repeater, which DVSwitch settings give a node with Node Controller the same link, what to change in Node Controller so that it tells whether the link is up, and a bench test with made-up repeaters. The text and the code are in [`docs/handoff/dstar_repeater/`](docs/handoff/dstar_repeater/):
[`docs/Node_Controller_DStar_Repeater_Handoff.pdf`](docs/Node_Controller_DStar_Repeater_Handoff.pdf)

Node Scope handoff: for a developer or an AI agent: the plan for a live scope and log for the sound in ASL, DVSwitch and the gateway, with what each meter means, the sound's path and ports, the settings check, better digital voice, and test scripts. Nothing in it is built yet:
[`docs/handoff/node_scope/HANDOFF.md`](docs/handoff/node_scope/HANDOFF.md)

Null apps manual (PDF, 12 pages): Null Downloader, Null Browser, Null Reader and their Android versions: the queue and quarantine, release and remove all, checks and sign-ins, feeds and GitHub links, updates, background running, the private browser, reading and bookmarks, how the apps hand work to each other, and troubleshooting. The source is in `docs/src/null_apps_manual/`:
[`docs/Node_Controller_Null_Apps_Manual.pdf`](docs/Node_Controller_Null_Apps_Manual.pdf)

A short primer on xrdp and the 44helper Remote Access tab (an XFCE desktop on an
Android phone):
[`docs/Node_Controller_xrdp_Primer.pdf`](docs/Node_Controller_xrdp_Primer.pdf)

CIDR primer (PDF, 8 pages): IP addresses, the slash, masks, CGNAT, 44Net and the slashes in a tunnel config, in plain language, with practice questions. The source is in `docs/src/cidr_primer/`. It is an independent rewrite based on the "CIDR Addressing: Reference Guide" by Thomas A. Salzer at [EtherHam](https://etherham.com/), which has the original and an [interactive calculator](https://github.com/EtherHamRadio/etherham-cidr-calculator):
[`docs/Node_Controller_CIDR_Primer.pdf`](docs/Node_Controller_CIDR_Primer.pdf)

To rebuild a PDF from its source: `cd docs/src/<folder> && node build.mjs` (needs Playwright with Chromium; set `PLAYWRIGHT_MODULE` and `CHROMIUM_PATH` if they aren't found by default).

**One line, on a new Pi:**

```
curl -fsSL https://raw.githubusercontent.com/kd8pgk/ASL-DVS/main/bootstrap.sh | sudo bash
```

This downloads the installer and runs it. On a node with nothing installed, the installer offers the whole suite (Dashboard, SysMon, wifimon, 44helper, Node Talker, Last Heard, Node Recorder, Pibrary, Node Monitor and Pi-Piper TTS, plus instmon), downloads it and installs it; Terminal Monitor is asked about on its own. Options go after `bash -s --`, for example `| sudo bash -s -- --with-termon`. For the testing channel: `| sudo ASL_DVS_CHANNEL=testing bash`.

**By hand:**

1. Copy the files you want onto the Pi, all in one folder.
2. Install instmon first:
   ```
   sudo python3 instmon_v2_134_3_20261230.py --install
   ```
   Then open `http://<pi-address>:8990`.
3. Install the rest with the installer:
   ```
   sudo bash install_all_v7_12_0_20261227.sh
   ```
   - The installer (7.3.0 and later) only needs its own file. A tool with no file on the Pi is downloaded from this repo (stable channel; set `ASL_DVS_CHANNEL=testing` for `main`). It also installs instmon when it isn't installed.
   - **Menu (7.7.0 and later):** an interactive run asks `Choose [1-5/q]`: 1 full first install, 2 full upgrade, 3 full replace, 4 component install, 5 reset only. Enter is 1 on a fresh node and 2 on an installed one; the old keys `c`, `i` and `u` still work. Before anything changes it shows the plan and asks `Go ahead?`; type `C` or `D` there to leave out the manuals or the reset (a replace needs `skip` typed to drop the reset). `--reset-only` is the quick repair. Without a terminal and without `--action` or `--reset-only` the run is the same as 7.6.0.
   - **Fresh node (7.6.0 and later):** when none of the tools is installed (instmon alone does not count), it asks once: Enter installs the whole suite, `c` chooses tool by tool, `n` quits. Without a terminal the whole suite is installed; `--core` keeps it to the Dashboard, SysMon, wifimon and 44helper. Terminal Monitor is never part of this: it has its own question (default no), `--with-termon` or `INSTALL_TERMON=1`.
   - **Needed programs (7.6.0 and later):** if git (for downloads), openssl (for the HTTPS pages) or iproute2 (for the port checks) is missing, it lists them and offers to install them with apt in one question, and it offers python3 the same way. Saying no to git carries on with the files on the Pi. Without a terminal, git is installed when a download needs it and the others get a warning.
   - A tool that is already installed but has no file on the Pi is left as it is; interactive runs ask whether to download and update it, and ask again before installing a download older than the installed version. Use `--offline` (or `--no-download`) to use only the files on the Pi.
   - On first install it asks for your callsign, node number and a label.
   - Run it with `--non-interactive` (or `-y`) to skip the questions. In that case, set `AUTO_CALLSIGN`, `AUTO_NODE` and `AUTO_LABEL` first.
   - Any subset of the tools can be installed.

   You can also stage the files in instmon's library and press Install there.

Each Python tool also installs and removes itself:

```
sudo python3 <file>.py --install
sudo python3 <file>.py --uninstall
```

Install checks that the tool's web port is open in ufw or firewalld, and opens it if it is not. Uninstall closes the port last. With no active firewall, nothing changes.

**Watchdog note:** the installer (v6.4 and later) no longer installs the
Watchdog, and it removes an installed copy. The Dashboard's own service
already restarts it with `Restart=always` and `WatchdogSec=30`. The Watchdog
script and its changelog are no longer in the repo.

## Node Talker

Node Talker (called Node Listen before 0.6.0) is a phone-friendly page for one
node on your home network. It:

- plays the node's audio about half a second behind;
- transmits with push-to-talk;
- connects or tunes up to 15 favorites.

It is optional.

- **The installer** (7.2.0 and later) asks before it installs it on a node
  that doesn't have it (non-interactive: set `INSTALL_NODETALKER=1`), and
  always updates it once it is installed.
- **instmon** (2.58.0 and later) lists it with the other tools: its library,
  GitHub Updates and Full Update, which updates it only where it is
  installed.
- **On its own:**

  ```
  sudo python3 nodetalker_v0_17_23_20261226.py --install
  ```

Then:

1. Open `http://<pi-address>:8993`. It moves you to `https://`; the
   certificate is made on the Pi, so accept the browser's warning.
2. Log in with the root password.
3. On the **Setup** tab, pick the node and press **Send its audio here**.
4. Press **Restart Asterisk**.

That adds one line to the node's stanza in `/etc/asterisk/rpt.conf`, with a
backup in `/etc/asl_dvs/nodetalker_backups/`:

```
outstreamcmd = /usr/bin/python3,/usr/local/bin/nodelisten.py,--feed,6200
```

- **How the audio gets there:** Asterisk runs that command and writes the
  node's audio (8 kHz, 16-bit) to it. The command passes it to Node Talker on
  `127.0.0.1:6200/udp`.
- **Why the line says `nodelisten.py`:** that path is a symlink to
  `nodetalker.py`. The older tools recognize the line by that name.
- **One `outstreamcmd` per node:** a node that already feeds Broadcastify is
  refused.
- **Listeners:** each uses about 64 kbit/s; the default limit is 3.
- **Listen without logging in** (Settings) lets anyone who can reach the page
  listen, but never change anything.
- **System card** (0.6.5 and later, top of the Setup tab): **Reboot** and
  **Shutdown**, as in Node Controller, plus quick links to Allmon3, DVSwitch
  and Cockpit, each shown only when its page answers on the Pi.
- **Header button:** opens Node Controller when it is running; otherwise
  InstMon (0.6.5 and later) when it is running; otherwise hidden.

**Push-to-talk** (0.3.0 and later) sends the phone's microphone to private
node 1921 (`rxchannel = USRP/127.0.0.1:34018:32018`). Node Talker keeps that
node linked to the main node.

- **Setup:** **Add node 1921** on the Setup tab writes its stanza and its
  `[nodes]` line, with a backup. Restart Asterisk once.
- **Hold or tap** (0.6.2 and later, set on each phone with a copy on the
  Pi): **Hold to talk**, or **Tap to talk, tap to stop** with a guard timer
  (30–180 s, 60 s by default). The guard gives two short beeps 10 s before it
  unkeys. **Wait 4 s after receive** (0.6.4 and later) locks push-to-talk
  while the node receives and for 4 s after, counting 3 to 0 on the
  spectrum.
- **A transmission stops** at the time-out (120 s by default), 1 s after
  audio stops arriving, when you let go (or tap again), or at the guard
  timer.
- **While the node is busy,** PTT is refused unless you turn that off.
- **HTTPS is on by default** because browsers only allow the microphone on an
  `https://` page.

**Favorites** (0.5.0 and later): the Connect tab offers only the (up to) 15
favorites set on the Setup tab.

- **Modes:** ASL, EchoLink, DMR, STFU, YSF, P25, NXDN, D-STAR and M17.
- **Where they're kept:** `/etc/asl_dvs/nodetalker_favorites.conf` (mode
  0600), in Node Controller's `asl_dvs.conf` format (`[ASL]`, `[ECHO]`,
  `[DMR_SERVERS]`, `[DMR_<NETWORK>]`, `[STFU]`, `[YSF]`, `[P25]`, `[NXDN]`,
  `[DSTAR]`, `[M17]`).
- **DMR networks:** up to 10 (`name|password|address:port|url`). Each DMR
  favorite uses its network's tune info.
- **Copying in:** the Dashboard's favorites and DMR networks can be copied in.

How each kind of favorite connects:

- **ASL and EchoLink:** Connect and Disconnect use `rpt cmd <node> ilink 3` /
  `ilink 1` (`ilink 11` for a permanent link). Links are always made from the
  main node.
  - **One link at a time,** as in Node Controller (0.6.1 and later):
    connecting a favorite drops the other links first.
  - **Private nodes (1999 and below) are left alone:** node 1921, a private
    hub, a phone node. The bridge nodes have their own rules (below).
  - **Disconnect** drops linked favorites only.
- **With Node Controller on the node:** ASL, EchoLink, DVSwitch and M17 all go
  through it, by a local call with the key in `/etc/asl_dvs/local_api.key`.
  - DVSwitch needs pi02w 9.3.94 or later; ASL and M17 need 9.3.89 or later.
  - When Node Controller has no DMR network for a DMR favorite, the Connect
    tab asks to **Add it to Node Controller and tune**, or to **Tune this
    once** (nothing saved).
- **Solo (no Node Controller running):** Node Talker tunes DVSwitch and M17
  itself, as Node Controller does.
  - **A DVSwitch favorite:**
    1. Starts the mode's gateway service if it isn't running.
    2. Runs `dvswitch.sh tune disconnect`, then `mode <MODE>`.
    3. For DMR, runs `tune <password>@<address:port>`, skipped when that
       network is already joined.
    4. Runs `tune <tg>` and links the digital bridge node.
  - **An M17 favorite** writes `USRP2M17.ini` (address from
    `M17Hosts.json`), restarts `usrp2m17` and links the M17 bridge node.
  - **One digital favorite is on the air at a time.** Tuning one drops
    every link except its bridge node and the private nodes.
  - **A guard** (every 5 s, the same rules as Node Controller) drops a bridge
    node that doesn't belong to what is tuned, links the tuned bridge again
    if it drops, and drops extra links to favorites.
  - **Bridge nodes and callsign:** the bridge nodes are found in `rpt.conf`
    (from the Analog_Bridge and USRP2M17 ports), and the M17 callsign in
    `USRP2M17.ini`. The **Digital** card on the Setup tab can set them, edit
    the DMR networks, and download or upload the favorites file.

instmon (2.63.0 and later) keeps `nodetalker*.conf` (and the older
`nodelisten*.conf`) in its Config library and installs each one under its
own name. An opt-in **Tune** card sets the mic and listen gains (-12 to
+12 dB) and the listen buffer. `--uninstall` removes the `outstreamcmd` line
and node 1921 too, and keeps the settings and favorites.

**The rename from Node Listen** (0.6.0). The service is now
`nodetalker.service`, the program is `/usr/local/bin/nodetalker.py`, and the
files are `/etc/asl_dvs/nodetalker*`. Installing over Node Listen moves the
settings, favorites and HTTPS certificate across. These keep working for
older tools:

- the old service name (`nodelisten.service` is an alias);
- the old program path (a symlink);
- the old settings and data paths (symlinks);
- a `[nodelisten]` copy of the settings;
- the `rpt.conf` lines (unchanged).

To go back to Node Listen 0.5.0, use instmon or the installer, which remove
Node Talker first, or run `sudo python3 /usr/local/bin/nodetalker.py
--uninstall` before installing it by hand. A node still on instmon 2.63.0
needs Full Update run twice: the first run updates instmon, the second
switches Node Listen to Node Talker.

## Node Talker for AMP

`amp_nodetalker_v*.py` (Node Listen for AMP before 0.3.0) is a fork of Node
Talker for a node that runs the
[Ampersand](https://github.com/Ampersand-ASL/amp-server) AMP server
(`amp-server`) instead of Asterisk.

- It is the same page (Listen, push-to-talk, favorites, the RX cleanup, the
  meters and the Audio check) with a different link to the node.
- It stands alone: the installer, instmon and the other tools don't install
  or use it.

```
sudo python3 amp_nodetalker_v0_3_7_20261101.py --install
```

1. Open `http://<pi-address>:8993`. It moves you to `https://`.
2. Log in with the root password or, when root has none, the password of the
   user that runs `amp-server`.
3. On the **Setup** tab, open **AMP link** and press **Set up for me**.

That adds one line (`nodelisten <password>`) to AMP's login file and AMP
reloads it within a second.

- The login file is AMP's `authFile`, by default `/etc/ampersand/auth.txt`.
  A backup goes in `/etc/asl_dvs/amp_nodetalker_backups/`.
- The login user stays `nodelisten`, so a node set up before the rename keeps
  working.

Node Talker then calls the AMP node over IAX2 as a private link, calling in as
node 1921:

- It hears everything the node passes, and push-to-talk goes out to the radio
  and every link.
- It reads the node number, the IAX port and AMP's web port and password from
  the running `amp-server` and its `amp-server.json`. **Advanced** on the
  same card sets them by hand.
- Links, Connect and Disconnect use AMP's web API.
- Favorites are AllStar node numbers, or a direct address
  (`iax:user@host:port/node,password`) for a private node.

## Node Talker Mobile

An optional Android app (Android 8.0 and newer) that opens only a Node
Talker page. Node Talker works the same in a browser; the app is for
phones that should keep receiving and transmitting with the screen locked.
It comes in phases:

1. **Shell (0.1.0):** a list of your nodes; the page opens with nothing
   else around it; Node Talker's own HTTPS certificate is trusted once, by
   its fingerprint, with no browser warnings after that.
2. **Receive in the background (0.2.0; needs Node Talker 0.6.10):**
   notification with Stop, reconnects, pauses for calls, Wi-Fi kept awake;
   Audio settings on the node list switch back to page audio, set the
   receive buffer and pick speaker or earpiece.
3. **Transmit in the app (0.3.0; needs Node Talker 0.6.11):** the page's
   push-to-talk keys through the app, works on plain HTTP too, and a
   tap-to-talk transmission keeps going with the screen locked.
4. PTT on the screen button or a volume key.

**Install a test build:** on the phone, open the repository's
[Releases](https://github.com/kd8pgk/ASL-DVS/releases), pick the newest
`android-v…` release and download `NodeTalker-….apk` (`NodeTalker-…-debug.apk`
before 0.3.2). Android asks to
allow installs from the browser once. From 0.3.1 every test build is signed
with the same key, so a new build installs over the old one and keeps your
nodes; going from 0.3.0 or older to 0.3.1 needs one uninstall first. (Signing
with a private release key, added in 0.10.27, was rolled back in 0.10.39; no
published build ever used it, so no uninstall is needed.)

**From the node itself (instmon 2.74.0 and later):** instmon downloads the
newest APK from GitHub into its library and lists **Node Talker Mobile** in
Components. On the phone, open instmon's page, log in and tap **Download APK**;
Android installs it. **Check GitHub** on the row fetches a newer one. Nothing
is installed on the Pi, and the app is not part of Full Update.

**Add a node:** the Pi's address (for example `192.168.1.50`), port `8993`,
and HTTPS if Node Talker uses it (needed for the microphone in page
audio). The first HTTPS connection shows the certificate's fingerprint;
check it on the Pi with:

  openssl x509 -noout -fingerprint -sha256 -in /etc/asl_dvs/nodetalker_tls/cert.pem

The source is in `android/`; the changelog is
[`nodetalker_android.md`](changelogs/nodetalker_android.md).

## Pibrary

Pibrary is a media library dashboard for a Pi Zero 2 W: Movies, Audio, PDF and Books tabs
over a USB drive or the SD card, with resume positions, played markers, a restorable
trash, a duplicate finder, drive health and an optional import from a plugged-in
drive. It is one stdlib-only file, `pibrary_v*.py`, and a common tool.

- Install: `sudo python3 pibrary_v0_20_1_20261229.py --install`, or from instmon.
  It listens on port 9000 (the port in `/etc/pibrary/pibrary.conf`). Install opens
  the port in `ufw` or `firewalld` and uninstall closes it.
- Login is on by default: sign in with the Pibrary password, or the node's root password
  until one is set. If the node has neither, login stays off (the log says so) and the
  page only reads until a password is set and Require login is turned on in Config.
  It serves plain HTTP, so keep it on a trusted network or VPN.
- Its settings and the library stay in `/etc/pibrary` and the library folder when it
  is uninstalled. It starts through the shared launcher (see below).
- instmon has a card and a library group for it, and Quiet System pauses it with the
  other web tools. The changelog is `changelogs/pibrary.md`.

## Updating from GitHub (instmon)

The **GitHub Updates** card in instmon reads this repo's file list directly.

- **Update channel** (instmon 2.50.0 and later): **Stable** (default) installs each
  tool's build from the stable list; **Testing** (opt-in) installs the newest
  file on `main`. On Stable, a tool newer than stable is left alone, and its row
  offers **Get stable** to go back. See "Release channels and checks" below.
- **After each update** Full Update watches the tool for 60 seconds (still running,
  not restarting, answering on its port) and puts the previous version back if it
  isn't steady.

- **Check GitHub:** shows the newest GitHub copy of each tool and whether it is newer than what is installed.
  - The full and Pi Zero 2 W builds get separate rows.
  - Rows for the build this Pi Zero 2 W isn't using are tagged "other build".
- **Update:** downloads one file into instmon's library. Every download is checked before it is saved: same file as GitHub's list, a version line, the right first line, a syntax check, and `--install` support. Nothing installs until you press Install.
- **Full Update:** updates every installed tool:
  1. Downloads and checks every new file before anything changes.
  2. Pauses the web tools.
  3. Goes one tool at a time: saves a copy of the installed file in the library, uninstalls it, then installs the new one. DMR_1701_Gateway is installed over the old one, so the hotspot programs it built stay. If the new one fails, it puts the old one back and moves on.
  4. Updates instmon last. A timer reinstalls the old instmon if the new one isn't answering after 90 seconds.
  5. Ends with a summary.

  New install scripts only go to the Scripts library. Full Update never runs them.
- **Quiet System / Restore:** pauses SysMon, the Dashboard, 44helper, Node Talker, Pibrary and any leftover Watchdog timer before a big upload or install on a small Pi.
  - Asterisk, the bridges, Allmon3, SSH and wifimon keep running.
  - Everything comes back automatically after 30 minutes.
- **Full quieting:** runs by itself before every install. It stops every service the node can do without, Asterisk
  and the bridges too, and clears the memory. The node is off the air until the install ends; then everything starts
  again. The network, SSH, tunnels, the firewall and instmon stay up. Swap is not touched.

To start using this on a node that has an older instmon, install the current
instmon once by hand. From then on, instmon updates itself.

## Release channels and checks

Every build lands on `main`, the **testing** channel. **Stable** is a list of
proven builds, one per tool, in [`channels/stable.json`](channels). instmon
reads it from version 2.50.0 on, with Stable as the default and Testing as an
opt-in; until then instmon keeps updating from `main`.

- **Releases and cosmetic builds.** `X.Y.Z` is a release. `X.Y.Z.N` is a
  cosmetic build (text, wording, colors or layout only). Cosmetic builds never
  go to stable and don't count below.
- **When a release becomes stable** (each tool on its own count; full and
  Pi Zero 2 W builds are separate):
  - four newer releases of that tool are on `main`, and it has been there at
    least 3 days; or
  - it has been the newest release for 14 days.
- **Overrides** in `channels/overrides.json`: `hold` keeps a release off
  stable; `hotfix` puts a release on stable at once.
- **instmon** is never older than 2.50.0 on stable, the first version that
  reads channels. A build still under an old file name is never promoted.
- The `promote-stable` workflow rewrites `channels/stable.json` after every
  merge to `main` and once a day. Each entry names the file, version, commit
  and git blob hash, so a node can fetch that exact file and check it. The
  rules are in `channels/rules.json`.

The `checks` workflow runs on every pull request (`python3
ci/check_repo.py --base origin/main` runs it locally). On the files the pull
request changes it runs `py_compile`, `pyflakes`, `node --check` on the page
JavaScript and `bash -n`, and checks that:

- each new file's version matches its name, has three or four parts, and ends
  in `-pi02w` only for the Pi Zero 2 W fork;
- the version is newer than the file it replaces, and a tool file is never
  changed in place;
- a cosmetic build changes only strings, not code;
- the README lists the file and its changelog names it at the top;
- each tool has one file, and the shared launcher text is the same everywhere;
- `channels/stable.json` is not edited by hand.

## The launcher

The Pi Zero 2 W builds and the common tools start through a small file,
`/usr/local/bin/asl_dvs_launch.py`:

```
ExecStart=/usr/bin/python3 /usr/local/bin/asl_dvs_launch.py /usr/local/bin/instmon.py
```

The launcher loads the tool as a module instead of running the file directly.
That way Python keeps the compiled copy in `__pycache__` and reuses it on each
start. Python recompiles by itself after an update. Launcher version 3
(instmon 2.43.0, wifimon 5.30, 44helper 0.0.181, SysMon Pi02w 6.13.67.13 and
Dashboard Pi02w 9.3.71.15) does this for a file whose name starts with a digit
too, such as `44helper_v….py`; version 2 recompiled those on every start.

The result is about half the memory and a faster start:

| Tool | Started directly | Through the launcher |
|---|---|---|
| SysMon (Pi Zero 2 W fork) | 54 MB | 26 MB |
| Dashboard (Pi Zero 2 W fork) | 45 MB | 25 MB |
| instmon | 34 MB | 21 MB |
| wifimon | 36 MB | 22 MB |
| 44helper | 48 MB | 26 MB |

Each tool writes the launcher when it installs. It removes the launcher on
uninstall once no service uses it any more.

### Memory savers

Launcher version 2 (written by SysMon Pi02w 6.13.67.3, Dashboard Pi02w
9.3.71.2, instmon 2.38.2, wifimon 5.24, 44helper 0.0.159 and installer v6.6)
adds three more savers. The service files do not change: the launcher starts
Python once more with the first two, in the same process.

| Saver | What it does | Off switch |
|---|---|---|
| `python3 -OO` | Drops the built-in help text (docstrings) from the loaded code. | `/etc/asl_dvs/launch_no_optimize` |
| `MALLOC_ARENA_MAX=2` | At most 2 memory pools instead of up to 8 per CPU core. Each pool keeps the memory its threads freed. | `/etc/asl_dvs/launch_no_arena_cap` |
| `malloc_trim` | 1 minute after start, then every 5 minutes, hands freed memory back to Linux. | `/etc/asl_dvs/launch_no_trim` |

To turn a saver off for every tool, create its file and restart the services:

```
sudo touch /etc/asl_dvs/launch_no_arena_cap
sudo systemctl restart sysmon nodecontrol instmon wifimon 44helper pibrary
```

Delete the file and restart to turn it back on. With `-OO`, the first start
after an update compiles the tool (and the parts of Python it uses) once more;
memory settles from the next restart on.

## Removing everything

```
sudo bash uninstall_all_v1_13_0_20261227.sh
```

This removes every tool except instmon. It leaves `/etc/asl_dvs/`,
instmon's library and every tool's config folder (`/etc/sysmon/`,
`/etc/wifimon/`, `/etc/44helper/`) in place. To remove instmon
afterwards, run its own `--uninstall`. If the SysMon Hardware tab (either build) turned off
the video driver or lowered GPU memory, it puts `/boot/firmware/config.txt` back
(reboot to apply).

## Files

| File | Build |
|---|---|
| `nodecontrol_v9_3_132_20261218.py` | Dashboard, full (current) |
| `nodecontrol_pi02w_v9_3_136_20261229.py` | Dashboard, Pi Zero 2 W (current) |
| `sysmon_v6_14_7_20261227.py` | SysMon, full (current) |
| `sysmon_pi02w_v6_13_118_20261229.py` | SysMon, Pi Zero 2 W (current) |
| `instmon_v2_134_3_20261230.py` | common |
| `wifimon_v5_72_0_20261229.py` | common |
| `44helper_v0_1_120_20261227.py` | common |
| `nodetalker_v0_17_23_20261226.py` | common |
| `noderecorder_v0_27_0_20261226.py` | common |
| `amp_nodetalker_v0_3_7_20261101.py` | AMP nodes only (stands alone). Archived 2026-11-13: no development for now |
| `pibrary_v0_20_1_20261229.py` | common |
| `termon_v0_2_11_20261224.py` | common (stands alone for now) |
| `nodemon_v0_12_1_20261227.py` | common |
| `lastheard_v0_85_0_20261229.py` | common |
| `dmrgate_v0_39_0_20261230.py` | common |
| `piper_dashboard_v0_19_0_20261226.py` | common |
| `routerflasher_v0_2_11_20261226.py` | PC only (not installed on a node) |
| `kindleflasher_v0_2_0_20261226.py` | PC only (not installed on a node) |
| `install_all_v7_12_0_20261227.sh` | common |
| `uninstall_all_v1_13_0_20261227.sh` | common |
| `confgetter_v1_0_3_20261116.sh` | common |
| `confputter_v1_0_0_20261027.py` | common |
| `wifi_menu_v3_1_20261011.sh` | common |

When there is more than one version of a tool, instmon and the installer
always pick the newest.

## Comment-stripped copies and changelogs

The scripts in this repo are comment-stripped copies: comments and docstrings
are removed, and the code is otherwise unchanged. A few comment lines stay
because something reads them:

- the first line (`#!...`) and a Python `coding` line;
- the title line of each `.sh` script (for example
  `# install_all.sh  v7.1  (2026-10-12)`): instmon reads a
  shell script's version from it.

Text inside strings is left alone, including files the tools write onto the
Pi, like service units and the launcher.

The change history of each script is in [`changelogs/`](changelogs), one file
per tool and build:

| Changelog | Scripts |
|---|---|
| [`sysmon.md`](changelogs/sysmon.md) | `sysmon_v*.py` (full) |
| [`sysmon_pi02w.md`](changelogs/sysmon_pi02w.md) | `sysmon_pi02w_v*.py` |
| [`nodecontrol.md`](changelogs/nodecontrol.md) | `nodecontrol_v*.py` (full) |
| [`nodecontrol_pi02w.md`](changelogs/nodecontrol_pi02w.md) | `nodecontrol_pi02w_v*.py` |
| [`instmon.md`](changelogs/instmon.md) | `instmon_v*.py` |
| [`wifimon.md`](changelogs/wifimon.md) | `wifimon_v*.py` |
| [`44helper.md`](changelogs/44helper.md) | `44helper_v*.py` |
| [`nodetalker.md`](changelogs/nodetalker.md) | `nodetalker_v*.py` (was `nodelisten_v*.py`) |
| [`noderecorder.md`](changelogs/noderecorder.md) | `noderecorder_v*.py` |
| [`amp_nodetalker.md`](changelogs/amp_nodetalker.md) | `amp_nodetalker_v*.py` (was `amp_nodelisten_v*.py`) |
| [`termon.md`](changelogs/termon.md) | `termon_v*.py` |
| [`nodemon.md`](changelogs/nodemon.md) | `nodemon_v*.py` |
| [`routerflasher.md`](changelogs/routerflasher.md) | `routerflasher_v*.py` |
| [`kindleflasher.md`](changelogs/kindleflasher.md) | `kindleflasher_v*.py` |
| [`lastheard.md`](changelogs/lastheard.md) | `lastheard_v*.py` |
| [`dmrgate.md`](changelogs/dmrgate.md) | `dmrgate_v*.py` |
| [`nodetalker_android.md`](changelogs/nodetalker_android.md) | `android/` (Node Talker Mobile) |
| [`nodecontroller_desktop.md`](changelogs/nodecontroller_desktop.md) | `desktop/` (Node Controller Desktop) |
| [`nullbrowser.md`](changelogs/nullbrowser.md) | `nullbrowser/` (Null Browser) |
| [`nullbrowser_android.md`](changelogs/nullbrowser_android.md) | `nullbrowser-android/` (Null Browser Mobile) |
| [`nulldownloader.md`](changelogs/nulldownloader.md) | `nulldownloader/` (Null Downloader, was Desktop Downloader) |
| [`nulldownloader_android.md`](changelogs/nulldownloader_android.md) | `nulldownloader-android/` (Null Downloader Mobile) |
| [`nullreader.md`](changelogs/nullreader.md) | `nullreader/` (Null Reader) |
| [`nullreader_android.md`](changelogs/nullreader_android.md) | `nullreader-android/` (Null Reader Mobile) |
| [`nullreader_reflow_android.md`](changelogs/nullreader_reflow_android.md) | `nullreader-reflow-android/` (Null Reader Reflow) |
| [`lastheard_android.md`](changelogs/lastheard_android.md) | `lastheard-android/` (Last Heard Mobile) |
| [`dmrgate_android.md`](changelogs/dmrgate_android.md) | `dmrgate-android/` (Gateway Mobile) |
| [`install_all.md`](changelogs/install_all.md) | `install_all_v*.sh` |
| [`uninstall_all.md`](changelogs/uninstall_all.md) | `uninstall_all_v*.sh` |
| [`confgetter.md`](changelogs/confgetter.md) | `confgetter_v*.sh` |
| [`confputter.md`](changelogs/confputter.md) | `confputter_v*.py` |
| [`wifi_menu.md`](changelogs/wifi_menu.md) | `wifi_menu_v3_1_20261011.sh` |

Every new version adds an entry at the top of its changelog.

## License

Licensed under [Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)](https://creativecommons.org/licenses/by-nc/4.0/). See [LICENSE](LICENSE).

You may share and adapt these files if you credit KD8PGK and don't use them for commercial purposes.
