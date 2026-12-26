# Node Talker changelog

Current file: `nodetalker_v0_17_23_20261226.py`. Newest entries first.

## 0.17.23 (2026-12-26)

- **Listen from**, a new choice on the RX card of the Setup tab: **Main feed (as now)** or **Node 1921**, the way Pi-Piper and Node Recorder get their audio. The main feed stays the usual one, and nothing changes until you pick node 1921. It is one setting for the node, saved in its config as `listen_from`, and it applies without a restart.
- **It changes over at a pause**, not in the middle of a transmission, and only once node 1921 is linked.
- **It goes back to the main feed by itself** when node 1921 is not linked or not set up, or after 2 seconds of a keyed station that is heard on the main feed only (15 seconds when the key-up state from Asterisk is missing). It returns to node 1921 once audio has come through it again. After 3 such silences within an hour it stays on the main feed until the hour is over. Your own transmissions, IDs and announcements do not count as a fault.
- The card says which feed is playing, why it went back, how often and when last. The feed light in the header says **node 1921** or **main feed**, and turns yellow after going back.
- If the main feed stops arriving, node 1921 carries on alone.
- `rpt.conf` is not changed and the main feed keeps arriving, so **Compare feeds** works with either choice.
- New tests: `ci/test_nodetalker_listenfrom.py`.

## 0.17.22 (2026-12-26)

- **Compare feeds**, a new card on the Setup tab. Node audio reaches the Pi twice: on the main feed (`outstreamcmd`), which Listen plays, and through node 1921, which Pi-Piper and Node Recorder use. The card listens to both for 5, 15 or 60 minutes and shows whether node 1921 could replace the main feed. It only measures: Listen, Talk, recording and `rpt.conf` are not touched.
- For each transmission it shows who keyed (your own, a node, EchoLink, a bridge, or no key-up for an ID or tone), the delay, the difference in level and sound, gaps, and anything heard on only one feed.
- The last 8 transmissions can be played from either feed, starting at the same moment, before the RX cleanup. The clips are at most 10 s, need a login, and are held in memory only until an hour after the run.
- The result says what was not heard yet (another station, your own transmission, an ID). **Copy result** copies it as text.
- Nothing runs and nothing is kept while no comparison is on.
- New tests: `ci/test_nodetalker_feedcheck.py`.

## 0.17.21 (2026-12-26)

- **Who keyed up, for Pi-Piper.** A new local route, `/api/local/keyups`, lists the last key-ups with their start, end and node, and says whether it was a linked node, EchoLink, a bridge or a radio on this node. EchoLink stations come with their call sign. It answers only on this computer and only with the suite's local key.
- It uses the key-up state Node Talker already reads from Asterisk, so it adds no work when nobody asks.

## 0.17.20 (2026-12-25)

- **Kerchunk log: key-ups after a quiet spell are logged.** After 20 s without audio Node Talker stops asking Asterisk who is keyed; the audio that woke it again belonged to a key-up it then threw away as incomplete. That key-up now counts from its first audio, with the node that keyed. One that ended before Asterisk could answer is logged from its audio alone, without a node. Audio with no key-up behind it (an ID or a courtesy tone) stays out.
- **Short key-ups on a busy channel are caught.** New audio asks Asterisk at once instead of at the next quarter second.
- Still not seen: a key-up with no audio at all when the channel has been quiet for 20 s. The Kerchunks card says so.
- **Drop kerchunks from Listen: 0.1 to 0.5 s are gone.** They never dropped anything, because a kerchunk is known to be over only 0.6 s after its audio ends. A node set to one of them now uses 1.0 s, so Listen there lags by 1.0 s; a quiet time limits that to the first transmission after a pause.
- **The Balancer never turns Listen on.** It started Listen for each measurement and left it on, so it could undo a Disconnect. It now measures only while you listen, and drops a measurement when you stop.
- **The Balancer rests.** After three measurements in a row with nothing to change it waits 30 minutes, or until you connect to another node or change a setting. A minute without enough speech does not count. While it waits it does not check the Pi's load, hold the screen on or keep other phones from balancing.
- **Reset on the Kerchunks card** says what it does: it clears the list and the labels. It named a backup file and a running test that no longer exist.
- New tests: `ci/test_nodetalker_keyups.py`.

## 0.17.19 (2026-12-25)

- **Quick buttons card** on the Setup tab, in the browser and in Node Talker Mobile. It is hidden at each start; **Show** opens it and **Hide** closes it.
- The buttons sit in rows of three. Every tool page that answers on the node has one: Node Monitor, DVSwitch, Cockpit, M17, Node Controller, SysMon, Install Monitor, WiFiMon, 44helper, Last Heard, Node Recorder, Terminal Monitor, Pi-Piper and Pibrary. A tool that is stopped or not installed has no button.
- Node Monitor, DVSwitch and Cockpit moved here from the System card.
- Each button opens on the port and with the scheme (http or https) the tool announces. A tool that announces nothing is looked for on its usual port; for Node Controller that is its own port setting.

## 0.17.18 (2026-12-24)

- **Net mode** for incoming audio, asked for by Pi-Piper: holds up to an hour of pieces waiting to be read, in place of 40 pieces. It stays on for 15 minutes after the last request that asks for it.

## 0.17.17 (2026-12-23)

- **Split level can be set.** The local receive route takes the split level (3 to 50% of the speaker's loudness, 15 as before) and the noise floor (50 to 3000, 400 as before) under which audio counts as a pause, so Pi-Piper can change them while running. A second local route gives the current level and pause point for Pi-Piper's level bar.

## 0.17.16 (2026-12-23)

- **Login focus.** The cursor goes to the password box whenever the login screen shows.
- **Received audio in pieces.** For Pi-Piper's Talk tab, a transmission is now handed over while it is still going on: cut at a quiet pause once a piece is 2.5 s long, or at 8 s at the latest (was one clip at unkey, up to 60 s). Text arrives sooner; a word can be split when the 8 s limit is hit. The last 40 pieces are held.

## 0.17.15 (2026-12-23)

- **Local key made at start.** `/etc/asl_dvs/local_api.key` is now created when Node Talker starts. Before, it was only made when Node Talker first called Node Controller, so on a node without one, Pi-Piper's Send to radio and Talk tab said "No local key yet" every time.

## 0.17.14 (2026-12-23)

- **Received audio for Pi-Piper.** A new local route, `POST /api/local/rx` (this node only, with the local key), hands over what node 1921 transmits, one clip per transmission (1 to 60 s, the last 10, in memory). Clips are collected only while something has asked in the last 90 s, and not while Node Talker is transmitting. Nothing changes on the radio side.

## 0.17.13 (2026-12-23)

- **Audio from Pi-Piper on the transmit node.** A new local route, `POST /api/local/speak` (this node only, with the local key), takes 8 kHz 16-bit mono audio and transmits it on node 1921 as "Pi-Piper". It goes through the same checks as PTT: PTT lock, transmit node ready and linked, busy-channel lockout, someone else talking and the transmit time-out; a clip longer than the time-out is refused. TX gain applies. Local action `speak-stop` ends it. It does not send the phone-call open tones.

## 0.17.12 (2026-12-17)

Last Heard on a swipe in Node Talker Mobile. This is a release: page logic and a new status field.

- **`/api/status`** (logged in) carries `lastheard`: `{port, scheme}` when Last Heard is running on the node, else `null`. It is read from the tool announcement Last Heard writes (`/run/asl_dvs/tools/lastheard.json`) with `tool_ports` from `shared/confio.py` (now copied into Node Talker), which also checks the process is alive; kept 10 s.
- **Connect tab, in Node Talker Mobile 0.17.12 or later only:** a swipe right (finger left to right, 60 px or more, mostly sideways, not starting on a field, a list or the talk card) or the new **Last Heard** button at the top of Connect asks the app to show Last Heard above the tab bar. Tapping any tab closes it first. In a browser or an older app nothing changes and the button stays hidden.
- Tests: `ci/test_nodetalker_local.py` adds `LastHeardPeer` (a running Last Heard, stale and bad announcement files, the 10 s cache).

## 0.17.11 (2026-12-17)

A local entry point so Last Heard can tune a node that runs Node Talker without Node Controller. This is a release: a new route.

- **`POST /api/local/action`**, the same shape as Node Controller's local API: only from the node itself (a loopback peer, not through a proxy) and only with the node's shared local key (`/etc/asl_dvs/local_api.key`, 32 characters or more, compared in constant time). Anything else gets 403 and a log line.
  - `fav-tune` `{mode, num, net, module, label}` tunes a favorite: the saved one when it matches (mode, number, DMR network, M17 module), else the same way the Tune card does. It waits for a recording like the page does, and says to tune from Node Talker when the recording needs a confirmation.
  - `tune-status` answers with what Node Talker is on (mode, target, name), whether Node Controller is running, the node number and its AllStar links.
- Tests: `ci/test_nodetalker_local.py` (new, in the checks workflow) covers the key, loopback and proxy refusals, the favorite match and the status reply. `ci/test_security.py` marks the local route in Node Talker's entry.

## 0.17.10 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Log fold (Setup tab):**
  - **Download log** saves the whole log: the service journal (`journalctl -u nodetalker.service`), or the in-memory lines when there is no journal. New route `GET /api/log/download` (login required), gzip when the browser takes it.
  - **Copy last 200** (was Copy log) copies the last 200 lines under a header line with the tool, version, node and time. It still copies through Node Talker Mobile.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.17.9 (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once. A login from the internet or through a proxy writes only the https cookie.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.

## 0.17.8 (2026-12-11)

Old copies retired (phase 4). This is a release: files the tool used to keep for old versions are no longer written or read.

- **No more copies for Node Listen.** Settings are saved in `[nodetalker]` only; the `[nodelisten]` copy is no longer written (it is taken out of `nodetalker.conf` at the next save) or read. The favorites are no longer mirrored to `nodetalker_favorites.json`, and a missing `nodetalker_favorites.conf` is no longer filled from that file (`.conf` has been the favorites file since Node Listen 0.5.0, and every tool that reads Node Talker's favorites reads it first). At start the leftover `nodetalker_favorites.json` and the old-name links (`nodelisten.conf`, `nodelisten_favorites.*`, `nodelisten_tuned.json`, `nodelisten_restore.json`, `nodelisten_tls`, `nodelisten_backups`) are removed, and old-name files are no longer moved across.
- **Kept on purpose:** `/usr/local/bin/nodelisten.py` and the `nodelisten.service` alias, because `rpt.conf` on nodes hooked before the rename still runs the feed by that name, and the old `; nodelisten:` notes in `rpt.conf` are still recognized.

## 0.17.7 (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/nodetalker.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.

## 0.17.6 (2026-12-11)

Shared node certificate. This is a release: which certificate the tool serves changed.

- **One HTTPS certificate for the whole node.** With HTTPS on, Node Talker now serves the node's shared certificate in `/etc/asl_dvs/tls/node/` (shared `tls_node_dir`, `shared/confio.py`). When the folder is first made it takes Node Talker's own certificate, so Node Talker Mobile keeps trusting the node with no new prompt. If the folder cannot be made, `nodetalker_tls/` is used as before; it is never removed. `ASL_DVS_NODE_TLS` sets another folder.

## 0.17.5 (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Working data moved out of `/etc/asl_dvs/` to `/var/lib/asl_dvs/nodetalker/`** (0700): `nodetalker_backups/` (the `rpt.conf` backups), `nodetalker_restore.json`, `nodetalker_bursts.csv`, `nodetalker_tuned.json`, `nodetalker_balance.json` and `nodetalker_setup.json`. Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. A file an older version writes again at the old path is moved back at the next start. Settings, favorites and the certificate stay in `/etc/asl_dvs/`. The old-name (`nodelisten_*`) move runs first. `NODETALKER_DATA_DIR` sets the new folder; with only `NODETALKER_CONFIG_DIR` set (the tests), nothing moves. Nothing moves when Asterisk starts the `--feed` helper.

## 0.17.4 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Saving settings keeps what it does not know.** The settings file is now updated in place with the shared `ini_update` (`shared/confio.py`): the tool's own keys get their new values and any missing key is added at the end of its section, while comments, other sections and keys this version does not know are left as they were. A key that a newer version wrote is no longer dropped when an older version saves. A file that cannot be read as settings at all is still written fresh. A line break in a value is folded onto one line, so a value can never add a key or a section. Both the `[nodetalker]` section and the `[nodelisten]` copy for older versions are updated this way.

## 0.17.3 (2026-12-10)

Zello is a mode on the Tune card and in favorites. This is a release.

- **Tune card: ZELLO.** Pick ZELLO, then a channel from Node Controller's saved Zello channels (its `[ZELLO]` section) or type a channel name (1 to 128 characters, no `|`). **Connect** sets the bridge's channel (`ZELLO_CHANNEL` in asl-zello-bridge's settings, 0600), reloads systemd and restarts the bridge only when the channel changed or the bridge was stopped, then links the Zello bridge node. **Disconnect** unlinks the bridge node; the bridge stays on its channel.
- **Favorites.** A Zello channel can be saved as a favorite (section `[ZELLO]`, `label|channel`) and connected from the Connect tab.
- It needs the bridge set up on 44helper's Zello tab first, and says so when it is not.
- Node Recorder keeps exact copies of the new functions and of the changed favorite and tune functions.

## 0.17.2 (2026-12-10)

The link badge shows the Zello channel. This is a release.

- **ZELLO badge.** While the Zello bridge node is linked, the link badge reads ZELLO and the channel, in orange, like SVX shows its talk group. It adds who is talking on Zello, "logging in", "not ready" or Zello's error while the bridge is not on the channel, and "bridge stopped" when asl-zello-bridge is not running.
- **Shared reader** `zello_bridge_state` (`shared/confio.py`, copied unchanged, as in SysMon and Node Controller) reads the bridge's journal; `zello_now` keeps the answer for 3 seconds. Node Recorder keeps exact copies of `zello_text` and `zello_now`.

## 0.17.1 (2026-12-10)

Node Talker knows the Zello bridge node. This is a release.

- **Zello bridge node.** `bridge_nodes` now also finds the Zello bridge (asl-zello-bridge): first by the USRP ports in its settings (`USRP_RXPORT` and `USRP_TXPORT` in `/etc/systemd/system/asl-zello-bridge.service.d/override.conf`, 34012/32012 when they are not set) matched against `rpt.conf`, then by Node Controller's fifth bridge field, then node 1918 when `rpt.conf` has it.
- **Fix: SvxLink bridge from Node Controller.** When `rpt.conf` did not name the SvxLink bridge, Node Talker took Node Controller's third bridge field, which is the Phone bridge. It now takes the fourth, the SvxLink one.
- The Zello bridge counts as one of the node's own links: the link badge does not show it as an ASL station, and it says "Bridge linked, nothing tuned" when only the bridge is linked.
- New `_zello_env_words` and `_zello_env` read the bridge's settings file the way systemd does (quotes, escapes, `%%`). Node Recorder keeps exact copies.

## 0.17.0 (2026-12-06)

The SVX badge keeps its talk group. This is a release: how the SvxLink status is read changed.

- **Shared reader** `svx_log_state` (`shared/confio.py`, copied unchanged into Node Talker, Node Monitor and the full Node Controller). It reads `/var/log/svxlink` from the end backward, in chunks, up to 4 MB, until it has both the latest login state and the latest `Selecting TG`; when the log was just rotated it carries on into `/var/log/svxlink.1`. Before, only the last 256 KB was read, so on a busy reflector the two lines scrolled out and the TG showed as unknown.
- **SVX badge** (`svx_text`) uses it, so it reads `TG n` reliably, `reflector not connected` while the reflector is down, and `no talkgroup` after TG 0.
- **Custom USRP ports.** The SvxLink bridge node is now also found from `USRP_TX_PORT` and `USRP_RX_PORT` in SvxLink's `UsrpLogic.conf` (not only 34000/32000), so a node that 44helper wired on other ports still gets its badge.
- `svx_events` is unchanged: Node Recorder keeps an exact copy of it.

## 0.16.3 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. Same behaviour as before; it is now the shared copy.
- **Launcher** writes go through the shared `launcher_write`, the shared atomic write, as before; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.16.2 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **One password check for every tool.** The check already held a lock around `crypt(3)`; it is now the shared `CryptCheck` from `shared/confio.py`, the same code as the other tools.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_parse_ip` and `page_answers` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 0.16.1 (2026-12-01)

SvxLink tuning works from the page. This is a release: the page logic, the favorite routes and the SVX connect changed.

- **The Tune card works for SVX.** Picking SVX stopped the page with an error (the mode had no hint, list name or number pattern), so the list stayed on "Loading..." and Tune never turned on. SVX now has all three: the hint reads "TG number", the saved talkgroups are listed, and a typed talkgroup of 1 to 9 digits can be tuned.
- **SVX favorites tune SvxLink.** A saved SVX favorite on the Connect tab was sent to Asterisk as an AllStar link (`ilink 3 SVX|240`). It now sends the talkgroup to SvxLink, and its Disconnect releases the talkgroup.
- **SVX favorites are kept.** They were written to `nodetalker_favorites.conf` under `[SVX]` but dropped when the file was read back. They now read back.
- **The bridge node is linked.** Tuning a talkgroup now links the SvxLink bridge node (1900, or the one found as before) to the node first when it is not linked, so the talkgroup is heard. Disconnect releases the talkgroup and unlinks the bridge again only when Node Talker linked it; a bridge that was already linked is left as it was. With no node set, the talkgroup is still sent, as before.
- Tests: `ci/test_nodetalker_svx_tune.py` covers the page tables, the favorite round trip, the favorite routes and the bridge link.

## 0.16.0 (2026-11-26)

Last Heard links name their network. This is a release: the Last Heard link carries a new part after `#`.

- **Named Last Heard.** The Last Heard button opens its link with a `#nc-name=` part: the network's name for a DMR network, or the mode (ASL, YSF, D-STAR, XLX, P25, NXDN, FCS, M17). Browsers never send the part after `#` to the server, so the page opened is the same. Node Controller Desktop uses it to name the Last Heard panel.
- Nothing else changes.

## 0.15.0 (2026-11-24)

Node Talker joins the shared login. This is a release: the login cookie and where sessions are kept change.

- **One login for four tools.** Node Talker now uses the `asl_dvs_session` cookie and the shared `/run/asl_dvs/auth_session.json` that Node Controller and SysMon already use, so a login on any of them opens the others, and any logout or a root password change ends every session.
- **Shared lockout.** Failed logins are counted in the same shared file, so a wrong password tried on one tool counts on all of them (5 s doubling to 300 s after 5 mistakes). Internet logins keep their own 20-in-10-minutes limit.
- **Sessions survive a restart.** They were kept in memory before; the shared file lives in `/run`, so they last until the node reboots.
- **Node Talker Mobile.** The app sends whatever cookie the node sets, so it needs no change; log in once after the node updates.
- **Mixed versions.** An older Node Talker keeps its own `nodetalker_session` cookie and its own memory store; the two do not interfere.
- **Shared code.** The `auth_*` helpers are copied from `shared/confio.py`.
- **No shared folder.** If `/run/asl_dvs` cannot be written (a test run as a normal user), the tool keeps its sessions and lockout in memory for itself, as it did before, and logs it once.

## 0.14.3 (2026-11-23)

The node's own address goes to Node Talker Mobile, so the app can still connect when the host name will not resolve. This is a release: `/api/internet` has a new key.

- **`lan_ips`.** `/api/internet` now lists the node's private IPv4 addresses (at most 4). They come from the Wi-Fi link file wifimon 5.58.0 writes (`ips`); with an older wifimon, or no file, Node Talker reads them itself (`ip -4 addr`). VPN and container interfaces are left out. The page already shows what it needs, so it is unchanged.
- **Nothing else changes.** An older app ignores the new key.

## 0.14.2 (2026-11-23)

The AllStarLink registration light now tells the truth and uses the same code as SysMon. This is a release: the registration verdict changed.

- **Every node in `rpt show registrations` counts.** Node Talker used to look only at its own node. It now reads the whole list, like SysMon: when any listed node is rejected, timed out or unregistered, the light is red and the line names the node. Its own node missing from the list is also red.
- **Node Controller's registration is no longer trusted.** The service rows may still come from Node Controller's file, but the registration verdict is always read here, so an old or differently-parsed answer from another build cannot show "Registered" while SysMon says otherwise.
- **Shared parser.** `reg_nodes` and `reg_verdict` in `shared/confio.py` replace the private `reg_parse`; SysMon (Pi Zero 2 W build) uses the same two. A port in the host column (`host:4569`) or a host name is never read as a node number, "Request Sent" and "Auth. Sent" are "not known yet" (not registered, not red), and "No Authentication" is red.
- Tests: `ci/test_nodetalker_services.py` covers all nodes, ports in the host column, the detail text and the file's registration being ignored.

## 0.14.1 (2026-11-23)

The speed code is now the shared one. This is a release: every GET reply carries a new header.

- **`X-Work-Ms` on every GET reply**, not only the status; the page still subtracts it before it judges the link.
- **Shared code.** The manager session, the refresher and the tag helpers come from `shared/confio.py` (`AmiCmd`, `ami_or_cli`, `Warm`, `etag_of`, `etag_match`, `etag_stable`, `with_work_ms`), the same code Node Recorder 0.18.0 and SysMon use. The private `_ami_*` copies are gone.
- Nothing else changes.

## 0.14.0 (2026-11-23)

The page answers faster and feels less laggy. This is a release: the status route, the page's polling and its page logic changed.

- **The slow reads left the request.** While a page is open, a background thread builds the full status once a second, so the Asterisk link list, Node Recorder's state, Node Controller's tuning state, the bridge nodes, the SvxLink log and the open-port checks are kept current. A status request now takes the kept answer (up to 8 s old, normally under 3 s) instead of starting a process or an HTTP call itself. When nothing has been kept yet, or after an action, it reads on the spot as before. The refresher rests 30 s after the last status or `whoami` request, and an action (link, tune, disconnect) wakes it at once.
- **No process per link check.** `rpt lstats` goes through one kept Asterisk manager (AMI) connection instead of starting `asterisk -rx` each time. It reconnects by itself, closes after a minute without use, and falls back to the command line when the manager login is missing, refused (not retried for 5 min) or fails (not retried for 30 s).
- **A steady status costs almost nothing.** The tag of `/api/status` ignores the values that tick every second (`uptime`, `last_rx_age`, `listener_list`), so an unchanged status answers 304. The ticking values travel in the `X-Volatile` header, also on a 304, and the page puts them back. The reply body still carries every field, as before, for other clients.
- **Slow server is not a slow network.** Every status reply carries `X-Work-Ms` (the server's own time). The page subtracts it before it judges the link, so a busy node no longer makes the page poll up to 8 times slower.
- **Polled faster.** The status is asked every 1 s (was 1.5 s) while busy and every 2.5 s (was 5 s) when settled. The slow-link factor, the busy rules and the pause in a hidden tab are unchanged.
- **Less work on the page.** Text and classes are written only when they changed, the link table is rebuilt only when its rows changed, and the 100 ms gap timer and the 2 s availability timer do nothing in a hidden tab.
- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304 to a matching `If-None-Match`, so a reload does not download the 97 KB (73 KB light) again. Replies from `/api` stay `no-store`. The fonts stay inside the page.
- **`rpt.conf` is parsed once per text** on the status path (it was parsed on every request).
- Nothing else changes: the same routes, fields, login and audio paths.
- Tests: new `ci/test_nodetalker_speed.py` (the manager session against a stand-in for Asterisk, the fast reads and the refresher, the tags and the volatile header, the page tag, the page script rules). `ci/test_nodetalker_slowlink.py` follows the page tag and the new sample call.

## 0.13.0 (2026-11-23)

An Internet access section in Setup, for reaching Node Talker from outside the home network through a Cloudflare Tunnel. This is a release: a new setting, a new route and new page content.

- **Allow logins from the internet.** The `allow_wan` setting (it already existed, but only through the settings route) is now a checkbox under Setup, Internet access. It stays off by default. With it on, requests that arrive through a tunnel running on this node (from 127.0.0.1, with Cloudflare's headers) may log in, over https only, as before.
- **Fixed address.** New setting `public_hostname`: a host name such as `node.example.com`, or empty. The Android app uses it, and the card shows it as the address.
- **Status.** New route `/api/internet` (login needed) and a block under the checkbox: whether a tunnel is found and connected, the address, how many internet logins worked and failed in the last 24 hours, the last login and last failure with their address and age, and warnings.
  - **Tunnel.** Found by asking `cloudflared`'s own metrics port (20241 to 20245 on 127.0.0.1) whether it is ready, or by `cloudflared.service` being active.
  - **Quick tunnel.** A running quick tunnel reports its `trycloudflare.com` address through the same port; Node Talker shows it, only when it has the expected form, and says it changes when the tunnel restarts. A fixed address takes its place when set.
  - **Warnings.** Listen without logging in is on while the internet is open; no tunnel on this node; requests through the tunnel without https.
- **Log and counts.** Every internet login and failure is counted by the visitor's address (the one Cloudflare gives, not the tunnel's) and still written to the log as before. The login limits for the internet, the Secure cookie and the refusal over plain http are unchanged and are now covered by tests.
- **Tests.** New `ci/test_nodetalker_internet.py`: the setting's checks, the tunnel probe against a stand-in for `cloudflared`, the status, and requests with Cloudflare headers (refused while off, counted, wait after repeated failures, cookie flags, plain http refused).
- Nothing else changes. Node Talker Mobile 0.13.0 uses the address: it asks `/api/internet` while on the home network and keeps the tunnel address as the node's away address.

## 0.12.0 (2026-11-23)

Listen gets three ideas from the Ampersand linking project's notes on jitter buffers, packet-loss concealment and kerchunk filtering. This is a release: Listen's buffering, its gap handling and the kerchunk filter changed, and there are three new settings (Setup tab, Listen).

- **The Listen buffer adapts.** The page measures how evenly the audio chunks arrive (the same smoothed deviation RFC 3550 uses) and sets the buffer from it. It starts at the Listen buffer (`jitter_ms`), which is now the most it will grow to, and settles lower on a steady link, down to 0.12 s, after about 3 seconds of audio. It changes only when the channel is silent: a silent chunk is dropped to shrink the buffer, or a short silence is added to grow it, so no speech is cut or stretched. After a real gap it starts again at the size the measurement now suggests. Setting **Adapt the Listen buffer to the connection** (`jitter_adapt`, on by default) turns it off, which gives back the old fixed buffer.
- **Short gaps are filled.** After every stretch of speech, Listen also queues up to 60 ms of a continuation of the last sound, found by matching the last pitch period (66 to 200 Hz) and fading out after 10 ms. If the next chunk arrives on time, the continuation is cancelled before it starts. If the chunk is late by less than 60 ms, the continuation covers the gap and the audio resumes 12 ms after the chunk arrives, instead of waiting for a full buffer. Noise and unvoiced sounds are not continued, and a gap longer than 60 ms is silent as before. Setting **Fill short gaps in Listen audio** (`rx_plc`, on by default).
- **Kerchunk filter that waits only when it must.** New setting `kerchunk_quiet_sec` (0, or 5 to 600; the page offers Always, 10 s, 30 s, 1 min, 5 min). With 0 (the default) every transmission waits, as before. With a quiet time, only the first transmission after that much silence waits and is checked; a reply that starts sooner plays at once with no added lag. A transmission that lasts past the check plays in full.
- **Page status.** `/api/status` carries `jitter_adapt` and `rx_plc` so the page, including a public Listen page, follows the settings.
- **Android.** The app's own listening has the same three changes in Node Talker Mobile 0.12.0; the app uses its Buffer setting as the most the buffer will grow to.
- Nothing else changes. Not copied to any other tool.

## 0.11.1 (2026-11-22)

The **Node Mon** quick link works again: it opens **https**, because Node Monitor serves TLS only. This is a release: the address a link opens changed.

- **Node Mon** and **Cockpit** open `https://<host>:<port>/`; before, Node Mon opened `http://` and got no answer. The SysMon link on the tune card opens https too.
- The console message after `--install` says `https://`.
- Node Controller and InstMon links stay on http (the full-build Node Controller has no TLS; the Pi Zero 2 W one sends http on to https).
- Nothing else changes.

## 0.11.0 (2026-11-21)

Node Talker tunes SvxLink, the same way Node Controller does. This is a release: there is a new tune mode and new service actions.

- **SVX tune mode.** Pick a talkgroup (1 to 999999999), connect it and disconnect it, as for the other modes. Saved SvxLink talkgroups from the `[SVX]` section of `/etc/asl_dvs/asl_dvs.conf` are listed, the same list Node Controller uses. A favourite is stored as `SVX|<talkgroup>`.
- **Connect and release** send the same commands to SvxLink's control device as Node Controller: `91<talkgroup>#` to tune, and `910#` then `9#` to release. Anything else is refused, and no command is sent if the control device is missing.
- **Services tab.** SvxLink (`svxlink-usrp`) has Start and Stop buttons, with a confirmation. Restart works as for the other services.
- **Nothing else changes.** The SvxLink bridge and its status are as before.
- The code is copied from Node Controller, not shared, so the two can be changed separately.

## 0.10.51 (2026-11-17)

Node Recorder now records your own transmission. This is a release: Node Talker sends the transmit audio to a second place.

- **The problem.** Node Recorder records what node 1921, Node Talker's transmit node, hears from its links. Your own voice goes into node 1921, so it never came back out, and a recording held only the other side. A call to the parrot node gave the parrot's reply and none of your call.
- **The fix.** Every USRP packet Node Talker sends to Asterisk for a transmission (the audio, and the silence that follows when you unkey) is also sent to Node Recorder's audio port, 127.0.0.1:9995, the same port that already carries the received audio. A recording then holds your call, followed by the reply.
- **Nothing changes for Asterisk.** The packet to the node is sent first and unchanged. If Node Recorder is not running, the copy is dropped and the transmission is not affected.
- **Both directions at once.** Your audio and received audio share one stream, so they are laid end to end. If both are heard at the same moment they are interleaved, not mixed. Node Talker's busy lockout, which is on by default, stops you from transmitting while the channel is busy, so this is rare.
- **Node Recorder is unchanged.** It already accepts these packets on that port.

## 0.10.50.1 (2026-11-16)

The Node Monitor quick-link button reads **Node Mon** instead of Nodemon. This is a cosmetic build: the button's text changed and nothing else, so the file name stays and it does not go to stable on its own.

- The button still opens Node Monitor on port 7777, in the same place. Node Monitor's own title stays "Node Monitor".
- Nothing else changes.

## 0.10.50 (2026-11-16)

The link badge under the push-to-talk button knows the SvxLink bridge. This is a release: the status reply for a link to that node changed.

- **A link to the SvxLink bridge node (1900) shows `SVX` and the tuned talkgroup**, for example `SVX  TG 240`, instead of `ASL` and `Node 1900`. The badge is lime, like Node Controller's SVX tab.
- **The talkgroup is read from SvxLink's own log** (`/var/log/svxlink`): the last talkgroup it selected, whether the reflector login is up, and whether the reflector link is on. Nothing is guessed. The label says what is known:
  - `TG 240`: logged in, talkgroup picked;
  - `no talkgroup`: logged in, none picked (talkgroup 0);
  - `reflector link off`: logged in, the link switched off;
  - `reflector not connected`: not logged in to the reflector;
  - `talkgroup unknown`: the log cannot be read or says nothing yet;
  - `SvxLink stopped`: the service is not running.
- **With an AllStar node linked as well,** the AllStar node stays the main badge and the SVX talkgroup goes in the small tag after it, the way an M17 reflector does.
- **Finding the node:** the node on USRP ports 34000 and 32000 in rpt.conf, else the third bridge node saved by Node Controller, else 1900 when rpt.conf has it. A node with no SvxLink bridge shows 1900 as an ordinary AllStar node, as before.
- Nothing else changes.

## 0.10.49 (2026-11-16)

The Allmon3 quick-link button on the Setup tab is replaced by **Nodemon**, which opens Node Monitor (port 7777). This is a release: the page asks which tools are answering, and that check changed.

- **Nodemon** appears in the links row only while Node Monitor answers on port 7777, like Cockpit. A node without Node Monitor shows nothing there.
- **Allmon3** is no longer offered here. The DVSwitch and Cockpit buttons are unchanged.
- Node Talker still updates Allmon3's node list (`allmon3.ini`) as before; only the button went.
- Nothing else changes.

## 0.10.48 (2026-11-13)

Fixes a login that succeeded and then was refused on an https page. This is a release: the server's cookie reading changed.

- **The cause.** Since the session rules moved onto the common model, the cookie on an https page is named with `__Host-` in front. A browser that still held the old cookie of the same name without the prefix (written by an earlier version, good for 12 hours) sent both, and the server read the old one first, so the new login was thrown away: the password was accepted, then every request got 401 and the login screen came back.
- **The fix.** The server now reads the `__Host-` cookie first and uses the old name only when there is no prefixed one. Nothing needs clearing in the browser.
- **Nothing else changes.**

## 0.10.47 (2026-11-13)

HTTPS code moves to the common code (`shared/confio.py`, the `tls_*` functions the other tools use) and the page answers plain HTTP from this Pi itself. This is a release: the server's connection handling changed.

- **Plain HTTP from the Pi itself is served.** Before, a plain request from the node (a health check, a script, a tunnel on this Pi) was answered with a redirect to https. Plain HTTP from any other address still gets a redirect to https.
- **The cookie's Secure flag follows the connection.** A request over https gets the Secure, `__Host-` cookie; a plain request from the Pi itself does not.
- **The login page note says "See the log"** (it named the Node Talker log before) when https could not start.
- **Nothing else changes.** Same certificate, same port, same `https` setting and fall back to plain HTTP with the note on the login page.

## 0.10.46 (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as the other tools will use). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use (before, its life was fixed at the login and the browser dropped it 12 hours after the login even while the page was in use).
- **Any Log Out ends every session.** There is no separate "log out everywhere"; the one Log Out button signs out all browsers.
- **A root password change ends every session.** The page asks for the new password.
- **Safer cookie.** Only a hash of each session's key is kept in memory (at most 50 sessions); on an https page the cookie is named with `__Host-` in front (Secure, no domain).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s; a login that works clears it. Many failures from the internet in 10 minutes also pause internet logins.
- **Nothing else changes.** Same password, same login request.

## 0.10.45 (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 0.10.44 (2026-11-13)

The Services card uses Node Controller's answer when it is running. This is a release: the server's source of data changed.

- **Node Controller's answer, when it is fresh.** Node Controller pi02w 9.3.114 writes `/run/asl_dvs/services.json` every 15 s with the five services and the registration. Node Talker reads it when it is no older than 45 s (or three of its own intervals), and the card's footer then says "Source: Node Controller (8 s old)". When the file is missing, old, from the future or not exactly what is expected, Node Talker checks systemd and Asterisk itself, as in 0.10.42. With Node Controller stopped the file goes stale and Node Talker takes over within a minute.
- **The file is checked before it is believed.** It must be a regular file (not a link) up to 64 KB, owned by root when Node Talker runs as root, version 1 from `nodecontrol`, with exactly the five services, a light that is one of the four, a unit name from the known list, and the registration in one of five states. Labels always come from Node Talker, and text is cut at 160 characters.
- **After a restart, Node Talker looks for itself for 20 s,** so the card shows the new state at once and not the state Node Controller saw up to 15 s ago.
- The shared code for the lights and the registration moved into `shared/confio.py` (`svc_table`, `svc_uptime_text`, `svc_unit_info`, `svc_classify`, `svc_rows`, `reg_parse`, `svc_reg_state`), copied unchanged into Node Talker and Node Controller pi02w. Analog Bridge's unit is found under both `analog_bridge` and `Analog_Bridge`, as Node Controller already did.
- Works the same with an older Node Controller (no file, so Node Talker's own checks) and an older Node Talker (ignores the file).
- Tests: `ci/test_nodetalker_services.py` is now 48 tests (the file's checks one by one, the source choice, the 20 s window after a restart, the footer) and `ci/test_nodecontrol_services.py` (11 tests) checks that what Node Controller writes is what Node Talker accepts.

## 0.10.43 (2026-11-12)

Slow link for the Node Talker page, the same idea as Node Controller 9.3.113-pi02w and instmon 2.95.0: less traffic on the node's Wi-Fi, which also carries the audio. This is a release: server and page behaviour changed. Not yet measured on a node. The audio path, the key-up path, the Balancer and the receive-health report are not changed.

- **The page is sent gzip-compressed** when the browser accepts it: 282 KB becomes 96 KB. The compressed page is made once and kept, so it costs the node nothing per load. JSON replies of 600 bytes or more are compressed too (level 5).
- **Unchanged replies cost almost nothing.** Every JSON reply to a GET carries an ETag (the same with and without gzip) and answers 304 when it is unchanged. The page asks that way for the status, the host links and the burst log, and reuses its last reply on a 304. `Cache-Control: no-store` is unchanged; error replies carry no ETag.
- **Slow link switch (Auto, On, Off)** next to the theme switch, in the cookie `asl_slow` shared with Node Controller and instmon. Auto times the status poll; over about 0.4 s the page polls less often (up to 8 times slower) and recovers when the line does. On is at least 6 times slower, Off is normal. A page nobody touched for two minutes polls half as often again while the line is slow.
- **What slows down.** The status and log polls, the host links (30 s), the Services card (10 s) and the burst log (10 s). The existing rule that a settled node polls less often is kept; the slow factor multiplies it.
- **What never slows down.** Polling at full rate while you are keyed, talking or running a check, and while the Balancer measures a window. While audio plays the factor is held to 4. The audio stream, the microphone path, the Balancer's 3 s watch, its boot check and the receive-health report are untouched.
- **A light page on a slow link.** With the cookie `on` or a browser that sends `Save-Data: on`, the page is sent without the embedded fonts (71 KB compressed instead of 96 KB; text uses the system font).
- **Compatible.** An older Node Controller or instmon does not write the cookie; this page's own switch works alone. A client that does not send `Accept-Encoding: gzip` (the Android app's connection library does, and decodes it) gets the same plain replies as before.
- Tests: new `ci/test_nodetalker_slowlink.py` (gzip with and without the header and `q=0`, small and error replies, ETag and 304 in every form, same tag with and without gzip, the page packed and light, look-alike cookies, the session cookie still read, the poll rules in the page, the Balancer and health report not slowed, and the shared helper run in Node: cookie, factor, cap, recovery, busy, check window, playing, hidden tab, idle).

## 0.10.42 (2026-11-12)

A Services card on the Setup tab. This is a release: the page and the server gained a feature.

- **New Services card under Links, open when the Setup tab opens.** A registration row on top, then Asterisk, Analog Bridge, MMDVM Bridge, STFU and USRP2M17. Each has a light in SysMon's style (a glowing dot): green running, amber starting, restarting or needing a look, red stopped or failed, grey not installed. Under it is a line saying what is wrong ("Failed: exit code 1", "Restarting often: 4 restarts") or how long it has been running. The card title carries a summary ("all good", "2 need attention"); tap the title to fold the card.
- **AllStarLink registration.** The main node's state from `rpt show registrations`: green registered, red not registered, amber not known (Asterisk down or not answering, or the request still being sent), grey for a private node (1000-1999 never registers) or when no node number is set. It reads the State column, so the host name `register.allstarlink.org` can no longer make a half-finished sign-in look registered.
- **Restart button on each service that is installed.** It asks first. Asterisk keeps its own warning that links drop. If a recording is running, you get the same question as for the other restarts, naming the service. A service that is not installed shows no button. Only these five can be restarted (`POST /api/services/restart`); the same service cannot be restarted twice at once.
- **Needs nothing else.** Node Talker asks systemd and Asterisk itself every 10 s while the Setup tab and the card are open, so it works with Node Controller and SysMon stopped. The card says "Source: Node Talker". A later Node Controller release can hand its own answer over (not in this version).
- **STFU started by hand** (no service unit, but `/opt/STFU/STFU` is running) shows green without a button, as Node Controller counts it.
- Tests: new `ci/test_nodetalker_services.py` (33 tests: the light for every service state, the registration parser on real column layouts, status and caching, the restart whitelist, units, failures, busy lock and recording question, and the page wiring).

## 0.10.41 (2026-11-12)

- **Listen tab: the link status shows at once.** The line below the push-to-talk button (the connected node or talkgroup) is read as soon as the page has logged in, instead of after the first 1.5 s poll.
- **No "PPT is Locked" notice under the button.** The notice hid the link status while the lock was on. The button already says "PPT locked" and the slider shows the lock, so the line now keeps showing the link status.
- Page JavaScript logic changed (the first status read), so this is a release, not a cosmetic build.

## 0.10.40 (2026-11-12)

The testing phase is done. The tests are gone and the balancer runs by itself.

- **The balancer starts by itself.** Any logged-in Node Talker page that is open (with the screen on) measures a minute of audio and changes RX and TX settings exactly as before: gains are applied directly, and a filter, gate, Automatic level or buffer change is put on trial and put back if the audio gets worse. The two "Run automatically" checkboxes are gone.
- **New Setup checkbox: Turn off the balancer.** It is saved on the Pi (`balancer_off`, default off) and applies to every phone. A node that had Automatic balancing switched off under Tests starts with the balancer off.
- **One page balances at a time.** The Pi hands the balancer to one page (`/api/balance/lease`); other open pages wait and say so. A page that closes gives it up within 7 minutes.
- **The Tests card is now the Balancer card.** It shows the RX and TX status lines and the Restore original settings and Keep changes buttons. Restore and Keep work as before.
- **Removed:** the Audio check and its results, the balance run, the RX and TX tone tests (and the TX tone test's link to a third-party node), Mic test, Node test, the Kerchunk test and the Mark kerchunk button, and the "Tests on this node" switches (`tests_off`). Kerchunk counting and labels, and the receive health verdict, stay.
- The routes `/api/tonetest/*` and `/api/kerchunks/test/*` are gone. The tone test no longer holds back Automatic level or the link list.
- A phone that stays on the Setup or any other tab while the balancer runs takes one listener slot, as it did with Run automatically on.
- Page JavaScript logic changed, so this is a release.

## 0.10.39 (2026-11-12)

Checks Node Talker against the Node Controller functions it shares (pi02w 9.3.112 / full 9.3.108) and mirrors the differences.

- **The connect check follows Node Controller.** After a connect Node Talker now waits up to 10 seconds (was 15), asking Asterisk every half second. It fails at once when the node appears and then drops out of the link list, and after 5 seconds when the node never appears. A node still connecting after 10 seconds is reported as still trying, as before.
- **A tune is not confirmed while Analog_Bridge is stopped.** The status file Analog_Bridge leaves behind could show the right talkgroup after the service stopped. The tuned line now counts the bridge service as well, and a talkgroup that was confirmed and is no longer reported is written to the log.
- **Same sound conversion code.** `_ulaw_byte` is now the same text as in Node Controller. A test checks every sample gives the same byte as before.
- Left as they are on purpose: the login session store (Node Controller shares its file with other tools), the Node Recorder lookups and the service helpers, which take different inputs here.
- More cases in `ci/test_nodetalker_links.py`.
- This is a release, not a cosmetic build.

## 0.10.38 (2026-11-11)

- **The page passes the Quick Key Guard setting to Node Talker Mobile.** When the page runs inside the app, the key-up options it hands the app now include `qk`, so the app (0.10.38 and later) sends it with the key-up instead of the server falling back to the copy saved on the Pi. In a browser nothing changes.
- An older app ignores the new option.
- This is a release, not a cosmetic build.

## 0.10.37 (2026-11-11)

- **Quick Key Guard keys up silently before you talk, and holds the key after you stop.** With Quick Key Guard on:
  - **Lead (2 s).** Push-to-talk keys the node at once and sends 2 seconds of silence before any audio is passed, so repeaters and links have time to open. Anything said during the lead is thrown away, not sent late. The corner of the spectrum counts 1, then 0 (the same place as the receive countdown; beside the PTT button when the spectrum is not showing). Talk after the 0: the button changes to TALKING and the phone vibrates.
  - **Tail (2 s).** After you release (or tap to stop) your audio stops, the key stays up with silence for 2 seconds, then the node unkeys. The same corner counts 1, 0 and push-to-talk is refused until it ends.
- **What does not get a lead or tail.** A transmission on a phone call (the phone patch), the tone test, and any transmission with Quick Key Guard off. A release during the lead unkeys at once. The TX time-out and a PTT lock unkey at once, with no tail; the lead and the tail count toward the time-out and the guard timer.
- **No new setting.** Lead and tail follow the Quick Key Guard checkbox. The page sends the choice with each key-up. A client that does not send it (Node Talker Mobile today) gets the copy of the setting saved on the Pi, so save it once from the phone.
- **Server side, so every client behaves the same.** The key stays up without a break between the lead and your audio. The dead-audio check does not cut the tail. "Time to first audio" in the health report is measured from the end of the lead. Node Talker's own transmissions were already left out of the kerchunk count.
- The `keyed` message on the talk channel carries `lead_ms` and `tail_ms`; the `key` request takes `qk`.
- More cases in `ci/test_nodetalker_links.py`.
- This is a release, not a cosmetic build.

## 0.10.36 (2026-11-11)

Second of three releases that check Node Talker for the faults fixed in Node Controller 9.3.109 to 9.3.111.

- **The tuned line shows whether the bridge agrees.** The "Tuned:" line and the link line showed what was asked for. They now carry a verdict: a tune is pending for up to 15 seconds, then confirmed, or marked with a "?" when Analog_Bridge never reports it or reports something else later.
  - **Solo mode:** Node Talker compares the talkgroup it sent with `last_tune` in Analog_Bridge's status file, and M17 with the reflector named in the USRP2M17 ini and its service. D-STAR keeps the normal look and is never marked, because the status file may not show a reflector link.
  - **Through Node Controller:** Node Talker passes on Node Controller's own verdict (9.3.112-pi02w / 9.3.108 and later). With an older Node Controller nothing is marked, as before.
- A talkgroup tuned by an older Node Talker, still remembered after the update, has no verdict until it is tuned again.
- `/api/status` carries `tuned_state`.
- More cases in `ci/test_nodetalker_links.py`.
- This is a release, not a cosmetic build.

## 0.10.35 (2026-11-11)

First of three releases that check Node Talker for the faults fixed in Node Controller 9.3.109 to 9.3.111. Most of these are in solo mode, when Node Controller is not running and Node Talker tunes DVSwitch itself.

- **A failed mode switch stops the tune (solo).** When `dvswitch.sh mode` failed it was logged and the tune went out anyway, in the old mode. The tune now stops with a message, and the next tune tries the mode again.
- **Disconnect reports a failure (solo).** The talkgroup disconnect and the M17 reset ignored their results and always said "Disconnected". A failed `dvswitch.sh` disconnect, an M17 ini that cannot be written, or a USRP2M17 service that does not restart now fails the disconnect, and what was tuned stays shown. A new tune still goes ahead when the old one's teardown fails.
- **Link drops are checked.** After a disconnect Node Talker reads the link list again (for up to 3 seconds). A node Asterisk still lists is reported as still linked instead of "Disconnected". If the list cannot be read, the disconnect is reported as before.
- **One missed link query no longer shows "Node unreachable".** The last good link list is kept for up to 10 seconds.
- **Disconnect All forgets the remembered mode and DMR network (solo)**, so the first tune after the services restart sets both again.
- **Node Talker waits 220 s for a tune through Node Controller**, up from 100 s. Node Controller can take longer than 100 s, so Node Talker could say "not answering" for a tune that then completed.
- New test: `ci/test_nodetalker_links.py`.
- This is a release, not a cosmetic build.

## 0.10.34 (2026-11-10)

- **The balancer judges each side by what its settings change.** The TX score now counts only what TX gain and the TX buffer can change, read at the Pi: transmissions with gaps, peaks over -1 dBFS at the Pi, and the level after TX gain (target -18 dBFS). Before, it scored the level and clipping measured on the phone, before TX gain, so a TX change was kept or put back by how you happened to talk that minute. The RX score adds station spread above 8 dB and sound below 300 Hz above -25 dB, which are what the Automatic level and Cut below 300 Hz trials are for.
- **RX gain can go down as well as up.** When received speech averages above -14 dBFS (and nothing is clipping), the check and the balancer suggest lowering RX gain to bring it to about -19 dBFS. Before, RX gain was lowered only once audio clipped. The 10 dB band between the raise and lower rules keeps it from hunting.
- **Gain changes are applied without a trial.** A gain change has a known effect on the level, and a one-minute trial mostly measured which stations talked, so a good gain change could be put back. Automatic balancing and the balance run in the Tests card now apply RX and TX gain changes directly and judge the next change against the new level. Automatic level, the 300 Hz cut, the gate and the buffers are still put on trial and put back if the audio gets worse. The node tone balancing is unchanged.
- Page JavaScript logic changed, so this is a release.

## 0.10.33 (2026-11-10)

- **Automatic CTCSS notch (new, off by default).** The RX card has **Find the CTCSS tone automatically**. When it is on and no tone is typed in CTCSS notch, the RX cleanup listens to the received audio (about 1 kHz after averaging, 50 standard tones from 67.0 to 254.1 Hz, a 2 s window), and when the same tone shows up as a clean steady line in two windows in a row (at least 30 times the median, 10 times each neighbour, and louder than -60 dBFS) it notches it (the tone must be within about 0.3 Hz of the standard one). The tone found is shown under the checkbox and in `/api/status` (`rx_notch_auto_hz`, logged-in only). The notch is dropped after 10 s with no tone. It costs about 1 to 2 % of a core while it is on and nothing while it is off. A typed tone always wins. It is the way to keep the voice below 300 Hz with Cut below 300 Hz off.
- **The mic limiter looks ahead (page).** The Leveler's limiter holds the audio back 16 samples (2 ms) and watches the 16 samples ahead, so the gain is already down when a sudden peak arrives. Peaks stay at or below 0.9 of full scale (the ceiling is still about -1 dBFS). It adds 2 ms to the mic path with the Leveler on. Node Talker Mobile 0.10.33 has the same change for app audio.
- New setting `rx_notch_auto` (default off). Page JavaScript logic changed, so this is a release.

## 0.10.32 (2026-11-10)

- **Automatic level no longer clips a loud station that follows a quiet one.** After a quiet station the gain sits at its highest (+18 dB), and it came down only 1.5 dB per 20 ms frame, so the first 8 frames of a loud station hit the soft clipper at full scale. The gain is now cut at once to the level the frame's peak allows (peak at most -1 dBFS, with the RX gain taken into account; never below -12 dB), with no ramp on that cut. In a test the first loud frame peaked at -1.1 dBFS instead of 0.0 dBFS.
- **Fast recovery after a pause arms after 0.6 s of quiet, not 1 s.** The faster rise of the gain (3.2 s to bring a quiet station within 3 dB of the target, instead of 5.8 s) now applies after any pause of 0.6 s or more between stations.
- Audio output changed on purpose, so this is a release.

## 0.10.31 (2026-11-10)

- **Lighter RX cleanup.** The 300 Hz cut runs in a transposed form with half the state and the filter gain is folded into the level and output scale, and the dot products use plain `sum` where `math.sumprod` is not available (Python before 3.12). The output is the same as before to within rounding. A frame takes about 30 % less time on Python 3.11 (65 instead of 94 microseconds in a test run) and about 6 % on 3.13.
- **"Pi load" counts CPU time.** The RX cleanup load shown in the RX card and used by the Audio check is now the CPU time the cleanup used, not the wall time it was running, so waiting on other threads no longer counts. The reading can be lower than before for the same audio.
- Behaviour changed, so this is a release.

## 0.10.30 (2026-11-10)

- **The balancer starts from the gain that is really in effect.** With Adjust audio levels off, the stored RX and TX gains do nothing, but the suggestions added to them. A stored +6 plus a suggested +5 became +11 instead of +5. The suggestions and the Apply button now start from 0 in that case, and Apply pins the other levels the way the balancer already did.
- **A favorite's own gain is respected.** While a favorite with its own RX or TX gain is connected, the Setup gain is not used. The balancer no longer offers a Setup gain change then; it says to change the gain in the favorite. `/api/config` carries `rx_gain_fav` and `tx_gain_fav` (null when none) for this; they are ignored on save.
- **Automatic level is paused during the RX tone test.** It treated the tone as speech and evened it out, so the tone balancer chased its own output. The tone report says when it was paused (`agc_bypassed`).
- **Restore also puts back the app's receive buffer.** A balance run that changed the Node Talker Mobile buffer now saves it with the settings; Restore sets it back and Keep forgets it.
- Page JavaScript logic changed, so this is a release.

## 0.10.29 (2026-11-10)

- **More Bluetooth detail in the Phone card (stage 2).** In Node Talker Mobile 0.10.29 the Bluetooth part of the Phone card has a **Show more Bluetooth detail** button. It asks Android for the Bluetooth permission (nearby devices); once allowed the card shows whether Bluetooth is on, the phone's Bluetooth name, whether LE Audio and LE Audio broadcast are supported, what is connected on each profile (call headset, music, hearing aid, LE Audio) and the paired devices with their class and link type. Read-only: nothing is connected or changed. The Data file holds it once allowed.
- Nothing is shown or asked until the button is pressed. An app without `bluetoothDetail` shows only the 0.10.28 table.
- Page JavaScript logic changed, so this is a release.

## 0.10.28 (2026-11-10)

- **Bluetooth section in the Phone card.** In Node Talker Mobile the Phone card has a Bluetooth table, read from the app (`NodeTalkerApp.bluetoothInfo()`): the phone's Bluetooth hardware, each connected Bluetooth audio device with its kind, direction, rates, channels and encodings, where call audio goes, whether Bluetooth call (SCO) and music (A2DP) audio are on, the audio mode, the media and call volumes and the last connect or disconnect. It needs no Bluetooth permission. The Data file holds it too.
- An app without `bluetoothInfo` shows "not reported by this app version"; in a browser the section is not shown. Needs Node Talker Mobile 0.10.28 for the table.
- Page JavaScript logic changed, so this is a release.

## 0.10.27 (2026-11-10)

- **One status probe of Node Recorder at a time.** When several status requests arrive together and the cached answer is older than 2 seconds, only one of them asks Node Recorder; the others use its answer.
- **TX first-audio time is set under the lock.** `first_at` is now written under the Talker lock.
- This is a release, not a cosmetic build.

## 0.10.26 (2026-11-08)

- **Questions instead of locks for tunes and restarts.** Node Recorder 0.9.0 and later tell Node Talker what is recording, which bridge a recording holds and when the next digital window starts. Node Talker now asks before it does something that would cut a recording short:
  - **Tune and Disconnect (tune).** Tuning DMR, D-STAR, YSF, P25, NXDN or STFU while a scheduled recording holds the digital bridge, or M17 while one holds the M17 bridge, shows a box naming the recording and when it ends, with **Cancel** and **Tune anyway**. Tune anyway stops that recording; what was recorded so far is kept. A tune disconnect asks the same while any recording holds a bridge.
  - **Asterisk restart, Reboot, Shutdown and Setup apply.** With any recording running they show a box saying the recording will be cut short and saved as a partial file, with **Cancel** and **Go ahead**. They were locked before. Their buttons are no longer greyed out.
- **Radio use is not locked by recordings on private nodes.** The other controls stay locked only when Node Recorder reports the main node busy (Record now, or a scheduled recording on the main node), as before.
- **Note under the header.** While a recording runs it says what is recording and, if it holds a bridge, that tuning that bridge stops it. Up to 30 minutes before a digital recording starts it says when, so a tune just before it can be avoided.
- Compatible with older Node Recorder versions: without the new fields Node Talker behaves as in 0.10.25, apart from the restart, reboot, shutdown and setup actions asking instead of being locked.
- This is a release, not a cosmetic build.

## 0.10.25 (2026-11-08)

- **The PPT lock message reads "PPT is Locked".** The line under the PPT button, shown while the PPT lock is on, now says only "PPT is Locked" instead of "PPT is locked: nobody can transmit until it is unlocked." The same short text is used when a press is refused because the lock is on, and in the Listen tab's refused-transmit message. The font size is unchanged.
- **The suite log keeps its version.** The shared suite-log redactor (`suitelog_redact` in `shared/confio.py`, also used by instmon) masked any value that looked like an IPv4 address. A four-part version such as `0.10.24.1` looks like one, so the `v` field of each row was written as `ip:xxxx`. The `v` value is now left alone; every other IP address is still masked. Same change as instmon 2.92.0.
- This is a release because the redactor is Python behaviour. The PPT text is page text.

## 0.10.24 (unreleased, PPT lock)

- Base build for this entry: the PPT lock slider under the PPT button (hold, then slide right to lock or left to unlock), the lock state sent to the page and to open talk channels, and a transmit stopped by the lock. Its changelog entry was not written before this cosmetic build.

## 0.10.21 (2026-11-06)

- **The phone's last report to the node is timed.** Each report the phone sends now carries how long its previous report took to reach the node (`probe_ms`), counted from the start of the send to the node's answer, so it includes opening a new connection when one is needed. The receive-health report's phone line shows "last report to the node took N ms" when that is 1 second or more. Reports go out about every 2.5 minutes when nothing is wrong, so this is a sample, not a continuous probe.
- **The phone's network changes are logged with their time.** The phone records each change between wifi, cell (mobile data), eth, other and none, with the local clock time, and sends the last 8 with its report (`net_log`). The phone's line shows the last three: "network: wifi to cell at 12:03:11, cell to wifi at 12:04:00". A failed send keeps its entries for the next try.
- Needs Node Talker Mobile 0.10.21 for the phone's new fields. An older app sends neither and the node shows nothing new; a newer app with an older node has its extra fields ignored.
- Nothing changes on the Pi's wifimon, the verdicts or the page.
- Tests: the probe and the network log kept, shown and bounded, and a bad entry dropped (`ci/test_ci.py`).
- Python behaviour changed, so this is a release.

## 0.10.20 (2026-11-06)

- **Copy log.** The Log card on the Setup tab has a Copy log button. It copies the lines shown (the last 400, one per line with their time) and says how many it copied. In Node Talker Mobile 0.10.20 or later the app puts them on the phone's clipboard itself, which a web view does not do reliably. In a browser it uses the browser's clipboard and, where that is blocked, the older copy method; if both are refused it says so. With an older app it says to update the app instead of failing without a word.
- **A long talk-channel error shows in full and is kept in the log.** The line under the talk button was cut at two lines, so a long address such as "failed to connect to MagicBox.local (192.168.0.50, fe80::...)" could not be read or copied. A message longer than 60 characters now shows in full, left aligned and selectable. The node's Listen events keep up to 300 characters of the error (it was 40) and no longer strip brackets, commas, percent signs or round brackets, so the whole address reaches the Node Talker log, where Copy log can copy it. A node older than this still cuts it at 40.
- **Link changes are logged.** The node now looks at its links every 5 seconds and writes to the Log when one connects, is connecting, disconnects or never connected, with the link's name: "Link connected: Allstar Hub (node 45192)", "Link disconnected: ...", "Link to ... did not connect". The name is the favorite's label, else the AllStar name, else "node N"; the transmit node and the digital and M17 bridges are named as such, with what is tuned when it is known. On start it lists the links already up ("Links now: ..."). A link has to be gone for two looks before it counts as disconnected, so a missed look does not log a false disconnect. It uses the same link list the page already reads.
- **Everything under the talk button is logged.** Each message that appears under the talk button is also written to the Log as "Talk button: ..." (a repeat of the same message is logged once, and at most 30 a minute are accepted). The route is `/api/ptt/log`; it needs a login.
- **Those messages clear after 30 seconds.** The talk-channel failure message used to stay until something replaced it, because it was set again on every retry. It is now shown once when the failure or its reason changes, and every message under the talk button clears itself 30 seconds after it first appeared. Two messages that differ only in their numbers, such as the phone's changing source port in a failed connection, count as the same message, so a failure that repeats every retry is shown and logged once.
- Tests: the link log (the first look, connect, connecting, disconnect, a one-look gap, a link that never connected, the names, a failed look and a changed main node), the talk-button log (levels, control characters, length, empty requests and the rate limit), every app call the page makes must exist in the app, and a long error keeps its whole address (`ci/test_ci.py`).
- Page JavaScript logic changed, so this is a release.

## 0.10.19 (2026-11-06)

- **Talk-channel problems in Node Talker Mobile are now shown at once and logged on the node.** The app tells the page the moment a try at opening the talk channel fails, with the reason ("Talk channel: ... Retrying..."), and when a send fails while you are transmitting ("Lost the talk channel while transmitting: ... Reconnecting..."). The app also reports each failure run to the node as a `talk_fail` event (and the recovery as `talk_up`), so it shows in the Node Talker log and the suite log. Reports are rate limited to one failure a minute, so a flapping connection cannot flood the log.
- **More exact reasons.** The node now knows `tls` (certificate), `reset`, `login` and `reconnected` besides the old ones, in the Listen events and in the app's receive-health report. A node older than this one files them as "other", so old and new mix safely.
- Works with Node Talker Mobile 0.10.19. With an older app nothing new arrives and everything behaves as before; the 0.10.18 page check still covers an app that does not report.
- Tests: the talk events are kept with their reason and detail, failures log as warnings and recoveries as OK, and the app's reasons, actions and detail keys are checked against what the node accepts (`ci/test_ci.py`).
- Page JavaScript logic changed, so this is a release.

## 0.10.18 (2026-11-05)

- **In Node Talker Mobile the page now shows why the talk channel will not open.** The page asked the app to open the talk channel and then waited for an "open" notice, showing "Opening the talk channel..." and nothing else. If the app could not connect it kept its reason to itself and retried quietly, and if the notice reached the page before the page was ready (for example as the app starts) the page waited for ever. Now, while waiting, the page asks the app every 1.5 s (for up to 60 s): it shows the app's reason ("Talk channel: ... Retrying..."), says so after 12 s if the app has given none, and takes the channel as open as soon as the app reports it open, even if the notice was missed. Nothing changes once the channel is open.
- Page only: Node Talker Mobile is not changed and needs no update.
- Page JavaScript logic changed, so this is a release.

## 0.10.17 (2026-11-05)

- **A busy suite-log lock no longer holds Node Talker up.** 0.10.16 waited on the suite-log file lock for as long as another process kept it, so every request or thread that logged waited too: the Listen events, the receive-health rows and the kerchunk log. In a test the Listen event request waited 5.5 s while another process held the lock; 0.10.15 never waited, and with 0.10.16 the Listen button could stay on without the feed connecting. The shared `suitelog_append` now tries the lock for up to half a second and, if it is still held, writes the row without it, as 0.10.15 did. Only the rotation of a full segment is skipped that time. No row is lost and nothing waits.
- Test: a held lock does not stall the writer (`ci/test_ci.py`).
- This is a release, not a cosmetic build.

## 0.10.16 (2026-11-05)

- **Suite log holds its lock for the whole write.** The shared `suitelog_append` (in `shared/confio.py`) wrote a row without the lock and checked the segment size after, so concurrent writers could push a segment past its limit before it was rotated. The lock is now held across the write and the rotation. This fixes an intermittent failure of the suite-log test in `ci/test_ci.py`.
- This is a release, not a cosmetic build.

Current file: `nodetalker_v0_10_48_20261113.py`. Before 0.6.0 the tool was Node Listen, the file was `nodelisten_v….py` and this log was `nodelisten.md`. Newest entries first.

## 0.10.15 (2026-11-05)

- **The Data download saves inside Node Talker Mobile.** In the app the page hands the file to the app, which opens Android's Save dialog (Node Talker Mobile 0.10.15 or later). Before, nothing was saved there: the app could not open the file the page builds in memory. With an older app the Data card now says to update the app or use a browser, instead of failing without a word. In a browser nothing changes.
- Page JavaScript logic changed, so this is a release.

## 0.10.14 (2026-11-05)

- **One Tests card.** The Audio check card is now Tests and holds every test and the balancer: the Audio check, the receive and transmit results, Automatic balancing (RX and TX), the RX tone test, the TX tone test and the Node test. The RX and TX cards keep only settings. The Mic test stays with the Microphone settings.
- **Tests can be turned on and off** under Tests on this node (Audio check, Automatic balancing, RX tone test, TX tone test, Mic test, Node test, Kerchunk test). The setting is kept on the Pi (`tests_off`) and applies to every phone: a test that is off is grayed out with the reason, and the Pi refuses the tone tests, balancing and the kerchunk test when they are off. All on by default.
- **Data card.** One button downloads a single file with every number: the last two Audio checks and what to change, the receive health field data, the last tone test, the kerchunk log, the settings on the Pi and on this phone, the phone and app details, the Pi's load and the recent log. Nothing is shown on the page and nothing goes through the clipboard, so nothing is cut short. It never holds audio or passwords. "Compare with a saved report" now reads a Data file (and older saved check reports).
- **Removed:** every "Copy all" button, "Copy report", "Download report", the kerchunk "Copy JSON" (and the JSON box it showed when the clipboard refused) and the RX card's field-data link. All of that is in the Data download.
- **Grayed out by mode, and only when it really can't work.** With Node Talker Mobile 0.10.13 or later the Mic settings, the Audio check and balancing are no longer grayed out in app audio (they were, after 0.10.13 made them work). In app audio the Listen buffer is grayed out (the app has its own receive buffer), and so are the Mic test and Node test (they record and play back with page audio). Noise suppression, echo cancellation and automatic gain are grayed out only when the app's own echo and noise filter is off. An older app keeps the old grays.
- **Receive buffer advice in app audio goes to the app.** The check and the balancer used to change the page's Listen buffer, which the app doesn't use. They now change the app's receive buffer, with Apply, Undo and the balancer's put-back. With an older app the advice is shown without an Apply button.
- **Balancer: one path instead of three.** The automatic balancer and the balance run now pick, apply and put back a change with the same functions (they were copied three times), and the two tone-test starters share one request. Behaviour is the same, except that a change can now be an app setting.
- "Run the RX tone test after the check" said after; it runs first. The label now says so.
- Audit (2026-11-05): every filter was measured and works as designed (the page's TX decimator, its smooth-playback upsampler, the Pi's high-pass, notch, AGC and gates, and the app's filters). Details are in the app's 0.10.14 notes.

## 0.10.13 (2026-11-05)

- **Every Mic setting works in Node Talker Mobile.** With app audio the page now sends its Mic settings (voice filter, radio voice, noise gate, leveler, noise suppression, echo cancellation, automatic gain) with each key-up, so the balancer's advice on them works there too. Before, only the gain reached the app. Needs Node Talker Mobile 0.10.13; an older app keeps using the gain only.
- **The live check and Automatic balancing run in app audio.** While a check runs, the app sends what it receives and what it sends (see the app's 0.10.13 notes), and the page feeds them into the same counters as its own audio: speech level, peak, full-scale samples, stations' spread, tones and hum below 300 Hz, squelch tails, transmit signal-to-noise, limiter and gate. "Switch the app to Page audio" is now only asked of an older app.
- **The phone panel shows the app's own settings:** received-audio clean-up, fixed clean-up on sent audio, whether sent audio follows the Mic settings, and the real microphone rate. Mic rows are no longer marked "not used: app audio" when the app can use them.
- Page JavaScript logic changed, so this is a release. No change on the node: the RX cleanup, the notch and the balancer's settings are as in 0.10.12.
- Tested in headless Chromium with a stand-in app: the stats feed the check counters, hum is counted only above -40 dB, squelch tails are found, the transmit counters move only while talking, the old `level` event still works, and the key-up carries the Mic settings.

## 0.10.12 (2026-11-04)

- **CTCSS notch for the receive audio.** A new setting, "CTCSS notch (Hz)" under RX cleanup, removes one sub-audible tone from what listeners hear. Enter the tone the radio sends (for example 100.0); 0 turns it off, and it is off by default. Only that tone is cut, about 40 dB at the tone, and voice is unchanged. The high-pass at 300 Hz stays as it was, so the notch is for stations that use a tone the high-pass does not fully remove. The setting is stored as `rx_notch_hz`, accepts 60 to 300 Hz, and takes effect at once; the status line under the RX cleanup section shows it when it is on.
- **Phone apps need no change.** The notch is applied on the node, so Node Talker Mobile and the page play the cleaned audio as they do now.
- Shared by the full build and the Pi Zero 2 W fork (Node Talker has no fork of its own). Off by default, so an existing install hears no change until the notch is set.
- Tests: a check of the notch on a 67, 100, 150, 1000 and 2500 Hz tone, the bypass when it is off, and the value checks. The file is renamed to `nodetalker_v0_10_15_20261105.py`.
- This is a release, not a cosmetic build.

## 0.10.11 (2026-11-04)

**Testing only.** The suite log, with instmon 2.88.0. Not meant for production copies; it does nothing until someone presses Start in instmon.

- **One file in memory.** Node Talker no longer writes `nodetalker_rxhealth.jsonl` and `nodetalker_listenlog.jsonl` on the SD card. While instmon's Suite Log is collecting, the per-minute receive-health rows and all listen events (user, system, page, the node's own stream records, and the app's) go into `/run/asl_dvs/suitelog.jsonl` (RAM, 20 MB cap in two segments). While it is stopped nothing is written, and `/api/rxhealth?all=1` answers from the last 120 minutes in memory. IP addresses, MAC addresses, network names and passwords are replaced by short tags or hidden before a row is written.
- **Kerchunk bursts are JSON in the same file.** The burst table, labels and reset are rows (`kc`, `kc_label`, `kc_reset`), written even when collection is stopped, so the Kerchunk tab works as before. The first start after this update converts `nodetalker_bursts.csv` once and renames it `.imported`. When the file rotates, the table is written again at the start of the new segment. A reboot clears the history (it is in RAM). Reset no longer keeps a `.bak` file. This block is marked to be removed after testing.
- This is a release, not a cosmetic build.

## 0.10.10 (2026-11-03)

From the audit of Node Talker and Node Talker Mobile with a test server.

- **A stalled listener no longer holds its slot for minutes.** A phone that went out of range, or a browser that stopped reading, kept its listener slot until the kernel's send buffer was full and the 15 s write timeout could fire. With the default Linux buffers that took about 4.5 minutes at 8 kB/s (measured: 267 s), and with 3 slots one dead phone blocked a third of them. Each listener socket now has a 64 KB send buffer, so a stalled listener is dropped 20 to 26 s after it stops reading (measured: 26 s for mu-law, 20 s for 16-bit). A listener that stops for a few seconds is unchanged; one that stops for longer than that gets no old audio burst when it comes back, it reconnects instead.
- **The talk channel says why it closed a bad frame.** A frame that is not masked closes with status 1002, and one over 64 KB with 1009. Before, the close frame carried no status.
- Checked and left as it is: `/api/listen/event` answers a bad batch with HTTP 200 and `ok: false`. Node Talker Mobile keeps events until it gets a 200 or 404, so a 400 would block every later event behind one bad batch.
- Checked and left as it is: a closed listener frees its slot on the next audio write, about 16 ms later, so a reconnect in that window can see one 503.
- This is a release, not a cosmetic build.

## 0.10.9 (2026-11-03)

From the first Listen-button log (a browser page playing the audio itself, ending after 13-16 minutes with "write timeout" and coming back by itself on reload).

- **Auto-open respects your last choice.** The page remembers whether you last pressed Connect or Disconnect. After a Disconnect, "Start listening when the page opens" no longer reconnects on reload. A Connect, or never having pressed either, behaves as before.
- **The page records its own lifecycle while it is playing** (browser audio only): hidden, shown (with how long it was hidden and how long since audio last arrived), frozen and resumed by the browser, and unloaded. They go to the Log tab and `nodetalker_listenlog.jsonl` as `page` events, sent so they survive the page closing. This shows whether a browser froze the page when it was in the background.
- **Reconnect on return.** If the page comes back and no audio has arrived for 5 seconds or more, it restarts the stream once and logs `resumed_dead`, instead of waiting for you to notice.
- **Spectrum in app audio.** With Node Talker Mobile 0.10.9 the Spectrum card now works when the app plays the audio: the app computes the bars from what it plays and sends them to the page, only while the Listen tab is showing and Spectrum is on. With an older app the Spectrum option stays off and says the app needs updating.
- This is a release, not a cosmetic build.

## 0.10.8 (2026-11-03)

- **The Listen tab's connect / disconnect button now leaves a record of every connect and disconnect, and why.** Each one says who did it: `user` (a tap on the button, or a headset button) or `system` (the page or the phone did it on its own), with a reason: auto-start on page open, balancer run, headset back or lost, Bluetooth, sound-format change, login rejected, stream ended, service destroyed, process killed, and so on. System events carry details: screen on/off, app in front or not, Doze, battery saver, battery optimisation, standby bucket, network, page age, and for a killed app Android's exit reason.
- **Where to read it.** Events appear in the Log tab ("Listen disconnect: android, system, process killed (exit low_memory, ...)") and in `nodetalker_listenlog.jsonl` next to the other node files (rotates at 1 MB, one old copy kept). The node also records its own view of each stream: when it opened and how it ended (client closed, 15 s write timeout, pump stopped, error) with the length in seconds. Compare the two when the phone and the node disagree.
- New `POST /api/listen/event` takes a list of events (up to 20 at a time). Older apps and pages do not send it and work as before. No IP addresses are written to the new file.
- This is a release, not a cosmetic build.

## 0.10.7 (2026-11-03)

- **Receive health records the phone's network.** The Node Talker Mobile 0.6.4 report now carries the phone's connection (Wi-Fi or mobile data, Wi-Fi signal, frequency and link speed, network changes, battery saver, idle mode, VPN) and how the listen stream behaved (reconnects with the reason, time to first audio, longest time audio stopped arriving). The node keeps them per device in each minute of `nodetalker_rxhealth.jsonl` and adds them to the phone text of the verdict. Reports without these fields (older apps, the browser) work as before.
- This is a release, not a cosmetic build.

## 0.10.6 (2026-11-03)

Fixes from the first real field data on a Wi-Fi-only Pi 4B.

- **The Wi-Fi verdict is relative to the node's own normal.** A busy 2.4 GHz link retries 25-35 % of packets and fails a few sends all day, so fixed limits would blame the Wi-Fi every time. The row now compares the last 5 minutes with the earlier minutes kept in memory (at least 2000 packets): retries count as a fault only when they are 30 % or more and 20 points above usual, failed sends only when they are 3 times the usual rate and at least 1 % of packets. With no baseline yet, only retries of 75 % or more, or failed sends of 5 % or more, count. The row shows "(usual N %)". Hard events (beacon loss, blips, drops, chip stalls, rejoins, roams, no link) are still faults. A Pi on Ethernet still shows "Wi-Fi is not connected" without a fault.
- **The loopback IAX link (127.0.0.1) is left out** of peers and per-link loss.
- **An IAX round trip of exactly 1000 ms is treated as "not measured"** (a placeholder from Asterisk), so it no longer fakes the worst round trip.
- **Link names lose a bare trailing dash** (`IAX2/1.2.3.4:4569-` is `IAX2/1.2.3.4:4569`).
- **The Wi-Fi band and channel are logged** (`wifi_band`, `wifi_chan` in each minute) and shown in the Wi-Fi row, to tell 2.4 GHz from 5 GHz in the field data.
- This is a release, not a cosmetic build.

## 0.10.5 (2026-11-02)

- **Fix: a Pi on Ethernet no longer shows a Wi-Fi fault.** In 0.10.4 a Pi whose Wi-Fi is not connected (for example a Pi 4B on a cable) counted every sample as "no link", so the Wi-Fi row turned bad and a loss could be blamed on the Wi-Fi. When the Wi-Fi is not connected for the whole window, the row now says so (the Pi may be on Ethernet) and is not a fault. Losing the link part-way through a window is still a fault.
- This is a release, not a cosmetic build.

## 0.10.4 (2026-11-02)

- **Receive health looks at the Pi's own Wi-Fi.** On a Pi Zero 2 W the Wi-Fi carries the IAX links and the phone's audio, so a weak or retrying link could show up as "outside the LAN" or "the phone". Node Talker now reads `/run/asl_dvs/wifi_link.json`, which wifimon 5.48.0 writes, and adds a "This Pi's Wi-Fi" row: worst signal, slowest send rate, retries as a share of packets, failed sends, beacon loss, link blips, drops, chip stalls, rejoins and roams.
- **Verdict.** If the Wi-Fi row is bad while audio was lost, late or stalled, and the Pi row is clean, the verdict is now "Not the Pi's software: the Pi's own Wi-Fi link" ahead of "the network outside the LAN". A Pi problem still comes first. A weak Wi-Fi on its own, with nothing lost, only marks the row.
- **Works with any wifimon.** With no file, an old wifimon, or a stale file (older than 30 s), the row says why there is no Wi-Fi data and nothing else changes. The per-minute rows in `nodetalker_rxhealth.jsonl` carry the `wifi_*` numbers (changes in counters, not the running totals).
- This is a release, not a cosmetic build.

## 0.10.3 (2026-11-02)

- **Receive health names the bad IAX link.** The loss, drops, out-of-order frames, jitter and round trip are now kept per link (the peer, without the call number), and the Outside the LAN row names the worst link and how many were affected. Up to 8 links are kept per minute, the worst first. The per-minute file rows carry them under `links`.
- **Receive health tells devices apart.** The page reports itself as `browser` and the Android app as `android` (Node Talker Mobile 0.6.3, which also marks its listen stream). The per-minute rows carry each device's counters under `clients`. The Phone / browser row lists them per device, and the verdict separates three cases:
  - audio stopped reaching the phone (its connection);
  - the phone's player underran while audio was waiting (the phone itself);
  - both.
  An older app or a command-line client shows as `other`.
- **Stalled listeners are seen from the Pi.** For each listener the Pi now reads how much audio is waiting unsent in the socket's send queue, which shows a slow phone link before the old slow-send check can. It counts a stall when 0.5 s or more is waiting, once per episode, and keeps the longest wait. The old slow-send and queue-overrun counts stay.
- A `trim` is still not blamed on the Pi: it follows a burst after an upstream gap.
- New tests replay real minutes from a Pi (`ci/fixtures/rxhealth_field_20261102.json`) and check each verdict. They also cover the per-link counts, the device tags, the send-queue reading on a real socket, and that the Android app's report keys are all accepted.
- This is a release, not a cosmetic build.

## 0.10.2 (2026-11-02)

- **Links and the receive feed are locked while Node Recorder is recording.** Node Talker asks Node Recorder (`http://127.0.0.1:8995/api/recorder/status`, answered only on this Pi) whether a recording is in progress. While one is, these are refused with a message that names the recording and when it ends: Connect, Disconnect and Disconnect All, Tune and its Disconnect, the receive feed (Send its audio here, Remove), the transmit node 1921 (Add, Remove), Set up, Restart Asterisk, Reboot and Shutdown, the Digital settings, the tone tests, and saving the web port, UDP port, HTTPS or node, because those restart Node Talker. Every other setting still saves. There is no override: a change waits until the recording ends.
- **The page shows it.** The locked buttons turn grey with a tooltip. Pressing one, or saving one of the locked settings, opens a "Recording in progress" box with the recording's name, how long it has run and when it ends. It opens on the first attempt, not when the page opens, and the locks clear a few seconds after the recording ends.
- Listening, talking and everything that only reads stay open. If Node Recorder is not installed or not answering, nothing is locked and nothing changes. `/api/status` has a `recording` key for a signed-in page.
- This is a release, not a cosmetic build.

## 0.10.1 (2026-11-02)

- **Audio for Node Recorder.** Node Talker already reads the audio Asterisk sends to transmit node 1921 (UDP 34018) and throws it away. It now also sends a copy of each packet to `127.0.0.1:9995/udp`, where Node Recorder listens. If nothing listens there, nothing changes: the copy is dropped and Node Talker behaves as before.
- **Node 1921 is shared.** Node Recorder creates the same node 1921 when Node Talker is not on the node. Node Talker accepts that node as its own. Setup offers "Take over node 1921 from Node Recorder", which only changes the note line above the stanza. The stanza itself is identical, so nothing else changes in rpt.conf.
- **Uninstall and the TX card's remove button hand node 1921 back** to Node Recorder when it is installed (`noderecorder.service`), by changing the note line. The node stays in rpt.conf and linked. Without Node Recorder, removing the node works as before.
- `/api/status` has a new `usrp_forward` key (always `true`) so Node Recorder can tell this version from an older one.
- This is a release, not a cosmetic build.

## 0.10.0 (2026-11-02)

- **Field test: where does the loss start?** The RX card has a new "Receive health" section that looks at the last 5 minutes of received audio and says whether a gap or drop started outside the LAN, on this Pi, or between the Pi and the listener. It only measures: no setting, the balancer and the Audio check are unchanged.
  - **Outside the LAN:** IAX link loss, drops, out-of-order frames, jitter and round trip, from `iax2 show netstats` (read every 5 s while audio is active, every 30 s otherwise). Only frames lost since the last read are counted. If Asterisk will not answer, the row says so and blames nothing.
  - **Audio arriving at the Pi:** gaps over 60 ms and arrival jitter between the packets Asterisk sends. A silence of 0.5 s or more is the end of a transmission and is not counted.
  - **This Pi:** input-queue overflow, an audio pump that ran late, under-voltage or throttling, and the RX processing load.
  - **Pi to listener:** sends to a listener that took 0.25 s or more, and listener queue overruns. This covers the browser and the Android app, which both read `/api/listen`.
  - **Phone / browser:** underruns, queue resets and silence time counted by the page while it plays (the Android app does not report these yet).
  - **Verdict:** a Pi problem is named first. Otherwise a problem upstream is "not the Pi: the network outside the LAN", and one only at the listener is "the phone's connection". A clean window says so.
- **`dropped` is split** in `/api/status` into `dropped_over` (input queue full) and `dropped_trim` (queue trimmed); `dropped` is still their sum.
- **Field data.** One row per minute with audio is appended to `nodetalker_rxhealth.jsonl` in the config directory (rotated at 1 MB), with the Listen buffer and TX buffer in force. `/api/rxhealth?all=1` returns it as JSON, and the RX card links to it. New routes: `/api/rxhealth` (GET) and `/api/rxhealth/client` (POST, counters from the page).
- This is a release, not a cosmetic build.

## 0.9.65 (2026-11-01)

- **Error replies carry a `message` key.** Every JSON error reply also has `message` with the same text as `error`, as Node Controller and SysMon use. The `error` key is unchanged.

## 0.9.64.1 (2026-11-01)

- **Connect buttons fill the row.** On the Connect tab, the Connect and Disconnect buttons on the favorite card and on the Tune card match the Tune card's button pair and fill their row. Connect is a little taller. Layout only: what the buttons do is unchanged. This is a cosmetic build, so it stays on testing.

## 0.9.64 (2026-10-30)

- **Disconnect drops every link on the node.** The Disconnect button on the favorite card and on the Tune card now drops every link the node lists, not only the favorites and the Tune link. The transmit node 1921 is left alone, because it is the local transmit feed and not a remote link. Private nodes and the digital and M17 bridge links are dropped too, so Disconnect will take down a bridge that is linked. Disconnect All is unchanged.
- **Fix:** when the favorites disconnect failed, the Disconnect result could fail with an error instead of the message. The failure is now shown.

## 0.9.63 (2026-10-30)

- **Connect and Disconnect are separate buttons.** On the Connect tab, the favorite card and the Tune card each have two buttons side by side, each half the width of the old single button. Connect is on the left and Disconnect on the right.
  - **Connect** only runs for its own card: the favorite card connects its favorite, and the Tune card connects what is set up in its bar. Connect is disabled while the favorite (or the Tune selection) is already linked.
  - **Disconnect** is the same on both cards. It drops every link the favorites and the Tune card know about, through the new `/api/disconnect-links` call, which runs the favorites disconnect and the Tune disconnect together. A link that is in neither is not dropped.
  - Disconnect All is unchanged.

## 0.9.62 (2026-10-30)

- **Mode colours follow the mode.** On the Connect and Tune cards, the mode tag border, the big number and the Listen badge take the colour of the mode (ASL, ECHO, DMR, STFU, YSF, FCS, P25, NXDN, D-STAR, XLX, M17), the same palette as Node Controller. The card headings are unchanged. The colour is set from the selected favorite and the Tune mode, and it follows a change to either.
- **The header CHECK badge is gone.** The badge that showed a running audio check, and its click to open Setup, are removed. The audio check still runs from the Setup tab.
- **Layout.** The status line in the header is centred.

## 0.9.59 to 0.9.61

- No entries were written in this file for 0.9.59 and 0.9.61. The mode colour for the Connect cards and the Listen badge is from 0.9.60 (see 0.9.62 above).

## 0.9.58 (2026-10-30)

- **The Node Controller look.** The page uses Node Controller's colours, with Readex Pro embedded in the page so it needs no internet. The header title is the amber Node Controller title with its glow and a small sub-line, the header buttons are outlined like Node Controller's, Connect and Disconnect are in the accent colour and red, and the cards and tabs follow Node Controller's shapes. Restored from the unmerged Node Talker 0.9.48 look and merged onto 0.9.57, so the light and dark switch, the phone patch and the rest of 0.9.57 are unchanged.

## 0.9.57 (2026-10-30)

- **Phone patch: keypad tones when you talk on a phone call.** On a Node Controller phone call (a SIP or IAX2 phone network), each time you talk Node Talker sends the open tones to the far end first, waits, then sends your voice; when you stop it sends the close tones. Works with tap to talk, hold to talk and a headset button. The new Phone patch section in the Audio settings holds the switch (off by default), the open tones (`*99`), the close tones (`#`) and the wait after open (500 ms, 0 to 3000). The tones and the wait are checked when saved; open and close take 1 to 8 of 0-9, `*` and `#`.
  - The phone status comes from Node Controller's `phone-status` and is cached for 5 s. The tones go out through `phone-tones`, so this needs Node Controller 9.3.104-pi02w or 9.3.99 or later; with an older Node Controller the page says so and the patch does nothing.
  - If the open tones can't be sent, Node Talker says so on the page and transmits anyway. The wait for the open tones never holds a talk longer than 5 s after it starts.
  - While a phone call is active the Talk button reads "· PHONE", and the Audio settings show the phone's state (no call, dialing, ringing, or in a call on the network).

## 0.9.56 (2026-10-29)

- **The TX card keeps Allmon3 in step.** Adding transmit node 1921 also adds it to `/etc/allmon3/allmon3.ini`, and removing it takes it out there. Allmon3 is not restarted: the result says to restart it. The Allmon3 update is the shared `allmon3_sync` in `shared/confio.py`, kept identical in 44helper, both Dashboard builds and Node Talker and checked by the repo check. It only adds a section that is missing, copying `host`, `port`, `user` and `pass` from this node's public node section, and only removes the section of a node this tool removed. The public node's section is never changed. With no allmon3.ini, or no public node section to copy from, Allmon3 is left alone and the result says so.

## 0.9.55 (2026-10-29)

Fixes from an audit of 0.9.50 to 0.9.54:

- **Automatic balancing changes settings now.** In 0.9.53 and 0.9.54 the Run automatically balancers skipped every node-side change (RX and TX gain, buffers, cleanup), so they never changed anything.
- **A change is on trial, and a rejected one waits.** Each change is judged against the minute just before it, and only on a minute with enough speech. It is put back only if it is clearly worse; a change that was put back is not tried again for 30 minutes. Before, the same bad change could be tried and put back over and over.
- **Keeping the screen on: what it really does.** The page can keep the screen on only over HTTPS, or in the app with its Keep screen on setting. When it can't, the balancer's status says so, and the balancer pauses while the screen is off. The checkbox text says this too. (0.9.53 said the screen was always kept on.)
- **Updates don't bring the setup popup back.** The installer marks setup as pending only the first time (when there is no setup file yet), so an update no longer asks again after Not now or after node 1921 was removed on purpose.
- **Status polling can't get stuck.** A request that never answers no longer stops the status and log polling; the next poll starts after 20 s at most.
- **TX tone test link: node numbers only.** Connect and Disconnect take 1 to 7 digits. Disconnect drops only the node Node Talker connected, or a node that is linked to the main node right now.
- **Setup's Save saves only the Setup card.** It used to save the Favorites, DMR networks and Digital cards too, so a blank favorite row made it fail; each of those cards has its own Save.
- **Dashboard favorites Add is off when there is nothing to add.** With no Dashboard favorites (or the first entry picked) the button is off, instead of doing nothing.
- **The LH (Last Heard) button is off when there is no Last Heard page** for what is tuned, instead of doing nothing.
- **The comment above node 1921 in rpt.conf says Node Talker.** New installs get `; nodetalker: transmit node for Node Talker (remove it from the TX card)`. A 1921 stanza with the old Node Listen comment is still recognised, so the TX card can still remove it.
- **The comment above the receive feed's outstreamcmd line says Node Talker too.** New lines get `; nodetalker: sends this node's audio to Node Talker (remove it from the RX card)`. The old Node Listen comment is still removed with the line by the RX card's Remove.
- **Smaller fixes.** The setup popup can't open twice. Opening the page doesn't read rpt.conf when no setup is pending. The balancer's load check runs every 15 s instead of 3 s once it has settled.

## 0.9.54 (2026-10-29)

- **First-open setup.** The installer now marks Node Talker as needing setup. The first time the page is opened after install, a Set up Node Talker popup lists what is missing: the transmit node 1921 in rpt.conf (its own stanza, a USRP channel on 127.0.0.1 ports 34018 and 32018, and a [nodes] line) and the receive feed (one outstreamcmd line for the node). Nothing is written until you press OK, install.
- **Reversible.** rpt.conf is backed up before each change, and the result shows the backup path. The TX card's Remove and the RX card's Remove undo the two changes.
- **Asterisk restarts after the changes**, so the links on this node drop and come back. The popup says so.
- **Nothing missing, nothing shown.** If both are already in place, the setup marker clears itself and no popup appears. A foreign outstreamcmd (such as a Broadcastify feed) or an existing node 1921 that Node Talker didn't add blocks the popup with the reason, and the OK button stays off.
- **Not now** keeps the setup pending, so the popup returns the next time the page is opened.

## 0.9.53 (2026-10-29)

- **Automatic balancing, one for RX and one for TX.** A Run automatically checkbox in the RX card and in the TX card. The RX one balances the RX gain, Listen buffer and cleanup settings; the TX one balances the TX gain and TX buffer. Each uses the same score and keep-or-put-back rule as the Audio check's balance. Changes are kept only if the score doesn't get worse.
- **It runs until you untick it.** It measures in one-minute windows, so the Listen and talk audio is used while it runs. The screen is kept awake while it runs. The browser pauses when the phone sleeps, so it resumes when the screen is back on.
- **Load pause.** It pauses when the Pi's CPU is above 70 % for 30 s, or when the load guard trips, and resumes once the CPU is back under 70 %.
- **Settles after five minutes.** For the first five minutes, windows follow one another. After that it checks once every five minutes, and status and log polling slow down (from 1.5 s to 5 s, and from 3 s to 10 s). Keying, a tone test or a check puts polling back to normal.
- The one-shot balance in the Audio check card is unchanged.

## 0.9.52 (2026-10-29)

- **TX tone test can connect to a third-party node.** The TX card's tone test has a Link to node field with Connect and Disconnect. Connect links the main node to that node (the same permanent link as the Listen tab's connect) so the tones reach it; the test then runs with that one link allowed. Any other link still refuses the test. The RX test still refuses any link. Disconnect drops the link. Connect and Disconnect are local-network only, like the tone test.
- **Live balance can lower the Listen buffer.** A check with no dropouts and enough speech suggests the next step down (0.5 s to 0.25 s, 0.25 s to 0.15 s), so the delay comes down. The balance keeps it only if no dropouts appear, the same rule as raising it.
- **RX tone balance can raise the Listen buffer.** When the gain is in range but tones drop out, the balance raises the Listen buffer one step, and puts it back if the score gets worse.

## 0.9.51 (2026-10-29)

- **Mic test is 20 seconds.** Test mic records and plays back 20 s (it was 4 s), and the report is labelled 20 s.
- **One Audio check.** The live check, the RX tone test and automatic balancing run from one Start and one Stop in the Audio check card. Length is the Audio check's Length. The separate Expanded test controls are gone.
- **Results are on their cards.** The Receive table, the RX tone test and the RX balance changes are on the RX card. The Transmit table and the TX balance changes are on the TX card. The per-minute strip, What to change, and the restore and keep panel stay in the Audio check card.
- **RX tone test is the known baseline.** It is the same test as before: tones go out through the node and come back, and the report shows the raw and cleaned response.
- **TX tone test is for third-party nodes.** A new tone test on the TX card keys node 1921 and sends the station ID and tones for other stations to measure. Nothing is analysed on the Pi. The test sends the same tones and level as the RX test, and is refused in the same cases (the node is linked, something is tuned, or the channel is busy).

## 0.9.50 (2026-10-29)

Settings are on the card they belong to:

- **RX card.** Max listeners, Drop kerchunks from Listen, Headset / audio output (output and app audio), and the Adjust audio levels switch are there now. The switch is shown on the RX and TX cards and both follow each other.
- **TX card.** TX time-out and Don't transmit while the node is busy are under Transmit limits. The headset microphone and headset button are under Headset microphone and button, with the push-to-talk settings.
- **Setup card.** Only the ports, HTTPS and Listen without logging in. Each card saves its own settings with its Save button.
- **Audio check card.** The Expanded test is part of it now, below the tone test. Its own card is gone.

Each card's settings are checked by `NodeTalkerCardTests` in `ci/test_ci.py`, so a setting that moves to another card fails the checks.

## 0.9.49 (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the Setup tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 0.9.48 (2026-10-28)

- **Sound through is on the Setup card.** In the Headset / audio output card, a new **Sound through (app audio)** choice sets speaker or earpiece for Node Talker Mobile. It appears only when the page plays through the app. The choice is saved on the phone, and the app restarts listening so it takes effect at once. It used to be in the app's own Audio settings, and that setting is gone; the page has the same choice now.
- **The app's details reach the page.** The Phone card's app rows (output, receive buffer, microphone filter) now have values in the app. The app had no way to report them before, so those rows showed a dash.

## 0.9.47 (2026-10-28)

Key-up polling now works the way Node Controller's does:

- **The AMI login comes from `/etc/asterisk/manager.conf`.** Node Talker used the user and password in `/etc/allmon3/allmon3.ini`, so a node without Allmon3 had no key-up state. It now reads the first manager user that has a secret (not `[general]`), the same way Node Controller does, through `ami_credentials` in `shared/confio.py`. It connects only to `127.0.0.1:5038`; the host and port in `allmon3.ini` are no longer used, so the password can't be sent to another machine. `NODETALKER_ALLMON3` is replaced by `NODETALKER_AMI_CONF`.
- **Polling runs on demand.** It checks the manager once at start, then closes the connection. It polls (4 times a second) while audio is heard or a transmit is tried, and for 20 seconds after, and while someone is keyed. A key-up that was already under way when polling began is not logged, because its start time is unknown.
- **A refused login is not retried every 10 seconds.** Node Talker tries again only when the user or password in `manager.conf` changes.
- **Replies are capped.** A reply over 1 MB, or no answer to an action within 5 seconds, drops the connection.

## 0.9.46 (2026-10-28)

- **The page opens on the Connect tab.** Each time Node Talker starts or the page is loaded again, it opens on Connect instead of the tab that was last open. The last tab is no longer remembered.

## 0.9.45 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that Node Talker's port (8993, or the port in its config) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 0.9.44 (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.

## 0.9.43 (2026-10-27)

Fixes for the listen graphs:

- **The spectrum graph starts again when the page comes back.** When the
  browser was minimized or the tab was hidden, the spectrum stopped drawing
  while the sound kept playing, and it stayed frozen until you relinked. The
  page now restarts the graph whenever it becomes visible again.

## 0.9.42 (2026-10-27)

Fixes from an audit of the page's JavaScript:

- **A failed connect no longer wipes the Tune card.** When Connect on the
  Tune card failed, the page went back to the Connect tab and reset the card:
  the error disappeared at once and the node, talkgroup or reflector you had
  typed or picked was cleared (with the DMR "add the network" question, its
  explanation went too). The error and your choice now stay. A favorite that
  fails to connect also stays selected instead of jumping back to the first.
- **The microphone can't be left open after push-to-talk.** Letting go while
  the microphone was still opening (most likely the first time, or while the
  phone asks for the microphone), or pressing again straight away, could
  leave the microphone on in the background until the next transmission. It
  is now closed.

## 0.9.41 (2026-10-27)

Fixes from a code audit:

- **Favorites whose label starts with `[`, `#` or `;` are no longer lost.**
  The favorites file read a label like `[Club] repeater` as a section header,
  so it and the favorites after it disappeared, and one like `#1 hub` as a
  comment. A line with a `|` is now always a favorite, and a label can no
  longer start with `#` or `;` (they are dropped when you save). Files
  already saved with a `[` label read correctly again.
- **A favorite's number must be 0 or more.** `-1` picked the last favorite
  (Connect, Disconnect); it now asks you to pick a favorite.
- **A gain of `inf` in the settings** now gets the usual "-12 to +12 dB"
  error instead of an error page.
- **A hand-edited burst log** with a bad row no longer breaks the Kerchunks
  card; the row is skipped.

## 0.9.40 (2026-10-26)

- **Text sliders go down to 10 px** on the Tune, Listen and Setup size
  sections (they stopped at 12 px).
- **Text first.** The Tune card's sliders are now Text, then Height.
- **No Gap slider.** The Gap slider did nothing on the Connect tab (a fixed
  6 px rule overrode it), so it is gone. The Tune card's gap is now 2 px. A gap
  saved by an older version is ignored.

## 0.9.39.1 (2026-10-26)

- **Links card follows the Setup text size.** The table on the Setup tab's
  Links card (and its "No links" line) now grows and shrinks with the Setup
  tab's Text slider. At the default 15 px it looks as before.

## 0.9.39 (2026-10-26)

- **One set of size functions.** The Tune, Listen and Setup size sliders now run
  on the same load, apply, reset and wiring code, driven by one table. What the
  sliders do, their saved values and their ids are unchanged.

## 0.9.38 (2026-10-26)

- **Setup headings back to their spacing.** The Setup card's headings have
  their 0.9.35 margins again. 0.9.36 had dropped them for the default spacing.
- **Spelling on screen.** Three words are spelled the US way like the rest of
  the page: "labeled bursts" (Kerchunks), "recognizes" (Listen's keyup message)
  and "Analyzing" (tone test stage).

## 0.9.37 (2026-10-26)

- **Size sliders for the Listen and Setup tabs.** The Setup card has a
  "Listen tab on this phone" and a "Setup tab on this phone" section, like the
  Tune card's. Each has **Text** (the tab's text size) and **Height**: on Listen
  the height of the push-to-talk and Mark kerchunk buttons, on Setup the height
  of its buttons. **Default size** puts a tab back to 15 px text and the default
  heights. Each tab's size is saved in its own browser entry (`nlListenSize`,
  `nlSetupSize`), so the Tune card's sizes are not changed.

## 0.9.36 (2026-10-26)

- **Connect.** The Disconnect All button shows its title only; the list of
  services under it is gone (the confirmation still names them). The line under
  the Tune card (`Tuned: ...`) is centred.
- **Listen.** The red "display max" line across the top of the spectrum is
  removed. The clip line on the level meter stays.
- **Setup.** The System card's buttons (Reboot, Shutdown) are centred, and the
  card has no Copy all button. The headings in the Setup card use the default
  heading spacing instead of their own margins.
- **Favorites.** The RX dB and TX dB gain fields open the full keyboard, so a
  minus sign can be typed (gains run from -12 to +12 dB). Numeric keypads have
  no minus key.
- **Expanded test.** The show/hide arrow on the card heading sits at the right
  edge.

## 0.9.35 (2026-10-26)

- **Mark kerchunk on the Listen tab.** While a kerchunk test runs (and you are
  logged in), the push-to-talk button splits into **Hold to talk** and an amber
  **Mark kerchunk** button beside it, so you can mark a key-up without leaving
  Listen. It works like the button on the Kerchunks card: it marks the key-up
  that just ended (within 5 s), or the next one if one is still going. The
  result shows under the button for 4 s. When no test runs, push-to-talk uses
  the full width as before.
- The status the Listen tab polls says whether a test is running (`kc_test`).

## 0.9.34 (2026-10-26)

- **Busy is fail-safe with key-ups.** When Node Talker reads key-ups from
  Asterisk, busy (and the activity light) now come on if Asterisk reports a
  key-up *or* audio is heard (a burst over 0.4 s). In 0.9.33 busy followed
  key-ups only, so if Asterisk did not report a linked node keying, net traffic
  would not block Talk. Kerchunk logging still uses key-ups only.

## 0.9.33 (2026-10-26)

- **Kerchunks from Asterisk's key-up state.** Node Talker logs in to the
  Asterisk manager (AMI) with the node's login from `/etc/allmon3/allmon3.ini`
  (the `[node]` stanza: host, port, user, pass) and asks for the node's state
  (`RptStatus` / `XStat`) four times a second. A key-up is the local receiver
  (`RPT_RXKEYED`) or a linked node keying (`RPT_ALINKS`); Node Talker's own TX
  node is left out.
- **New kerchunk rule with key-ups:** a key-up shorter than 3 s with less audio
  than the cut-off. Carrier-only key-ups, which pass little or no audio, are now
  caught. Courtesy tones, IDs and telemetry fall outside key-ups and are not
  logged. Each row records the source, the keyed time, the audio time and who
  keyed (`local` or the node number), and the report counts kerchunks by node.
- **Busy follows key-ups.** With key-ups, "Don't transmit while the node is
  busy" and the activity light follow the keyed state (plus the 0.6 s hold), so
  busy starts at the key-up, with no 0.4 s wait.
- **Fallback.** Without `allmon3.ini`, a login, or a manager that answers,
  Node Talker uses audio as before. The Kerchunks card says which source it is
  using and why key-ups are not available. The log says when key-ups start and
  stop.
- **Card.** Bars are sized by keyed time when the source is key-ups; the dashed
  cut-off is drawn only for the audio source. List rows show who keyed and for
  how long.
- The burst log gains three columns (`source`, `keyed_secs`, `who`). Older
  five-column logs still read.

## 0.9.32 (2026-10-26)

- **Our own transmissions are not logged as bursts.** Audio heard while Node
  Talker is keyed, within 1 s after it unkeys, or while the tone test runs is
  left out of the burst log, the kerchunk count, the test and the Listen drop.
- **The burst log is written off the audio thread.** Appending a burst, the
  200 KB trim and labels from Mark kerchunk now go through a writer thread, so a
  slow SD card write can no longer hold up the audio pump (and Listen).
- **One clip level everywhere.** The red line on the Audio check strips, the red
  line on the spectrum's level meter and the report's "Samples at full scale"
  count all use -0.5 dBFS (the strips and meter drew -1 dBFS before). The lines
  stay inside the graph at the top edge.
- **Spectrum label.** The red line at the top of the spectrum is labelled
  "display max": it is the top of the analyser's range (-25 dB per bin), not
  clipping.

## 0.9.31.1 (2026-10-26)

- **Burst list in a sub-card.** The list of bursts on the Kerchunks card is in
  its own sub-card, hidden by default, with a Show / Hide button and a count of
  bursts. Layout only: nothing else changes. Cosmetic build, not for stable.

## 0.9.31 (2026-10-26)

- **The kerchunk test counts only what you mark.** 0.9.30 recorded every burst
  on the node during a test, so a test sample could be other stations' traffic.
  Now press **Mark kerchunk** after each key-up you make. Only marked bursts are
  counted in the test, and each one is labelled Kerchunk in the log, which
  feeds the learned cut-off. The button is enabled only while a test runs.
- A mark applies to the burst that just ended (within 5 s), or to the next burst
  if one is still going. Marks are refused when no test is running.
- The test summary and the copied JSON count marked bursts only.

## 0.9.30 (2026-10-26)

- **Busy and activity use the fixed 0.4 s again.** 0.9.27 to 0.9.29 used the
  learned cut-off here, so a learned 1.5 s stopped real short transmissions from
  setting busy, and Talk was not blocked. The learned cut-off now only sets the
  kerchunk flag, the card and the Listen drop.
- **Learning is capped at 0.8 s.** A split above that is not used, and the card
  says so (the default stays).
- **Copy JSON** (Kerchunks card) copies the whole report: cut-off, label counts,
  the longest kerchunk label and the shortest real label, whether they overlap,
  how many labels the cut-off gets wrong, every labelled length, and the last
  300 bursts. If the clipboard refuses, the JSON is selected in a box below.
- **Reset** (Kerchunks card, after a confirm) moves the log to a timestamped
  `.bak` file, clears the labels, puts the cut-off back to 0.4 s and stops a test.
- **Kerchunk test** (Start test / Stop test, with minutes, 15 by default, 1 to
  60). While it runs the card shows a countdown and the bursts and kerchunks so
  far. It stops by itself when the time is up. Its bursts appear in the report
  and the copied JSON.
- `/api/kerchunks/test/start`, `/api/kerchunks/test/stop` and
  `/api/kerchunks/reset` added. `/api/kerchunks` returns the report and the test.

## 0.9.29 (2026-10-26)

- **Spectrum has a dB axis and a level meter.** The left axis labels the
  spectrum from -100 to -40 dB (the analyser's own range). A meter on the right
  shows the peak level in dBFS from 0 to -60, with a peak hold that stays for
  1 s. The meter's red line is at -1 dBFS.
- **Clip line across the spectrum.** A solid red line at the top of the bars
  marks where clipping begins: the analyser saturates there, at -25 dB.
- **Clip line across the Audio check strips.** The RX strip (and the sent and
  your-level strips) has a solid red line at -1 dBFS, drawn over the bars, and
  dBFS labels on the right. The bars are coloured by level on the spectrum's
  colour ramp, no longer one teal colour. The old red band behind the bars is
  gone, since the line replaces it.
- Client-side only (the page script and CSS). The server is not changed.

## 0.9.28 (2026-10-26)

- **Drop kerchunks from Listen** (Setup tab, under "Don't transmit while the
  node is busy"). Off, or a delay of 0.1 s to 1.0 s. Listen waits that long
  before it plays audio. A burst that has ended before its audio would play is
  a kerchunk under the learned cut-off, and its audio is not played. Every
  delay adds the same lag to Listen. A kerchunk is known to be over only after
  its length plus 0.6 s, so a short delay drops only the shortest kerchunks.
  At 1.0 s, kerchunks up to 0.4 s are dropped in full. Default: off.
- The listen feed to every listener now goes through that delay queue (it is
  empty when the setting is off, so the feed is unchanged).
- Fix: the RX level calculation could raise a math-domain error when the filter
  output decayed to denormal values after a loud burst. The level is now floored
  at -300 dB, which fits the existing -120 dB floor, so the pump keeps running.
- `kerchunk_delay_ms` added to the config.

## 0.9.27 (2026-10-26)

- **Kerchunks are tracked.** Every burst of node audio of 0.1 s or more is
  logged to `nodetalker_bursts.csv` in the config folder (time, length, peak
  level, kerchunk or not, your label). The file is trimmed to the last 2000
  bursts, and it is rewritten at 200 KB. A kerchunk is written to the log, too.
- **Kerchunks card** (Kerchunks, between Phone and Log). A bar graph of the last
  100 bursts: each bar's height is its length, the dashed line is the cut-off,
  and labelled bursts are drawn in full colour. Below it is the list, with
  Kerchunk and Real buttons to label each burst (press again to clear it), and
  today's and total kerchunk counts.
- **Kerchunks are learned from the labels.** The cut-off starts at 0.4 s. Once
  there are six labels with both kinds present, Node Talker fits the cut-off
  between them (one length threshold, limited to 0.15 to 1.5 s). If the best cut
  still gets more than a third of the labels wrong, the 0.4 s default stays.
  Activity uses the learned cut-off from then on.
- `/api/kerchunks` and `/api/kerchunks/label` added.

## 0.9.26 (2026-10-26)

- **Kerchunks no longer make the node look busy.** A kerchunk is a brief key-up
  with no speech. Node Talker treated any short burst of audio above the activity
  level as activity, so a kerchunk on the node blocked Talk (Don't transmit while
  the node is busy) and showed the channel as active. A burst now counts as
  activity only after it has lasted 0.4 s (`KERCHUNK_MAX_SEC`). Shorter bursts are
  ignored for busy and activity; the audio still goes to Listen. Bursts with gaps
  under 0.6 s stay one burst.

## 0.9.25 (2026-10-26)

- **Disconnect All** (Connect tab, under the Tune card). An emergency general
  reset. After one confirm it:
  1. stops a transmission from Node Talker, a tone test, and an expanded test
     or audio check on this page;
  2. drops what is tuned, the same as Disconnect on the Tune card (through Node
     Controller when it runs). It waits at most 5 s for this, and if Asterisk
     doesn't answer it goes on;
  3. restarts md380-emu, Analog_Bridge, MMDVM_Bridge, USRP2M17 and Asterisk,
     one at a time in that order. A service that isn't installed is skipped,
     and one that fails doesn't stop the rest.
- The button shows each step as it runs ("MMDVM_Bridge... (5 of 7)"), then what
  was restarted, what failed and what isn't installed. Each step goes to the log.
  Under its label it lists the services this node has. It needs the login, like
  Restart Asterisk, and refuses while a reset is already running.
- It fills the width of the screen. Its height (44-64 px) and text size follow
  the screen size, from a small phone in landscape to a desktop.
- `/api/disconnect-all` and `/api/disconnect-all/status` added.

## 0.9.24 (2026-10-26)

- **The Expanded test card opens.** In 0.9.23 its header showed on the Setup
  tab, but tapping it did nothing, so the test, its options and Start could not
  be reached. The card was missing from the page's list of fold-out cards. It
  now opens and closes like the others.

## 0.9.23 (2026-10-26)

- **Expanded test** (Setup tab, new card above the Audio check). Tick the live audio check, the node tone test, or both; they run one after the other, tone first. Live length is 2, 5, 10 or 15 min.
- **Balance automatically** (optional). Between runs it changes one setting at a time, applied live. Live check: it takes the highest-ranked Audio check suggestion that has an Apply change (the same ones the Apply buttons offer) and applies it only after the channel has been quiet for 5 s (no audio and no transmission, as the Pi sees it); if the channel stays busy for 2 min, balancing stops without a change. Node tones: it changes RX gain toward a 1 kHz return level (about -19 dBFS RMS), starting from the gain in effect. Each run is scored; a change that makes the score worse is put back and balancing stops. Phone-side mic changes are never balanced automatically. At most three runs per path.
- **Adjust audio levels** is turned on when a balance change needs it (RX gain, TX gain, Listen buffer, TX buffer), and the level settings the change does not set are written with the values that were in effect while it was off, so only the change itself is heard.
- **Restore and Keep.** The settings are saved to `nodetalker_balance.json` in the config folder before the first change. Restore original settings puts them back (also after a restart); Keep changes drops the saved copy. The card shows Restore and Keep while a saved copy exists, checked again each time the card is opened.
- **Tone test limit raised to 2 min** (was 60 s). The tone set itself stays well under it: 12 tones of 2 s with both station IDs come to about 40 s.
- **Tone test refuses to key while the node is linked or something is tuned.** The link to the TX node (1921) is expected; any other link, a DVSwitch or M17 bridge included, or a tuned talkgroup or reflector, refuses the test. It checks before starting and every 5 s during the test, and stops if a link appears. The checks run beside the transmission, so a slow answer from Asterisk or Node Controller never holds up the tones.
- **Load guard** for both paths: CPU, memory, throttling and temperature are checked every second during a tone test and every 3 s during the expanded test. Limits: CPU above 90 % of all cores for 10 s; free memory below the larger of 40 MB or 10 % of RAM; Pi throttling or temperature at 80 C (Pi readings only where the Pi reports them). A breach stops the test, puts the original settings back, and says why. The tone test report shows the CPU and memory peaks.
- `/api/load`, `/api/balance`, `/api/balance/snapshot`, `/api/balance/restore` and `/api/balance/keep` added.

## 0.9.22 (2026-10-25)

- **0.9.21 brought into the repo** (it came in as a file, not through the repo). Comments and docstrings are stripped and the history below is moved here.
- `ptt_rx_gap` stays off by default (0.9.21 had turned it on).
- Pi health (`pi`) is part of the status only for a logged-in client, not the public status.
- Tone test: the Stop route is local network only like Start, and a test that would run past the TX time-out less 5 s is refused.

Entries 0.9.0 to 0.9.21 below were kept in the file header and carry no dates of their own; the 0.7 and 0.8 series have no written history.

## 0.9.21 (2026-10-25)

- Settings that can't be used right now are grayed out, with the reason in a note under the section: in app audio (Node Talker Mobile) the page playback options, the page's mic processing, Mic test, Test through the node, output / mic picking, the headset button and Start check; without the https:// page the microphone options; browser-unsupported echo cancel / noise suppression / auto gain; the Voice filter while Radio voice is on; the level fields while Adjust audio levels is off. Phone card: rows the app doesn't use are marked, and inside the app a Node Talker Mobile section shows the audio mode and version, plus the app's own settings when the app provides audioInfo().

## 0.9.20 (2026-10-25)

- Review fixes. Audio check: Download report works again (the page used an undefined VERSION). RX cleanup: the squelch-tail gate counts a frame as noise only when its samples one and two apart are both unrelated (flat hiss), so steady tones and loud "s" sounds are no longer muted; the check's squelch-tail count uses the same test. When the gate opens it keeps the 40 ms before the opening and fades in. TX: a gap repeats the last frame faded out instead of a hard cut, and the frame after a gap fades in. Phone mic: longer down-sampling filter (flat to 3 kHz, less hiss folding back) and a steeper Voice filter. Listen: a burst that runs far ahead is dropped until playback is back at the Listen buffer, instead of playing on top of queued audio; Disconnect drops audio already queued. Listen line reads the bridge settings at most every 5 s. Copy all hides password fields. Audio check: suggestions use the table's own limits. Tone test: the processed column is measured 80 ms later when the gate is on (its delay). Faster gain and WebSocket unmasking on the Pi.

## 0.9.19 (2026-10-25)

- Listen tab: the feed button label is two lines in a smaller font (Connect / feed, Disconnect / feed).

## 0.9.18 (2026-10-25)

- Listen tab: the feed button reads Connect feed / Disconnect feed.

## 0.9.17 (2026-10-25)

- Listen line: the DVSwitch and M17 status is read only when a bridge is linked to the main node.

## 0.9.16 (2026-10-25)

- Listen line: with no ASL node linked, a tuned DVSwitch or M17 bridge is the primary (its talkgroup or reflector, with the mode badge) instead of No ASL node linked.

## 0.9.15 (2026-10-25)

- Listen line shows the ASL node the main node is linked to (its number from rpt lstats, named from the favorites or astdb.txt). TX node 1921 and bridges 1999/1917 are infrastructure, so they never become the primary; a tuned bridge (DVSwitch or M17) follows as a tag. Favorites editor counter fixed.

## 0.9.14 (2026-10-25)

- Audio check suggestions: ordered by how much audio they affect (lost or distorted audio first, then levels, then noise and filters). At most two changes carry Apply at once; the rest are marked Later. Level suggestions use the report table's targets and need 5 s of speech before they are made.

## 0.9.13 (2026-10-25)

- Listen line under PTT shows the live link, not the Connect or Tune selection. It reads the main node's links; a DVSwitch or M17 bridge is labelled from its own status. Shows Not connected, Node unreachable, or Bridge linked, nothing tuned. The badge is sized to the line's font.

## 0.9.12 (2026-10-25)

- Settings tab: every card has a Copy all button at its foot. It copies the whole card as plain text, including folded sections and the values of its fields. Audio check's button is renamed to match.

## 0.9.11 (2026-10-25)

- Node cross-check: rpt stats parser now reads the 'since system initialization' keyup count and TX time (HH:MM:SS:mmm). It used to read the 'today' count, which resets at midnight.

## 0.9.10 (2026-10-25)

- Audio check: Copy whole card moved to the Start check row so it is visible before a check runs (it was inside the report area, which stays hidden until a check finishes).

## 0.9.9 (2026-10-25)

- Page layout: Favorites (with the favorites file) and Digital (with DMR networks) are now cards of their own, each with its own save button; Setup keeps node settings, Save and Restart. Audio check has a Copy whole card button that copies the card as plain text.

## 0.9.8 (2026-10-25)

- Tone test: the busy check looked at any packet from the node, which the node sends continuously, so the test always refused with 'channel busy'. It now uses audio above the activity level only.

## 0.9.7 (2026-10-25)

- Audio check (Phase 4, page only): Download report saves the current report to this phone as a JSON file. Compare with a saved report loads such a file and compares it with the current check; nothing is kept on the Pi. Compare with last check is unchanged.

## 0.9.6 (2026-10-25)

- Audio check (Phase 3): Pi temperature and throttling sampled every 10 s (in memory, shown in the report); PTT round trip from the page and key-to-first-audio on the Pi (from the unkeyed event); node cross-check comparing rpt stats keyups with the phone's transmissions (/api/node/counters). The rpt stats format is parsed defensively and shows raw lines when it is not recognised.

## 0.9.5 (2026-10-25)

- Audio check (Phase 2): per-minute data (speech level, noise floor, Pi load, dropouts) for up to 15 minutes, shown as a bar strip in the report. Run totals are unchanged. Saved runs in the older format are migrated on load instead of discarded.

## 0.9.4 (2026-10-25)

- Audio check (Phase 1, client only): full-scale sample rows for RX and TX; dropouts split into under 0.1 s, 0.1-0.5 s and over 0.5 s, with silent seconds; queue resets counted separately; screen kept awake during a check (Wake Lock, with a warning if it can't be held); optional "talk now" prompts every 2 minutes from 0:30 (on by default).

## 0.9.3 (2026-10-25)

- Tone test in the web page: Audio check card, Tone test section (length, tone list, run and stop). Shows the report as a per-tone table with raw, after-cleanup and cleanup-effect columns, the usable band and warnings. Reloads the last in-memory report when the Setup tab opens.

## 0.9.2 (2026-10-25)

- Tone test: reports are no longer saved to disk. The report stays in memory until the next test. Removed /api/tonetest/list and /api/tonetest/report (test results are not logged).

## 0.9.1 (2026-10-25)

- Tone test: station ID (Morse "DE <callsign>") sent at the start and end, using the callsign from Setup; the test refuses to key without one. Each finished run is saved as JSON in CONFIG_DIR/nodetalker_tonetests (newest 50 kept). New GET endpoints: /api/tonetest/list and /api/tonetest/report?name=. Start ID also sets the delay figure.

## 0.9.0 (2026-10-25)

- Tone test (Pi side): raw and processed RX taps in the audio pump (inactive unless a test runs); tone sequence keyed through the Talker; Goertzel analysis with frequency search; /api/tonetest/start, /stop and /status (start is LAN-only and needs login).

## 0.6.12 (2026-10-21)

- **Spectrum on the Listen tab is bars only.** The waterfall view is gone,
  and tapping the spectrum no longer switches views; a saved "waterfall"
  choice is ignored. The setting (Setup tab, Playback) still shows or hides
  the spectrum.

## 0.6.11 (2026-10-21)

- **Works with Node Talker for Android 0.3.0 (transmit in the app).** With app
  audio on, push-to-talk goes through the app: it opens the talk channel,
  keys, sends the phone's microphone and unkeys, so the page needs no HTTPS
  for the microphone and a tap-to-talk transmission carries on with the
  screen locked. The page shows the same messages as before (keyed, busy,
  time-out, guard timer) from the node's own answers, and the TX level from
  the app. The page's microphone gain is passed on; its other microphone
  settings (leveler, gate, filter) apply in a browser only.
- In app mode, switching apps or the screen going off keeps a tap-to-talk
  transmission going and unkeys a hold-to-talk one.
- In a browser, or with page audio, nothing changes.

## 0.6.10 (2026-10-21)

- **Works with Node Talker for Android 0.2.0 (app audio).** Inside the app,
  with app audio on, Listen hands receive to the app, which keeps playing
  with the screen locked; the page shows the app's state (connecting,
  listening, reconnecting, paused for a call) and level, a Stop from the
  app's notification turns the page's button back, push-to-talk mutes the
  app's receive and the volume slider sets the app's volume.
- In a browser, or in the app with page audio, nothing changes.

## 0.6.9 (2026-10-21)

- **ASL and EchoLink on the Tune card**, first in the Mode menu.
  - Search as you type (2 characters or more), as in Node Controller: ASL
    searches the AllStar node list (`/var/lib/asterisk/astdb.txt`) by node
    number, call or place; EchoLink searches Asterisk's station list
    (`echolink dbdump`, kept for 5 minutes) by number or call. A number
    alone matches nodes that start with it. Up to 200 matches are listed.
  - A node number can be typed when it isn't found, or the list is missing.
  - Connect links the node as an ASL or EchoLink favorite does, through Node
    Controller when it runs, and checks the link for up to 15 s.
  - LH opens the node's AllStar stats page (ASL). Save adds it to favorites.
  - Disconnect drops the link to the node picked or typed.
  - Bridge nodes and the transmit node are left out of the ASL search and
    refused.
- New API: `GET /api/tune-search?mode=&q=`; `/api/tune` and
  `/api/tune/disconnect` take ASL and EchoLink.

## 0.6.8 (2026-10-21)

- **Tune card** on the Connect tab, after Node Controller's search cards:
  Mode, Network (DMR) or Module (D-STAR, M17), Search, the list, Connect,
  LH and Save on one line (wrapping on a phone), with Disconnect below.
  - The lists come from the files on the Pi that Node Controller reads:
    `YSFHosts.txt`, `P25Hosts.txt`, `NXDNHosts.txt`, `TGList_BM.txt` (STFU),
    the DPlus, DExtra and DCS host lists (D-STAR) and `M17Hosts.json`. Search
    matches every word typed; one match is picked for you.
  - A talkgroup, room or reflector can also be typed when it is not in the
    list, or when the list is missing. DMR has no list: type the talkgroup.
  - Connect tunes through Node Controller when it runs, otherwise on its own,
    the same way a favorite does. A DMR network Node Controller doesn't have
    gets the same "add it / tune this once / cancel" question.
  - LH opens Last Heard for the pick: the network's link for DMR, the
    reflector's own link or its address for the others.
  - Save adds the pick to the favorites (up to 15).
  - Disconnect ends whatever DVSwitch or M17 has tuned, favorite or not; the
    card shows what is tuned.
  - The mode, network, module, search and pick are remembered on the phone.
- **Tune card on this phone** (Setup tab, Settings): sliders for the card's
  gap, height and text size, kept on the phone, with "Default spacing".
- **Links card** moved from the Connect tab to the Setup tab, under System.
- New API: `GET /api/tune-list?mode=`, `POST /api/tune`, `/api/tune/save`,
  `/api/tune/disconnect`. `/api/status` adds `tuned_now`; `/api/favorites`
  adds `net_links`. Node Controller needs no update.

## 0.6.7.1 (2026-10-21)

- **Favorites list on the Connect tab**: text 5% smaller (16px to 15.2px).

## 0.6.7 (2026-10-20)

- **Dashboard favorites list** (Setup, *Favorites*, "From the Dashboard...")
  shows only each favorite's name, as the Connect tab's list does since
  0.6.6.

## 0.6.6 (2026-10-20)

- **Favorites list on the Connect tab** shows only each favorite's name. The
  mode and number still show under it for the one selected.

## 0.6.5 (2026-10-20)

- **System card** at the top of the Setup tab.
  - **Reboot** and **Shutdown**, as in Node Controller: the page asks
    "Reboot the system?" or "Shut down the system?", the Pi answers
    *Rebooting…* or *Shutting down…*, then runs `reboot` or
    `shutdown -h now` 1 s later. Login is required, and each request is
    written to the log.
  - **Quick links** to Allmon3 (`/allmon3`), DVSwitch (`/dvswitch`) and
    Cockpit (port 9090), in Node Controller's style. Each shows only when its
    page answers: the Pi checks them (a page answers with a status below
    400; Cockpit's port accepts a connection) every 30 s. The row is hidden
    when none answers.
- **Header button:** when Node Controller isn't running, it opens InstMon
  (port 8990) if InstMon is running, and is hidden if neither is. The page
  re-checks every 30 s, so it switches without a reload.

## 0.6.4 (2026-10-20)

- **Wait 4 s after receive before talking** (Settings, *Push-to-talk on this
  phone*; off by default).
  - When it's on, push-to-talk is locked while the node receives and for 4 s
    after receive ends.
  - The waterfall or bars show the count, 3, 2, 1, 0, in the upper-right
    corner: a quarter of the width and half the height (1/8 of the space),
    in white at 25 % opacity (75 % see-through).
  - The button reads *Wait...*. Pressing it, tapping it or using the headset
    button says how long is left.
  - **What counts as receive:** the node's RX light (the node's audio
    before any cleanup, the same signal the Pi's own busy lockout uses), plus,
    while listening, the audio as it arrives (above −50 dBFS), which times the
    end exactly. Someone else transmitting from Node Talker counts too.
  - Your own transmission and the 2.5 s after it don't start the wait.
  - With the spectrum hidden, the count shows beside the Talk button.
  - Saved per phone, with the rest of the push-to-talk settings, and backed
    up on the Pi as `ptt_rx_gap`.
- Removed an unused byte counter in the audio input.

## 0.6.3 (2026-10-20)

- **Connect moves to the Listen tab.**
  - Pressing **Connect** on the Connect tab (or answering the add-network
    question) switches to the Listen tab. The line under the Talk button
    reads *Connecting to …* or *Tuning …*.
  - When the link comes up, the result shows there for 8 s.
  - If it fails (refused, no answer after 15 s, the node still trying, or a
    DMR network Node Controller doesn't have), the page goes back to the
    Connect tab with the error, and the add-network question when it
    applies. It does this only if you are still on the Listen tab.
- Disconnect stays on the Connect tab.

## 0.6.2 (2026-10-20)

- **Push-to-talk on this phone** (Settings card): **Hold to talk** (as
  before, the default) or **Tap to talk, tap to stop**.
  - In tap mode, one tap keys and the next tap unkeys. Lifting the finger
    does nothing. A tap within 0.5 s of keying is ignored, so a double tap
    can't key and drop at once.
  - Space or Enter toggle in tap mode, and are held in hold mode.
  - Losing focus or going to the background still unkeys, in both modes.
  - The button label and its screen-reader label follow the mode. While
    talking in tap mode it reads **TALKING · tap to stop** with the seconds left counting down.
- **Guard timer** for tap mode and the headset button's push-to-talk: 30, 60,
  90, 120 or 180 s, 60 s by default.
  - 10 s before the end: two quick short beeps (80 ms at 1 kHz, played only
    on this phone, never into the transmit audio), an amber border and a
    flashing countdown, and a vibration where the browser allows it.
  - At zero it unkeys and says *Guard timer: unkeyed after …*. The Audio
    check counts these with the time-outs.
  - It never runs past the node's TX time-out, and the setting says so when
    the time-out is shorter. The TX time-out and the 1 s dead-man on the Pi
    stay in both modes.
- **Saved on each phone, backed up on the Pi.**
  - **Save on this phone** also writes `ptt_mode` and `ptt_guard_sec` to
    `nodetalker.conf`.
  - A phone with nothing saved (new phone, cleared browser, private window)
    starts from that copy.
  - **Restore from the Pi** puts it back on a phone.
  - The card says where the values came from. The copy on the Pi is the last
    one any phone saved.
  - Older versions ignore the two keys.

## 0.6.1 (2026-10-20)

Solo, Node Talker now connects, disconnects and guards links the way Node
Controller does. With Node Controller running on Node Talker's node, Node
Controller does all of this and Node Talker's guard stays off.

- **One link at a time, everywhere.** Connecting an ASL or EchoLink favorite
  drops every other link first, as Node Controller does. Before, it was
  added next to the existing links.
- **Tuning a digital favorite** drops every link except that mode's bridge
  node. Before, only linked favorites and the other bridge were dropped.
- **Private nodes (1999 and below) have their own rules.**
  - The one-link rule doesn't drop them or count them.
  - The digital bridge nodes are handled by the reaper and watchdog below.
  - Node 1921 is kept by its own keeper.
  - Any other private node (a private hub, a phone node) is left alone.
  - This differs from Node Controller, which also drops a private node that
    isn't one of its bridges.
- **Permanent links** (the `nodes =` line in the node's `rpt.conf` stanza)
  are dropped with `ilink 11`, as in Node Controller. This applies to
  connect, tune and Disconnect.
- **If Asterisk doesn't list the links,** connect and tune change nothing and
  say so. Node Controller instead sends `ilink 6`, which would also drop the
  private nodes.
- **Guard,** every 5 s. It uses Node Controller's thresholds (2 polls, 8 s
  cooldown) and starts once Node Talker has connected or tuned something
  itself. It stops while Node Controller runs on the node, and starts again
  only after the next connect or tune in Node Talker.
  - **Reaper:** a bridge node that is linked but isn't the bridge of what
    Node Talker tuned is dropped.
  - **Watchdog:** the tuned favorite's bridge node is linked again if it
    drops.
  - **Multi-link cleanup:** when more than one public link is up and nothing
    digital is tuned, extra links that are favorites are dropped, keeping the
    one connected last. Other stations' links are left alone, as in Node
    Controller.
- An AllStar link added by DTMF or Allmon while a digital favorite is tuned
  is left up, as in Node Controller.
- Drops are 0.25 s apart, at most 16 per action, as in Node Controller.

## 0.6.0 (2026-10-20)

**Node Listen is now Node Talker**, and with Node Controller on the node,
every mode goes through Node Controller.

- **Through Node Controller.** When Node Controller runs (pi02w 9.3.94 or
  later), DMR, STFU, YSF, P25, NXDN and D-STAR favorites are tuned by Node
  Controller through its local API (`dvs-tune`), as ASL, EchoLink and M17
  already were. The Connect button shows Disconnect for a favorite Node
  Controller tuned (`dvs-status`); Disconnect sends `dvs-disconnect`.
  - **A DMR network Node Controller doesn't have.** The Connect tab asks
    either to **Add it to Node Controller and tune** (`dmr-server-add`, then
    the tune) or to **Tune this once** (Node Controller joins it for this tune
    only and saves nothing), or to Cancel.
  - An older Node Controller without these actions gets "update Node
    Controller". Node Talker never tunes DVSwitch behind a running Node
    Controller.
  - Without Node Controller, Node Talker tunes all three itself, as in 0.5.0.
- **Renamed.** The service, the files and the paths are renamed too:

  | | Was | Now |
  |---|---|---|
  | Service | `nodelisten.service` | `nodetalker.service` |
  | Program | `/usr/local/bin/nodelisten.py`, `/usr/local/lib/asl_dvs/nodelisten/` | `/usr/local/bin/nodetalker.py`, `/usr/local/lib/asl_dvs/nodetalker/` |
  | Settings | `nodelisten.conf` `[nodelisten]` | `nodetalker.conf` `[nodetalker]` |
  | Data | `nodelisten_favorites.conf` and `.json`, `_tuned.json`, `_restore.json`, `_tls/`, `_backups/` | `nodetalker_…` |

  The page title, header, login, lock-screen media info, the messages and the
  logs say Node Talker.
- **Kept working for older tools and versions:**
  - `nodetalker.service` has `Alias=nodelisten.service`.
  - `/usr/local/bin/nodelisten.py` stays as a symlink to `nodetalker.py`.
    The service starts through it, so tools that look for `nodelisten` in
    the process list (the full-build SysMon's port checks) still see it.
    Where that path is some other program's file, it is left alone and the
    service starts as `nodetalker.py`.
  - A plain copy of Node Listen or Node Talker at that path (instmon makes
    one before an install) is turned back into the symlink. If the new
    service doesn't start, the copy is put back.
  - Each old settings or data path is a symlink to the new one.
  - The settings file holds the same settings under both `[nodetalker]` and
    `[nodelisten]`.
  - The full-build SysMon and Node Controller, and Node Listen itself, still
    find the tool and read its port, node and favorites.
  - **`rpt.conf` is not changed.** The audio line still runs
    `/usr/local/bin/nodelisten.py,--feed,…`, and both comment markers
    (`; nodelisten: …`) stay exactly as they are. The full-build SysMon,
    Node Controller (both builds) and Node Listen 0.5.0 recognize them by
    that text. Node Talker recognizes either program name.
- **Install over Node Listen** moves the settings and data, including the
  HTTPS certificate, so browsers keep trusting it.
  - It stops Node Listen and keeps its unit until `nodetalker` has started.
    If `nodetalker` doesn't start, Node Listen is put back and started again.
  - After a Full Update (which runs Node Listen's own uninstall first), the
    `rpt.conf` lines are put back from `nodelisten_restore.json`.
  - A newer file that an older version wrote at an old path wins. An older
    stray file is kept as `….pre-nodetalker`.
- **Uninstall** removes `nodetalker.service`, its alias, both program links
  and `/usr/local/lib/asl_dvs/nodetalker`. It keeps the settings and data.
- **Going back to Node Listen 0.5.0:** run
  `sudo python3 /usr/local/bin/nodetalker.py --uninstall` first. instmon
  2.64.0 and the installer 7.4.0 do this on their own.

## 0.5.0 (2026-10-20)

Node Listen can now run a node on its own, with no Node Controller: its
favorites tune DVSwitch and M17 as well as ASL and EchoLink. The Connect tab
looks and works as before; everything new is on the Setup tab.

- **Up to 15 favorites** (was 10), now also **DMR, STFU, YSF, P25, NXDN and
  D-STAR**. FCS and XLX are not offered.
- **Favorites file in Node Controller's format.** Favorites, DMR networks and
  the digital settings are kept in `/etc/asl_dvs/nodelisten_favorites.conf`
  (mode 0600, because it holds DMR passwords), with the same sections and
  `name|...` lines as `asl_dvs.conf`. The Connect tab lists favorites in file
  order.
  - On first start the favorites in `nodelisten_favorites.json` move into it.
  - The JSON file is kept up to date with only the ASL, EchoLink and M17
    favorites (up to 10), so going back to an older Node Listen stays safe:
    older versions read any favorite they don't know as an ASL node.
- **DMR network list** (Setup tab, Digital card), up to 10:
  `name|password|address:port|url` in `[DMR_SERVERS]`, with each DMR favorite
  in its network's `[DMR_<KEY>]` section.
  - The page never receives a password. An empty password field keeps the
    saved one.
  - Renaming a network keeps its favorites. A network that a favorite uses
    can't be removed.
  - **Copy from Node Controller** adds the Dashboard's networks. Adding a
    Dashboard DMR favorite copies its network too.
- **Solo tuning (Node Controller not running):**
  - **DVSwitch modes:**
    1. Start the mode's gateway (`ysfgateway`, `p25gateway`, `nxdngateway`,
       `ircddbgatewayd`, `stfu`) if it isn't running.
    2. Link the digital bridge node.
    3. `dvswitch.sh tune disconnect`, then `mode <MODE>`.
    4. DMR only: `tune <password>@<address:port>`, skipped when that network
       is already joined.
    5. `tune <tg>`.
    - D-STAR uses Node Controller's tune string (`REF001 C` becomes
      `REF001CL`), and is unlinked first when you leave it.
  - **M17:** writes `USRP2M17.ini` the way Node Controller does, with the
    address from `M17Hosts.json` (checking that the module is published),
    restarts `usrp2m17` and links the M17 bridge node.
  - **One digital favorite on the air at a time.** Tuning one drops linked ASL
    and EchoLink favorites and the other bridge. Connecting an ASL or EchoLink
    favorite releases a digital tune. Disconnect unlinks the bridge.
  - Every `dvswitch.sh` call has a time-out, and one lock covers connect and
    disconnect. A DMR password is never logged or shown in an error.
  - What was tuned is kept in `nodelisten_tuned.json`. The Connect button
    turns into Disconnect while the bridge stays linked.
- **With Node Controller running:**
  - ASL, EchoLink and M17 go through it as before.
  - DVSwitch favorites are refused, with a note to tune them on its page, so
    the two don't both drive `dvswitch.sh`.
  - If Node Controller starts after Node Listen tuned something, Node Listen
    leaves it in control.
- **Digital card** (Setup):
  - Control mode, what was found (dvswitch.sh, Analog_Bridge, USRP2M17,
    M17Hosts.json) and the service states.
  - The digital and M17 bridge nodes and the M17 callsign. Each is set here,
    or found on its own:
    - bridge nodes: from the `rpt.conf` USRP ports that match
      `Analog_Bridge.ini` / `USRP2M17.ini`, then Node Controller, then
      1999/1917;
    - callsign: from `USRP2M17.ini`, then Node Controller.
  - The DMR networks.
  - Download and upload of the favorites file. An upload is checked line by
    line and refused if any line is bad.
- `--install` writes an empty favorites file when none exists and prints what
  it found. `--uninstall` keeps it.

## 0.4.20 (2026-10-20)

Fixes from an external-interface audit.

- **Login could reject the right password** when several logins ran at once
  and the `/etc/shadow` check was used (no `pam` module). `crypt(3)` uses one
  shared buffer; the call now runs under a lock. In a test with 16 threads,
  0.4.19 rejected about half of the correct passwords. A wrong password was
  never accepted.
- **HTTPS that can't start is no longer silent.** A certificate that won't load
  is moved aside (`….bad`) and a new one is made, once. If HTTPS still can't
  start, the page is served over plain HTTP as before (internet logins stay
  blocked without HTTPS), and the login card now says in red that the page is
  not encrypted and the password is sent in plain text.
- **`systemctl` calls have a timeout** (120 s) and report a missing or stuck
  `systemctl` instead of hanging or crashing the install.
- **Install keeps the previous version until the restart works.** The old
  `nodelisten_v….py` in `/usr/local/lib/asl_dvs/nodelisten` is removed only
  after `systemctl restart` succeeds. The copy and the symlink use unique
  temporary names. A failed `daemon-reload` or `enable` is now reported.
- **HTTP-to-HTTPS redirect:** a request with a bad `Host` header is sent to the
  Pi's LAN address, not to `127.0.0.1`.
- **Transmit:** the USRP sequence number and the transmit socket are set under
  a lock, so two threads can't send the same number or make two sockets.
- The internet-login gate (20 failed internet logins in 10 minutes pauses
  internet logins) stays. It now keeps only the last 20 failures.

## 0.4.19 (2026-10-20)

- **Headset / audio output** (new Setup card), for a wired, USB-C or
  Bluetooth headset. Saved in this browser only.
  - **Audio output:** a list of outputs where the browser can switch (Chrome
    with `setSinkId`); elsewhere a note says to pick the headset in Android's
    sound settings.
  - **Microphone for push-to-talk:** Default (follows Android), or a chosen
    mic. If the chosen mic is gone, the default is used.
  - **Headset button:** Listen on / off (as before), **Push to talk**, or Off.
    Push to talk: press once to talk, press again to stop. It uses the same
    transmit as the Talk button, with the same time-out, and the button reads
    `TALKING (headset)`. Android only passes the button to the page while Node
    Listen is playing.
  - Shows which output and microphone are in use. **Show device names** asks
    for the microphone once when the browser hides the names.
- **Headset unplugged or output lost.** When Android pauses playback on its own
  (headset unplugged, Bluetooth dropped), Node Listen stops transmitting, stops
  listening and says so, where before it kept showing "playing". When the
  headset comes back within 30 minutes, listening starts again.
- After a transmission, playback is resumed straight away if the phone paused
  it, so the sound comes back to the headset.
- **Audio check** report adds the audio output, the microphone, how many times
  the headset was unplugged or the output was lost, and how many transmissions
  came from the headset button.

## 0.4.18 (2026-10-20)

- **Connect turns into Disconnect.** On the Connect tab, the Connect card's
  button reads **Disconnect** (in red) when the selected favorite is linked, and
  pressing it drops that favorite only. Other links stay up. It goes back to
  **Connect** once the link is gone.
- **Links card:** the "Linked favorites" line, its small Disconnect button and
  the note under them are gone. The links table stays.

## 0.4.17 (2026-10-20)

- **Audio check** (new Setup card, before Audio levels). Press **Start check**,
  go to the Listen tab and use the node as usual for 2 to 15 minutes (5 by
  default): listen, talk, listen. A `CHECK 2:13` badge on the Listen tab's
  status line shows it is running (tap it to come back). When it ends, or you
  press Stop, the card shows a report. Only numbers are kept, never audio, and
  only in this browser. The check carries on across tab changes and a page
  reload; time with the page closed or asleep is reported as paused.
- **Receive** rows: time listened, speech level, peak, how far apart the
  quietest and loudest stations were (taken from the node's own level, so it
  is right even with Automatic level on), sound below 300 Hz (CTCSS tones and
  hum), playback dropouts, squelch tails heard, and the Pi's processing load.
- **Transmit** rows: your transmissions, speech level, peak, voice above
  background, how often the limiter worked and the noise gate closed while you
  talked, transmissions with gaps and the peak the Pi saw (from the Pi), and
  how many transmissions stopped because audio stopped, timed out, or were
  refused.
- Each row is green, amber or red against its target, and **What to change**
  lists suggestions with amounts. Each has **Apply**, which makes the change
  (node settings need you to be logged in), and **Undo**.
- **Compare with last check** adds the previous check's numbers next to this
  one's; **Copy report** copies it all as text for asking for help.
- **Fix: the squelch-tail gate could mute speech.** Since 0.4.15 it told hiss
  from voice by how often the audio crosses zero, and a voice rich in
  harmonics crosses zero often too, so loud speech could be muted as a tail.
  It now uses how alike neighbouring samples are (energy-weighted): voice
  scores high, hiss and de-emphasised FM squelch noise score low. Tested with
  speech at three levels and white and de-emphasised tails on Light and
  Strong: all speech kept, all tail frames muted. The Audio check counts
  squelch tails the same way.

## 0.4.16 (2026-10-20)

- **Live meter for the audio tests** (Setup tab, Microphone card). While
  **Test mic** or **Test through the node** runs, a bar shows your level from
  -60 to 0 dBFS: the average, the peak, and a peak hold for 1 second. The
  target zone (-6 to -3 dBFS) is green and above -1 dBFS is red. A thin bar
  under it shows how much the leveler or limiter is turning you down, and the
  text says "limiting 4.2 dB" or "gate closed".
- **Mic test report** after the test: a 4 s level strip (with a playhead
  during playback), the peak, the speech level, the background level, how far
  your voice is above the background, how often the limiter worked (and the
  noise gate, when it is on), and one line saying what to change, with an
  amount: "Too hot: lower Mic gain by about 7 dB", "Quiet: raise Mic gain by
  about 12 dB", "Noisy: ...", or "Good".
- **Node test report**: what you sent and what came back from the node, as
  two strips lined up in time, with both levels, the difference, the round
  trip (about 0.5 s), the peak that came back, and what to change (TX gain,
  or the node's levels in SysMon). With Automatic level on, the report says
  the levels coming back are evened out.
- **TX on the Listen tab's level bar**: while you hold push-to-talk, the bar
  under the spectrum shows your mic level, labelled TX in red; it goes back to
  the node's level when you let go. The Listen tab still fits one screen.
- All of this is worked out by the phone; nothing changes on the Pi.

## 0.4.15 (2026-10-20)

**RX cleanup** for what listeners hear, done once on the Pi for every listener
(the node and its other links are not changed). Setup tab, Audio levels card,
"RX cleanup"; all three are **on by default**, so a node that updates hears the
difference at once. They are separate from "Adjust audio levels here".

- **Cut below 300 Hz** (on): a 4th-order high-pass. A 100 Hz tone drops by about
  38 dB, 150 Hz by 24 dB, 250 Hz by 7 dB (the highest CTCSS tones are only
  partly removed); 1 kHz is unchanged.
- **Automatic level** (on): aims speech at about -20 dBFS, with up to +18 dB of
  boost and down to -6 dB. It turns down fast, up at 3 dB a second (faster for
  the first half-second of a new transmission), and holds between
  transmissions. Peaks are still soft-limited, so it never clips.
- **Squelch-tail gate** (Light): mutes the burst of hiss after a station
  unkeys, and long silences. Listeners hear the audio 80 ms later than before
  so the start of a tail can be muted too. Strong also mutes shorter, quieter
  hiss, which can clip hissy speech sounds.
- **Processing load** on the same card: the share of one CPU core the cleanup
  took over the last 5 seconds, to check it on a Pi Zero 2 W. Nothing is done
  while nobody listens, or for frames that are near silent.
- New settings `rx_hpf`, `rx_agc` and `rx_gate` (0 off, 1 light, 2 strong) in
  `nodelisten.conf`.

## 0.4.14 (2026-10-20)

- **The Listen tab fits on one screen.** Everything is in one panel, top to
  bottom: Listen / Stop with the volume, a one-line status (node, feed, RX,
  TX, listeners), the spectrum with the level bar under it, the message line,
  and push-to-talk. Only the spectrum grows or shrinks with the screen, so on
  a phone the tab doesn't scroll (checked down to 375 × 553). On a very short
  screen (a phone on its side) the spectrum hides first, and only then does the
  tab scroll.
- **Push-to-talk is an oblong button** across the panel, 80 px tall, with the
  time on the right while you talk. When someone else transmits from Node
  Listen it turns amber and reads "Busy: <who> 0:12".
- **Spectrum** of what the node is passing, 0 to 4 kHz, drawn in the page
  (nothing extra on the Pi). It starts as a waterfall; tap it to switch to
  bars and back (each browser remembers). Below 300 Hz is shaded, where CTCSS
  tones and hum sit. It runs only while you listen and the page is on screen;
  **Show the spectrum** (Setup, Playback, on by default) turns it off.
- **The Status tab is gone**; the tabs are Connect, Listen and Setup. Its node,
  feed, RX and TX lights are on the Listen tab's status line (hover for the
  details), and the Links table is at the top of the Connect tab with
  Disconnect. A browser that last had Status open shows Listen.

## 0.4.13 (2026-10-20)

- **Setup tab: cards open and close.** Each card's title is a button
  (▸ / ▾) and every card starts closed when the page opens; closed, it shows
  a one-line summary (Receive "Node 41234 sends audio here", Transmit "Set up
  and linked", Settings "HTTPS · 3 listeners", Favorites "4 / 10", and so on).
  The Log is only fetched while its card is open, and the Dashboard's
  favorites list only once the Favorites card is opened.
- **Setup tab in a new order**, one job per card: Receive, Transmit,
  Settings, Favorites, Audio levels, Microphone, Playback, Log. The old Tune
  card is split into Audio levels (with its Save and Reset), Microphone and
  Playback.
- **Connect tab: always from the main node.** The Connect from menu is gone;
  Connect and Disconnect use the main node. A page still open from an older
  version that sends a node is answered from the main node too. For an M17
  favorite on a node that isn't Node Controller's, the message says to send
  Node Controller's node's audio here instead.
- **Listen tab:** the volume slider sits to the right of Listen / Stop on the
  same line (a speaker icon replaces the word Volume). **Keep the screen on**
  moved to the Setup tab's Playback card.
- **Status tab:** the Links table keeps each link on one line: its text
  shrinks with the screen (14 px down to 10.5 px), long names end in "…" (the
  full name shows on hover), and node 1921 is marked "(TX)". Table labels no
  longer break mid-word, and the Name column is filled right after logging in.

## 0.4.12 (2026-10-20)

- **Listening starts when the page opens.** When the page loads (and after
  logging in), Node Listen starts playing the node's audio by itself. A new
  setting, **Start listening when the page opens** (Setup tab, This device's
  playback), is on by default and is kept per browser like the other playback
  settings; turn it off to go back to pressing Listen.
- Most browsers hold sound until the page has been tapped once. Then the
  Listen tab says "Tap anywhere to start listening" in amber, and the first
  tap or key press anywhere on the page starts it. Tapping Listen itself also
  works and starts one stream, not two.
- Stop still stops; listening only starts by itself on opening the page or
  logging in. With "Listen without logging in" off, nothing plays until you
  log in.

## 0.4.11.1 (2026-10-19)

- **The title bar and the tabs bar stay in place.** The title bar is fixed at
  the top and the tabs bar at the bottom; only the page between them
  scrolls. Before, the title bar could slide off on some phones. On a phone
  with a notch, the title bar clears it. Layout only, no change in behaviour.

## 0.4.11 (2026-10-19)

- **Connect says whether the link came up.** After Connect on an ASL or
  EchoLink favorite, Node Listen watches the node's links (`rpt lstats`) for
  up to 15 seconds and reports one of:
  - connected ("Node 12345 is connected to ASL 2000."),
  - still trying, in amber, when the link is there but not established yet
    (the node may be offline or busy),
  - failed, in red, when no link appeared (wrong number, or the node is
    offline or refusing connections).
  This works the same whether the connect went through Node Controller or
  straight to Asterisk. The Connect button is greyed out while it checks, and
  the result goes to the log. M17 favorites report what Node Controller
  answers, as before.

## 0.4.10 (2026-10-19)

- **M17 favorites.** A favorite can now be an M17 reflector: pick **M17** in
  the Favorites editor and type the reflector and module, for example
  `M17-USA A`, or `M17-USA @ALL` (just `M17-USA` means @ALL) for every module.
  M17 is added to the favorites only; Node Listen has no M17 tab.
- **Connect** on an M17 favorite asks Node Controller to tune the M17 bridge
  to that reflector and module and link the M17 bridge node to its node, the
  same as Connect on Node Controller's M17 tab. It goes from Node
  Controller's node only. **Disconnect** drops the M17 reflector when it is
  one of the favorites, and "Linked now" shows it.
- Needs Node Controller 9.3.92-pi02w or later. With an older Node Controller,
  or none running, an M17 favorite says so and nothing else changes; ASL and
  EchoLink favorites work as before. Older Node Listen versions skip M17
  favorites in the favorites file.
- **From the Dashboard** also offers the Dashboard's M17 favorites.

## 0.4.9 (2026-10-19)

Review cleanup: duplicate code folded together, dead code removed, a few
best-practice fixes. The page, rpt.conf edits and audio work as before.

- **Removed dead code.** The `/api/restart` route had no caller (SysMon
  restarts Node Listen with systemctl); it is gone. The talk channel no
  longer sends a "hello" message on connect, which the page never read and
  which cost an rpt.conf read and an Asterisk call each time. `/api/whoami`
  drops its unused `https` field.
- **Server helpers.** One helper runs `rpt cmd ... ilink` and clears the link
  cache (four places did both by hand); one builds the "changed, backup ..."
  answer of the rpt.conf edits (five places); small helpers find a stanza,
  check a node name, compare lines without spaces and remove a file quietly.
  The busy check for push-to-talk reads the audio activity directly instead
  of building the whole status. The status poll reads the main node once
  instead of twice. The local key and Node Controller answers are read by one
  code path each.
- **Settings save** takes the old and new settings from one snapshot.
- **Installer.** The service unit and the shared launcher are written
  atomically (temp file, then rename); the launcher text is unchanged. Two
  config reloads that did nothing are gone. The launcher check closes the
  unit files it reads.
- **Page.** Live playback and test playback build their audio buffers with
  one function; push-to-talk messages take their color from one call instead
  of patching it after (and two states that were never used are gone); the
  Settings fields and favorite copies are listed once.

## 0.4.8 (2026-10-19)

- **The login screen matches instmon's.** Login is now a centered card over a
  dark, blurred background instead of a card at the top of the page: an amber
  "Node Listen Login" title, a "Root password" field and a LOG IN button
  (greyed out while it checks), with errors in red under it. The header
  button reads "Log Out".
- **Public listening keeps working without logging in.** With public
  listening on, the login card stays closed and the player is shown; a
  **Log In** button in the header opens the card, and **Cancel** closes it.

## 0.4.7 (2026-10-19)

First step to using Node Listen from the internet (WAN), with minimal
security. Only Node Listen is meant to be reachable from outside; Node
Controller and SysMon stay on the LAN.

- **Internet access is off by default.** A new setting, `allow_wan` in
  `/etc/asl_dvs/nodelisten.conf` (no page checkbox yet), decides whether
  clients from the internet are served at all. Off (the default), they get
  403 for every page and API. **A node that already reaches Node Listen
  through a router port forward loses that access until `allow_wan = true`
  is set** (then `systemctl restart nodelisten`).
- **LAN** is private, loopback and link-local addresses, plus 100.64.0.0/10
  (Tailscale). Tailscale works with `allow_wan` off, which suits a node behind
  CGNAT, where a port forward can't work.
- **A tunnel counts as internet.** A request from the Pi itself that carries
  a proxy header (Forwarded, X-Forwarded-For, X-Real-IP, CF-Connecting-IP,
  Tailscale-Funnel-Request) is treated as coming from the internet, so a
  Cloudflare Tunnel or Tailscale Funnel can't slip past these rules; the
  forwarded address is used for logs and lockouts.
- **No password over plain HTTP from the internet.** An internet login on
  plain HTTP gets 403 before the password is checked (behind a tunnel,
  `X-Forwarded-Proto: https` counts as HTTPS). The session cookie is marked
  Secure in that case too.
- **Shared lockout for internet logins.** On top of the per-address lockout
  (5 tries), after 20 failed internet logins in 10 minutes from any
  addresses, every internet login waits until that window ends. LAN logins
  are never held. The failed-login table forgets entries after an hour and
  holds at most 1000.
- **Internet logins are logged as warnings**, with the address and
  "(internet)".

## 0.4.6 (2026-10-19)

Refactor with no change in what Node Listen or its page does: the same
rpt.conf edits, API answers, transmit packets and page behaviour.

- **Server**: one range check builds the integer settings checks (same
  messages); one helper reads and parses rpt.conf (seven places did it by
  hand); the [nodes] line for node 1921 is put in by one function, which
  Add node 1921 used to spell out twice; the audio pump and the transmit pacer
  share one 20 ms loop; the UDP sockets share one bind (a socket that fails to
  bind is now closed); the POST routes are one table instead of four
  copy-pasted error blocks; the page is built once and kept.
- **Page**: one windowed-sinc builder makes the filters for both the mic
  resampler and the playback upsampler (bit-for-bit the same coefficients);
  small helpers for messages, POST calls, gain labels, list options, playback
  and the audio context replace repeated code. Mic settings are saved with
  the same values (the keys are in a different order).

## 0.4.5 (2026-10-19)

Transmit audio fixes from an external audit (server side only; the page and
its default settings are unchanged).

- **Soft limit instead of hard clip** on the TX and RX gains (Tune card). Up to
  29000 (about -1 dBFS) the gain stays linear; above that a tanh curve rounds
  peaks off towards full scale instead of squaring them off at ±32767. This
  matters on TX: with the leveler on, the page sends peaks at -1 dBFS, so any TX
  gain above +1 dB used to clip them. Samples are now rounded, not truncated.
- **Fade-out on release**: when push-to-talk is let go, the last 20 ms frame of
  audio is faded to zero before the radio unkeys, so the transmission ends
  without a click. Time-out and deadman unkeys are unchanged.
- **Nagle off** on all page connections (`TCP_NODELAY`), so small writes such
  as listen-stream chunks go out at once instead of waiting on the browser's
  ACK. Transmit audio flows from the browser, which already sends without
  delay, so this mainly helps listening.
- Not taken from the audit: a lower TX buffer default (it only delays the
  start of a transmission, and the Tune card already offers 60 ms), a shorter
  deadman (it never fires while push-to-talk is held, even during pauses, so
  it would only add false unkeys), a server DC blocker (the page's voice filter
  already removes DC, and the keyup flag, not the audio, keys the radio) and a
  server-side leveler (the page's leveler is on by default).

## 0.4.4 (2026-10-19)

More audio options, all per device (kept in each browser) on the Tune card.

- **Leveler** (on by default): a compressor and peak limiter in the page keep
  the mic at an even level and never clip (peaks stop at -1 dBFS); it replaces
  the hard clip. **Automatic gain** is now off by default; a phone that saved
  mic settings with 0.4.1 to 0.4.3 has it turned off once, since it fights the
  leveler. Test mic says when the leveler is limiting hard.
- **Noise gate**: Off (default), Light or Strong. Between words the mic drops
  by 15 dB (Light, below -45 dBFS) or 30 dB (Strong, below -35 dBFS), with a
  250 ms hold so word endings aren't cut.
- **Radio voice** (off by default): cuts below 300 Hz and lifts 2.5 kHz by
  4 dB. Leave it off if the radio already adds pre-emphasis.
- **Test through the node**: after a confirmation, keys node 1921 for 4 s,
  records what the node sends out (its audio feed) and plays it back with the
  peak level. It goes out over the air and to linked nodes, and it obeys the
  busy lockout.
- **This device's playback**: **16-bit audio** (on by default) streams the
  node's audio as 16-bit samples instead of µ-law (128 kbit/s instead of 64)
  for cleaner quiet audio and noise tails; `/api/listen?fmt=s16`, with the
  format in the `X-Audio-Format` header, so an older Node Listen just keeps
  sending µ-law. **Smooth playback** (on by default) upsamples the 8 kHz audio
  to the phone's rate with a filter instead of the browser's basic resampler;
  Test mic playback uses it too.

## 0.4.3 (2026-10-19)

- **An update keeps node 1921 and the audio feed.** InstMon's Full Update runs
  the installed version's `--uninstall` and then the new file's `--install`.
  The uninstall removes the transmit node 1921 and the `outstreamcmd` line from
  rpt.conf, and the install used to leave them out, so Setup asked to add node
  1921 again. Now `--uninstall` notes what it removed in
  `/etc/asl_dvs/nodelisten_restore.json` (mode 0600), and an `--install` within
  30 minutes puts those lines back and deletes the note; an older note is
  ignored and deleted. A plain uninstall still leaves rpt.conf clean.
- The note is written by 0.4.3 and later, so updating from 0.4.2 or older
  still drops node 1921 that one time; press **Add node 1921** on Setup after
  that update, or install 0.4.3 from InstMon's Library card instead.

## 0.4.2 (2026-10-19)

- **Node Controller** (header) drops the arrow icon and goes back to the
  Dashboard's tab instead of opening a new one each time: it switches to the
  open Dashboard tab without reloading it, or opens the Dashboard once in a new
  tab when there isn't one. A Dashboard older than 9.3.90-pi02w doesn't name
  its tab, so the first press opens one new Dashboard tab and later presses
  reuse it.
- The page names its own tab, so the Dashboard's **Listen** button (9.3.90-pi02w
  or later) finds it even when Node Listen was opened from a bookmark.

## 0.4.1 (2026-10-19)

- **Cleaner TX audio.** The page now resamples the mic to 8 kHz with a filtered
  (windowed-sinc) resampler, so sounds above 3.4 kHz no longer fold back as
  hiss and whine; it was a plain average before.
- **TX buffer** on the Tune card: 60, 120 (default), 200 or 300 ms of mic audio
  are held before the node is fed (was a fixed 60 ms). If the phone's audio
  stalls and the buffer runs dry, Node Listen sends silence and waits for the
  buffer to refill instead of feeding the node a few ms at a time. The card shows
  **TX gaps** (live while talking, else the last transmission), and the log
  counts them at unkey. Raise the buffer if gaps show up.
- **This device's microphone** (Tune card, kept in each browser): **Automatic
  gain**, **Noise suppression**, **Echo cancellation** (now off by default; the
  listen audio is muted while you talk), **Voice filter** (cuts rumble below
  about 250 Hz) and **Mic gain** (-12 to +24 dB, applied in the page; browsers
  can't set the phone's own mic volume). With automatic gain on the browser
  undoes most of the mic gain, so turn it off for a fixed level.
- **Test mic**: records 4 s, plays back what the node would get, and rates the
  peak (too hot, good, quiet). Nothing is sent to the node.

## 0.4.0 (2026-10-19)

- **Tune card** (Setup), opt in with **Adjust audio levels here**: **Mic to node
  (TX)** and **Node to phone (RX)** gains, -12 to +12 dB, and the **Listen
  buffer** (0.15, 0.25, 0.5 or 1 s). Off, audio passes through unchanged and the
  buffer is 0.25 s. Gains apply at once, with clipping; the card shows the TX
  peak (live while talking, else the last transmission) and the RX level. When
  SysMon answers on port 9999 the card points to it for the node's own levels
  (radio, DVSwitch and USRP gains).
- **Connect from** (Connect tab): pick the local node that makes the link, from
  rpt.conf's numbered nodes (not 1921, not the Dashboard's bridge nodes); the
  main node is the default. Shown when there is a choice.
- **Connects go through Node Controller when it runs.** When the connecting node
  is the Dashboard's node and the Dashboard (pi02w 9.3.89 or later) answers, Node
  Listen sends the connect or disconnect to the Dashboard's local API
  (`POST /api/local/action` on 127.0.0.1, with the key in
  `/etc/asl_dvs/local_api.key`, made by whichever starts first, mode 0600). The
  Dashboard switches to its ASL or Echo tab (dropping any digital bridge, so the
  phone can't bridge DMR to AllStar), connects as if you had pressed Connect, and
  counts the link as its own, so its permanent-link "Bridging risk" banner and
  extra-link clean-up leave it alone. A refusal from the Dashboard is shown as
  is. Without the Dashboard, or with an older one, Node Listen connects directly
  as before.
- The header's **Node Controller** link is hidden when the Dashboard isn't
  running.
- The busy lockout's grace after Node Listen's own unkey is 1 s (was 2 s), so
  quick re-presses can't key over someone who answers straight away.

## 0.3.1 (2026-10-19)

Fixes from an audit of 0.3.0.

- **`[nodes]` line follows the IAX port.** 0.3.0 always wrote
  `1921 = radio@127.0.0.1/1921,NONE`, so on a node whose `bindport` in
  `/etc/asterisk/iax.conf` isn't 4569 (44helper's Nodes tab recommends
  4560-4580 for several nodes on one network) node 1921 could never link. Node
  Listen now reads `bindport` from `[general]` (following `#include` /
  `#tryinclude`, two levels deep) and writes `radio@127.0.0.1:<port>/1921`
  when it isn't 4569, the same rule as the Dashboard's Phone nodes. The
  transmit card says when the line is missing or has the wrong port, and **Add
  node 1921** fixes it (with a backup). Remove takes out the line whatever its
  port.
- **PTT is refused while 1921 isn't linked** ("not linked yet": Asterisk not
  restarted since it was added, or the link keeper hasn't relinked it), instead
  of appearing to transmit into nothing.
- **No false "busy" right after your own transmission.** The node's audio comes
  back on the listen feed about half a second late, so pressing PTT again
  straight after letting go was refused as busy. The busy lockout now ignores
  the 2 s after Node Listen's own unkey.
- **First press with the microphone prompt.** The browser's permission prompt
  takes focus, which released PTT at once on the very first press. Losing focus
  no longer releases PTT while the microphone is being opened.

## 0.3.0 (2026-10-19)

Node Listen becomes a phone page for the LAN: listen, push-to-talk and a short
favorites list, with no app to install.

- **Four tabs** (bottom bar): **Status** (node, receive and transmit lights,
  feed, links from `rpt lstats`), **Connect**, **Listen** (with push-to-talk)
  and **Setup** (the receive hook, the transmit node, favorites, settings, log).
  The header links to the Node Controller Dashboard (its port from
  `/etc/asl_dvs/asl_dvs.conf`, default 8989). Logged out, only Listen shows,
  and only with **Listen without logging in** on.
- **HTTPS, on by default.** Browsers only allow the microphone on a secure page.
  Node Listen makes a self-signed certificate on first start
  (`/etc/asl_dvs/nodelisten_tls/`, names and LAN addresses in it) and serves
  HTTPS on the same port; a plain `http://` request is sent a 301 to
  `https://`, so old links (the Dashboard's Listen button) still work. The
  browser shows a warning to accept. The session cookie gets `Secure`. An
  **HTTPS** setting turns it off (push-to-talk then can't work); changing it
  restarts the service.
- **Push-to-talk** to private node **1921**: hold the big button (or Space /
  Enter on it). The page records the microphone with echo cancelling, cuts it
  to 8 kHz 16-bit in the browser (AudioWorklet, ScriptProcessor fallback) and
  sends 20 ms frames over a WebSocket (`/api/talk`, login and same-origin
  required). Node Listen sends them as USRP to `127.0.0.1:32018` with keyup set,
  three keyup=0 frames on release, and drains what Asterisk sends back on
  34018. Listen audio is muted while you talk.
  - Unkeys on release, at the **time-out** (`tot_sec`, 30-600 s, default 120),
    1 s after frames stop (**dead-man**), or when the page closes, loses
    focus or is hidden.
  - **Busy lockout** (on by default): PTT is refused while the node is passing
    audio. One talker at a time.
  - Every keyup and unkey is logged with the address and length.
- **Transmit node card** (Setup): **Add node 1921** appends a `[1921]` stanza
  (the main node's template, `rxchannel = USRP/127.0.0.1:34018:32018`,
  `duplex = 0`, no hang time, no telemetry, no courtesy tone) and
  `1921 = radio@127.0.0.1/1921,NONE` under `[nodes]`, after backing rpt.conf
  up. It refuses if rpt.conf already has a `[1921]` it didn't add. **Remove**
  takes both out. A **link keeper** checks `rpt lstats` every 20 s and issues
  `rpt cmd <main> ilink 3 1921` when 1921 isn't linked.
- **Favorites, up to 10** (Setup): network (ASL or EchoLink), number and name,
  saved to `/etc/asl_dvs/nodelisten_favorites.json`. A list offers the
  Dashboard's ASL and EchoLink favorites (bridge nodes left out). Node 1921 and
  duplicates are refused. The **Connect** tab has them in a drop-down;
  Connect runs `rpt cmd <main> ilink 3 <node>` (EchoLink as `3` + six digits),
  Disconnect runs `ilink 1` for each linked favorite only, so the transmit node,
  bridges and links made elsewhere stay.
- The main node is the one picked for the receive hook, else the Dashboard's
  `asl_node`.
- The systemd watchdog also needs the transmit pacer alive, and its health
  check speaks HTTPS when HTTPS is on.
- Node 1921 is linked only while Node Listen runs: on stop (systemd's SIGTERM)
  Node Listen unlinks it (`ilink 1 1921`), and **Remove** unlinks it before
  taking it out of rpt.conf. The Dashboard (pi02w 9.3.87) leaves it alone while
  Node Listen runs and unlinks it if Node Listen isn't running.
- After you let go of PTT the listen audio stays muted for 1 s, so the delayed
  tail of your own transmission doesn't play back.
- `--uninstall` removes node 1921 as well as the `outstreamcmd` line.
- Setup-page messages with long paths wrap instead of widening the page on a
  phone.

## 0.2.0 (2026-10-18)

Background listening, aimed at Android Chrome. Page changes only; the server and
stream are unchanged.

- **Plays through a media element.** The Web Audio output now goes to a hidden
  `<audio>` element (`MediaStreamAudioDestinationNode` -> `srcObject`) instead of
  straight to the speakers. The browser then treats the page as playing media, which
  is what lets Android keep it going in the background and with the screen off. If
  the element can't play, it falls back to the 0.1.0 path.
- **Phone media controls.** Media Session metadata ("Node <number>", "Node Listen",
  the Pi's address) and play / pause / stop handlers, so the notification and lock
  screen show it and can stop or restart it. The playing / paused state follows the
  Listen button.
- **Keep the screen on while listening** (checkbox, remembered in the browser). It
  uses the Screen Wake Lock API, which browsers only allow over HTTPS or on
  localhost, so on a plain `http://<pi>:8993` page the checkbox stays hidden.
- A line under the Listen card says playback can carry on in the background.

## 0.1.0 (2026-10-18)

First release. A common tool: one stdlib-only file, built on the same skeleton
as instmon and Pibrary (root-password login, sessions and lockout, the
X-Requested-With check, the `sd_notify` watchdog, `--install` / `--uninstall`,
the shared launcher).

- **Listen card.** Listen / Stop, volume (0-200%), a level meter, and lights for
  "feed from Asterisk" and "audio passing". The browser reads `GET /api/listen`
  as a stream (8 kHz mu-law, 64 kbit/s) and plays it with Web Audio, about
  0.25-0.5 s behind the node. It reconnects by itself after 3 s if the stream
  drops. Listeners are capped (default 3; a full house gets a 503).
- **Node card.** Lists the numbered nodes in `/etc/asterisk/rpt.conf` and their
  `outstreamcmd` (own, another one, or inherited from a template). **Send its
  audio here** adds
  `outstreamcmd = /usr/bin/python3,/usr/local/bin/nodelisten.py,--feed,<udp_port>`
  to that node's stanza, with a comment line above it, after backing rpt.conf up
  to `/etc/asl_dvs/nodelisten_backups/` (last 10 kept). Only one node is hooked at
  a time. A node with someone else's `outstreamcmd` (for example Broadcastify) is
  refused. **Remove** takes the line out; **Restart Asterisk** asks first. The
  card also shows whether the feeder process is running and the UDP input state.
- **Feed mode.** `nodelisten.py --feed <port>` is what Asterisk runs: it copies
  stdin to `127.0.0.1:<port>/udp` and never stops on send errors, so Asterisk's
  pipe never blocks while Node Listen restarts.
- **Audio pump.** A 20 ms clock takes the node's audio from a short queue (0.5 s
  cap, trimmed past 0.2 s to keep the delay low) and sends silence when the node
  is quiet, so the browser's timing stays steady.
- **Settings.** Web port (8993), UDP port (6200), max listeners, and **Listen
  without logging in** (off by default: listening only, never the Node or
  Settings cards). Changing a port restarts the service; a new UDP port also
  rewrites the rpt.conf line.
- **Watchdog.** systemd's watchdog ping needs both the web server and the audio
  pump to be alive.
- Config in `/etc/asl_dvs/nodelisten.conf`. `--uninstall` removes the rpt.conf
  line (with a backup) and keeps the config and backups.
- Not yet in the installer, the uninstaller or instmon's tool list; install it
  with its own `--install` or from instmon's library.
