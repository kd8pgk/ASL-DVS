# SysMon, Pi Zero 2 W build changelog

Current file: `sysmon_pi02w_v6_13_118_20261229.py`. Newest entries first.

## 6.13.118-pi02w (2026-12-29)

**Less work in the background, and faster replies.** This is a release: how the readings are taken changed. What the page shows stays the same, apart from the last two points under Background.

**Background.** SysMon reads the node every 10 seconds and tests the pinned services every 30, day and night, with or without a page open. On a test machine without the services that started 76 programs a minute; it is 22 now. On a node with the services installed the old number was higher.

- **All pinned services are asked for in one `systemctl` call** (shared `svc_unit_info`). It was one call per service to see if it is installed, and one more for its state.
- **The listening ports are read once** and used for both the services' port tests and the check for ports used twice. It was one `ss` per service with a port, and one more.
- **The host name, the kernel version and the uptime are read directly**, without starting `hostname`, `uname` and `uptime` every 10 seconds. The uptime is written the same way.
- **A port test looks for that exact port.** It also accepted a longer number that starts the same, so a service on port 22 passed when only 2222 was open.
- **A pinned service with an `@` in its name** (one copy of a template, such as `name@1.service`) gets a pass or a fail. It always read as not installed.

**Faster replies.** Every request the page makes on an open connection was answered about 44 ms late.

- **The cause:** a reply goes out in two pieces, the headers and then the content. The system held the second piece back until the browser had confirmed the first, which takes about 44 ms. The server now sends both at once (`disable_nagle_algorithm`), as Node Talker, Node Recorder and Node Monitor already do.
- Measured on a test machine: `/api/hardware` went from 48 ms to 4 ms.

Tests: new `ci/test_sysmon_background.py`. `ci/test_servers.py` now fails for any tool whose replies all wait on an open connection. The old and the new quick tests gave the same answers for 4,000 made-up nodes, and the uptime text matched the `uptime` program for 525 values. Not yet tried on a real node. The full build is unchanged.

## 6.13.117-pi02w (2026-12-27)

A box for the new group name, and a Reset for the name announcer's install. This is a release: page logic and what a button does changed.

- **New group** (Overview, pin a service) asks for the name in a box on the page. It used the browser's own question, which Node Controller Desktop does not have, so nothing happened there.
- **Reset** on the **Hostname & name announcer** card (Net tab). It shows only when the last activation failed or was stopped and the announcer is not running. It asks first, then takes back what that activation added: the packages, the start at boot and the firewall opening.
- What was on the node before is kept: an announcer that was already installed, its settings, and a firewall opening that was already there. A running announcer is never touched.
- To know the difference, **Activate name announcer** notes what is missing in `/etc/asl_dvs/sysmon_announcer_install` before it starts, and removes the note when it works. A failed activation from an older version has no note, so no Reset shows for it.
- Not yet tried on a real Pi.
- Tests: new `ci/test_text_boxes.py` and `ci/test_install_reset.py`.

## 6.13.116-pi02w (2026-12-25)

Net tab with one card, **Hostname & name announcer** (the full build's Net tab without ping, trace and Wi-Fi details). This is a release: a new tab and routes.

- **Links** to each tool that runs, by name (`name.local`) and by each address the node has now.
- **Set hostname**, and **Activate name announcer** (avahi). It also allows mDNS in firewalld or ufw: firewalld's default zone blocks it, and then no phone can find the name.
- **Test from this device:** the phone or computer opens the name itself, and SysMon sees whether it arrived. The full build's test only asks the node about itself.
- A warning when the firewall blocks the announcer, or when another device already has the name.
- The tab shows after the update; hide it on Edit, Visible Tabs. The firewall is only read when the tab opens.
- The AI tab can send the Net tab, as it does every other tab.
- New routes `GET /api/net`, `GET /api/net/seen` and `POST /api/net/run` (login required; changes need root).
- Not yet tried on a real Pi or phone.

## 6.13.115-pi02w (2026-12-24)

- **Node files: `NODE=` in extensions.conf fails only when the dialplan uses `${NODE}`** (included files count). A stock file without the line now shows "not set (not used)" instead of a failure.

## 6.13.114-pi02w (2026-12-24)

Package installs show a progress bar and say when they stop moving. This is a release: how apt is run changed.

- **Installs from SysMon** (module reinstall): the output ends with apt's percentage as a bar, and after 20 s with nothing new "No data for N s. It may have stalled." Nothing is stopped by the warning.
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 6.13.113-pi02w (2026-12-22)

Bluetooth card on the Hardware tab. This is a release: a new card and route.

- **Bluetooth card:** shows the adapter and devices; scan, pair and connect, disconnect, forget, audio mode (headset or music) and adapter on/off. It does not install anything: when packages or setup are missing it points to 44helper's Bluetooth tab.
- New route `GET` and `POST /api/bluetooth` (login required; changes need root).
- The pairing code is the shared `bt_*` set in `shared/confio.py`, the same as 44helper's.
- Not yet tried with a real adapter or headset.

## 6.13.112-pi02w (2026-12-15)

A whole-log download and a copy button for the last 200 lines on every log, next to 6.13.111's **⤓ Download .txt** of the lines shown, as in the full build's 6.14.3. This is a release: new route and page logic.

- **Logs:**
  - **Journal tab, DV Gateway Logs:** each log row gets **⤓ Whole log** (the whole file with its rotated and `.gz` copies, or the whole journal); its copy button reads **⎘ Copy last 200**; 6.13.111's **⤓ .txt** stays. The row grid has a column for the new button.
  - **Journal pop-up** (services and file logs): **⤓ Whole log** saves the whole journal or file from the node; **⎘ Copy last 200** copies the last 200 lines that pass the filter, under a header line; **⤓ Download .txt** still saves every line shown.
  - **SD Card, Kernel storage log:** **⤓ Download kernel log** (`journalctl -k`); **⎘ Copy last 200**.
  - New route `GET /api/logs/download?id=…|unit=…|kernel=1` (login required), gzip when the browser takes it.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 6.13.111-pi02w (2026-12-15)

Download buttons on the log views, as in the full build's 6.14.2 (this build has no SVX or Zello tab, so their buttons are not here). This is a release: new page logic.

- **Journal and log viewer:** **⤓ Download .txt** saves the lines shown after the filter, with SysMon's header, the viewer's time zone line and the line count.
- **Journal tab, DV Gateway Logs:** each log row has **⤓ .txt** (the last 200 lines, the same text as its Copy button).
- Files are made in the browser and named after the log, the node's host name and the local time, for example `analog_bridge_mynode_20261215-1359.txt`, so downloads do not overwrite each other. No new route; the bundle's own **Download .txt** is unchanged.

## 6.13.110-pi02w (2026-12-15)

A clear answer when the AI account has no credit. This is a release: how API errors are read changed.

- **AI tab, Connect the node by API:** a call refused because the account has no credit (Anthropic's "credit balance is too low", OpenAI's `insufficient_quota`, a 402, or a 400/403/429 that talks about credit, quota or billing) now says the account has no credit yet, that the key was accepted, and to add credit on the provider's billing page (step 2 of the checklist). Before, it read "HTTP 400" or "rate limit or no credit left". A plain rate limit still says so.
- Like Node Recorder 0.23.1. The full build is unchanged.
- Tests: `ci/test_sysmon_ai.py` checks the message on this build.

## 6.13.109-pi02w (2026-12-14)

The AllStarLink App Authentication warning. This is a release: a new field in the overview and page logic.

- **App Authentication card on the Overview**, shown only when the node still needs the AppAuth update: `extensions.conf` has an `[allstar-public]` context (from `asl3-asterisk-config`) that does not validate against `api.allstarlink.org/v1/appauth/validate`. It names the two dates (2027-06-03, old web-phone apps stop working; 2027-12-06, nodes without AppAuth stop accepting apps) with the days left, and links to 44helper, whose **Update** tab has the App Authentication card that makes the change. A node that is ready, or has no AllStarLink app context, shows nothing.
- The check is the shared `appauth_state` (`shared/confio.py`, also in Node Controller pi02w): it only reads the file, with no command and no network. A context kept in an included file is not followed (44helper's card covers that case).
- `/api/overview` carries the result as `appauth`.

## 6.13.108-pi02w (2026-12-14)

The AI tab, from the full build's 6.14.0. This is a release: new routes, a new tab and page logic.

- **AI tab**, between SD Card and Edit, with a checkbox on the Edit page. A node that saved its visible tabs before this release shows it once (`ui.ai_tab` marks that the list has been saved since).
- **AI card:** a drop-down of AI sites with **Open AI ↗**, up to 6 links you can name and edit (Claude, ChatGPT and Gemini to start; `https://` only), and a **send** button per tab (Overview, Services, Ports, Firewall, Journal, ASL-DVS, Reg, Phone, Tune, Hardware, STFU, M17, SD Card); a hidden tab's button is hidden too. A button shows the tab's plain-text report first (`GET /api/ai/snapshot?tab=`, at most 48 KB; the Journal report is the last 24 hours of warnings and errors). Passwords, keys and tokens are always taken out; public IP addresses too while **Hide public IP addresses** is ticked (the default). **Copy and open AI** copies it and opens the site; **Send by API** sends it from the node.
- **Connect the node by API**, the same step-by-step checklist as the full build: Anthropic (Claude, default model Sonnet, `claude-sonnet-5-5`), OpenAI, Google Gemini, Mistral, xAI, and a custom OpenAI-style server. The key stays on the node in `/etc/asl_dvs/sysmon/ai.json` (0600; the full build's `/etc/sysmon/ai.json`, the same file through the link) and only its last four characters reach the page. Calls: one at a time, at most 10 a minute, 60 s each, redirects not followed.
- **Kept small for the Pi Zero 2 W:** the code is the full build's, with the Net, Zello and SVX send buttons left out, and `urllib.request` is loaded only on the first API call (it costs about 3.5 MB once loaded). Measured through the launcher after its memory trim, the running service is about 0.5 MB larger than 6.13.107-pi02w (0.8 MB on the first start, before the compiled copy is cached). The reachability check's DNS hint names `/etc/resolv.conf`, since this build has no Net tab.
- **Popups stay on screen** (the owner's rule of 2026-12-13): the AI box, the confirm box, the radio preset box, the wifimon shutdown notice, the journal and all-configs viewers and the service detail panel are kept 8 px inside the window and scroll when too tall. The file editor stays a full-window page.
- `--help` names the tool "SysMon".
- Tests: `ci/test_sysmon_ai.py` runs on this build too (`ASL_TEST_SYSMON_BUILD=pi02w`), with checks that the dropped tabs have no send button and that `urllib.request` is not loaded at start.

## 6.13.107-pi02w (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed, and page logic.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.
- **Page:** on load, only a 401 shows the login screen. When the node is busy or does not answer, the page says so and asks again up to five times before showing the login. After a good password the page checks that the login holds before it starts; if it does not, it says so instead of looping back to the login screen.

## 6.13.106-pi02w (2026-12-11)

Old copies retired (phase 4). This is a release: files the tool used to keep for old versions are no longer written or read.

- **Node Listen names retired** in the Node Talker card: it looks only for `nodetalker.py`, `nodetalker.conf` (`[nodetalker]`) and `nodetalker.service`, no longer for `nodelisten.py`, `nodelisten.conf`, `[nodelisten]` or `nodelisten.service`. The `rpt.conf` feed lines of either name are still recognized.

## 6.13.105-pi02w (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/sysmon.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- Uses the ports registry (shared `tool_ports`): the Node Controller, Node Mon and WiFiMon quick links and the Node Controller probe follow the registry, with the fixed numbers as before when a tool has no entry. New `/api/tools` (login required).
- **Owned system files.** At start (as root) the tool lists the system drop-in files it may write, as patterns, in `/var/lib/asl_dvs/owned_files.json` with the files that exist now (shared `owned_record`). The uninstaller 1.12.0 removes what is left of them.

## 6.13.104-pi02w (2026-12-11)

Shared node certificate. This is a release: which certificate the tool serves changed.

- **One HTTPS certificate for the whole node.** With HTTPS on, SysMon now serves the node's shared certificate in `/etc/asl_dvs/tls/node/` (shared `tls_node_dir`, `shared/confio.py`). The first tool to start makes that folder: it takes Node Talker's certificate if there is one (Node Talker Mobile already trusts it), else this tool's own, else makes a new one. If the folder cannot be made, `sysmon_tls/` is used as before; it is never removed, so an older version or the full build still finds it. `ASL_DVS_NODE_TLS` sets another folder.

## 6.13.103-pi02w (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Settings folder moved to `/etc/asl_dvs/sysmon/`** (was `/etc/sysmon/`). Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. The full build, which still uses `/etc/sysmon/`, works through the link. `boot_restore.json` stays with the settings: the version after an update reads it, and that can be the full build.

## 6.13.102-pi02w (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **`boot_restore.json` is written atomically** with the shared `atomic_write` (a temporary file renamed into place, then synced). A power cut while it was written could leave a cut-off file.

## 6.13.101-pi02w (2026-12-07)

Clean-up. This is a release: two unused helpers are removed. Result: 24,291 -> 24,279 lines.

- `_process_umask` and `_TEMPLATE_SECTION_RE` removed: nothing called them. Nothing a user sees changes.

## 6.13.100-pi02w (2026-12-07)

Firewall tab restored from the full build (removed when the build branched, in 6.13.67-pi02w). This is a release: a tab, its route and page logic are back. Result: 23,083 -> 24,291 lines.

- **Firewall tab** as in full build 6.13.112: the ufw, nftables and firewalld rule views, adding and deleting rules, enable and disable, the raw ruleset and the manual. Route `/api/firewall` (GET and POST), with the code it uses copied unchanged from the full build (`get_raw_ruleset`, the `_nft_*`, `_firewalld_*`, `_fw_*` and `_ufw_*` helpers, `_sec_sshd_directives` for the SSH-port guard). The tab sits between Ports and Journal and has its Edit-page checkbox.
- **Saved tab lists:** a Visible Tabs list saved by an older version gets Firewall turned on once (`[ui] firewall_tab`, as the full build does for SVX). After you save the Edit page, your own choice is kept.
- Not brought back: the Firewall zone in the Ports tab's port details, so `/api/ports` still does not read the firewall on each refresh.

## 6.13.99-pi02w (2026-12-07)

DVSM tab removed. This is a release: a tab and its route are gone. Result: 23,867 -> 23,083 lines.

- **DVSM tab removed:** the tab, its Edit-page checkbox, route `/api/dvsm` and the code only it used: the four account cards, the compatibility checks, the DVSM card helpers and the `iax.conf` readers they used. STFU and M17 keep the card helpers they share.
- **The removed code is kept** in `archive/sysmon/pi02w/dvsm/`: the panel, styles, page script and server code, as they were in 6.13.98-pi02w.
- A saved Visible Tabs list that names DVSM still loads; the name is dropped.

## 6.13.98-pi02w (2026-12-01)

Shared login sessions. This is a release: the session code changed.

- **The shared session code.** Logins, session checks, sign-out and the failed-login wait now go through the shared `auth_*` functions in `shared/confio.py`, the same code Node Talker and Node Monitor use for `/run/asl_dvs/auth_session.json`. The old local copies (`_shared_auth_mutate`, `_sess_load`, `_sess_save`, `_lock_wait_for`) are gone. The file's layout, the cookie, the 5 s doubling to 300 s wait and the session tiers are unchanged, so nodes running older versions still read the same file.
- **A session store that cannot be written** (for example `/run/asl_dvs` not writable) now keeps sessions in memory for this tool and logs it once. Before, every check started from an empty store, so no login could last.
- The extra in-process lock is gone: each call opens its own handle on the file and `flock` already makes them wait for each other.

## 6.13.97-pi02w (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 6.13.96-pi02w (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc`, `_pyc_for` and `_read_wifimon_shutdown_state` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 6.13.95-pi02w (2026-11-23)

Status dots on the Tunnel card. This is a release: a route gains a field and the page logic changed.

- **Status dots on the Tunnel card.** The `wg0` line is green when the interface is present and red when it is not. The Handshake line is green up to 3 minutes old, amber up to 15 minutes, red when older or when there has been none (it then reads `Handshake: none`). Address and Transfer carry no dot.
- `/api/overview` `tunnel` gains `handshake_age` (seconds, or `null`).

## 6.13.94-pi02w (2026-11-23)

A Tunnel card on the Overview tab. This is a release: a route gains a field and the page logic changed.

- **New Tunnel card on the Overview tab**, below the Pinned Services cards. It shows only the connection state, as 44helper's Tunnel / wg0 card does: `wg0 interface present` (or `not present`), `Address`, `Handshake` and `Transfer`. It is left out when the node has no WireGuard (no `wg0` interface and no `/etc/wireguard/wg0.conf`).
- `/api/overview` carries one new key, `tunnel` (`null` without WireGuard). Nothing else changes.

## 6.13.93-pi02w (2026-11-23)

The live registration reading is now the shared code that Node Talker uses. This is a release: what counts as registered changed.

- **Shared parser.** `reg_nodes` and `reg_verdict` (`shared/confio.py`) read `rpt show registrations`. A "Request Sent" or "Auth. Sent" line was shown as registered because the host name `register.allstarlink.org` contains "regist"; it is now "waiting". A port in the host column (`host:4569`, IAX) was read as the node number; it no longer is. "No Authentication" is now counted as not registered.
- The red / waiting / green verdict of the ASL header and the Reg tab is unchanged otherwise: any listed node rejected or unregistered is red.

## 6.13.92-pi02w (2026-11-23)

Faster page and fewer processes. This is a release: replies carry a new header, the page logic changed, and two Asterisk reads take another route.

- **The page does not mistake a busy node for a slow network.** Every GET reply carries `X-Work-Ms`, the server's own time. The page subtracts it before the slow-link logic judges the link, so a node that is busy no longer makes the page poll slower.
- **No process for the registration and link checks.** `rpt show registrations` and `rpt lstats` go through one kept Asterisk manager (AMI) connection instead of starting `asterisk -rx` each time. It reconnects by itself, closes after a minute unused and falls back to the command line when the manager login is missing or refused. The code is the shared one in `shared/confio.py` (`AmiCmd`, `ami_or_cli`).
- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304 to a matching `If-None-Match`, so a reload does not download it again. JSON replies are unchanged.
- Shared code: `ami_credentials`, `ami_msg`, `ami_read`, `ami_read_for`, `ami_output`, `AmiCmd`, `ami_or_cli`, `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`.
- Nothing else changes.

## 6.13.91-pi02w (2026-11-22)

The **Cockpit** quick link opens **https**, like Node Mon. This is a release: the address a link opens changed.

- Cockpit opens `https://<host>:9090/`. The other quick links are unchanged (Node Controller stays on http, DVSwitch and USRP2M17 are on port 80).
- This is the SysMon Pi Zero 2 W build; the other build got the same change in its own release.
- Nothing else changes.

## 6.13.90-pi02w (2026-11-21)

The Node Mon quick link opens **https**, because Node Monitor serves TLS only from 0.7.0. This is a release: the link's address changed.

- **Node Mon** opens `https://<host>:7777/`. The other quick links are unchanged.
- Node Monitor's certificate is self-signed unless the node has a CA-signed one, so the browser shows a warning the first time.

## 6.13.89.1-pi02w (2026-11-16)

The Node Monitor quick-link button reads **Node Mon** instead of Nodemon. This is a cosmetic build: the button's text changed and nothing else, so the file name stays and it does not go to stable on its own.

- The button still opens Node Monitor on port 7777, in the same place. Node Monitor's own title stays "Node Monitor".
- Nothing else changes.

## 6.13.89-pi02w (2026-11-16)

The Allmon3 quick-link button in the bar under the header is replaced by **Nodemon**, which opens Node Monitor (port 7777). This is a release: the page's link table changed.

- **Nodemon** takes the first place in the bar and opens `http://<this node>:7777/`, like WifiMon and Cockpit, which are fixed buttons too. It does not check whether Node Monitor is running first.
- **Allmon3** is no longer offered in this bar. SysMon's Allmon3 settings editor is unchanged.
- The DVSwitch, Cockpit, USRP2M17, WifiMon and Node Controller buttons are unchanged.
- This is the Pi Zero 2 W build. The full build gets the same change in its own release, 6.13.100.
- Nothing else changes.

## 6.13.88-pi02w (2026-11-13)

SysMon is served over HTTPS, the way Node Talker is. This is a release: the server and the Edit page changed.

- **HTTPS is on by default.** SysMon makes a self-signed certificate on first start (kept in `/etc/asl_dvs/sysmon_tls`, valid 10 years, for this node's name and addresses). The browser shows a certificate warning once.
- **One port.** An `http://` address on the same port is sent on to `https://`, so old bookmarks and links from the other tools keep working. Plain HTTP from the Pi itself (the health check, scripts, tunnels) is answered as before.
- **Edit page, Server: "Use https".** Untick it to go back to plain HTTP; the page asks for a restart of sysmon to apply it. The setting is `https` under `[server]` in `/etc/sysmon/sysmon.conf`.
- **If the certificate cannot be made or loaded** (for example openssl is missing) SysMon serves plain HTTP and the login page says so.
- **Safer cookie.** Over https the login cookie is Secure and named with `__Host-` in front. Node Controller (still on http here) asks for the password once more.
- **A refused request no longer drops the connection.** When SysMon answered a POST without reading its body (not logged in, locked out), the unread bytes made the closing connection reset on https and the browser lost the answer. SysMon now reads the rest of a small body before it closes.
- **Common code.** The HTTPS handling is the `tls_*` code in `shared/confio.py`.

## 6.13.87-pi02w (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as the other tools). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use (before, its life was fixed at the login).
- **Any Log Out ends every session**, on Node Controller and SysMon alike (they share one login).
- **A root password change ends every session.**
- **Only a hash of each session's key is kept** in `/run/asl_dvs/auth_session.json` (at most 50 sessions).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s (before, a flat 15 minutes after 5 mistakes in 5 minutes); a login that works clears it. The lock is shared by Node Controller and SysMon.
- **Mixed versions keep working.** The shared file keeps its three old parts (`sessions` with a number for every entry, `failures`, `locked`) and adds `meta` and `lock`. A session written by an older build is accepted once and moved to a hashed entry; a lock written by an older build is honoured; an older build does not recognise a session issued by this one, so on a mixed node each page asks for the password once.
- **Names kept** for SysMon's Security tab: `_SESSION_COOKIE_NAME`, `_require_auth` and `/api/login`.
- **Nothing else changes.** Same password, same login request.

## 6.13.86-pi02w (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 6.13.85-pi02w (2026-11-12)

Slow link for the SysMon page, the same idea as Node Controller 9.3.113-pi02w, Node Talker 0.10.43 and instmon 2.95.0: less traffic on the node's Wi-Fi. This is a release: server and page behaviour changed. Not yet measured on a node.

- **Slow link switch (Auto, On, Off)** next to the theme switch, in the cookie `asl_slow` shared with Node Controller, Node Talker and instmon. Auto times the status poll; over about 0.4 s the page polls less often (up to 8 times slower) and recovers when the line does. On is at least 6 times slower, Off is normal. A page nobody touched for two minutes polls half as often again while the line is slow.
- **What slows down.** The status poll (5 s), the Services list (30 s), Ports (15 s), Registration (15 s) and the Phone live card (5 s). The status poll is held to 4 times, so a low-voltage or lost-network shutdown warning (which arrives with the status) is shown within 20 s at the slowest.
- **What never slows down.** A running SD card test (1.5 s), and every button you press. The page already paused its polls on a hidden tab; that is unchanged.
- **Unchanged replies cost almost nothing.** Every JSON GET reply carries an ETag and answers 304 when it is unchanged. The page asks that way for the Services list, Ports and the two Registration checks, and reuses its last reply on a 304. The status reply is not asked that way: it carries the uptime, which changes every second. `Cache-Control: no-store` is unchanged; error and POST replies carry no ETag.
- **One connection for many polls.** The server speaks HTTP/1.1 keep-alive for GET replies that have a length (and 304). A reply to a POST, a reply with no length, and every reply to an address that already holds more than half of the per-address cap (6 of 12) still closes the connection, so the connection caps behave as before.
- **A light page on a slow link.** With the cookie `on`, or a browser that sends `Save-Data: on`, the page is sent without the embedded fonts (88 KB compressed instead of 113 KB; text uses the system font).
- Tests: new `ci/test_sysmon_slowlink.py` (keep-alive kept and closed, the half-cap rule, ETag and 304, gzip kept with the same tag, error and POST replies untagged, the light page and look-alike cookies, every timer behind the gate, and the shared helper run in Node: cookie, factor, cap, recovery, hidden tab, idle).
- Nothing changed in the full build; this is a pi02w release only. Needs no other tool.

## 6.13.84-pi02w (2026-11-11)

A fact check of the text on every tab, against the code and against the AllStarLink, Asterisk and DVSwitch documentation.
- **STFU: port.** The BM Port default shown, and written into the sample stanza, was 62031, the MMDVM hotspot port. STFU uses BrandMeister's Open DMR Terminal port, 54006.
- **STFU: ports are AMBE, not USRP.** The port group is named "AMBE Ports (Analog_Bridge)": STFU exchanges AMBE frames with Analog_Bridge. The sample stanza uses DVSwitch's own spelling (`txPort`, `rxPort`) and defaults (36100, 36103).
- **STFU: Talker Alias and Log Level.** Talker Alias is text sent with each transmission (27 characters at most), not a 1/0 switch. Log Level is 0 none, 1 debug, 2 message, 3 info, 4 warning, 5 error, with 3 the default (the tab said 1 normal, 2 debug).
- **STFU: no subscriber file.** STFU has no `subscriberFile` setting (the DMR ID list belongs to Analog_Bridge), so the Subscriber File row, its check (which warned on every node) and the line in the sample stanza are removed.
- **STFU: install.** The fix text says to install the `stfu` package (`sudo apt install stfu`); it described downloading `STFU.armhf` and copying a unit file by hand.
- **IAX users are found: templates and included files.** `iax.conf` stanzas such as `[iaxrpt](!)` and `[KD8PGK](iaxrpt)` did not match the section reader, so their settings were attached to the stanza above, and the `#tryinclude` files ASL3 keeps its IAXRpt users in were never read. The DVSM IAXRpt and IAX2 Direct cards then said "No user section with secret= found". Sections with a template list are now read, templates are inherited, and `#include` / `#tryinclude` files are followed (up to three deep, only inside `/etc/asterisk`).
- **DVSM: `requirecalltoken`** is read from the user section the cards use (template included), not only from `[general]`.
- **DVSM: Node Mode** no longer shows this node's own number and registration password as the account to enter. It says to use a separate unused node and its own password, and the badge is INFO.
- **DVSM: the `remote_dtmf_allowed` and `phonesendlinks` rows are removed.** They are HamVoIP settings that ASL3 does not read.
- **DVSM: the USRP note** no longer says DVSM and the node's Asterisk link cannot share Analog_Bridge's ports; that could not be confirmed.
- **STFU: new checks.** A warning when BMPort is 62030 or 62031 (hotspot ports), and when TalkerAlias is longer than 27 characters.
- The tab colour table gains `reg` and `m17`; the Security-to-Reg tab rule (there is no Security tab here) and the Phone note that named "sysmon 6.13.67.4" are removed.
- **Hardware: ALSA Cards note.** The Playback note said to set `devusb = hw:CARD,0` in `chan_simpleusb.conf`. There is no such setting or file: chan_simpleusb finds its card by USB port (`devstr` in `simpleusb.conf`). The note now says so.
- **DVSM: USRP card.** The notes named `analog_bridge.cfg`; the file read is `Analog_Bridge.ini`. "Host (local)" said to use it when DVSM runs on this node; it is the address Analog_Bridge sends its audio to. The ports are Analog_Bridge's, not Asterisk's.
- **DVSM: Compatibility Checks.** `remote_dtmf_allowed` and `phonesendlinks` are HamVoIP settings that ASL3 does not read (their rows are removed, below). `propagate_phonedtmf` is an ASL3 setting too (the row said HamVoIP). The `requirecalltoken` row no longer says DVSM handles call tokens automatically, which could not be confirmed; it says what applies when the line is not set.
- **DVSM: Node Mode.** The Username note says the number shown is this node's own, for reference; DVSM needs a different, unused one.

## 6.13.83-pi02w (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the Edit tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 6.13.82-pi02w (2026-10-28)

- **Find in every editor.** The file editor (Asterisk, Allmon3, DVSwitch and app config files, and unit files) has a Find bar in its header, next to Save. The All Visible Config Files view (ASL and DVS AllConf) has one next to Copy All. The Edit tab's Pinned Services box, the DVSwitch.ini (STFU) editor and the M17 editor have one under the text. Type to search; Enter and Shift+Enter (or ▲ Prev and ▼ Next) step through matches; the count shows "2 of 5" or "No matches"; Escape clears it. The bar clears each time a file opens.
- **Find scrolls to the match.** The first match, and each Next or Prev match, scrolls into view. The position is measured from the text, so wrapped lines and the padding above the file text do not put the match off screen.
- **File editor on top.** The editor does not scroll as a whole, so the header with the file name, Find, Save and Copy stays pinned above the path bar and the file text, and opens above the offline bar and the other panels. Toast messages still show above it.

## 6.13.81-pi02w (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that SysMon's port (9999, or the port in its config) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 6.13.80-pi02w (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.

## 6.13.79-pi02w (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK System Monitor" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 6.13.78-pi02w (2026-10-27)

- **Log Out in the header.** A Log Out button sits beside the uptime, as in Node Controller. It signs out the same way as the Logout button on the command bar.
- **Node Controller.** The nav button that opens Node Controller reads "Node Controller" (was "Node Control").

## 6.13.77-pi02w (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK System Monitor" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 6.13.76.2-pi02w (2026-10-27)

- **Header and page names.** The header, the login card and the page title read "System Monitor". Cosmetic only; no change in behaviour.
- The header sub-line drops "Node Control". The ASL-DVS tab keeps its name.

## 6.13.76.1-pi02w (2026-10-27)

- **Smaller type and the shared look.** The text is set in Readex Pro (built into the page), with one size scale for the whole page, so the tabs, buttons and cards fit more on screen. The header matches Node Control: the sub-line now starts with "Node Control". The Global Actions bar wraps on a phone instead of running off the right edge. The ASL-DVS tab keeps its name. Cosmetic only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 6.13.76-pi02w (2026-10-20)

- **Node Listen is now Node Talker.** The Node Talker card finds the tool
  under either name:
  - the service `nodetalker.service` or `nodelisten.service`;
  - the program `/usr/local/bin/nodetalker.py` or `nodelisten.py`;
  - the settings `nodetalker.conf` or `nodelisten.conf`, with a
    `[nodetalker]` or `[nodelisten]` section;
  - an `rpt.conf` audio line with either program name;
  - a feeder process with either name.
- **Restart Node Talker** restarts whichever service is installed.
- The card, its checks and messages say Node Talker.

## 6.13.75-pi02w (2026-10-19)

- **Code cleanup, no change in behaviour.** Reboot and Shut down share one
  handler instead of two copies of the same code.

## 6.13.74-pi02w (2026-10-19)

The ASL-DVS tab gets a **Node Listen** card at the bottom, with Node Listen's
listen ports and connection checks. SysMon does all the checks itself; Node Listen
is not changed and any version of it works. The full build is not changed.

- **Service:** whether `nodelisten.service` is running, and the version from its
  `/api/health` page (no login needed).
- **Listen ports** (from `ss`), with the ports read from
  `/etc/asl_dvs/nodelisten.conf` (Node Listen's defaults when it is missing): the web
  port (8993/tcp), node audio in (6200/udp on 127.0.0.1), push-to-talk audio back
  from node 1921 (34018/udp), and, when push-to-talk is on, Asterisk's 32018/udp. A
  port held by another program shows as a port conflict.
- **Connection checks:** the web page answers on 127.0.0.1 (and whether it is on
  HTTPS when HTTPS is set); the main node's `outstreamcmd` hook in rpt.conf points at
  Node Listen's UDP port; the feeder process is running; node 1921's `rxchannel` and
  whether 1921 is linked to the main node (`rpt lstats`); and internet access
  (`allow_wan`), with a warning when it is on without HTTPS.
- **Connected browsers:** each address connected to the web port, marked LAN,
  internet or this Pi (local or a tunnel), with a **Disconnect** button. It closes
  that address's connections with `ss -K`; the person's page tries again in 3 s if
  they are still listening. A kernel that can't close sockets is reported.
- **Buttons:** Restart nodelisten, Unlink 1921 (shown when push-to-talk is on; Node
  Listen links it again within 20 s while it runs), Open Node Listen, Refresh and
  Copy. A node without Node Listen shows "not installed" and no checks.

## 6.13.73-pi02w (2026-10-18)

- **Reg tab: "Registered as" shows the node's own address.** `rpt show registrations`
  lists the registration server first (Host, such as `52.20.63.146:443`) and the
  address the server sees for the node after it (Perceived). 6.13.72 took the first
  address on the line, so it showed the server's address and called it "your public
  internet address" (magicbox). It now reads the Perceived column, and, when the
  columns can't be read, the last address on the line that isn't the server's. A line
  whose only address is the server's shows no "Registered as" row.

## 6.13.72-pi02w (2026-10-18)
The Reg tab shows the address the node is registered as. The full build is not
changed.

- **Registered as.** For each registered node the Reg tab adds a "Registered as"
  line with the address and port the AllStarLink server sees it at (from the
  Perceived column of `rpt show registrations`), and whether that is through the
  44Net tunnel, your public internet address or a private address. The ASL field's
  tooltip in the header shows it too.
- Tested: the parser on `rpt show registrations` output (registered node, perceived
  44.x address, through the tunnel) and the Reg tab checks.

## 6.13.71-pi02w (2026-10-17)

The Reg tab is back, and a new **ASL** field in the header shows on every
tab whether the node is registered. The Security tab is gone. The full build
is not changed.

- **Why:** on a slow cellular hotspot (a Franklin T10, for example) ASL3 can
  take minutes to come up and register. Before, nothing on the page said
  whether the node was connected yet.
- **ASL field in the header**, next to Pwr. It shows the live state from
  `rpt show registrations`, and how long it has been in that state:
  - `REG` (green): every listed node is registered.
  - `WAIT 2m` (amber): a request is out, or HTTP registration is set up but
    Asterisk lists no node yet.
  - `NOT REG 5m` (red): a node is unregistered, rejected or timed out.
  - `ASL DOWN 3m` (red): the Asterisk CLI isn't answering, so ASL3 isn't
    running yet.
  - `—`: no HTTP registration is set up (IAX-only, or a private node).
  - Hover for each node's state, the time the state began, and when it was
    last checked. Click it to open the Reg tab.
- **Faster checks while not registered.** The background poll checks
  `rpt show registrations` every 10 s until the node registers, then every
  30 s as before.
- **Reg tab restored** from the full build (removed in 6.13.67-pi02w):
  - the HTTP Registration and IAX Registration cards, with every config
    check, and routes `/api/reg/http` and `/api/reg/iax`
  - the "Live registration" rows add how long the node has been in a state
    other than registered, for example "not registered (for 5 min)"
  - new: the tab refreshes itself every 15 s while it is open and the page is
    visible
  - the tab and its Edit-page checkbox are back. A saved Visible Tabs list
    from an older version (one that still names Security) gets Reg turned on.
    After you save the Edit page once, your own choice is kept.
- **Security tab removed:** the tab, its Edit-page checkbox, the 14 checks,
  route `/api/security/checks`, and `--selftest` (which ran only those
  checks). On Overview, the owner and unit-mode cells no longer link to it;
  their hover text is unchanged. Result: 24,008 -> 22,022 lines.
- Tested:
  - unit tests with mocks: the header state for each case (registered,
    request sent, unregistered, CLI down, nothing listed with and without
    HTTP registration set up), "since" kept while the state holds and reset
    when it changes, and the 10 s / 30 s poll rule
  - the page in headless Chromium: the header field in each state, the Reg
    tab cards and its timer, no Security tab, no script errors, no
    horizontal scroll at 390 px
  - `ci/check_repo.py`

## 6.13.70-pi02w (2026-10-14)

A Node Health card for the things that most often take a Pi Zero 2 W down
without anyone noticing, and a systemd watchdog that checks the right things
(reliability plan, Stage 6). The full build is not changed.

- **Node Health card** at the top of the Hardware tab. Each check shows OK,
  WARN, PROBLEM or ? (couldn't check), with a details line, and is part of
  "Copy hardware report". New `/api/health` (login needed), cached for 30 s.
  - **Clock:** `timedatectl` sync state.
    - WARN when not in sync. The note explains that the Pi Zero 2 W has no
      clock battery, and what a wrong clock breaks (HTTPS updates, ASL
      registration).
    - The note gives the fix: turn sync on, or check UDP 123.
  - **Out-of-memory kills:** the kernel's `oom_kill` count since boot.
    PROBLEM when it isn't 0, listing the last 5 killed processes from the
    kernel log.
  - **Memory:** available memory, and swap (zram is noted).
    - WARN below 64 MB available; PROBLEM below 32 MB.
    - WARN when swap is more than 75% used.
  - **Disk and logs:** free space on `/`, the journal size, and `/var/log`.
    - Root: WARN below 10% free, PROBLEM below 5%.
    - Journal: WARN over 200 MB, with the SystemMaxUse fix in the note.
    - `/var/log`: WARN over 300 MB. The count gives up after 3 s on huge
      trees.
  - **Memory per service:** state, memory and restart count for the suite's
    services, Asterisk and the bridges. Only the ones installed are listed.
    WARN when systemd restarted one 3 or more times.
- **systemd watchdog, done right.** Before, the background poll sent both
  "ready" (before the web server was listening) and "alive" (at the end of
  each poll pass). A hung web server went unnoticed, and one slow pass of more
  than 30 s got SysMon killed. Now:
  - "ready" is sent once the web server is listening;
  - a `sd-heartbeat` thread sends "alive" (every 10 s, `WatchdogSec=30`
    unchanged) only while:
    - the background poll started a pass in the last 180 s, and
    - SysMon's own new `/healthz` (no login, same reply as `/api/ping`)
      answered in the last 25 s. A `health-probe` thread asks every 10 s on
      the bound address.
  - The log says which one failed.
- Tested:
  - Unit tests with mocks (9):
    - Clock: synced / not synced / sync off / tool missing
    - OOM: none / two kills with names from the kernel log / counter
      missing
    - Memory: thresholds, zram, no swap
    - Disk: thresholds, journal size in G, `/var/log` over the limit, a
      `/var/log` count that gave up, and a real 2 MB directory
    - Services: memory, "[not set]" memory, the restart warning, units not
      installed skipped
    - the 30 s cache, and a check that raises shows "?"
    - the heartbeat rules
    - against a real server and a real notify socket: `/healthz` answers
      without login while `/api/health` needs it; "alive" messages stop
      while the server refuses connections and resume after
  - The Hardware tab in headless Chromium, with the checks running for real
    in a test container: the card comes first, the header reads "OK · 2
    couldn't be checked" (no systemd there), "Copy hardware report" includes
    it, no horizontal scroll at 390 px, no script errors.
  - `ci/check_repo.py`

## 6.13.69-pi02w (2026-10-14)

Connection limits that refuse instead of queue (reliability plan,
Stage 3c). The full build is not changed.

- Before, SysMon allowed 24 connections at once, but extra connections queued:
  each one still got its own thread, which then waited. A burst, or a
  stuck client, could pile up threads on the 512 MB Pi.
- Now, past the limit, a new connection is refused at once, with no thread:
  - at most 24 open connections in all (as before)
  - new: at most 12 from one address. A browser uses about 6, so one
    misbehaving client can't take every slot.
  - The page polls, so a refused request is simply retried on the next poll.
  - Refusals are logged at most once a minute.
- The 20-second idle limit per connection is unchanged.
- Tested against a real server on a free port:
  - the 13th connection from one address is refused, and no thread is added
  - the 25th connection overall is refused
  - slots come back when connections close, and when idle ones time out
  - 60 requests in a row leave no slot or per-address count behind
  - `ci/check_repo.py`

## 6.13.68-pi02w (2026-10-13)

Journal tab: the DV gateway log files, and Copy on every log. First three-part
version of this build (after 6.13.67.17-pi02w). The full build is not changed.

- **DV Gateway Logs card** at the top of the Journal tab. One row per log, grouped
  by program, with size and age:
  - ircDDBGateway: the last 7 days of `ircDDBGateway-YYYY-MM-DD.log`, `Headers.log`,
    `Links.log`, `STARnet.log` (`/var/log/ircddbgateway`).
  - MMDVM_Bridge, YSFGateway, P25Gateway, NXDNGateway, USRP2M17: the last 7 dated
    logs, from each `.ini`'s `[Log]` `FilePath` and `FileRoot`. With file logging
    off (`FileLevel=0`), no `FilePath` or no files, the row says so and opens the
    program's journal instead.
  - Analog_Bridge, STFU, netcheck, ircddbgatewayd: their journal (no log file).
- **Open** shows a log in the journal pop-up, which now takes files as well: Lines
  50 / 200 / All (a file's All is the last 2 MB), the filter and Copy. A line under
  the toolbar gives the time zone (gateway files are UTC), the path and how many
  lines are shown of the total.
- **Copy** on a row copies that log's last 200 lines, with a header line naming the
  file, its time zone and its line count.
- **Copy for agent** copies the last 50 lines of every log (the newest dated file
  per program) plus this boot's journal warnings, each block with a header line;
  empty logs are listed once at the end. The button shows the size before it is
  pressed. **Download .txt** saves the same text.
- **Copy everywhere a log opens**: the service panel's Status box gains Copy (the
  journal pop-up and the SD card kernel log had it). Every copy is read back from
  the clipboard; a short copy brings up a warning that points to Download. A copy
  that needs a server read first is written inside the tap (promise-backed
  `ClipboardItem`), so phone browsers allow it.
- New routes behind the login: `/api/logs/list`, `/api/logs/read?id=&lines=`,
  `/api/logs/agent`. Read-only. A log is named by an id SysMon built from the
  config files, never by a path from the page, and must be a regular file under
  `/var/log` after links are resolved (a `FilePath` elsewhere, or a link out of
  `/var/log`, is ignored). Files are read from the end, so a large file is never
  loaded whole.
- Tested with mocks against a temporary `/var/log` (dated files, `FileLevel=0`, no
  `[Log]`, a `FilePath` outside `/var/log`, a link out of it, a 2 MB cut, refused
  ids, the agent bundle's headers and empty list) and in headless Chromium at
  390 px (open, line buttons, filtered Copy, row Copy, agent Copy fresh and after a
  read, Download, the short-copy warning, no horizontal scroll).

## 6.13.67.17-pi02w (2026-10-13)

Easier to read: the grey-blue text is white, successes are green and failures are
red, as in 44helper 0.0.187x. Only text colours change. The full build is not
changed.

- The grey-blue colours are now plain white `#ffffff`:
  - `--text` (was `#d0dff0`, used for body text)
  - the typed-in `#9fb4cc` (Phone tab notes, labels and table headers),
    `#c8d8e8` (config editors), `#5a7898` and `#3a5278` (Tune and Hardware
    hints), `#cfe3ff` and `#2a4060` (the power flag when clear)
  - the shutdown sub-line `#c98a92`
- Failures that were pale pink (`#f88`, `#ff6b6b`, `#ffb0b8`) are bright red
  `--red`: the radio dialog errors, panel load errors, the alert bar and the
  shutdown message.
- The Hardware checks and Security rows had dark detail text. It is now bright:
  - success: `#007a50` -> green `--green`
  - failure: `#7a2030` -> red `--red`
  - warning: `#7a5800` -> amber `--amber`
- Results that were already green or red are unchanged.
- Tested:
  - The page in headless Chromium, before and after: body text
    `rgb(255,255,255)`, a success detail `rgb(0,255,176)`, a failure detail
    `rgb(255,61,90)`, no script errors.
  - No old colour codes left.
  - `node --check` on the page JavaScript.

## 6.13.67.16-pi02w (2026-10-13)

SysMon checks the USRP pairs on its own, so 44helper's Port check can be verified
against it. The full build is not changed.

- **DVSwitch tab**, Analog_Bridge card: a new **USRP pair with rpt.conf** row.
  - Pass when an rpt.conf node has `rxchannel = USRP/127.0.0.1:rxPort:txPort`.
  - Fail when the node's ports don't mirror `[USRP]`, or no node uses them.
- **New command-line flag** `--usrp-pairs`: prints the pairing of rpt.conf,
  Analog_Bridge.ini and USRP2M17.ini as one `USRP-PAIRS-JSON:` line, then exits
  without starting the web server. 44helper's **Verify with SysMon** button runs it.
- Tested:
  - Mock files covering a good pair, a wrong txPort, a missing M17 node, an
    rxchannel to nowhere and no USRP2M17.ini. 44helper and SysMon gave the same
    result in every case.
  - The new DVSwitch row.
  - The flag on a machine with no config files.

## 6.13.67.15-pi02w (2026-10-13)

SysMon's ASL-DVS tab is named **ASL-DVS** again (it was "Node Controller" in
6.13.67.14-pi02w): the tab button, its Edit-page checkbox and the "Hide from ASL-DVS tab"
labels. The tab is an exception to the "Node Controller" naming. Nothing else
changes. The same change is in the full build (6.13.81).

## 6.13.67.14-pi02w (2026-10-13)

The Phone tab and D-Star card fixes from an audit against Dashboard 9.3.71.16-pi02w and
ircDDBGateway's source, and the "Node Controller" naming. The same change is in the full build (6.13.80).

- Page title, logo and login heading say SysMon / SYSMON (no "ASL-DVS"). The
  ASL-DVS tab is now the **Node Controller** tab (same tab, same id, so saved tab
  choices still apply); the Edit page's "ASL-DVS Config Files" is "Config Files".
  System names and saved settings (paths, markers, the Services group names in
  `sysmon.conf`) are unchanged.
- D-Star card:
  - A setting left out of `/etc/ircddbgateway` now counts as ircDDBGateway's
    default: `ircddbEnabled`, `ircddbEnabled2` and `dextraEnabled` are on unless
    the file turns them off. Before, a missing key showed FAIL or WARN.
  - ircDDB counts as on when any of `ircddbEnabled`, `ircddbEnabled2`-`4` is on.
    Off is now WARN (reflectors still work; gateway callsigns can't be found).
  - `dextraEnabled` off is now FAIL: ircDDBGateway refuses gateway links and XRF
    reflectors without it.
  - The remote-control hint no longer says it keeps the module (the tune path
    keeps it too). It says what remote control adds: the dashboard hears whether a
    link was accepted, and links work with a fixed reconnect.
- Phone tab:
  - Dialing rules shows an extension network's real dial line
    (`PJSIP/${EXTEN}@...`), not its Test call number.
  - Phone networks shows Hams Over IP and AmateurWire by name.
  - Health checks: one row per helper script, with the codes it serves and what
    breaks without it: the hang-up script (`*62`, `*65`; it ends every phone call,
    not only incoming ones), and new rows for the radio dial script (`*61`) and the
    radio tone script (`*980`-`*982`). The radio tone codes row lists the codes in
    `rpt.conf` (the old text named `*983`-`*987`, removed in Dashboard 9.3.71.3).
  - The checks for the removed Hams Over IP AllStar Link feature are gone.
  - Router advice: forwarding is no longer the default instruction. Signing in
    usually keeps the SIP port open; forward only if incoming calls don't arrive
    (and the audio range if audio is one-way), since forwarding opens Asterisk to
    the internet.
  - Autopatch modules: `func_callerid.so` (caller ID and trusted numbers) is
    listed, and `chan_iax2.so` is always listed and locked, because the phone nodes
    link to the radio node over IAX2. A `noload` of `chan_iax2.so` is flagged.
  - Router test: the incoming result names the real SIP port; Call audio says it
    covers SIP calls only; the incoming hint fits any provider. The no-PIN warning
    names the network instead of its id.
- Tested against the files Dashboard 9.3.71.16-pi02w writes for a Hams Over IP and a
  VoIP.ms network (helper scripts missing, present and world-writable), four
  `/etc/ircddbgateway` cases (keys left out, DExtra off, ircDDB off, only
  ircDDB 2 on), and the page in headless Chromium (no script errors).

## 6.13.67.13-pi02w (2026-10-12)

Knows the Dashboard by its new name, `nodecontrol`, as well as the old
`asl_dvs_dashboard`. The same change is in the full build (6.13.79).

- Services tab: the pinned Dashboard row follows whichever unit is installed.
  A saved list that still says `asl_dvs_dashboard.service` keeps working; it
  shows `nodecontrol.service` once the Dashboard has been renamed (on SysMon's
  next start; Full Update restarts SysMon after the Dashboard). The default list
  for a new node names `nodecontrol.service`.
- Security tab: the Dashboard login check finds the Dashboard through
  `nodecontrol.service` or `/usr/local/bin/nodecontrol.py` first, and the
  root/non-root unit lists include both names.
- Launcher version 3 (the same text in every tool that writes it): a tool file
  whose name starts with a digit, like `44helper_v….py`, is loaded through
  `importlib`, so its compiled copy in `__pycache__` is used instead of being
  recompiled on every start.
- Tested with mocks: the pinned row with neither unit, the old one, the new
  one and both; the default list.

## 6.13.67.12-pi02w (2026-10-12)

Standard install layout (same as instmon 2.40.0, wifimon 5.29 and 44helper
0.0.180). The same change is in the full build (6.13.78).

- `--install` copies the file to `/usr/local/lib/asl_dvs/sysmon/` (was
  `/usr/local/lib/asl_dvs_sysmon/`) and points `/usr/local/bin/sysmon.py` at it.
  The link is swapped in with one rename, so the path is never missing. Any
  other version in the new folder is removed, and so are the SysMon files (and
  their compiled copies) in the old folder, which is then removed if empty.
  Anything else in the old folder is left alone. Running `--install` through the
  link changes nothing. The unit is unchanged.
- `--uninstall` also removes the empty lib folder, `/usr/local/lib/asl_dvs/` if
  that is then empty, and the old folder if it is empty.
- Tested with mocks against a temporary root: a fresh install, an install over
  the old folder and over the new layout, reinstall through the link, uninstall,
  and an old folder that holds a file that isn't SysMon's.

## 6.13.67.11-pi02w (2026-10-11)

- Config editor **Thresholds**: "CPU warn %" and "RSS warn MiB" now do
  something. In a service's detail panel the CPU and memory badges turn amber
  with a ⚠ when the service is at or over them. Before, both were saved but
  never read, and the badges were always plain.
- All four thresholds (with NRestart warn and crit) now load from the saved
  config when the page opens. Before, NRestart warn and crit were only picked up
  after a Save in the editor, so after a reload the badges used the built-in
  3 and 10 whatever was saved. A blank or non-numeric value keeps the default.
- Tested in headless Chromium with the API mocked: badges below, at and over each
  threshold, loaded from config on page start, and changed by a Save.

## 6.13.67.10-pi02w (2026-10-11)

- M17 tab, sample `USRP2M17.ini` stanza: when `[M17 Network]` has no `LocalPort`,
  the sample now fills in `17010`, the port the Pi02w Dashboard writes (9.3.71.11 on).
  It used to fill in `32010`, which is the P25 bridge's port, so copying the
  sample onto a node running P25 made M17 and P25 fight over the same UDP port.
- Tested: the sample stanza with an empty config and with a set `LocalPort`.

## 6.13.67.9-pi02w (2026-10-07)

- Hardware tab video options now survive an update. SysMon's `--uninstall` puts
  the HDMI/video driver and GPU memory options in `config.txt` back to stock, and
  instmon's Full Update and Update uninstall before they install, so an update
  silently undid "Disable HDMI and video driver" and "Lower GPU memory" (the
  reboot applied it).
  - `--uninstall` now saves which options were on, in `/etc/sysmon/boot_restore.json`
    (mode 600, with the time), and still restores the stock `config.txt`.
  - `--install` puts them back if that file is under 30 minutes old, then
    deletes it. A real removal, or a fresh install much later, does not bring
    them back by surprise.
  - The first update from an older SysMon still runs the old uninstall, which
    saves nothing. For that case `--install` falls back to the copy of
    `config.txt` SysMon keeps (`config.txt.asl_dvs.bak`) when it is under 30
    minutes old and the service file is gone (so it is an install after an
    uninstall, never an install over a running SysMon where you may have just
    turned an option off). The age is the file's change time, because the
    backup keeps the old file's modified time.
  - Covers instmon's Full Update and Update, a manual reinstall, and the
    44helper reinstall job.
- Tested: 17 checks of the save and put-back logic, and 6 end-to-end checks that
  run the real `install_service` and `uninstall_service` against a sandbox
  (config.txt comes back identical, installing over the top changes nothing, a
  fresh install with nothing set changes nothing).

## 6.13.67.8-pi02w (2026-10-07)

- Screen-size fixes, found sweeping every tab at the Galaxy Tab S6 Lite's widths
  (about 800 px portrait, 1280 px landscape, 980 px in Vivaldi's "Desktop site")
  and at phone width.
  - **Ports tab:** the column headers (PID, Known Service, Conflict) sat 28 to 56
    px left of their values at every width from 600 px up, because the header and
    each row sized their `auto` and `1fr` columns separately. Both now use the
    same fixed columns, with a little less letter spacing so PROTO and PROCESS no
    longer touch. On a phone the header now hides the same columns the rows hide
    (it used to spill onto extra lines). The Copy buttons wrap to a second line on
    a phone instead of running off the card.
  - **STFU tab:** at phone width the "Hotspot Password → Self Care" pill, the
    "✕ Close" button and the "Save then Restart to apply changes" text ran off
    the card. The BrandMeister bar and the editor button bar now wrap. (The M17
    editor bar uses the same class and gets the same fix.)
  - Checked in headless Chromium at 390, 600, 800, 980 and 1280 px, with the
    old build as a control (it fails the same checks), and with live-looking
    data on Ports, Services, Overview, Hardware and Security: no clipped
    content and no misaligned rows.

## 6.13.67.7-pi02w (2026-10-07)

- Copy buttons that copy the full desktop layout, whatever the screen size.
  The text is built from the data the page already holds, not from what is
  on screen, so a phone (where the table hides columns) and a desktop copy the
  same text. Checked in headless Chromium at 390px and 1400px: identical.
- **Ports tab:** `Copy table` (current All/TCP/UDP filter), `Copy all` (every
  open port, TCP and UDP) and `Copy port details` in the port panel. Columns:
  port, proto, process, PID, listen address, service, conflict (OK/DUP) and the
  full command line (new: read from `/proc/<pid>/cmdline`, up to 300 chars).
  The page now reads the full port list once and filters by All/TCP/UDP in the
  page, so the filter buttons answer at once.
- **Services, Overview, Hardware and Security tabs:** a Copy button on each.
  Services and Overview copy unit, state, owner, perms and port. Hardware copies
  the whole tab (AMBE, audio, power and thermal, video, USB bus, asl-find-sound,
  ALSA playback and capture). Security copies every check with its result and,
  for warnings and failures, what it means and how to fix it.
- The Journal tab already copies from its popup; unchanged.

## 6.13.67.6-pi02w (2026-10-07)

- Copy buttons on the DVSwitch / M17 / STFU cards work again (Copy Stanza on
  the sample USRP2M17.ini and DVSwitch.ini cards, and the copy buttons for
  values and secrets). They used only `navigator.clipboard`, which browsers
  provide on https or localhost but not on `http://<node-ip>`, so nothing was
  copied. They now copy through a hidden text box first (works on plain http,
  iOS too) and use `navigator.clipboard` only where it exists. A failed copy
  says so ("Copy failed" and a message) instead of showing a tick.
- Copy Stanza no longer leaves its button stuck on "✓": its own label change
  fought the shared copy helper's.

## 6.13.67.5-pi02w (2026-10-07)

- Hardware tab: new **Video & GPU Memory** card with two checkboxes. Each one edits
  `/boot/firmware/config.txt` (Bookworm and Trixie) and takes effect after a reboot.
  Unchecking puts the file back the way it was.
  - **Disable HDMI and video driver (headless):** comments out `dtoverlay=vc4-kms-v3d`
    as `#ASL-DVS-VIDEO-OFF# dtoverlay=vc4-kms-v3d`. The `vc4` driver no longer loads,
    which frees its memory on the 512 MB board. Refused when config.txt has no such line.
  - **Lower GPU memory to 16 MB:** adds a marked block at the end of config.txt
    (`#ASL-DVS-GPUMEM-BEGIN`, `[all]`, `gpu_mem=16`, `#ASL-DVS-GPUMEM-END`). Camera and
    video decoding stop working.
- The card shows what is running now (vc4 loaded or not, HDMI outputs, GPU memory from
  `vcgencmd get_mem gpu`, CMA reserved), a "Reboot required" badge when config.txt and
  the running system differ, and a Reboot now button.
- Before turning the video driver off, the card lists the HDMI sound card(s) that go
  away and any setting in `/etc/asterisk`, `/opt/Analog_Bridge`, `/opt/MMDVM_Bridge`,
  `/etc/asound.conf` or `/root/.asoundrc` that names a sound card by number, since
  card numbers can change.
- Every change writes `config.txt.asl_dvs.bak` (the file before the change), then
  replaces config.txt in one step (temporary file, fsync, rename).
- `--uninstall` puts both settings back.

## 6.13.67.4-pi02w (2026-10-06)

- Phone tab, Dialing rules card: it now starts from each phone node's own
  `context =` as well as the `*61` autopatch context. Since Dashboard Pi02w 9.3.71.9,
  `*61` lands in a short `dvs-radio-<network>` context that hands the number to the
  dashboard, so the card stopped there and didn't show the dialing rules. The HOIP
  voicemail check that reads the same list works again.
- The card has a "Why there's a short dvs-radio context (show/hide)" note when that
  context is present.
- Autopatch modules card: lists `app_system.so` (hands numbers dialed from the radio
  to the dashboard) when the dialplan uses `System()`.

## 6.13.67.3-pi02w (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### sysmon_pi02w_v6_13_67_4_20261006.py (module docstring)

```text
ASL-DVS SYSMON  --  sysmon.py
Version : 6.13.67.3-pi02w  (20261006)
Build   : Pi Zero 2 W fork of v6.13.67
Authors : Claude AI (Anthropic) / KD8PGK
License : CC BY-NC 4.0
Nodes   : KD8PGK 652701 / 652702 / 652703

Changelog: the last 10 versions are below.  Older entries (v6.13.55 and
earlier) are in sysmon_changelog_v6_13_65_20261004.txt.

v6.13.67.3-pi02w -- Launcher version 2 (the same file every ASL-DVS --install writes): three memory savers, each with an off switch -- python3 -OO (drops docstrings from the loaded code; off: /etc/asl_dvs/launch_no_optimize), MALLOC_ARENA_MAX=2 (at most 2 malloc pools instead of up to 8 per CPU core; off: /etc/asl_dvs/launch_no_arena_cap) and malloc_trim every 5 minutes (freed memory handed back to Linux; off: /etc/asl_dvs/launch_no_trim).  Create the file and restart the service to turn one off.  The service files are unchanged; the launcher starts Python once more with -OO and MALLOC_ARENA_MAX (same PID).

v6.13.67.2-pi02w -- --uninstall no longer stops part-way if a compiled copy or the launcher is already gone (removed by another uninstall at the same moment).

v6.13.67.1-pi02w -- Zello tab removed (Pi Zero 2 W build).  The tab
for asl-zello-bridge (install/status/config/compatibility cards, sample
and override editor, start/stop/restart), its routes /api/zello GET and
POST, the "zello_installed" check in /api/status and the tab's entries in
the tab lists are gone.  A saved enabled_tabs list that still names zello
is fine -- unknown tabs are dropped when the config is read.  The bridge
service itself is untouched; Services and Journal still show it.
  Launcher: the service now starts through /usr/local/bin/asl_dvs_launch.py
(written by --install, shared with the Pi02w dashboard), which imports
this file instead of running it, so Python keeps its compiled copy in
__pycache__ and reuses it: about 26 MB settled instead of 54 MB, and twice
as fast to start.  --install also clears compiled copies of older
versions; --uninstall removes this version's and, when no other unit uses
it, the launcher.  The Security check "dashboard requires login" now takes
the last .py in the dashboard's ExecStart (the program, not the launcher).

v6.13.67-pi02w -- Pi Zero 2 W build, branched from v6.13.67.  A lighter
sysmon for the Pi Zero 2 W (512 MB RAM, 4 slow cores): tabs are removed
in stages; everything else matches v6.13.67.
  Console tab removed: the in-browser Asterisk console (websocket,
  asterisk -rvvv, embedded xterm.js), every Troubleshooting check and the
  Page self-check.  Routes gone: /api/console/*, /static/xterm.js,
  /static/xterm.css, /static/addon-fit.js.  The D-Star card keeps its
  "Remote control listening" row (helpers moved into the card).
  Net tab removed: hostname / .local tools, mtr install, ping and trace
  to Google, allstarlink.org, DV hosts and reflectors.  Routes gone:
  /api/net, /api/net/run, /api/net/cancel.  The background job runner
  and /api/net/job stay -- Phone -> Modules "Reinstall" uses them.
  Reg tab removed: the HTTP and IAX2 registration check cards.  Routes
  gone: /api/reg/http, /api/reg/iax.  The shared check-list renderer
  stays (Phone uses it).
  Firewall tab removed: ufw / nftables / firewalld rule views and
  editing, raw ruleset, enable / disable.  Route gone: /api/firewall (GET
  and POST).  Ports -> port details loses its Firewall zone (state and
  Allow / Deny), so /api/ports no longer reads the firewall on every
  15 s refresh.  Phone's read-only "Pi firewall" checks stay; their fix
  hints now give the Cockpit / firewall-cmd / nftables / ufw step.
  Cleanup: section labels updated for the tabs that remain, tab colour
  map trimmed.  A saved enabled_tabs list that still names a removed tab
  is fine -- unknown tabs are dropped when the config is read.
  Result: 33,068 -> ~23,400 lines, page 440 -> 358 KB, 53 -> 42 GET and
  30 -> 22 POST routes.  Checks run each stage: pyflakes (clean),
  node --check, dead-code and reachability scans, --selftest, every GET
  route called directly, and every tab opened in Chromium (no errors).

v6.13.67 -- D-Star card: gatewayAddress row fixed.  gatewayAddress is the
Pi's own address that ircDDBGateway binds every socket to (DExtra, D-Plus,
DCS, G2 and remote control), not the router's.  Blank (or 0.0.0.0) now
passes -- it is the normal setting -- with a "don't forward the port" note
when remote control is on.  127.0.0.1 fails (blocks reflector and gateway
links) and an address this Pi doesn't have (e.g. the router's) fails
(ircDDBGateway can't bind it).  The row shows whatever the remote-control
setting, since the address covers every link.  v6.13.66 passed 127.0.0.1
and warned on blank.

v6.13.66 -- D-Star -- ircDDBGateway card (ASL-DVS tab).
For dashboard v9.3.71, whose D-STAR tab links to gateway callsigns as well
as reflectors.  A new card under "DVSwitch -- Config Files" reads
/etc/ircddbgateway and checks: ircddbgatewayd running, gatewayCallsign,
repeaterBand1 (shown as the 8-character callsign the dashboard uses),
ircddbEnabled (gateway lookup), dextraEnabled (gateway links), and remote
control -- remoteEnabled (WARN when off: the dashboard falls back to
dvswitch.sh tune), remotePassword set (never shown), remotePort valid and
listening (catches settings not yet applied by a restart), gatewayAddress
(WARN when blank: listens on every interface).  Buttons: Edit (the file
is now in the DVSwitch config-file list), Restart ircddbgatewayd (root),
Refresh, Copy.  Read-only -- nothing changes the file but the editor.
New route /api/dstar-gw (GET checks, POST restart), added to the Page
self-check.  Console -> Saved favorites now passes D-STAR gateway rows
("W1ABC BL") and treats the unpadded "W1ABCBL" as old form (the dashboard
fixes it on load).

v6.13.65 -- Console Dashboard checks, stage 4 of 4 (release).
Summary of v6.13.62-v6.13.64: a new "Dashboard" group in Console ->
Troubleshooting (before Sysmon) with three read-only checks for the
dashboard's v9.3.61-v9.3.69 refactor -- "Dashboard file check" (version,
compiles, functions defined twice, every page button's function present),
"Node search lists" (the astdb.txt and EchoLink lists the ASL and Echo
search cards use) and "Saved favorites" (each saved ASL, Echo, D-STAR and
XLX row in asl_dvs.conf).  None connects to port 8989.  Run all goes from
33 to 36 checks (the Console keeps 40 results).  The Page self-check is
unchanged: it reads tab data routes, and these checks already run through
/api/console/tcatalog, which it covers.  Changelog entries v6.13.52-
v6.13.55 moved to sysmon_changelog_v6_13_65_20261004.txt.  Checks run:
py_compile, pyflakes (no new warnings), duplicate-function scan, node
--check, --selftest, and tests of each new check against dashboard
v9.3.60 and v9.3.69, broken copies (a missing page function, a file that
won't compile), sample astdb.txt / echolink dbdump output, and a sample
asl_dvs.conf with good, old-form, duplicate, bridge and bad rows.

v6.13.64 -- Console Dashboard checks, stage 3 of 4: Saved favorites.
"Saved favorites" reads asl_dvs.conf and checks every saved ASL, Echo,
D-STAR and XLX row: node numbers are 1-7 digits, no bridge or phone node
is saved as a favorite, nothing is saved twice, ASL/Echo rows past slot 10
(not loaded) are flagged, D-STAR rows are the 6-character base + module +
L (REF/XRF/DCS + 3 digits), XLX rows are XLX + 3 + module + L, and old
4-field XLX rows (skipped when the dashboard loads) are flagged.  Run it
after tapping Save on the dashboard to see the row landed right.

v6.13.63 -- Console Dashboard checks, stage 2 of 4: Node search lists.
"Node search lists" shows what the dashboard's ASL and Echo search cards
(dashboard v9.3.61/62) have to search: astdb.txt found, its date and how
many nodes it holds (read the way the dashboard reads it), the EchoLink
stations logged in now (asterisk -rx "echolink dbdump"), and the bridge
and phone nodes the dashboard leaves out of both searches.

v6.13.62 -- Console Dashboard checks, stage 1 of 4: Dashboard file check.
New "Dashboard" group in Troubleshooting (before Sysmon).  "Dashboard
file check" reads the installed asl_dvs_dashboard.py (never connects to
port 8989): shows its version (WARN if older than 9.3.69), compiles it in
memory (nothing written to the SD card), flags a function defined twice,
and checks that every on...= handler on the dashboard page names a
function the page script defines -- a renamed or removed function there
breaks a button.  _ts_dash_version() now finds the file through the new
shared _ts_dash_paths().  BUILD_DATE was a release behind; now 20261004.

v6.13.61 -- rpt.conf templates, stage 3 of 3: Console reader.
_ts_rpt_sections() (used by the Console's Bridge port check, Bridge
traffic and Stuck autopatch) now keeps the last value when a setting appears twice
in one section, as Asterisk does -- it used to keep the first.  It also
skips ;-- ... --; block comments instead of reading the lines inside.

v6.13.60 -- rpt.conf templates, stage 2 of 3: Console check.  New
"Template values" button in Troubleshooting -> Links: for each node it
lists the settings that come only from a template such as [node-main],
marks the ones the sysmon tabs read (callsign, idrecording, idtalkover,
rxchannel, statpost_url and the four DTMF settings) and fails any node
whose template isn't defined above it in rpt.conf.

v6.13.59 -- rpt.conf templates, stage 1 of 3: shared scanner.
_rpt_scan() now reads rpt.conf the way Asterisk does (checked against
Asterisk's main/config.c): a node's template values go in first, then
its own lines, and the last value wins -- so the node's own line beats
the template, and with two templates the second beats the first.
Templates of templates work, as does [name](!,base); a template must be
defined above the node that uses it.  ;-- ... --; block comments are now
skipped (a line inside one used to be read as a setting).  This changes
what the ASL-DVS rpt.conf card, the Reg tab, the DVSM tab, the M17 and
Zello rpt.conf checks, the header callsign and the Security identity
show when a value is set only in the template.  Checked: output
identical to v6.13.58 on sample files with no templates or block
comments; new cases (value only in template, node overrides, two
templates, template of template, missing template, block comments)
give Asterisk's answer.  #include lines are still not followed by this
scanner (the Phone tab and Node Settings reader does follow them).

v6.13.58 -- Refactor by tab and card, stage 6 of 6 (release).
Summary of v6.13.51-v6.13.57: a dead-code scan found nothing unused that
is safe to delete (the 58 decorator-registered Phone/Console checks and
the two web-server overrides only look unused; /api/dashboard-status,
/api/appconf/files and /api/abinfo are kept on purpose).  The code is now
grouped by tab, then by card, with no change to what any tab shows or
does.  Changelog entries before v6.13.49 moved to the separate file
sysmon_changelog_v6_13_58_20261004.txt (shipped with this file); the last
10 versions stay here.  _RADIO_TUNE_DRIVERS was checked and kept as is --
it is the allowlist the Tune save checks, and one item is correct today.
Checks run on every stage: py_compile, pyflakes (no new warnings), a
before/after comparison of every top-level statement and every module
value (route tables, Phone sections, Console checks, security checks),
the page outside the script byte-identical, every script statement
present once with non-function statements in the same order, node
--check, and --selftest.

v6.13.57 -- Refactor stage 5 of 6: Console.  The Troubleshooting checks
are grouped by their button group (Links, Bridges, Phone, Asterisk, Pi
health, Network, Sysmon), each helper beside the group that uses it;
helpers used by several groups come first.  Buttons, their order in
each group, and Run all are unchanged (checked against the old
catalog).  The unused "order" list in /api/console/tcatalog now follows
group order -- the page doesn't read it.  _ts_netcheck split into
_ts_nc_state, _ts_nc_network and _ts_nc_bridges.

v6.13.56 -- Refactor stage 4 of 6: Phone.  _phone_sec_health split into
_phone_health_nodes, _phone_health_files, _phone_health_live and
_phone_health_routes; _ph_hoip_checks split into _ph_hoip_server_ports,
_ph_hoip_transport_auth, _ph_hoip_signin and _ph_hoip_network_vm.  The
splits are mechanical (same statements, values passed in and out).
Health, HOIP and Netcheck output compared old vs new over 80 mocked
system states each (sample rpt/extensions/pjsip/iax files, canned
command output): identical.
```
