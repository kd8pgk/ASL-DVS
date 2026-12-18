# Dashboard, full build changelog

Current file: `nodecontrol_v9_3_132_20261218.py`. Before 9.3.76 / 9.3.71.15-pi02w the file was `asl_dvs_dashboard[_pi02w]_v….py` and this log was `asl_dvs_dashboard[_pi02w].md`. Newest entries first.

## 9.3.132 (2026-12-18)

- **Saving a favorite from the connect bar keeps the talkgroup's name on more tabs.** ASL, EchoLink, YSF, FCS, STFU, M17 and BrandMeister DMR already saved a name with the number. Now:
  - **P25 and NXDN** take the name from the comment line above each talkgroup in the hosts file (`# 10100 World Wide`), as DVSwitch's own lists do. They used to save the talkgroup and its server address. With no comment, the address is kept.
  - **DMR on TGIF** takes the name from DVSwitch's `TGList_TGIF.txt` (or `/tmp/TGIF_node_list.txt`). It used to save `TG 31665`.
  - D-STAR and XLX reflectors keep saving the reflector and module (`REF001 Mod-C`), because the node's reflector lists carry no names. Other DMR networks keep `TG n`.
  New test `ci/test_nodecontrol_favnames.py` covers both builds.

## 9.3.131 (2026-12-18)

- **The M17 callsign now stays after a restart** (as 9.3.133-pi02w). Node Controller rewrites `/opt/USRP2M17/USRP2M17.ini` at boot and on every M17 connect and disconnect, and it wrote the callsign it found in the DVSwitch/MMDVM files (or an empty one), so a callsign set in SysMon's M17 tab was lost at the next restart. It now keeps the `Callsign=` already in `USRP2M17.ini` when it is a real one (letters, digits, `/ - .` and a space, 3 to 9 characters, not `N0CALL`, `NOCALL` or `MYCALL`); otherwise it uses the callsign saved on the Edit page, then the one found in the DVSwitch/MMDVM files. An empty Edit-page callsign no longer blanks the found one. `ci/test_nodecontrol_m17call.py` covers both builds.

## 9.3.130 (2026-12-17)

- **DMR tunes from Last Heard and Node Talker now land on a new network.** A local tool's DMR tune (`dvs-tune`, mode DMR) switched the server and sent the talkgroup in the same instant, before the node had logged in to the new network, so the network connected but the talkgroup was lost. After a real server switch (or a network joined for one tune) the local API now waits for the same "server ready" check the DMR tab's own page uses (`action_dmr_server_ready`, up to 20 s, checked each second), then tunes the talkgroup; if the network is not confirmed in 20 s it tunes anyway, as the page lets you. A tune on the network already in use is sent at once, as before. New test `ci/test_nodecontrol_dmrtune.py` covers both builds.

## 9.3.129 (2026-12-17)

SvxLink talkgroups from the local API. This is a release: a new local action. Full build only.

- **`svx-tune` local action.** A tool on the node (Last Heard 0.17.0) can pick an SvxLink talkgroup through `/api/local/action` with the node's local key: `{"action":"svx-tune","tg":"240","name":"Chat"}`. It does what the SVX tab's Connect does (opens the SVX tab, links the SvxLink bridge, sends `91<TG>#`), with the same checks: SvxLink installed, a valid talkgroup, a reflector set up. A recording in progress refuses it with the usual message unless the override is on.
- **`dvs-status` carries `svx_tg`**, the SvxLink talkgroup picked while the SVX tab is open (empty otherwise), so a tool can show what the node is on.
- **Mixed versions:** an older Node Controller answers `svx-tune` with "Unknown local action", which Last Heard shows as too old.

## 9.3.128 (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed, and page logic.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once. This build serves http only, so it writes the plain cookie and reads both.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.
- **Page:** on load, only a 401 shows the login screen. When the node is busy or does not answer, the page says so and asks again up to five times before showing the login. After a good password the page checks that the login holds before it starts; if it does not, it says so instead of looping back to the login screen.

## 9.3.127 (2026-12-10)

Zello stage 5 of 5: the indicator badge shows the Zello channel. This is a release: page logic changed. Full build only.

- On the Zello tab the badge under the title bar reads the channel the bridge is on, with "channel ready" or "channel not ready" as its tooltip, in orange. It follows a Connect, a Disconnect (back to "ZELLO") and every status poll, so a channel changed from 44helper or SysMon shows up too.
- The Zello work in Node Controller is complete: the fifth bridge slot (9.3.123), the tab that links the bridge while open (9.3.124), the status line (9.3.125), channel favourites with Connect and Disconnect (9.3.126) and the badge.

## 9.3.126 (2026-12-10)

Zello stage 4 of 5: Zello channel favourites, Connect and Disconnect. This is a release: new actions that change the bridge's settings, a new config section and page logic. Full build only.

- **Connect** (a typed channel or a favourite): when the channel differs from the bridge's, writes it into the bridge's settings file (`ZELLO_CHANNEL` in `override.conf`, the file 44helper and SysMon use; other lines kept, file stays 0600, value quoted with `%` doubled and quote marks and backslashes escaped), reloads systemd and restarts asl-zello-bridge, then links the Zello bridge node. The same channel just links. A channel is 1 to 128 characters, with no `|` or line breaks, spelled exactly as Zello shows it.
- **Disconnect** unlinks the Zello bridge node and keeps it off (the watchdog leaves it alone) until Connect or the tab is opened again.
- **Favourites:** a list on the Zello tab (click a row to connect) and a **Save** button beside Connect; a **Zello** section on the Edit tab with name and channel rows. Kept as `name|channel` lines in a new `[ZELLO]` section of `asl_dvs.conf` (50 at most).
- **Mixed versions:** an older Node Controller keeps the `[ZELLO]` section when it saves (it only rewrites the sections it knows).
- Actions `zello-connect`, `zello-disc`, `save-zello`, `save-zello-favorite`; refused while a recording holds the link, like SVX. Tests in `ci/test_nodecontrol_zello.py`: connect writes the channel (other values and the file mode kept), restarts and links; the same channel does not restart; a bad channel is refused; disconnect holds against the watchdog until the tab is opened again; favourites round-trip through the config.

## 9.3.125 (2026-12-10)

Zello stage 3 of 5: the Zello tab shows the bridge's state. This is a release: new status fields and page logic. Full build only.

- **Status line on the Zello tab:** bridge running or stopped; logged in; channel ready; the channel the bridge is set to (from its settings file); who is talking (a Zello user, or the radio side going to Zello); the last error (not authorized, kicked) or warning (woodpecker, channel not ready).
- **Shared reader** `zello_bridge_state` (`shared/confio.py`, copied unchanged; SysMon has used it since 6.13.117): the bridge's journal, or with the G4ZWH fork its status page on `HEALTH_PORT`. Read at most every 3 s, and only while the bridge is running; `/api/status` gains `zello` (null when the bridge is not installed).
- The settings file is read with systemd's quoting rules, like 44helper and SysMon.
- Tests in `ci/test_nodecontrol_zello.py`: the channel and the state from a running bridge, the 3 s cache, a stopped bridge reads no log.

## 9.3.124 (2026-12-10)

Zello stage 2 of 5: a **Zello** tab, after SVX. This is a release: a new tab and page logic. Full build only.

- **Shown when** ASL3 is installed and asl-zello-bridge is, and Zello is ticked under Visible Tabs (a new **Zello** box on the Edit tab).
- **Opening the tab links the main node to the Zello bridge node** (the Zello Bridge field, or 1918 when it is blank) and keeps it linked while the tab is open, like the M17 and SVX tabs; the watchdog relinks it if it drops, and leaving the tab drops the link. With the bridge not installed nothing is linked. The page says so; the status card, channel favourites and the badge come in the next stages.
- **Mixed versions:** like `svx_tab`, the config also writes `zello_tab=on|off` and a missing `zello_tab` counts as on, so an older Node Controller's save does not hide the tab.
- Orange is the Zello colour (tab, rows, card).
- Tests: the tab in `ci/test_nodecontrol_zello.py` (page and slot, entering links 1918, the watchdog relinks, no bridge no link, `zello_tab` and five bridge values written); `tab-zello` in `ci/test_pages.py`.

## 9.3.123 (2026-12-10)

Zello stage 1 of 5: Node Controller knows the Zello bridge and gets a fifth bridge slot. This is a release: a new bridge slot and a new detection. Full build only.

- **Zello Bridge**, a fifth field on the Edit tab beside SvxLink Bridge (blank means 1918, the node 44helper's Zello tab adds). `bridge_nodes` in `asl_dvs.conf` now holds five values.
- **Detection:** asl-zello-bridge counts as installed when its program (`/opt/asl-zello-bridge/venv/bin/asl-zello-bridge`) or its unit file is there, or `systemctl status` knows it; checked every 60 s like SvxLink.
- With the Zello Bridge field blank, node 1918 counts as a bridge node wherever Node Controller checks (the link poller, the watchdog, Connect by number, the phone node picker) when the bridge is installed, so it is never taken for a foreign link. The startup banner lists the fifth slot.
- **Mixed versions:** an older Node Controller keeps four values when it saves, which drops the fifth; blank means 1918, so nothing changes on a node with the default.
- The Zello tab itself comes in 9.3.124. Tests: `ci/test_nodecontrol_zello.py` (the slot, blank means 1918, 1918 a bridge only when installed, an old four-value list padded).

## 9.3.122 (2026-12-06)

The indicator badge shows the SVX talk group. This is a release: the page script changed. Full build only.

- **The badge under the title bar** read "SVX" on the SVX tab whatever talk group SvxLink was on, because it was fed the tuned favorite, which the SVX tab never has. It now shows the talk group from `svx_tg` (the one SvxLink is on, since 9.3.121), with the talk-group name as its tooltip, and goes back to "SVX" when there is none. It follows a pick, a disconnect and every status poll, and has its own lime color.

## 9.3.121 (2026-12-06)

The SVX talk group shown is the one SvxLink is on. This is a release: where the shown talk group comes from changed. Full build only; the Pi Zero 2 W build has no SvxLink.

- **Shared reader** `svx_log_state` (`shared/confio.py`, copied unchanged into Node Talker, Node Monitor and the full Node Controller). It reads `/var/log/svxlink` from the end backward, in chunks, up to 4 MB, until it has both the latest login state and the latest `Selecting TG`; when the log was just rotated it carries on into `/var/log/svxlink.1`. Before, only the last 256 KB was read, so on a busy reflector the two lines scrolled out and the TG showed as unknown.
- **`/api/status` `svx_tg`** is now read from SvxLink (`_svx_live_tg`, checked at most every 3 s), so the highlighted talk group follows a change made from Node Talker, 44helper, DTMF or a restart. It is empty while SvxLink is stopped or the reflector is not connected. The talk group you just picked (or left) is shown for 4 s so the grid does not flicker back. When the log cannot be read, the remembered pick is shown as before.
- Leaving the SVX tab now releases the talk group SvxLink is on, even when it was set elsewhere.

## 9.3.120 (2026-12-01)

Shared login sessions. This is a release: the session code changed.

- **The shared session code.** Logins, session checks, sign-out and the failed-login wait now go through the shared `auth_*` functions in `shared/confio.py`, the same code Node Talker and Node Monitor use for `/run/asl_dvs/auth_session.json`. The old local copies (`_shared_auth_mutate`, `_sess_load`, `_sess_save`, `_lock_wait_for`) are gone. The file's layout, the cookie, the 5 s doubling to 300 s wait and the session tiers are unchanged, so nodes running older versions still read the same file.
- **A session store that cannot be written** (for example `/run/asl_dvs` not writable) now keeps sessions in memory for this tool and logs it once. Before, every check started from an empty store, so no login could last.
- The extra in-process lock is gone: each call opens its own handle on the file and `flock` already makes them wait for each other.

## 9.3.119 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 9.3.118 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc` and `_read_wifimon_shutdown_state` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour), and the firewall functions are now checked against it too.

## 9.3.117 (2026-11-26)

Last Heard links name their network (full build). This is a release: the Last Heard link carries a new part after `#`.

- **Named Last Heard.** Each Last Heard link now ends in a `#nc-name=` part that names the network: the DMR server's name for a DMR server, or the mode (ASL, STFU, FCS, YSF, D-STAR, XLX, P25, NXDN, M17). Browsers never send the part after `#` to the server, so the page a Last Heard opens is the same. Node Controller Desktop uses it to name the Last Heard panel.
- **Grid rows** (DMR servers and talkgroups) carry the name in `data-name` on their LH button. Reflector rows do not yet; the desktop names those from the address it knows, or by host.
- Nothing else changes.

## 9.3.116 (2026-11-23)

Faster page (full build). This is a release: replies carry a new header.

- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304 to a matching `If-None-Match`.
- **`X-Work-Ms`** on every GET reply, the server's own time.
- Shared code: `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`.
- Nothing else changes.

## 9.3.115 (2026-11-22)

Quick links to tools that serve TLS open **https**. This is a release: the address a link opens changed.

- **Listen** (Node Talker) and **SysMon** open `https://<host>:<port>/`, and Cockpit joins Node Mon on https. A tool whose HTTPS is turned off in its own Setup needs its link opened by hand over http.
- InstMon, WiFiMon and DVSwitch stay on http (they have no TLS, or sit on port 80).
- This is the full build's own change, made at the owner's request; the Pi Zero 2 W build got the same in 9.3.120-pi02w.
- Nothing else changes.

## 9.3.114 (2026-11-21)

The Node Mon quick link opens **https**, because Node Monitor serves TLS only from 0.7.0. This is a release: the link's address changed.

- **Node Mon** opens `https://<host>:7777/`. The other quick links are unchanged.
- Node Monitor's certificate is self-signed unless the node has a CA-signed one, so the browser shows a warning the first time.

## 9.3.113.1 (2026-11-16)

The Node Monitor quick-link button reads **Node Mon** instead of Nodemon. This is a cosmetic build: the button's text changed and nothing else, so the file name stays and it does not go to stable on its own.

- The button still opens Node Monitor on port 7777, in the same place. Node Monitor's own title stays "Node Monitor".
- Nothing else changes.

## 9.3.113 (2026-11-16)

The Allmon3 quick-link button at the top left of the page is replaced by **Nodemon**, which opens Node Monitor (port 7777). This is a release: the page's link table changed.

- **Nodemon** is the first button of the left group and opens `http://<this node>:7777/`, like Cockpit, InstMon and WiFiMon, which are fixed buttons too. It does not check whether Node Monitor is running first.
- **Allmon3** is no longer offered in the button groups. The DVSwitch and Cockpit buttons are unchanged.
- This is the full build. The Pi Zero 2 W build gets the same change in its own release, 9.3.118-pi02w.
- Nothing else changes.

## 9.3.112 (2026-11-16)

New **SVX** tab, after Echo: SvxReflector talkgroups through SvxLink USRP, modelled on the ASL tab. Full build only.

- **Shown when** ASL3 is installed and SvxLink USRP is (`/usr/local/etc/svxlink/svxlink.conf` or the `svxlink-usrp` service), and SVX is ticked under Visible Tabs.
- **Opening the tab** links the main node to the SvxLink bridge node and keeps it linked while the tab is open, like the M17 tab; leaving it clears the talkgroup and drops the link.
- **Connect** (a typed talkgroup number or a favorite) picks that talkgroup on the reflector: Node Controller writes `91<TG>#` to SvxLink's control device, `/var/lib/svxlink/dtmf_ctrl`. **Disconnect** clears it (`910#`) and turns SvxLink's reflector link off (`9#`); the bridge stays linked while the tab is open. **Save** adds the talkgroup to the favorites; **LH** opens the reflector dashboard URL set on the Edit tab.
- When SvxLink has no control device yet, the tab says so and Connect only links the bridge: run Connect to an SvxReflector on 44helper's SvxLink tab (44helper 0.1.39 or later) first.
- **Edit tab:** the fourth bridge field, Reserved before, is now **SvxLink Bridge** (blank means 1900, the node 44helper's Add SvxLink bridge node creates); an **SVX** box under Visible Tabs; an **SVX** section after Echo with name and talkgroup rows and a dashboard URL. They are saved in a new `[SVX]` section of `asl_dvs.conf`.
- With the SvxLink Bridge field blank, node 1900 counts as a bridge node wherever Node Controller checks (the link poller, the watchdog, Connect by number, the phone node picker) when SvxLink USRP is installed, so it is never taken for a foreign link. The watchdog relinks it if it drops while the tab is open.
- **Needs 44helper 0.1.41 or later** on nodes where the bridge node was added with an `exten` line: older 44helper wrote `exten => 1900,1,rpt,1900`, which ASL3's Asterisk rejects, so the main node can't link to it.
- **Mixed versions:** an older Node Controller keeps the `[SVX]` section and the fourth bridge node when it saves, but it drops SVX from `enabled_tabs`. This version also writes `svx_tab=on|off` and treats a missing `svx_tab` as on, so an older save does not hide the tab.
- This is a release: the server and the page gained a tab.

## 9.3.111 (2026-11-13)

The full build's login sessions and lockout follow the common model (`shared/confio.py`), the same as the Pi Zero 2 W builds (Node Controller 9.3.116-pi02w, SysMon 6.13.87-pi02w). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use (before, its life was fixed at the login).
- **Any Log Out ends every session**, on Node Controller and SysMon alike (they share one login).
- **A root password change ends every session.**
- **Only a hash of each session's key is kept** in `/run/asl_dvs/auth_session.json` (at most 50 sessions).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s (before, a flat 15 minutes after 5 mistakes in 5 minutes); a login that works clears it. The lock is shared by Node Controller and SysMon.
- **Mixed versions keep working.** The shared file keeps its three old parts (`sessions` with a number for every entry, `failures`, `locked`) and adds `meta` and `lock`. A session written by an older build is accepted once and moved to a hashed entry; a lock written by an older build is honoured; an older build does not recognise a session issued by this one, so on a mixed node each page asks for the password once.
- **Names kept** for SysMon's Security tab: `_SESSION_COOKIE_NAME`, `_require_auth` and `/api/login`.
- **Nothing else changes.** Same password, same login request.

## 9.3.110 (2026-11-13)

The login screen is the same as in the other tools and has an eye button in the password field. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". The style comes from one shared block of code, the same as in the pi02w builds and the common tools; the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before.

## 9.3.109 (2026-11-13)

The full build gets what the Pi Zero 2 W build got in 9.3.114-pi02w: it hands its service lights to Node Talker, and its registration check no longer takes a half-finished sign-in for a registered one. This is a release: the server writes a new file and judges one thing differently. The full build is named in the request for this change.

- **New file `/run/asl_dvs/services.json`, written every 15 s.** The five services Node Talker's Services card shows (Asterisk, Analog Bridge, MMDVM Bridge, STFU, USRP2M17: light, one line of text, installed, restartable) and the AllStarLink registration (registered, not registered, not known, private node, no node number), written whole and readable by everyone, next to `asl_reg.json`. Node Talker 0.10.44 reads it while it is fresh; an older Node Talker ignores it. Nothing on the Dashboard page changes.
- **The registration check reads the State column.** The old check called any line of `rpt show registrations` containing "regist" registered, and the host name `register.allstarlink.org` is on every line, so "Request Sent" and "Auth. Sent" counted as registered. Now only a State of "Registered" does. The Dashboard's own registration indicator uses the same check.
- **`asl_reg.json` gets a `changed` mark inside Node Controller** so "since" is the time the state changed, not the time Node Controller started. The file's own fields are as before.
- The shared code (`svc_table`, `svc_uptime_text`, `svc_unit_info`, `svc_classify`, `svc_rows`, `reg_parse`, `svc_reg_state`) is copied unchanged from `shared/confio.py`, the same text as in the pi02w build and Node Talker 0.10.44.
- Tests: `ci/test_nodecontrol_services.py` now runs its 11 file and registration tests against both builds, and checks that what each writes is what Node Talker accepts (24 tests).

## 9.3.108 (2026-11-11)

- **Node Talker can read the bridge's verdict.** The `dvs-status` answer of the local API, which Node Talker already asks for, now also carries `state` (pending, confirmed, unconfirmed or sent for the tuned talkgroup) and `m17_state` (the same for M17). Node Talker 0.10.36 and later uses them to mark a talkgroup the bridge does not confirm. An older Node Talker ignores the new fields.
- Nothing else is changed.
- Same change as the Pi Zero 2 W build's 9.3.112-pi02w, made here because the full build was named.
- This is a release, not a cosmetic build.

## 9.3.107 (2026-11-10)

Third of three releases from the audit of tuning, disconnecting and the indicator under the title. This one makes the digital tabs show what the bridge reports.

- **The server checks the tuned talkgroup against the bridge.** Every 2 seconds, while something is tuned on a digital tab, the Dashboard compares what it sent with what Analog_Bridge reports (`last_tune` in its status file) and gives a verdict: pending, confirmed or unconfirmed. A tune is pending for up to 15 seconds. It is unconfirmed when the bridge never reports it, reports something else later (a change made from DVSwitch Mobile, a DTMF command or another program), has no status file, or is not running. The check waits while a connect, disconnect or tab switch is running.
- **"Confirmed" now means confirmed.** The page used to flash confirmed and say READY 10 seconds after any tune, whether or not the bridge had reported it. It now does that only on a real match, asking every 2 seconds while a tune is pending.
- **An unconfirmed talkgroup is marked.** The indicator keeps the talkgroup you asked for and shows it as "3100 ?" with a dashed border, both dots off, and a tooltip saying it is not confirmed. It goes back to normal when the bridge reports it.
- **Tapping the same favorite again re-tunes it** when it is unconfirmed. Before, a second tap did nothing because the page thought it was already there.
- **M17 is checked too**, against the USRP2M17 service and the reflector named in its ini.
- **D-STAR and XLX keep the normal look.** They show confirmed when the bridge reports the link string, and otherwise stay as sent; they are never marked unconfirmed, because the bridge's status file may not show a reflector link.
- **FCS confirms on the tune string** (`900102`), so a favorite typed as `FCS00102` confirms like one saved from the card.
- `/api/status` and `/api/abinfo` carry `tune_state`.
- More cases in `ci/test_nodecontrol_links.py`.
- Same changes as the Pi Zero 2 W build's 9.3.111-pi02w, made here because the full build was named.
- This is a release, not a cosmetic build.

## 9.3.106 (2026-11-10)

Second of three releases from the audit of tuning, disconnecting and the indicator under the title. This one makes the ASL and Echo tabs show the real link.

- **A connect is checked before it is shown.** An ASL or EchoLink connect used to be stored and shown as connected whether or not the node linked. The Dashboard now watches Asterisk's link list for up to 10 seconds after the connect. If the node does not appear, or appears and goes away, the connect fails with "did not link" and nothing is stored. If the node is still connecting after 10 seconds, the message says so and the indicator shows the node only once it links. If Asterisk does not answer at all, the connect is sent unchecked, as before, and the message says it could not be checked.
- **A link that drops is cleared.** When the node you connected is missing from the link list for two polls in a row, the stored node is cleared and the status line says the link ended.
- **The indicator shows the real link on ASL and Echo.** The ASL indicator shows the node you connected only while it is in the link list; otherwise it shows another linked node, or nothing. A node that is still connecting is not shown as linked. The Echo indicator and the Echo favorites highlight now come from the link list too (they showed the last node asked for, linked or not).
- **One missed Asterisk poll no longer blanks the indicator.** A single poll that got no answer was stored as "nothing linked, not keyed". The last good reading is now kept until three polls in a row fail. After that the ASL and Echo indicators show "ASL ?" or "ECHO ?" (link state unknown) instead of looking idle.
- **Echo Disconnect drops every link**, as ASL Disconnect does since the last release. Node Talker's transmit node is kept, and a disconnect of one node asked for by Node Talker still drops only that node.
- **Disconnects and tab changes clear the shown link at once**, without waiting for the next poll.
- `/api/status` and `/api/keyed` carry `link_known`; `/api/keyed` carries `echo_node`.
- More cases in `ci/test_nodecontrol_links.py`.
- Same changes as the Pi Zero 2 W build's 9.3.110-pi02w, made here because the full build was named.
- This is a release, not a cosmetic build.

## 9.3.105 (2026-11-10)

First of three releases from an audit of tuning, disconnecting and the indicator under the title. This one stops the Dashboard recording things that did not happen.

- **A failed tune no longer leaves the old talkgroup showing.** A tune drops the current talkgroup before it sends the new one. When the new tune failed or timed out, the old talkgroup stayed stored and the indicator kept showing it. It is now cleared on a failed tune (DMR, STFU, YSF, FCS, P25, NXDN), a failed D-STAR or XLX connect, and a failed DMR network switch (from the page and from Node Talker).
- **A failed mode switch is tried again.** Entering a tab stored the new mode even when `dvswitch.sh mode` failed, so the next tune skipped the mode step and went out in the old mode. The mode is now stored only when the command succeeds. A mode switch that fails during a tune stops the tune with a message instead of tuning in the wrong mode.
- **A gateway that does not start is an error.** Switching to a tab whose gateway service did not start answered "ready". It now answers with the name of the service that did not start, and a tune or connect that had to enter the tab first stops with the same message.
- **Disconnect reports a failure.** The talkgroup, D-STAR and XLX disconnects checked nothing and always said "Disconnected". They now report a failed or timed-out `dvswitch.sh` command and keep the indicator as it was.
- **Disconnect All resets M17.** On the M17 tab it restarted Analog_Bridge, MMDVM_Bridge and Asterisk but left USRP2M17 connected to the reflector, so the audio came back when the M17 bridge node was relinked. It now writes the placeholder ini and restarts USRP2M17 as well.
- **Disconnect All clears the indicator at once.** The stored talkgroup was cleared only after the restarts finished, so the page showed the old one again for several seconds. It is now cleared before the restarts start.
- **ASL Disconnect drops every link.** The button says "Disconnecting all" but dropped at most two links. It now drops every linked node. Node Talker's transmit node is kept. A disconnect of one node asked for by Node Talker still drops only that node.
- **ASL and EchoLink connect enter their tab on the server first**, like every other connect. A connect made while the server was on another tab (a second browser, for example) left the old tab's talkgroup tuned and its cleanup undone.
- **The page waits 130 s for a tune or connect**, up from 95 s. The server can take up to 120 s (a disconnect, a mode and a tune at 40 s each), so the page could show "Request timed out" for a tune that then completed.
- New test: `ci/test_nodecontrol_links.py` runs these cases on both builds with the radio commands mocked.
- Same changes as the Pi Zero 2 W build's 9.3.109-pi02w, made here because the full build was named.
- This is a release, not a cosmetic build.

## 9.3.104 (2026-11-08)

- **Phone node numbers use the shared rpt.conf number search.** Which numbers rpt.conf already has, and the next free phone node counting up from the Phone Bridge and wrapping at 1999, now come from `rpt_scan` and `rpt_next_free` in `shared/confio.py`, the same code Node Recorder and 44helper use. The numbers it hands out are the same as before: the cycle starts at the Phone Bridge, skips the main node, the bridge nodes and every number rpt.conf already has outside the Dashboard's own block, and starts again at 1000 after 1999.
- **Slightly stricter.** A section written with spaces inside the brackets, such as `[ 1777 ]`, now counts as a number in use.
- How the phone nodes are written to rpt.conf (stanzas, function lists, `[nodes]` lines, the Dashboard's own block) is unchanged.
- The Pi Zero 2 W build is not changed by this release.
- This is a release, not a cosmetic build.

## 9.3.103 (2026-11-08)

- **Questions instead of locks for tunes and restarts.** Node Recorder 0.9.0 and later tell the Dashboard what is recording, which bridge a recording holds and when the next digital window starts. The Dashboard now asks before it does something that would cut a recording short:
  - **Tuning a bridge.** Tuning DMR, D-STAR, YSF, P25, NXDN or STFU (or switching to those tabs, or a DMR network) while a scheduled recording holds the digital bridge, or M17 while one holds the M17 bridge, shows a box naming the recording and when it ends, with **Cancel** and **Tune anyway**. Tune anyway stops that recording; what was recorded so far is kept.
  - **Reboot, shutdown and Asterisk restarts.** With any recording running, Reboot, Shutdown and a Phone apply, activate or revert that restarts Asterisk show a box saying the recording will be cut short and saved as a partial file, with **Cancel** and **Go ahead**. These were locked behind the Override before.
- **Radio use is not locked by recordings on private nodes.** Links on the main node are locked only when Node Recorder reports the main node busy (Record now, or a scheduled recording on the main node), as before. A recording on a private node leaves ASL links and the other controls free.
- **Bar at the top.** While a recording runs on a private node the bar says what is recording and, if it holds a bridge, that tuning that bridge stops it. Up to 30 minutes before a digital recording starts it says when, so a tune just before it can be avoided.
- Compatible with older Node Recorder versions: without the new fields the Dashboard behaves as in 9.3.102, apart from Reboot and Shutdown now asking instead of being locked.
- The Pi Zero 2 W build is not changed by this release.
- This is a release, not a cosmetic build.

## 9.3.102 (2026-11-02)

- **Links and settings are locked while Node Recorder is recording, with an Override.** The Dashboard asks Node Recorder (`http://127.0.0.1:8995/api/recorder/status`, answered only on this Pi) whether a recording is in progress, every 3 s from the page and before it acts. While one is, connecting, disconnecting and tuning (ASL, EchoLink, D-STAR, XLX, M17, DMR networks and the other digital modes, Disconnect All), the tab switch that retunes, saving the node, mode and phone settings (Save, Save all, the DMR and XLX and M17 lists), the phone patch settings and calls, Reboot and Shutdown are refused with a message that names the recording and when it ends. Saving a favorite, hanging up a call and the CPU-weight calls stay open. If Node Recorder is not installed or not answering, nothing is locked.
- **The popup.** When you use a locked control, a box names the recording (how long it has run and when it ends) and offers **OK** or **Override…**. A bar at the top of the page shows "Recording in progress" while one runs.
- **Override needs a second confirmation** ("Override the recording lock?"). It lets changes through while the recording keeps running, and it can spoil the recording. It is held in memory only, belongs to that one recording, and clears when the recording ends or another one starts, or when the Dashboard restarts. The page then repeats the action you asked for. Starting the override, each action it lets through, and its end are written to a short in-memory list (the last 50) that is not written to disk or the system log; `GET /api/recording` returns it. New: `GET /api/recording` and the `recording-override` action.
- Same change as the Pi Zero 2 W build's 9.3.107-pi02w, made here because the full build was named.
- This is a release, not a cosmetic build.

## 9.3.101 (2026-11-01)

- **The service block has a timestamp.** `/api/status` now carries `svc_at`, the time the services were last checked (every 15 seconds). The status response is refreshed on each check, so the time stays current when no service changes.

## 9.3.100 (2026-11-01)

- **The service states show on every node.** The services block on the status (analog bridge, STFU, YSF, P25, NXDN, IRCDDB and M17) was checked only when DVSwitch was found. On a node without DVSwitch it stayed `unknown`, even while a service ran. It is checked on every node now; a service that is not installed reads `none`.

## 9.3.99 (2026-10-30)

- **Two local API actions for the phone.** Node Talker can read the phone's state and send phone tones through Node Controller, on localhost with the key in `/etc/asl_dvs/local_api.key`, like the other actions:
  - `phone-status`: `{state, net, type, type_label, node}`. The state is the phone call state (`idle`, `dialing`, `incoming` or `in_call`), `net` and `type` name the phone network in use, `type_label` is its readable label, and `node` is the live node number for it.
  - `phone-tones {tones}`: sends the tones through the same code as the Phone tab, and returns its result.

## 9.3.98 (2026-10-29)

- **The Phone tab keeps Allmon3 in step.** Saving or switching on the phone adds each phone network's private node to `/etc/allmon3/allmon3.ini`; a phone network that is gone, or switching the phone off, removes its node there. Allmon3 is not restarted: the result says to restart it. The Allmon3 update is the shared `allmon3_sync` in `shared/confio.py`, kept identical in 44helper, both Dashboard builds and Node Talker and checked by the repo check. It only adds a section that is missing, copying `host`, `port`, `user` and `pass` from this node's public node section, and only removes the section of a node this tool removed. The public node's section is never changed. With no allmon3.ini, or no public node section to copy from, Allmon3 is left alone and the result says so.

## 9.3.97 (2026-10-29)

- **Event address through a tunnel needs the login.** `/api/event` (Asterisk's hook that makes the Dashboard re-read its link status) was answered without a login for any request from 127.0.0.1. A Cloudflare Tunnel delivers its traffic from 127.0.0.1 too, so with the Dashboard published through it anyone on the internet could call it. The exemption now applies only when the request carries no proxy or tunnel headers (Cf-Connecting-Ip, X-Forwarded-For and the like). Asterisk's own hook on the node works as before.

## 9.3.96 (2026-10-28)

The full-build port of the Pi Zero 2 W Dashboard's upgrades that were not in the full build yet (9.3.76, 9.3.77 and 9.3.94-pi02w), and a theme switch. The full build keeps its own list search in memory, its 1-second poll, its 3-second idle and 500 ms keyed page polls, and its bridge and registration timings.
- **Fresh-boot fixes** (9.3.76 and 9.3.77-pi02w). The startup DVSwitch tune runs in the background and waits up to 5 minutes from Analog_Bridge's start for its report from this boot (at most 10 minutes after boot); the boot marker is written only when the fresh-boot work is done. The boot disconnect-all waits until Asterisk has been up 30 s and, when 44helper's boot order is in place, `44helper-netready` has finished (at most 7.5 minutes); a Dashboard restart in the same boot does not run it again (`/run/asl_dvs/boot_disconnect_done`). Analog_Bridge's report is matched against its own start time, so an NTP clock step no longer throws it out, and the registration "since" time in `/run/asl_dvs/asl_reg.json` is counted on the monotonic clock. The Phone refresh at start tries again every 15 s for up to 5 minutes while Asterisk is not up.
- **Node Talker under either name** (9.3.94-pi02w). The port is read from `nodetalker.conf`, then `nodelisten.conf`; the transmit node is recognised by either `rpt.conf` marker; the Listen link and the log say Node Talker.
- **Local API for Node Talker's digital modes** (9.3.94-pi02w): `dvs-tune` (DMR, STFU, YSF, P25, NXDN, D-STAR, through the same code as the tabs; `dmr-network-missing` when the DMR network isn't in Node Controller, `once` joins it for one tune), `dvs-disconnect`, `dvs-status` and `dmr-server-add` (up to 20 networks, with a backup). DMR passwords are never logged.
- **Shared launcher.** The service starts through `/usr/local/bin/asl_dvs_launch.py`, the same launcher the other tools write (`-OO`, `MALLOC_ARENA_MAX=2` and `malloc_trim`, each with its off switch in `/etc/asl_dvs/launch_no_*`). Uninstall removes it only when no other service uses it.
- **Dark and light mode.** A Dark / Light switch at the bottom of the Edit tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 9.3.95 (2026-10-28)

- **The built-in font loads.** The page's Content-Security-Policy now allows the font built into the page (`font-src 'self' data:`). Without it the browser blocked Readex Pro and showed the fallback font, so the Node Control look was not applied. Nothing else changes.

## 9.3.94 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that the Dashboard's port (8989, or the port in asl_dvs.conf) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 9.3.93 (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.
- **Asterisk files keep their owner and mode.** The phone setup's edits to `rpt.conf`, `pjsip.conf`, `extensions.conf`, `modules.conf` and `iax.conf` used to leave them mode 0600, owned by root. `USRP2M17.ini` is written the same safe way.

## 9.3.92 (2026-10-27)

- **Fix: the M17 network config keeps the node's callsign.** The 9.3.96 build wrote KD8PGK into the M17 network's Callsign line for every node. It writes the node's own callsign again, as before. Only the splash shows KD8PGK.

## 9.3.91 (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK Node Controller" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 9.3.90 (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK Node Controller" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 9.3.89.2 (2026-10-27)

- **Header and page names.** The logo, the login card and the page title read "Node Controller". Cosmetic only; no change in behaviour.

## 9.3.89.1 (2026-10-27)

- **Readex Pro for the page text.** Text on the page is now set in Readex Pro, a Latin subset built into the page, so no internet is needed. Monospace is kept only for log, config and code boxes. Font and sizes only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 9.3.89 (2026-10-19)

- **The Dashboard follows changes made from Node Listen**, ported from the
  Pi02w build (9.3.93-pi02w). When Node Listen connects a favorite or an M17
  reflector, the Dashboard page now switches to that mode's tab and shows the
  favorite on its next refresh. Before, the page kept being told nothing had
  changed ("not modified") until some other event happened. Any change to the
  dashboard's state now refreshes the page; a refresh with nothing changed
  costs the same as before.

## 9.3.88 (2026-10-19)

- **M17 for Node Listen**, ported from the Pi02w build (9.3.92-pi02w). The
  local API that Node Listen uses (0.4.10 or later) can now connect an M17
  reflector: it tunes the M17 bridge (USRP2M17) to the reflector and module
  and links the M17 bridge node, just like Connect on the M17 tab. The
  reflector is looked up in the M17 reflector list, or in the M17 favorites
  when the list doesn't have it. Node Listen can also ask which M17
  reflector is connected and disconnect it. Nothing changes on the Dashboard
  page.

## 9.3.87 (2026-10-19)

- **Code cleanup, no change in behaviour.** The M17 and XLX host-list readers
  share one text helper instead of two identical copies.

## 9.3.86 (2026-10-19)

Node Listen support, ported from the Pi02w build (9.3.86, 9.3.87, 9.3.89 and
9.3.90-pi02w). Behaviour is the same as there.

- **Listen button** next to the connection indicator in the quick-link row (on a
  phone, beside the indicator). It opens Node Listen in its own tab and reuses that
  tab on later presses, so playing audio keeps playing. It is greyed out when Node
  Listen isn't running. The page asks the new `GET /api/nodelisten-status` at start;
  the server reads the port from `/etc/asl_dvs/nodelisten.conf` (default 8993) and
  checks it answers on 127.0.0.1, cached 15 s. The Dashboard names its own tab, so
  Node Listen's Node Controller button can switch back to it.
- **Node Listen's transmit node (1921)** is kept out of the Dashboard's link
  handling when rpt.conf has the `; nodelisten: transmit node` line right above
  `[1921]`: never shown as the connected node or an extra link; kept by Disconnect,
  tab switches and teardowns while Node Listen runs (relinked after the `ilink 6`
  fallback); unlinked by the poll, at most once every 30 s, when Node Listen isn't
  running. A node 1921 of your own is handled as before.
- **Local API for Node Listen:** `POST /api/local/action`, accepted only from
  127.0.0.1 / ::1 with the `X-ASL-DVS-Local-Key` header matching
  `/etc/asl_dvs/local_api.key` (made at start if missing, mode 0600). `connect`
  (ASL or EchoLink; switches tab first when needed, then the tab's own Connect) and
  `disconnect` (bridge nodes and 1921 refused). Refused requests are logged.

## 9.3.85 (2026-10-19)

The full-build port of 9.3.88-pi02w's IAX port fix.

- **`bindport` in an included file.** The Phone tab writes its nodes' `[nodes]`
  lines as `radio@127.0.0.1:<bindport>/<node>` when iax.conf's `bindport` isn't
  4569. A `bindport` set in a file pulled in with `#include` / `#tryinclude`
  under `[general]` was missed unless that file had its own `[general]` line, so
  the Dashboard used 4569 and the Phone nodes couldn't link. An included file now
  carries on in the section it was included from, as Asterisk reads it.

## 9.3.84 (2026-10-18)

The full-build port of Pi Zero 2 W Dashboards 9.3.78-pi02w to 9.3.85-pi02w: the
tab layout clean-up, the Connect-button service warnings and the M17 changes. The
page is the same as the fork's apart from the full build's existing differences
(3-second idle poll, 500 ms keyed poll, one Phone help line).

- **Top rows removed.** ASL, Echo, STFU, YSF, P25, NXDN, FCS, D-STAR, XLX and M17
  keep only their search row. When nothing is picked from the menu, Connect (or
  Enter in the search box) takes what the old row took: a node number (ASL, Echo), a
  talkgroup or ID number (STFU, P25, NXDN), a `host:port` address (YSF), a reflector
  or gateway callsign with an optional module (D-STAR, XLX). FCS and M17 have no
  search box and use their menus only. The search box stays usable when its list is
  missing.
- **Save** falls back to the typed number and then the last one connected on ASL,
  Echo, STFU, P25 and NXDN, and takes a typed reflector or callsign on D-STAR.
- **LH.** ASL, Echo and STFU open the Edit tab's Last Heard address. FCS opens the
  picked server's page, else the Edit tab's FCS address. M17 opens the reflector's IP
  address (`http://<ip>/`, no port; `/api/m17-hosts` rows carry a new `ip` field).
- **DMR** keeps its row; its Tune button is now Connect, like the FCS, D-STAR and XLX
  buttons. No button says Tune any more.
- **Connect warnings.** A 15 s background check (only when DVSwitch is found) of
  Analog_Bridge, STFU, YSFGateway, P25Gateway, NXDNGateway, ircDDBGateway and
  USRP2M17 in one `systemctl show` call goes out in the status reply (`svc`). Each
  tab's Connect shows red with a strike-through, and a hover note, when its service
  or Analog_Bridge isn't running. Not installed or unknown shows no warning. The
  ASL "not registered" warning moves from Tune to Connect.
- **Leaving the M17 tab runs M17's Disconnect first** (bridge-node link, placeholder
  ini, USRP2M17 restart), before anything else in the switch. Edit doesn't change the
  server's page, so M17 stays connected on Edit.

## 9.3.83 (2026-10-14)

The full-build port of Pi Zero 2 W Dashboards 9.3.74-pi02w and 9.3.75-pi02w
(reliability plan, Stages 2 and 7). The code is the same as the fork's. The
only difference is the full build's 1-second poll.

- **A systemd watchdog that checks the right things.** Before, the link-poll
  loop said "alive" at the top of each poll. A hung web server went
  unnoticed. A frozen Asterisk holding the poll on AMI could get the
  Dashboard restarted. With no ASL and no DVSwitch nothing said "alive" at
  all, so systemd restarted the Dashboard every 30 s. Now a `sd-heartbeat`
  thread says "alive" (every 10 s, `WatchdogSec=30` unchanged) only while:
  - the poll loop started a pass in the last 120 s (or isn't running), and
  - the Dashboard answered its own `GET /healthz` within 25 s (the
    `health-probe` thread asks every 10 s on 127.0.0.1).
- **`/healthz`** (new, no login): the same `{"ok":true}` as `/api/ping`.
  instmon 2.50.0 uses it after an update.
- **The poll no longer queues behind a stuck AMI command.** Its read waits at
  most 3 s for the AMI lock, then skips that poll and leaves the page state
  alone. Page commands still wait for the lock. The `asterisk -rx` fallback
  still runs outside the lock.
- The link-mode table is replaced in one step, and `USRP2M17.ini` is forced
  to disk before it replaces the old file.
- **Registration status for alerts:** after every AllStarLink registration
  check, the Dashboard writes `/run/asl_dvs/asl_reg.json` (node, state,
  since, checked_at, next_check_secs). wifimon 5.34.0 reads it for its
  "registration lost" alert. Nothing changes on the page.
- Tested: the same unit tests as the fork, run against this file (12):
  - the AMI lock wait, the fallback outside the lock, the lock released on
    errors
  - the poll loop keeps going while AMI is held
  - the heartbeat rules, with a real server and a real notify socket
  - `/healthz` public, `/api/status` not
  - the link-mode swap, the M17 file write and fsync
  - the registration file contents, mode 644, and an unwritable path
  - `ci/check_repo.py`

## 9.3.82 (2026-10-14)

The ASL tab's Tune button shows whether the node is registered with
AllStarLink, from the Pi Zero 2 W build (9.3.73-pi02w).

- New background check `asl-reg` asks Asterisk `rpt show registrations` (over
  AMI) and looks for the node set in Edit. It uses SysMon's rule:
  - a line naming the node with "unregist", "rejected", "failed", "timeout"
    or "timed out" → unregistered
  - a line naming the node with "regist" → registered
  - the node missing from the list → unregistered
  - Asterisk not answering → unknown
- `/api/status` carries the result as `asl_reg` (read from a cache).
- The Tune button next to the node number box:
  - registered or unknown: its normal teal look
  - unregistered: red border, red text with a line through "Tune", and the
    tooltip "Node N is not registered with AllStarLink". It can still be
    clicked.
- How often it checks:
  - every 30 s while the node is not registered (or the state is unknown);
    the Pi02w build uses 60 s
  - every 15 min once registered
  - again 5 s after a network change (an interface going down or up, or a
    Wi-Fi reconnect, read from `/sys/class/net/*/operstate` and
    `carrier_changes`), then every 30 s until registered
  - at once when the node number in Edit changes
- Tested:
  - Unit test with a mocked AMI: Registered, Rejected, node missing, no
    registrations, and AMI down give registered / unregistered / unregistered
    / unregistered / unknown. With a mocked clock: checks at 0, 30 and 60 s
    while unregistered, then backs off to 15 min, and a network change at
    600 s brings a check at 606 s.
  - The page in headless Chromium: registered teal `rgb(0,255,229)` with no
    line through; unregistered red `rgb(255,61,90)` with a line through and
    the tooltip; unknown teal. No script errors. `node --check` on the page
    script.

## 9.3.81 (2026-10-14)

The Phone tab carries a notice that sending music over a radio node breaks FCC
rules, from the Pi Zero 2 W build (9.3.72-pi02w).

- A boxed amber notice under the Phone tab's Hang Up / Keypad / Patch / Report
  bar:
  - music on an amateur station is prohibited by 47 CFR §97.113(a)(4), and
    that includes a phone system's hold music or a recording played into a call
  - §97.113(e) also bars retransmitting broadcast stations
  - hang up if a call goes to hold music
  - radioless nodes and phone systems with no RF link should be fine
- `BUILD_DATE` is 2026-10-14.
- Tested:
  - The page in headless Chromium: the notice shows on the Phone tab in amber
    `rgb(255,208,64)`, no script errors. `node --check` on the page script.

## 9.3.80 (2026-10-13)

Easier to read: the grey-blue text is white, successes are green and failures are
red, from the Pi Zero 2 W build (9.3.71.18-pi02w). Only text colours change.

- **Grey-blue to white `#ffffff`:**
  - `--text` (was `#d0dff0`), `--muted` (was `#4a6080`) and the Edit page's
    Back/Reload button text (was `#9ab8d0`)
  - the typed-in `#5a7898`, `#7a9ec0`, `#3a5278`, `#6f8aa8`, `#5a6b7c`,
    `#4a5a6a` and `#4a5a3a`
  - the shutdown sub-line `#c98a92`
- **Failures to bright red `--red`:** the error box, the alert bar, the shutdown
  message and a failed phone sign-in (they were pale pink or salmon), and a
  disconnected row's name (it was dark red).
- **Phone tab result line** under Apply, Activate and Revert: green when the step
  worked, red when it failed (the `phMsg` helper). It used to be grey-blue
  whatever the result.
- Toasts were already green and red. Warnings stay amber.
- The full build now uses exactly the same text colours as the Pi Zero 2 W build.
- **Tested** in headless Chromium, before and after: body text
  `rgb(255,255,255)`; the Phone result line green `rgb(0,255,176)` on success and
  red `rgb(255,61,90)` on failure; section labels white; no script errors.
  `node --check` on the page JavaScript.

## 9.3.79 (2026-10-13)

Phone audit fixes and the "Node Control" title, from the Pi Zero 2 W build
(9.3.71.17-pi02w). The same code as pi02w for these parts.

- **Edit page, network cards:** each card shows only its own hints.
  - The router hint shows only on SIP-type cards (it was on IAX2 cards too). It
    no longer tells everyone to forward ports: signing in usually keeps calls
    working, so forward UDP 5060 only if incoming calls don't arrive, and the
    audio ports only if audio is one-way.
  - A "SIP by IP address" network, which doesn't sign in, is told it needs the
    forward for incoming calls.
  - AmateurWire cards get their own Voicemail Access note instead of the Hams
    Over IP port hint.
- **Saved tones:** a favorite's saved tones (Straight to the provider and As
  sound routes) are sent if the call answers any time within the 65-second ring
  time. Before, the dashboard waited only the `*61` digit timeout plus 15 s (35 s
  by default).
- **Wording:**
  - "Dial timeout (ms)" is now "*61 digit timeout (ms)", with a tooltip. The
    setting and its saved value are unchanged.
  - Incoming-call status: an open network with trusted numbers says "trusted
    numbers only"; a PIN network with trusted numbers says "waiting for PIN
    (trusted numbers skip it)".
  - The Send keypad tones choices drop the "(v9.3.13 way)" and "(test)" tags.
- **Naming:** the page title, logo, login heading and console banner say "Node
  Control" (no "ASL-DVS"). The service description, the command-line help, the
  phone report and the config files the dashboard writes are unchanged.
- **Tested:**
  - In headless Chromium, the hints for each network type (SIP, SIP by IP, Hams
    Over IP, AmateurWire, IAX2), the label, the tone choices and the titles, with
    no script errors.
  - Saved-tones wait with a simulated clock: answered at 50 s, sent at 51 s
    (9.3.78 gave up).
  - `node --check` on the page JavaScript.

## 9.3.78 (2026-10-13)

Two layout fixes from the Pi Zero 2 W build (9.3.71.12-pi02w and 9.3.71.13-pi02w).

- **Edit page, Phone tab:** the network cards line up on tablet-width screens
  (about 560 to 1200 px).
  - Fields in a row sit on a common bottom line, so a field whose label wraps
    to two lines no longer pushes its box lower.
  - The checkbox rows have the height of a box and sit level with it.
  - The favorites rows use the same columns and gap as the field grid, with the
    clear (✕) button inside the "Then send" cell.
  - The phone layout is unchanged, and so is what is saved.
- **M17 favorites:** the module drop-down is 7.6 rem wide on the M17 grid and the
  M17 quick bar, so "All Modules" is no longer clipped to "All Modu". D-STAR and
  XLX keep the narrow box.
- Tested in headless Chromium at 390, 800 and 1200 px: the M17 drop-down is
  121.6 px (7.6 rem), and the favorites rows render with the new tone cell. No
  script errors; `node --check` on the page JavaScript.

## 9.3.77 (2026-10-12)

The USRP2M17 quick-link button is now an **InstMon** button. The same change is in the Pi Zero 2 W build (9.3.71.16-pi02w).

- The right-hand quick links are now InstMon, WiFiMon and SysMon. InstMon has
  the same look as the other quick-link buttons and opens instmon
  (`http://<host>:8990/`) in a new tab.
- The M17 tab is unchanged.
- File: `nodecontrol_v9_3_77_20261012.py`.

## 9.3.76 (2026-10-12)

The Dashboard is now named **nodecontrol**. The same change is in the Pi Zero 2 W build (9.3.71.15-pi02w).
Needs instmon 2.43.0 or later to show it under the new name.

- File: `nodecontrol_v9_3_76_20261012.py` (was `asl_dvs_dashboard…`).
- Service: `nodecontrol.service` (was `asl_dvs_dashboard.service`). `--install`
  stops, disables and removes the old unit before it starts the new one, so
  port 8989 is never held twice.
- Program: `/usr/local/bin/nodecontrol.py`, a link into
  `/usr/local/lib/asl_dvs/nodecontrol/`. `/usr/local/bin/asl_dvs_dashboard.py`
  stays as a second link to the same file, for older instmon and uninstaller
  versions. The old copies in `/usr/local/lib/asl_dvs/dashboard/` and directly
  in `/usr/local/lib/asl_dvs/` are removed; other tools' folders are not touched.
- `--uninstall` removes both units, both links, the lib file and the empty
  folders.
- Unchanged: `/etc/asl_dvs/asl_dvs.conf`, `phone.json`, the login, port 8989, and
  the `asl_dvs_dashboard` markers on the Phone tab's Asterisk files (existing
  nodes' dialplans carry them, and the Dashboard finds its own blocks by them).
- Tested with mocks against a temporary root: a fresh node, a node on the old
  service with the file in the old flat folder or in `dashboard/`, the new
  layout, installing through either link, and uninstall with a stray old unit;
  another tool's folder survives each time.

## 9.3.75 (2026-10-12)

Standard install layout (same as instmon 2.40.0, wifimon 5.29, 44helper 0.0.180
and SysMon). The same change is in the Pi Zero 2 W build (9.3.71.14-pi02w).

- `--install` copies the file to `/usr/local/lib/asl_dvs/dashboard/` (it used to
  sit directly in `/usr/local/lib/asl_dvs/`, which now holds one folder per tool)
  and points `/usr/local/bin/asl_dvs_dashboard.py` at it. The link is swapped in
  with one rename, so the path is never missing. Any other version in the new
  folder is removed, and so are the old `asl_dvs_dashboard*.py` files (and their
  compiled copies) directly in `/usr/local/lib/asl_dvs/`. The other tools'
  folders there are not touched. Running `--install` through the link changes
  nothing.
- Unit: adds `NotifyAccess=main`, the same as SysMon and instmon. Otherwise
  unchanged.
- `--uninstall` also removes the empty lib folder, and `/usr/local/lib/asl_dvs/`
  if nothing else is left in it.
- Tested with mocks against a temporary root: a fresh install, an install over
  the old flat layout (with another tool's folder next to it) and over the new
  layout, reinstall through the link, and uninstall.

## 9.3.74 (2026-10-11)

- M17: USRP2M17 now listens on UDP 17010 for reflector traffic (`LocalPort` in
  `[M17 Network]` of `USRP2M17.ini`), was 32010. Same fix as Dashboard Pi02w
  9.3.71.11: MMDVM_Bridge's stock `[P25 Network]` also listens on 32010, so both
  programs could hold the port at once and reflector packets could reach
  MMDVM_Bridge instead of USRP2M17. The new port is written the next time the
  dashboard connects or disconnects an M17 reflector. Reflectors answer the port
  USRP2M17 sends from, so nothing else needs to change.
- Tested: the `USRP2M17.ini` text the dashboard writes now has `LocalPort=17010`.

## 9.3.73 (2026-10-06)

Phone tab brought level with the Pi Zero 2 W build (Dashboard Pi02w 9.3.71.3 to
9.3.71.10). The phone code is now the same in both builds; see
`changelogs/asl_dvs_dashboard_pi02w.md` for each step in detail.

- Simplex and hang time always use the defaults. The Edit page's Simplex box, its
  VOX/delay fields and Hang time are gone. Phone nodes always get `duplex = 1` and
  the default VOX lines (`voxtimeout = 10000`, `voxrecover = 2000`,
  `simplexpatchdelay = 25`, `simplexphonedelay = 25`).
- The five programmable tone buttons and radio codes *983-*987 are gone; *980 (*),
  *981 (#) and *982 (*99) stay. The keypad pop-up is the keys, tones sent and the
  call check; "Send keypad tones" moved to the Edit page.
- Keypad tones on every SIP network go as tone packets (RFC 2833); the Tone mode
  picker is gone.
- The Hams Over IP AllStar Link card and everything behind it (incoming IAX2
  account, `[dvs-hoiplink]` dialplan, dial-string button, Phone tab caller row) are
  removed.
- Sign-in is always "Picked network only"; the Sign in picker and each network's
  register box are gone.
- New "Listen only" box: phone nodes link to the radio node as monitor links
  (`ilink 2`), so nothing from the radio goes into calls. The link watchdog relinks
  in the right mode.
- The favorite in use lights up on the Phone tab, for calls you dial and incoming
  calls from a favorite's number; Test call and Voicemail rows too.
- Calls dialed from the dashboard use AMI `Originate` into `rpt(<node>,Pv)` instead of
  autopatch, so a simplex radio keys only while the far end talks (no dead key).
- `*61` from the radio hands the number to the dashboard through a new
  `dvs-radio-<network>` context and `/var/lib/asterisk/dvs_phone_dialreq`, so
  radio-dialed calls work the same way. `app_system.so` joins the phone modules.
- `*65` runs the hang-up script like `*62`; Hang up also cancels a radio dial still
  collecting digits. New "How calls from the radio work (show/hide)" note on the Edit
  page.
- The start-up refresh rewrites the phone parts of `rpt.conf`, the dialplan, the SIP
  and IAX2 files and the scripts on the first start of this build.

## 9.3.72 (2026-10-06)

- No code change from 9.3.71. Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### asl_dvs_dashboard_v9_3_73_20261006.py (header comments, as of 9.3.71)

```text
ASL-DVS Node Control  —  asl_dvs_dashboard.py  —  v9.3.72  —  2026-10-06
KD8PGK / Claude AI (Anthropic)  —  CC BY-NC 4.0
```

### asl_dvs_dashboard_v8_0_3_20260822.py (older copy kept in the repo, stripped in place)

```text
ASL-DVS Node Control  —  asl_dvs_dashboard.py  —  v8.0.3  —  2026-08-22
KD8PGK / Claude AI (Anthropic)  —  CC BY-NC 4.0

v8.0.3: startup() no longer forces an ASL disconnect-all or an idle-mode
DVS retune on every dashboard process restart -- only on a genuine fresh
system boot (detected via /proc/sys/kernel/random/boot_id + a /run
marker, see _is_fresh_boot()). This was previously running unconditionally
on EVERY restart of asl_dvs_dashboard.service: the external watchdog's
restart, systemd's own Restart=always/WatchdogSec=30, and manual
`systemctl restart` all funneled through the same code path and would
hard-drop live ASL links (and blip-retune live DVS links) even though
Asterisk/Analog_Bridge themselves never went down -- only this process did.
```
