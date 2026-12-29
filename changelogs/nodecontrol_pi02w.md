# Dashboard, Pi Zero 2 W build changelog

Current file: `nodecontrol_pi02w_v9_3_136_20261229.py`. Before 9.3.76 / 9.3.71.15-pi02w the file was `asl_dvs_dashboard[_pi02w]_v….py` and this log was `asl_dvs_dashboard[_pi02w].md`. Newest entries first.

## 9.3.136-pi02w (2026-12-29)

**Faster replies.** Every request the page makes on an open connection was answered about 44 ms late.

- **The cause:** a reply goes out in two pieces, the headers and then the content. The system held the second piece back until the browser had confirmed the first, which takes about 44 ms. The server now sends both at once (`disable_nagle_algorithm`), as Node Talker, Node Recorder and Node Monitor already do.
- Measured on a test machine: `/api/config` went from 44 ms to 0.2 ms.
- **Login:** the cursor goes to the password box whenever the login screen shows (shared `login_focus_inject`).
- Tests: `ci/test_servers.py` now fails for any tool whose replies all wait on an open connection.
- Not yet tried on a real node. The full build is unchanged.

## 9.3.135-pi02w (2026-12-23)

- **New phone network type: FreeSTAR Everywhere** (Edit page, Phone, under AmateurWire). The card asks for the extension, server, port, SIP username, authentication ID and password. FreeSTAR publishes no server or port that could be checked, so none is filled in: take them from your extension ticket. No voicemail boxes. The extension is the username, authentication ID and caller ID unless you type others.
- **Picking a ham phone service now sets Dialing to Extensions.** Choosing Hams Over IP, AmateurWire or the new type left Dialing on Phone numbers (and Hams Over IP got no test number), because the page recorded the new type before comparing it with the old one.
- Not tried against the live service (no account). New test `ci/test_nodecontrol_fstar.py`. The full build is unchanged.

## 9.3.134-pi02w (2026-12-18)

- **Saving a favorite from the connect bar keeps the talkgroup's name on more tabs.** ASL, EchoLink, YSF, FCS, STFU, M17 and BrandMeister DMR already saved a name with the number. Now:
  - **P25 and NXDN** take the name from the comment line above each talkgroup in the hosts file (`# 10100 World Wide`), as DVSwitch's own lists do. They used to save the talkgroup and its server address. With no comment, the address is kept.
  - **DMR on TGIF** takes the name from DVSwitch's `TGList_TGIF.txt` (or `/tmp/TGIF_node_list.txt`). It used to save `TG 31665`.
  - D-STAR and XLX reflectors keep saving the reflector and module (`REF001 Mod-C`), because the node's reflector lists carry no names. Other DMR networks keep `TG n`.
  New test `ci/test_nodecontrol_favnames.py` covers both builds.

## 9.3.133-pi02w (2026-12-18)

- **The M17 callsign now stays after a restart.** Node Controller rewrites `/opt/USRP2M17/USRP2M17.ini` at boot (the boot disconnect-all on the M17 page) and on every M17 connect and disconnect, and it wrote the callsign it found in the DVSwitch/MMDVM files (or an empty one), so a callsign set in SysMon's M17 tab was lost at the next restart. It now keeps the `Callsign=` already in `USRP2M17.ini` when it is a real one (letters, digits, `/ - .` and a space, 3 to 9 characters, not `N0CALL`, `NOCALL` or `MYCALL`), the way Node Talker does; otherwise it uses the callsign saved on the Edit page, then the one found in the DVSwitch/MMDVM files. An empty Edit-page callsign no longer blanks the found one. New test `ci/test_nodecontrol_m17call.py` (it covers both builds; the full build has the same fix in 9.3.131).

## 9.3.132-pi02w (2026-12-17)

- **DMR tunes from Last Heard and Node Talker now land on a new network.** A local tool's DMR tune (`dvs-tune`, mode DMR) switched the server and sent the talkgroup in the same instant, before the node had logged in to the new network, so the network connected but the talkgroup was lost. After a real server switch (or a network joined for one tune) the local API now waits for the same "server ready" check the DMR tab's own page uses (`action_dmr_server_ready`, up to 20 s, checked each second), then tunes the talkgroup; if the network is not confirmed in 20 s it tunes anyway, as the page lets you. A tune on the network already in use is sent at once, as before. New test `ci/test_nodecontrol_dmrtune.py` covers both builds.

## 9.3.131-pi02w (2026-12-14)

The AllStarLink App Authentication warning, and popups kept on screen. This is a release: a new route and page logic.

- **App Authentication notice** at the top of every page, shown only when the node still needs the AppAuth update (the same check as SysMon pi02w 6.13.109, shared `appauth_state`: it only reads `extensions.conf`, with no command and no network). It gives the days left until the next date (2027-06-03, old web-phone apps stop working; 2027-12-06, nodes without AppAuth stop accepting apps) and links to 44helper's **Update** tab, App Authentication card. **Hide** puts it away for 24 hours in this browser. It is checked at start and every 30 minutes.
- **New route** `GET /api/appauth` (login required): `{"state": "old"|"ready"|"none", "deadlines": [...]}`.
- **Popups stay on screen** (the owner's rule): the confirm, error, working, Wi-Fi shutdown, phone dialog, keypad and report boxes are kept 8 px inside the window, shrink to fit a narrow window and scroll when too tall. The toast stack keeps the same 8 px margin.

## 9.3.130-pi02w (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed, and page logic.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once. Through a proxy, only the https cookie is written.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.
- **Page:** on load, only a 401 shows the login screen. When the node is busy or does not answer, the page says so and asks again up to five times before showing the login. After a good password the page checks that the login holds before it starts; if it does not, it says so instead of looping back to the login screen.

## 9.3.129-pi02w (2026-12-11)

Old copies retired (phase 4). This is a release: files the tool used to keep for old versions are no longer written or read.

- **Old copies retired.** The one-time copy of `/etc/dvswitch/dvswitch.conf` to `/etc/asl_dvs/asl_dvs.conf` at start is gone, and Node Talker's port is read from `nodetalker.conf` only (no longer from `nodelisten.conf`). The old `; nodelisten:` notes in `rpt.conf` are still recognized.

## 9.3.128-pi02w (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/nodecontrol.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- Uses the ports registry (shared `tool_ports`): the Node Mon, InstMon and WiFiMon quick links, the SysMon link (and its http or https) and Node Talker's port follow the registry, with today's fixed numbers when a tool has no entry. New `/api/tools` (login required) gives the page the ports and schemes.

## 9.3.127-pi02w (2026-12-11)

Shared node certificate. This is a release: which certificate the tool serves changed.

- **One HTTPS certificate for the whole node.** With HTTPS on, Node Controller now serves the node's shared certificate in `/etc/asl_dvs/tls/node/` (shared `tls_node_dir`, `shared/confio.py`). The first tool to start makes that folder: it takes Node Talker's certificate if there is one (Node Talker Mobile already trusts it), else this tool's own, else makes a new one. A browser then accepts one certificate for every tool on the node. If the folder cannot be made, the tool's own certificate in `nodecontrol_tls/` is used as before; it is never removed, so an older version still finds it. `ASL_DVS_NODE_TLS` sets another folder.

## 9.3.126-pi02w (2026-12-01)

Shared login sessions. This is a release: the session code changed.

- **The shared session code.** Logins, session checks, sign-out and the failed-login wait now go through the shared `auth_*` functions in `shared/confio.py`, the same code Node Talker and Node Monitor use for `/run/asl_dvs/auth_session.json`. The old local copies (`_shared_auth_mutate`, `_sess_load`, `_sess_save`, `_lock_wait_for`) are gone. The file's layout, the cookie, the 5 s doubling to 300 s wait and the session tiers are unchanged, so nodes running older versions still read the same file.
- **A session store that cannot be written** (for example `/run/asl_dvs` not writable) now keeps sessions in memory for this tool and logs it once. Before, every check started from an empty store, so no login could last.
- The extra in-process lock is gone: each call opens its own handle on the file and `flock` already makes them wait for each other.

## 9.3.125-pi02w (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 9.3.124-pi02w (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc` and `_read_wifimon_shutdown_state` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 9.3.123-pi02w (2026-11-26)

Last Heard links name their network. This is a release: the Last Heard link carries a new part after `#`.

- **Named Last Heard.** Each Last Heard link now ends in a `#nc-name=` part that names the network: the DMR server's name for a DMR server, or the mode (ASL, STFU, FCS, YSF, D-STAR, XLX, P25, NXDN, M17). Browsers never send the part after `#` to the server, so the page a Last Heard opens is the same. Node Controller Desktop uses it to name the Last Heard panel.
- **Grid rows** (DMR servers and talkgroups) carry the name in `data-name` on their LH button. Reflector rows do not yet; the desktop names those from the address it knows, or by host.
- Nothing else changes.

## 9.3.122-pi02w (2026-11-23)

The AllStarLink registration check uses the shared reader. This is a release: the verdict changed.

- **Shared reader.** `reg_nodes` and `reg_verdict` (`shared/confio.py`, the code Node Talker and SysMon use) replace `reg_parse`. Every node listed by `rpt show registrations` counts: one that is rejected, timed out or unregistered makes the verdict "not registered", and so does this node missing from the list. A port in the host column is not read as a node number, "Request Sent" and "Auth. Sent" are "not known yet", and "No Authentication" is "not registered".
- The full build keeps `reg_parse` until it is asked for.
- Nothing else changes.

## 9.3.121-pi02w (2026-11-23)

Faster page. This is a release: replies carry a new header and the page logic changed.

- **The page does not mistake a busy node for a slow network.** Every GET reply carries `X-Work-Ms`, the server's own time. The page subtracts it before the slow-link logic judges the link.
- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304 to a matching `If-None-Match`, so a reload does not download it again. JSON replies and the status tag are unchanged.
- Shared code: `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`.
- Nothing else changes.

## 9.3.120-pi02w (2026-11-22)

Quick links to tools that serve TLS open **https**. This is a release: the address a link opens changed.

- **Listen** (Node Talker) and **SysMon** open `https://<host>:<port>/`, and Cockpit joins Node Mon on https. A tool whose HTTPS is turned off in its own Setup needs its link opened by hand over http.
- InstMon, WiFiMon and DVSwitch stay on http (they have no TLS, or sit on port 80).
- Nothing else changes.

## 9.3.119-pi02w (2026-11-21)

The Node Mon quick link opens **https**, because Node Monitor serves TLS only from 0.7.0. This is a release: the link's address changed.

- **Node Mon** opens `https://<host>:7777/`. The other quick links are unchanged.
- Node Monitor's certificate is self-signed unless the node has a CA-signed one, so the browser shows a warning the first time.

## 9.3.118.1-pi02w (2026-11-16)

The Node Monitor quick-link button reads **Node Mon** instead of Nodemon. This is a cosmetic build: the button's text changed and nothing else, so the file name stays and it does not go to stable on its own.

- The button still opens Node Monitor on port 7777, in the same place. Node Monitor's own title stays "Node Monitor".
- Nothing else changes.

## 9.3.118-pi02w (2026-11-16)

The Allmon3 quick-link button at the top left of the page is replaced by **Nodemon**, which opens Node Monitor (port 7777). This is a release: the page's link table changed.

- **Nodemon** is the first button of the left group and opens `http://<this node>:7777/`, like Cockpit, which is a fixed button too. It does not check whether Node Monitor is running first.
- **Allmon3** is no longer offered in the button groups. The DVSwitch and Cockpit buttons are unchanged.
- This is the Pi Zero 2 W build. The full build got the same change in 9.3.113.
- Nothing else changes.

## 9.3.117-pi02w (2026-11-13)

Node Controller is served over HTTPS, the way Node Talker is. This is a release: the server and the Edit page changed.

- **HTTPS is on by default.** Node Controller makes a self-signed certificate on first start (kept in `/etc/asl_dvs/nodecontrol_tls`, valid 10 years, for this node's name and addresses). The browser shows a certificate warning once.
- **One port.** An `http://` address on the same port is sent on to `https://`, so old bookmarks keep working. Plain HTTP from the Pi itself (the event script Asterisk runs, the health check, other tools on this node) is answered as before.
- **Edit tab: "Use https (restart to apply)".** Untick it to go back to plain HTTP. The setting is `https=true` or `https=false` in the `[CONFIG]` part of `/etc/asl_dvs/asl_dvs.conf`; when it is missing, https is on.
- **If the certificate cannot be made or loaded** (for example openssl is missing) Node Controller serves plain HTTP and the login page says so.
- **Safer cookie.** Over https (or behind an https tunnel) the login cookie is Secure and named with `__Host-` in front.
- **A refused request no longer drops the connection.** When Node Controller answered a POST without reading its body (not logged in, locked out), the unread bytes made the closing connection reset on https. It now reads the rest of a small body before it closes.
- **Common code.** The HTTPS handling is the `tls_*` code in `shared/confio.py`.

## 9.3.116-pi02w (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as the other tools). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use (before, its life was fixed at the login).
- **Any Log Out ends every session**, on Node Controller and SysMon alike (they share one login).
- **A root password change ends every session.**
- **Only a hash of each session's key is kept** in `/run/asl_dvs/auth_session.json` (at most 50 sessions).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s (before, a flat 15 minutes after 5 mistakes in 5 minutes); a login that works clears it. The lock is shared by Node Controller and SysMon.
- **Mixed versions keep working.** The shared file keeps its three old parts (`sessions` with a number for every entry, `failures`, `locked`) and adds `meta` and `lock`. A session written by an older build is accepted once and moved to a hashed entry; a lock written by an older build is honoured; an older build does not recognise a session issued by this one, so on a mixed node each page asks for the password once.
- **Names kept** for SysMon's Security tab: `_SESSION_COOKIE_NAME`, `_require_auth` and `/api/login`.
- **Nothing else changes.** Same password, same login request.

## 9.3.115-pi02w (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 9.3.114-pi02w (2026-11-13)

Node Controller hands its service lights to Node Talker, and its registration check no longer takes a half-finished sign-in for a registered one. This is a release: the server writes a new file and judges one thing differently.

- **New file `/run/asl_dvs/services.json`, written every 15 s.** It holds the five services Node Talker's Services card shows (Asterisk, Analog Bridge, MMDVM Bridge, STFU, USRP2M17: light, one line of text, installed, restartable) and the AllStarLink registration (registered, not registered, not known, private node, no node number). It is written whole and readable by everyone, next to `asl_reg.json`. Node Talker 0.10.44 reads it while it is fresh; an older Node Talker ignores it. Nothing on the Dashboard page changes.
- **The registration check reads the State column.** The old check called any line of `rpt show registrations` that contained "regist" registered, and the host name `register.allstarlink.org` is on every line, so "Request Sent" and "Auth. Sent" counted as registered. Now only a State of "Registered" does; "Request Sent" and "Auth. Sent" are not known yet, and "Unregistered", "Rejected", "Timeout", "No Authentication" and similar are not registered. The Dashboard's own registration indicator uses the same check.
- **`asl_reg.json` gets a `changed` mark inside Node Controller** so the time shown as "since" is the time the state changed, not the time Node Controller started. The file's own fields are as before.
- The shared code (`svc_table`, `svc_uptime_text`, `svc_unit_info`, `svc_classify`, `svc_rows`, `reg_parse`, `svc_reg_state`) is copied unchanged from `shared/confio.py`, the same text Node Talker 0.10.44 carries.
- Not changed: the full build (`nodecontrol_v9_3_108_20261111.py`) keeps the old registration check and writes no `services.json`. Node Talker's own checks cover a node that runs it.
- Tests: new `ci/test_nodecontrol_services.py` (11 tests: the shape of the file, its permissions, the capital-A Analog Bridge unit, registration for a private node, no node, Asterisk down, the "since" rule, the half-finished sign-in, and that Node Talker accepts what this writes).

## 9.3.113-pi02w (2026-11-12)

Slow link for the Dashboard, the same idea as instmon 2.95.0: less traffic on the node's Wi-Fi, which also carries the IAX links and the phone's audio. This is a release: server and page behaviour changed. Not yet measured on a node.

- **Slow link switch (Auto, On, Off)** next to the theme switch. Auto times the status poll; when it takes longer than about 0.4 s the page polls less often (up to 8 times slower) and goes back to normal when the line recovers. On is always slow (at least 6 times), Off is always normal. A page nobody has touched for two minutes polls half as often again while the line is slow.
- **The choice is shared with the other tools.** It is kept in the cookie `asl_slow` (`on` or `off`; no cookie means Auto), `Path=/`, `SameSite=Strict`, one year. A cookie is shared by every port on the same address, so the choice made here (or in instmon 2.106.0) applies to every tool that reads it. A node whose instmon is older still works: this page has its own switch and instmon simply does not write the cookie.
- **A hidden tab does not poll.** The status, key-up and recording polls skip their turn while the tab is hidden and run at once when it is shown again.
- **Slower polls on a slow link.** Status every 5 s (was 5 s), key-up every 1 s, recording every 3 s, each multiplied by the slow factor. The key-up indicator is never slowed by more than 4 times, and not at all while the node is keyed or a change is being made, so a call is not shown late.
- **Unchanged replies cost almost nothing.** `/api/keyed` and `/api/recording` carry an ETag (as `/api/status` already did) and answer 304 when nothing changed. The page reuses its last reply on a 304, so a tab change still repaints. `Cache-Control: no-store` is unchanged.
- **One connection for many polls.** The server speaks HTTP/1.1 keep-alive for GET replies that have a length (and 204/304). Any reply to a POST, any reply with no length, and every reply to an address that already holds more than half of the per-address connection cap (8 of 16) still closes the connection, so uploads, a tunnel with many browsers behind one address, and the connection caps behave as before.
- **A light page on a slow link.** With the cookie set to `on`, or a browser that sends `Save-Data: on`, the page is sent without the embedded fonts (text uses the system font), about a quarter smaller on the wire. The page is otherwise the same.
- Tests: new `ci/test_nodecontrol_slowlink.py` (keep-alive kept and closed, the per-address guard, ETag and 304 for both polls, a changed reply, a login-less 304 refused, the light page and its look-alike cookies, the poll rules in the page, and the shared helper run in Node: cookie, factor, cap, recovery, hidden tab, idle).
- Nothing changed in the full build; this is a pi02w release only. The Slow link switch needs no other tool.
- Common tool changed: instmon 2.106.0 writes the same cookie.

## 9.3.112-pi02w (2026-11-11)

- **Node Talker can read the bridge's verdict.** The `dvs-status` answer of the local API, which Node Talker already asks for, now also carries `state` (pending, confirmed, unconfirmed or sent for the tuned talkgroup) and `m17_state` (the same for M17). Node Talker 0.10.36 and later uses them to mark a talkgroup the bridge does not confirm. An older Node Talker ignores the new fields.
- Nothing else is changed.
- Same change as the full build's 9.3.108.
- This is a release, not a cosmetic build.

## 9.3.111-pi02w (2026-11-10)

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
- Same changes as the full build's 9.3.107.
- This is a release, not a cosmetic build.

## 9.3.110-pi02w (2026-11-10)

Second of three releases from the audit of tuning, disconnecting and the indicator under the title. This one makes the ASL and Echo tabs show the real link.

- **A connect is checked before it is shown.** An ASL or EchoLink connect used to be stored and shown as connected whether or not the node linked. The Dashboard now watches Asterisk's link list for up to 10 seconds after the connect. If the node does not appear, or appears and goes away, the connect fails with "did not link" and nothing is stored. If the node is still connecting after 10 seconds, the message says so and the indicator shows the node only once it links. If Asterisk does not answer at all, the connect is sent unchecked, as before, and the message says it could not be checked.
- **A link that drops is cleared.** When the node you connected is missing from the link list for two polls in a row, the stored node is cleared and the status line says the link ended.
- **The indicator shows the real link on ASL and Echo.** The ASL indicator shows the node you connected only while it is in the link list; otherwise it shows another linked node, or nothing. A node that is still connecting is not shown as linked. The Echo indicator and the Echo favorites highlight now come from the link list too (they showed the last node asked for, linked or not).
- **One missed Asterisk poll no longer blanks the indicator.** A single poll that got no answer was stored as "nothing linked, not keyed". The last good reading is now kept until three polls in a row fail. After that the ASL and Echo indicators show "ASL ?" or "ECHO ?" (link state unknown) instead of looking idle.
- **Echo Disconnect drops every link**, as ASL Disconnect does since the last release. Node Talker's transmit node is kept, and a disconnect of one node asked for by Node Talker still drops only that node.
- **Disconnects and tab changes clear the shown link at once**, without waiting for the next poll.
- `/api/status` and `/api/keyed` carry `link_known`; `/api/keyed` carries `echo_node`.
- More cases in `ci/test_nodecontrol_links.py`.
- Same changes as the full build's 9.3.106.
- This is a release, not a cosmetic build.

## 9.3.109-pi02w (2026-11-10)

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
- Same changes as the full build's 9.3.105.
- This is a release, not a cosmetic build.

## 9.3.108-pi02w (2026-11-08)

- **Questions instead of locks for tunes and restarts.** Node Recorder 0.9.0 and later tell the Dashboard what is recording, which bridge a recording holds and when the next digital window starts. The Dashboard now asks before it does something that would cut a recording short:
  - **Tuning a bridge.** Tuning DMR, D-STAR, YSF, P25, NXDN or STFU (or switching to those tabs, or a DMR network) while a scheduled recording holds the digital bridge, or M17 while one holds the M17 bridge, shows a box naming the recording and when it ends, with **Cancel** and **Tune anyway**. Tune anyway stops that recording; what was recorded so far is kept.
  - **Reboot, shutdown and Asterisk restarts.** With any recording running, Reboot, Shutdown and a Phone apply, activate or revert that restarts Asterisk show a box saying the recording will be cut short and saved as a partial file, with **Cancel** and **Go ahead**. These were locked behind the Override before.
- **Radio use is not locked by recordings on private nodes.** Links on the main node are locked only when Node Recorder reports the main node busy (Record now, or a scheduled recording on the main node), as before. A recording on a private node leaves ASL links and the other controls free.
- **Bar at the top.** While a recording runs on a private node the bar says what is recording and, if it holds a bridge, that tuning that bridge stops it. Up to 30 minutes before a digital recording starts it says when, so a tune just before it can be avoided.
- **Phone node numbers use the shared rpt.conf number search.** Which numbers rpt.conf already has, and the next free phone node counting up from the Phone Bridge and wrapping at 1999, now come from `rpt_scan` and `rpt_next_free` in `shared/confio.py`, the same code Node Recorder, 44helper and the full build use. The numbers it hands out are the same as before. Slightly stricter: a section written with spaces inside the brackets, such as `[ 1777 ]`, now counts as a number in use.
- Compatible with older Node Recorder versions: without the new fields the Dashboard behaves as in 9.3.107-pi02w, apart from Reboot and Shutdown now asking instead of being locked.
- Same changes as the full build's 9.3.103 and 9.3.104, made here because the Pi Zero 2 W build was named.
- This is a release, not a cosmetic build.

## 9.3.107-pi02w (2026-11-02)

- **Links and settings are locked while Node Recorder is recording, with an Override.** The Dashboard asks Node Recorder (`http://127.0.0.1:8995/api/recorder/status`, answered only on this Pi) whether a recording is in progress, every 3 s from the page and before it acts. While one is, connecting, disconnecting and tuning (ASL, EchoLink, D-STAR, XLX, M17, DMR networks and the other digital modes, Disconnect All), the tab switch that retunes, saving the node, mode and phone settings (Save, Save all, the DMR and XLX and M17 lists), the phone patch settings and calls, Reboot and Shutdown are refused with a message that names the recording and when it ends. Saving a favorite, hanging up a call and the CPU-weight calls stay open. If Node Recorder is not installed or not answering, nothing is locked.
- **The popup.** When you use a locked control, a box names the recording (how long it has run and when it ends) and offers **OK** or **Override…**. A bar at the top of the page shows "Recording in progress" while one runs.
- **Override needs a second confirmation** ("Override the recording lock?"). It lets changes through while the recording keeps running, and it can spoil the recording. It is held in memory only, belongs to that one recording, and clears when the recording ends or another one starts, or when the Dashboard restarts. The page then repeats the action you asked for. Starting the override, each action it lets through, and its end are written to a short in-memory list (the last 50) that is not written to disk or the system log; `GET /api/recording` returns it. New: `GET /api/recording` and the `recording-override` action.
- **Pi Zero 2 W build only.** The full build is not changed.
- This is a release, not a cosmetic build.

## 9.3.106-pi02w (2026-11-01)

- **The service block has a timestamp.** `/api/status` now carries `svc_at`, the time the services were last checked (every 15 seconds). The status response is refreshed on each check, so the time stays current when no service changes.

## 9.3.105-pi02w (2026-11-01)

- **The service states show on every node.** The services block on the status (analog bridge, STFU, YSF, P25, NXDN, IRCDDB and M17) was checked only when DVSwitch was found. On a node without DVSwitch it stayed `unknown`, even while a service ran. It is checked on every node now; a service that is not installed reads `none`.

## 9.3.104-pi02w (2026-10-30)

- **Two local API actions for the phone.** Node Talker can read the phone's state and send phone tones through Node Controller, on localhost with the key in `/etc/asl_dvs/local_api.key`, like the other actions:
  - `phone-status`: `{state, net, type, type_label, node}`. The state is the phone call state (`idle`, `dialing`, `incoming` or `in_call`), `net` and `type` name the phone network in use, `type_label` is its readable label, and `node` is the live node number for it.
  - `phone-tones {tones}`: sends the tones through the same code as the Phone tab, and returns its result.

## 9.3.103-pi02w (2026-10-29)

- **The Phone tab keeps Allmon3 in step.** Saving or switching on the phone adds each phone network's private node to `/etc/allmon3/allmon3.ini`; a phone network that is gone, or switching the phone off, removes its node there. Allmon3 is not restarted: the result says to restart it. The Allmon3 update is the shared `allmon3_sync` in `shared/confio.py`, kept identical in 44helper, both Dashboard builds and Node Talker and checked by the repo check. It only adds a section that is missing, copying `host`, `port`, `user` and `pass` from this node's public node section, and only removes the section of a node this tool removed. The public node's section is never changed. With no allmon3.ini, or no public node section to copy from, Allmon3 is left alone and the result says so.

## 9.3.102-pi02w (2026-10-29)

- **Event address through a tunnel needs the login.** `/api/event` (Asterisk's hook that makes the Dashboard re-read its link status) was answered without a login for any request from 127.0.0.1. A Cloudflare Tunnel delivers its traffic from 127.0.0.1 too, so with the Dashboard published through it anyone on the internet could call it. The exemption now applies only when the request carries no proxy or tunnel headers (Cf-Connecting-Ip, X-Forwarded-For and the like). Asterisk's own hook on the node works as before.

## 9.3.101-pi02w (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the Edit tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 9.3.100-pi02w (2026-10-28)

- **The built-in font loads.** The page's Content-Security-Policy now allows the font built into the page (`font-src 'self' data:`). Without it the browser blocked Readex Pro and showed the fallback font, so the Node Control look was not applied. Nothing else changes.

## 9.3.99-pi02w (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that the Dashboard's port (8989, or the port in asl_dvs.conf) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 9.3.98-pi02w (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.
- **Asterisk files keep their owner and mode.** The phone setup's edits to `rpt.conf`, `pjsip.conf`, `extensions.conf`, `modules.conf` and `iax.conf` used to leave them mode 0600, owned by root. `USRP2M17.ini` is written the same safe way.

## 9.3.97-pi02w (2026-10-27)

- **Fix: the M17 network config keeps the node's callsign.** The 9.3.96 build wrote KD8PGK into the M17 network's Callsign line for every node. It writes the node's own callsign again, as before. Only the splash shows KD8PGK.

## 9.3.96-pi02w (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK Node Controller" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 9.3.95-pi02w (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK Node Controller" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 9.3.94.2-pi02w (2026-10-27)

- **Header and page names.** The logo, the login card and the page title read "Node Controller". Cosmetic only; no change in behaviour.

## 9.3.94.1-pi02w (2026-10-27)

- **Readex Pro for the page text.** Text on the page is now set in Readex Pro, a Latin subset built into the page, so no internet is needed. Monospace is kept only for log, config and code boxes. Font and sizes only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 9.3.94-pi02w (2026-10-20)

Node Talker (the new name of Node Listen) can now tune every digital mode
through Node Controller, so on a node that runs both, ASL, DVSwitch and M17
all go through Node Controller.

- **New local API actions** (localhost only, with the key in
  `/etc/asl_dvs/local_api.key`, like `connect` and `m17-connect`):
  - `dvs-tune {mode, tg, name, net, once}`: DMR, STFU, YSF, P25, NXDN and
    D-STAR. It goes through the same code as the tabs, so the tab switch,
    link drops, gateways and settle times are unchanged.
    - DMR switches to the DMR tab, then joins the network: the DMR server
      with the same address, or else the same name, through the normal
      server switch.
    - When Node Controller has no such network, the answer starts with
      `dmr-network-missing`. With `once`, it joins `password@address:port`
      for this tune only and saves nothing.
    - D-STAR takes Node Controller's tune string (`REF001CL`).
    - STFU is refused when STFU isn't running.
  - `dvs-disconnect`: tunes `disconnect` on the open digital tab; D-STAR
    unlinks first.
  - `dvs-status`: the open tab, the tuned TG or reflector, and the active DMR
    server and its address.
  - `dmr-server-add {net}`: adds a DMR network to `[DMR_SERVERS]` through
    the same save as the DMR server editor (with a backup). Refused for a
    duplicate name, a missing password, or more than 20 networks.
  - DMR passwords are never logged and are hidden in errors.
- **Node Talker under either name.**
  - The port is read from `nodetalker.conf`, then `nodelisten.conf`.
  - The transmit node is recognised by either `rpt.conf` marker
    (`; nodelisten: transmit node` or `; nodetalker: transmit node`).
  - The Listen link and the log lines say Node Talker.

## 9.3.93-pi02w (2026-10-19)

- **The Dashboard follows changes made from Node Listen.** When Node Listen
  connects a favorite or an M17 reflector, the Dashboard page now switches to
  that mode's tab and shows the favorite on its next refresh. Before, the
  page kept being told nothing had changed ("not modified") until some other
  event happened, so it went on showing the old mode. Any change to the
  dashboard's state now refreshes the page; a refresh with nothing changed
  costs the same as before.

## 9.3.92-pi02w (2026-10-19)

- **M17 for Node Listen.** The local API that Node Listen uses (0.4.10 or
  later) can now connect an M17 reflector: it tunes the M17 bridge
  (USRP2M17) to the reflector and module and links the M17 bridge node, just
  like Connect on the M17 tab. The reflector is looked up in the M17
  reflector list, or in the M17 favorites when the list doesn't have it.
  Node Listen can also ask which M17 reflector is connected and disconnect
  it. Nothing changes on the Dashboard page.

## 9.3.91-pi02w (2026-10-19)

- **Code cleanup, no change in behaviour.** The M17 and XLX host-list readers
  share one text helper instead of two identical copies, and an unused
  `__pycache__` helper is gone.

## 9.3.90-pi02w (2026-10-19)

- **Listen** keeps its green look but drops the speaker icon. Like SysMon's
  button it is greyed out (instead of hidden) when Node Listen isn't running.
- **Listen opens one tab and reuses it.** The first press opens Node Listen in
  a new tab; later presses switch to that tab without reloading it, so audio
  that is playing keeps playing. Once the tab is closed, the next press opens
  a new one. This also works after the Dashboard page is reloaded.
- The Dashboard names its own tab, so Node Listen's **Node Controller** button
  (0.4.2 or later) can switch back to it instead of opening another.

## 9.3.89-pi02w (2026-10-19)

A local API for Node Listen, so its phone page connects through the Dashboard.
Pi02w only; the full build is unchanged.

- **`POST /api/local/action`**, accepted only from 127.0.0.1 / ::1 and only with
  the `X-ASL-DVS-Local-Key` header matching `/etc/asl_dvs/local_api.key` (a
  64-hex-digit key, mode 0600, made at start if missing; Node Listen makes it
  too if it starts first). No login cookie is involved; refused requests are
  logged.
  - `{"action": "connect", "mode": "ASL" | "EchoLink", "node", "name"}`:
    switches to the ASL or Echo tab when another tab is open (the normal tab
    switch, which takes down a digital mode's bridge), then runs the same
    connect as the tab's Connect button, so the link is the Dashboard's own.
  - `{"action": "disconnect", "node"}`: the ASL or Echo tab's Disconnect when it
    is the current link, else drops just that link. Bridge nodes and Node
    Listen's 1921 are refused.
- This keeps the permanent-link "Bridging risk" banner, the extra-link clean-up
  and the bridge watchdog right when the phone page connects, and stops a phone
  connect from linking AllStar while a digital bridge is still linked.

## 9.3.88-pi02w (2026-10-19)

The IAX port is read from included files too. Pi02w only; the full build has the
same code and is unchanged.

- **`bindport` in an included file.** The Phone tab writes its nodes' `[nodes]`
  lines as `radio@127.0.0.1:<bindport>/<node>` when iax.conf's `bindport` isn't
  4569. A `bindport` set in a file pulled in with `#include` / `#tryinclude`
  under `[general]` was missed unless that file had its own `[general]` line, so
  the Dashboard used 4569 and the Phone nodes couldn't link. An included file now
  carries on in the section it was included from, as Asterisk reads it. Found
  while auditing Node Listen 0.3.1, which uses the same rule.

## 9.3.87-pi02w (2026-10-19)

Node Listen's transmit node (1921) is kept out of the Dashboard's link handling.
Pi02w only; the full build is unchanged.

- **Which node:** Node Listen's (nodelisten 0.3.0 and later) transmit node is
  1921, and the Dashboard treats it as Node Listen's only when rpt.conf has the
  `; nodelisten: transmit node` line right above `[1921]` (read when rpt.conf
  changes). A node 1921 of your own is handled as before.
- **Never "the connected node":** the status poll drops it from the link list,
  so it isn't shown as the connected node, a foreign or permanent link, or an
  extra link for the multi-link clean-up.
- **Kept while Node Listen runs** (`/api/nodelisten-status`, the port check
  behind the Listen button): Disconnect, tab switches and every other teardown
  that drops links one by one skip it; the `ilink 6` fallback (link query
  failed) relinks it straight after; the teardown check no longer warns about it.
- **Dropped when Node Listen isn't running:** if it is linked and Node Listen
  doesn't answer, the poll unlinks it (`ilink 1 1921`), at most once every 30 s.
  Node Listen also unlinks it itself when it stops.

## 9.3.86-pi02w (2026-10-18)

A **Listen** button for Node Listen. Pi02w only; the full build is unchanged.

- **Listen button** next to the connection indicator in the quick-link row (on a
  phone, beside the indicator in the row above the links, where there was room).
  It opens Node Listen (`nodelisten`) in a new tab to hear the node in the browser.
- It shows only when Node Listen is running. The page asks the new
  `GET /api/nodelisten-status` once at start; the server reads the port from
  `/etc/asl_dvs/nodelisten.conf` (default 8993) and checks it answers on
  127.0.0.1, cached 15 s. Without Node Listen the row looks as before.

## 9.3.85-pi02w (2026-10-18)

Leaving the M17 tab runs M17's Disconnect first. The full build gets the same change in
9.3.84.

- **M17 disconnects when you leave its tab.** Switching from M17 to any other tab (or
  connecting from another tab's favorites while M17 is active) now does exactly what
  M17's Disconnect button does, before anything else in the switch: drop the ASL link
  to the M17 bridge node, write the placeholder M17 ini, restart USRP2M17 and clear
  the M17 connection. Before, the switch wrote the ini and restarted USRP2M17 but left
  the bridge-node link to the new tab's general link clean-up, which ran afterwards.
  Both now share one helper (`_m17_disconnect_core`).
- Opening the Edit tab doesn't change the server's page, so M17 stays connected while
  you are on Edit. Re-clicking the M17 tab (re-tune) doesn't disconnect.

## 9.3.84-pi02w (2026-10-18)

M17 tab loses its top row; its LH opens the reflector's IP address; its Connect warns
when USRP2M17 or Analog_Bridge is down. The full build is not changed.

- **M17: top row removed.** The reflector IP box, its module menu and Connect above
  the Reflector / Module menus are gone. Reflectors come from the menus only (an
  unlisted reflector can no longer be typed in); saved favorites still connect from
  the grid. The card's module menu already offers All Modules.
- **LH opens the reflector's IP address.** `/api/m17-hosts` rows carry a new `ip`
  field (the IPv4 address from M17Hosts.json, or the IPv6 address when there is no
  IPv4). The card's LH opens `http://<ip>/` with no port (IPv6 in brackets), never
  the DNS name. It is greyed out with no reflector picked or when the reflector
  publishes no IP. Connect still uses the same address as before, and saved
  favorites keep the Last Heard link they were saved with.
- **Connect warning.** The 15 s service check also covers `usrp2m17.service`
  (status `svc.m17`). M17 Connect shows red with a strike-through when USRP2M17 or
  Analog_Bridge isn't running, with a hover note naming what is down.
- The page code for the old row (`m17QuickConnect`, `initModuleSelects`) is removed.

## 9.3.83-pi02w (2026-10-18)

D-STAR and XLX tabs lose their top row; their Connect buttons warn when ircDDBGateway
or Analog_Bridge is down. The full build is not changed.

- **D-STAR, XLX: top row removed.** The reflector box, its module menu, Connect (and
  D-STAR's Save) above the search row are gone. The search row's own A–Z module menu
  stays.
- **Connect takes the top row's job.** When no reflector is picked from the menu,
  Connect (or Enter in the search box) links what is typed there with the module
  menu's letter, through the same connect calls the top row used: a D-STAR reflector
  (`REF001`, `XRF012`, `DCS001`) or gateway callsign (`W1ABC`), or an XLX reflector
  (`XLX334`). A module letter typed after a space (`W1ABC B`, `XLX334 C`) wins over the
  menu, also for a reflector picked from the list. Plain search words and numbers
  ("DAM", "307") stay searches. The search box stays usable when the list is missing.
- **Save.** D-STAR Save takes the picked reflector, or else the typed reflector or
  callsign with its module, like the old top-row Save. XLX Save is unchanged (picked
  reflector only).
- **Connect warning.** The 15 s service check also covers `ircddbgatewayd.service`
  (status `svc.ircddb`). D-STAR and XLX Connect show red with a strike-through when
  ircDDBGateway or Analog_Bridge isn't running, with a hover note naming what is down.
- The page code for the old rows (`dstarQuickConnect`, `dstarQuickSave`,
  `xlxQuickConnect`, `reflectorQuickConnect`) is removed.

## 9.3.82-pi02w (2026-10-18)

FCS tab loses its top row; its Connect warns like YSF's. The full build is not
changed.

- **FCS: top row removed.** The room box, its Connect and the network LH above the
  Server / Room menus are gone. Rooms are picked from the menus only; there is no
  typed room any more.
- **LH falls back to the FCS network.** The card's LH opens the picked server's Last
  Heard page; with no server picked (or a server with no page) it opens the Edit tab's
  FCS Last Heard address, which the removed network LH used to open. It is greyed out
  only when neither exists.
- **Connect warning.** FCS Connect shows red with a strike-through when YSFGateway
  (which FCS runs through) or Analog_Bridge isn't running, with a hover note naming
  what is down. It uses the `ysf` state the server already reports.

## 9.3.81-pi02w (2026-10-18)

YSF, P25 and NXDN tabs lose their Tune row; their Connect buttons warn when their
gateway or Analog_Bridge is down; every Tune button is now Connect. The full build is
not changed.

- **YSF, P25, NXDN: Tune row removed.** The text box and Tune button above the search
  row are gone.
- **Connect takes Tune's job.** When nothing is picked from the menu, Connect (or Enter
  in the search box) tunes what is typed there, through the same quick tune Tune used:
  a talkgroup number (1–8 digits) on P25 and NXDN, a `host:port` or `IP:port` address
  on YSF (other YSF text stays a search). Something picked from the menu still wins.
  The search box stays usable when the list is missing or empty.
- **Save.** P25 and NXDN Save the picked talkgroup, or else the typed number, or else
  the last number tuned (the server still only saves talkgroups in the host list).
  YSF Save is unchanged (a picked reflector only).
- **Gateway warnings.** The 15 s service check also covers `ysfgateway.service`,
  `p25gateway.service` and `nxdngateway.service`, in the same single `systemctl` call,
  and the status reply's `svc` carries `ysf`, `p25` and `nxdn`. YSF, P25 and NXDN
  Connect show red with a strike-through when their gateway or Analog_Bridge isn't
  running, with a hover note naming what is down. A restarting gateway counts as
  running; a gateway that isn't installed, or an unknown state, shows no warning.
- **Tune renamed Connect** on the FCS, D-STAR and XLX quick rows. No button on the
  Dashboard says Tune any more.

## 9.3.80-pi02w (2026-10-18)

STFU tab gets the ASL tab's layout; DMR and STFU warn when their services are down.
The full build is not changed.

- **STFU: Tune row removed.** The talkgroup box and its Tune and LH buttons above the
  search row are gone.
- **STFU: Connect takes Tune's jobs.** A bare number (1–8 digits, talkgroup or ID) in
  the search box tunes with Connect or Enter when no talkgroup is picked from the
  menu, through the same quick tune Tune used, so numbers not in the list work. A
  talkgroup picked from the menu still wins. The search box stays usable when the
  talkgroup list is missing or empty, for typed numbers.
- **STFU: Save.** Saves the picked talkgroup, or else the typed number, or else the
  last number tuned. The server still only saves talkgroups in the BrandMeister list.
- **STFU: LH moved into the search row,** between Connect and Save. It opens the Edit
  tab's STFU Last Heard address and is greyed out while that address is blank.
- **DMR: Tune is renamed Connect.** The DMR row is otherwise unchanged.
- **Service warnings.** Every 15 s the Dashboard checks Analog_Bridge
  (`analog_bridge.service` or `Analog_Bridge.service`) and `stfu.service` (or, with
  no unit, the `/opt/STFU/STFU` process), and the status reply carries the result
  (`svc`). DMR Connect shows red with a strike-through when Analog_Bridge isn't
  running; STFU Connect does when STFU or Analog_Bridge isn't. The hover note names
  what is down. A service that isn't installed, or an unknown state, shows no
  warning. The check runs only when DVSwitch is found.

## 9.3.79-pi02w (2026-10-18)

Echo tab: the same change 9.3.78 made to the ASL tab. The full build is not changed.

- **Tune row removed.** The node-number box and its Tune, LH and Save buttons above
  the search row are gone.
- **Connect takes Tune's jobs.** A bare node number (1–7 digits) in the search box
  connects that node with Connect or Enter when no station is picked from the menu,
  even one that isn't logged in right now. A station picked from the menu still wins.
  The search box stays usable when the station list is missing or empty, for typed
  numbers.
- **Save.** Saves the picked station, or else the typed number, or else the last node
  connected by number.
- **LH opens the Edit tab's Echo Last Heard address.** It no longer opens EchoLink's
  logins page. It is greyed out while that address is blank.
- The page code left over from the two Tune rows is removed.

## 9.3.78-pi02w (2026-10-18)

ASL tab: the Tune row is gone. The search row does its jobs. The full build is not
changed.

- **Tune row removed.** The node-number box and its Tune, LH and Save buttons above
  the search row are gone.
- **Connect takes Tune's jobs.** A bare node number (1–7 digits) in the search box
  connects that node with Connect or Enter when no node is picked from the menu, even
  a node that isn't in the AllStar node list. A node picked from the menu still wins.
  The search box stays usable when the node list is missing or empty, for typed
  numbers.
- **"Not registered" warning moved to Connect.** When the node isn't registered with
  AllStarLink, Connect shows in red with a strike-through (and the hover note), even
  when it is greyed out.
- **Save.** Saves the picked node, or else the typed number, or else the last node
  connected by number.
- **LH opens the Edit tab's ASL Last Heard address.** It no longer opens the picked
  node's AllStar stats page. It is greyed out while that address is blank.

## 9.3.77-pi02w (2026-10-18)

Fresh-boot fixes from the boot audit: the boot disconnect-all now waits for the
network, a Dashboard restart no longer repeats it, and clock steps from NTP no longer
upset the boot checks or the registration time. The full build is not changed.

- **Boot disconnect-all waits for the network.** It ran 30 s after Asterisk started,
  which could be before WiFi and the 44Net tunnel were up, so links made afterwards
  (startup macro, permanent links) stayed up. If Asterisk was late, it ran after
  2 minutes with no Asterisk at all. Now it waits (at most 7.5 minutes from the
  Dashboard's start) until Asterisk has been up 30 s and, when 44helper's boot order
  is in place, `44helper-netready` has finished. Without 44helper it waits for
  Asterisk only. If Asterisk never starts, disconnect-all is skipped and the log says
  so.
- **A Dashboard restart doesn't run disconnect-all again.** A marker for this boot
  (`/run/asl_dvs/boot_disconnect_done`, holding the boot id) is written as soon as
  disconnect-all has run, and a restart during the rest of the fresh-boot work skips
  it. The boot marker is now written once all the fresh-boot work is done.
- **The startup tune waits from Analog_Bridge's start.** The 5-minute wait for
  Analog_Bridge counts from when `analog_bridge.service` (or `Analog_Bridge.service`)
  became active, not from the Dashboard's start, with a limit of 10 minutes after
  boot. Without an Analog_Bridge unit the wait is unchanged.
- **Analog_Bridge's report survives a clock step.** The "from this boot" check on
  `/tmp/ABInfo_*.json` is made against Analog_Bridge's start time from systemd (5 s
  margin) instead of the boot time, so a file written before NTP moved the clock
  forward is still used. Without an Analog_Bridge unit the old check is kept.
- **"Not registered since" survives a clock step.** The time since the registration
  state last changed is counted on the monotonic clock; before, NTP moving the clock
  forward by hours made a fresh "unregistered" look hours old, and wifimon alerted at
  once. `asl_reg.json` keeps the same fields.
- **Phone setup refresh waits for Asterisk.** It tries again every 15 s for up to
  5 minutes instead of one try at 20 s.
- Tested (mocks): disconnect-all with and without 44helper, a late or missing
  Asterisk, a netready unit not in this boot; the tune limits; ABInfo across a
  3-hour clock step; the restart marker; registration "since" after a 5-hour clock
  step; the Phone refresh retry.

## 9.3.76-pi02w (2026-10-18)

Fresh-boot start-up fixes from a boot audit (44helper's boot order now makes
Analog_Bridge wait up to 3 minutes for the network and the tunnel).

- **The fresh-boot DVSwitch tune waits for Analog_Bridge.** On a fresh boot the
  Dashboard sent its startup tune (DMR server, or disconnect and re-select the mode)
  straight away. With Analog_Bridge still waiting for the network the tune went
  nowhere, and the boot marker, written first, stopped it being tried again. Now
  the tune runs in a background thread that waits up to 5 minutes for
  Analog_Bridge's `/tmp/ABInfo_*.json` from this boot, then tunes (or tunes anyway
  after the limit). The boot marker is written only after that, so a Dashboard
  restart during the wait tries again. A restart within the same boot still
  keeps the live links, unchanged.
- **The tune no longer runs before the service reports ready**, so a slow
  `dvswitch.sh` can't push the Dashboard past systemd's 90 s start limit.
- **Fresh-boot disconnect-all waits for Asterisk to settle.** It now runs in the
  background once Asterisk has been active for 30 s (at most 2 minutes), so it
  doesn't race Asterisk's own start-up.
- Tested (mocks): the tune waits for Analog_Bridge and then tunes; with no report
  it tunes after the limit; the marker is written only afterwards; disconnect-all
  waits for a settled Asterisk; `startup()` on a fresh boot starts both in the
  background and returns at once; a same-boot restart keeps the live links.

## 9.3.75-pi02w (2026-10-14)

The Dashboard shares the AllStarLink registration state with other tools, so
wifimon can send an alert when the node drops off AllStarLink (reliability
plan, Stage 7). The full build is not changed.

- After every registration check, the Dashboard writes
  `/run/asl_dvs/asl_reg.json`, readable by all:
  - `node`, `state` (`registered`, `unregistered` or `unknown`);
  - `since`: when the state last changed;
  - `checked_at`: this check;
  - `next_check_secs`: 900 when registered, 60 otherwise, so a reader can
    tell when the file is stale.
- `/run` is in memory, so this doesn't wear the SD card. If the file can't be
  written, the check carries on as before.
- Nothing changes on the page.
- Tested (unit tests with mocks, 2): registered, then registered again (`since`
  kept, `checked_at` moves on), then unregistered (`since` moves, and the
  next check is in 60 s); mode 644; no `.tmp` left; an unwritable path
  doesn't break the check. `ci/check_repo.py`.

## 9.3.74-pi02w (2026-10-14)

The systemd watchdog now checks the right things (reliability plan, Stage 2).
The full build is not changed.

- **New heartbeat.** Before, the link-poll loop told systemd "alive" at the
  top of each poll. So a hung web server went unnoticed. Worse, a frozen
  Asterisk that held the poll on AMI could get the Dashboard killed and
  restarted for Asterisk's fault. With no ASL and no DVSwitch, there was no
  poll loop at all, so systemd restarted the Dashboard every 30 s. Now a
  `sd-heartbeat` thread sends "alive" (every 10 s, `WatchdogSec=30`
  unchanged) only when both hold:
  - the link-poll loop started a pass in the last 120 s (or it isn't
    running), and
  - the Dashboard answered its own `GET /healthz` within the last 25 s. A
    `health-probe` thread asks every 10 s on 127.0.0.1, on the port the
    server is bound to.

  When either fails, the log says which, and systemd restarts the Dashboard
  within about a minute.
- **`/healthz`** (new, no login): the same tiny `{"ok":true}` as
  `/api/ping`, for this probe and for instmon's check after an update.
- **The poll no longer waits behind a stuck AMI command.** Its
  `rpt show variables` waits at most 3 s for the AMI lock. When the lock is
  busy it skips that poll and leaves the page state as it was (before, a
  failed poll could blank the link state). The log says so once. Commands
  from the page wait for the lock as before. The `asterisk -rx` fallback
  still runs outside the lock.
- The link-mode table is replaced in one step instead of cleared and
  refilled, so another thread never reads it empty.
- `USRP2M17.ini` (M17 bridge) is forced to disk before it replaces the old
  file, like the Dashboard's own config.
- Tested (unit tests with mocks, 10):
  - the AMI lock wait gives up in time; calls without a wait still queue;
    the fallback runs with the lock free; the lock is released on errors
  - with AMI held, the poll loop keeps running and doesn't touch the page
    state
  - the heartbeat rules
  - against a real server on a free port: `/healthz` answers without login
    while `/api/status` needs it; "alive" messages reach a real notify
    socket, stop while the server refuses connections, and resume after
  - the link-mode swap; the M17 file write and fsync
  - `ci/check_repo.py` (py_compile, pyflakes, node --check, version,
    README, changelog, launcher)

## 9.3.73-pi02w (2026-10-14)

The ASL tab's Tune button shows whether the node is registered with
AllStarLink. The full build is not changed.

- New background check `asl-reg` asks Asterisk `rpt show registrations` (over
  AMI) and looks for the node set in Edit. It uses SysMon's rule:
  - a line naming the node with "unregist", "rejected", "failed", "timeout"
    or "timed out" → unregistered
  - a line naming the node with "regist" → registered
  - the node missing from the list → unregistered
  - Asterisk not answering → unknown
- `/api/status` carries the result as `asl_reg` (read from a cache, so the
  status call does no extra work).
- The Tune button next to the node number box:
  - registered or unknown: its normal teal look
  - unregistered: red border, red text with a line through "Tune", and the
    tooltip "Node N is not registered with AllStarLink". It can still be
    clicked.
- How often it checks:
  - every 60 s while the node is not registered (or the state is unknown)
  - every 15 min once registered
  - again 5 s after a network change (an interface going down or up, or a
    Wi-Fi reconnect, read from `/sys/class/net/*/operstate` and
    `carrier_changes`), then every 60 s until registered
  - at once when the node number in Edit changes
- Tested:
  - Unit test with a mocked AMI: Registered, Rejected, node missing, no
    registrations, and AMI down give registered / unregistered / unregistered
    / unregistered / unknown. With a mocked clock: checks at 0, 60 and 120 s
    while unregistered, then backs off to 15 min, and a network change at
    600 s brings a check at 606 s.
  - The page in headless Chromium: registered teal `rgb(0,255,229)` with no
    line through; unregistered red `rgb(255,61,90)` with a line through and
    the tooltip; unknown teal. No script errors. `node --check` on the page
    script.

## 9.3.72-pi02w (2026-10-14)

The Phone tab carries a notice that sending music over a radio node breaks FCC
rules. The full build is not changed.

- A boxed amber notice under the Phone tab's Hang Up / Keypad / Patch / Report
  bar:
  - music on an amateur station is prohibited by 47 CFR §97.113(a)(4), and
    that includes a phone system's hold music or a recording played into a call
  - §97.113(e) also bars retransmitting broadcast stations
  - hang up if a call goes to hold music
  - radioless nodes and phone systems with no RF link should be fine
- Version moves from four parts to three: 9.3.71.18-pi02w -> 9.3.72-pi02w.
  `BUILD_DATE` is 2026-10-14.
- Tested:
  - The page in headless Chromium: the notice shows on the Phone tab in amber
    `rgb(255,208,64)`, no script errors. `node --check` on the page script.

## 9.3.71.18-pi02w (2026-10-13)

Easier to read: the grey-blue text is white, successes are green and failures are
red, as in 44helper 0.0.187x and SysMon 6.13.67.17-pi02w. Only text colours
change. The full build is not changed.

- The grey-blue colours are now plain white `#ffffff`:
  - `--text` (was `#d0dff0`), `--muted` (was `#4a6080`) and the Edit page's
    Back/Reload button text (was `#9ab8d0`)
  - the typed-in `#5a7898` (section labels, row numbers, reflector hosts,
    column headers, hints, input placeholders), `#7a9ec0` (card messages and
    muted buttons), `#3a5278` (the idle TG indicator, the edit count, section
    headers), `#6f8aa8`, `#5a6b7c`, `#4a5a6a` and `#4a5a3a`
  - the shutdown sub-line `#c98a92`
- Failures that were pale pink or salmon are bright red `--red`: the error
  box, the alert bar, the shutdown message and a failed phone sign-in. A
  disconnected row's name, which was dark red, is bright red.
- The Phone tab's result line under Apply, Activate and Revert:
  - green when the step worked, red when it failed (new `phMsg` helper)
  - it was grey-blue whatever the result
- Toasts were already green and red and are unchanged. Warnings stay amber.
- Tested:
  - The page in headless Chromium, before and after: body text
    `rgb(255,255,255)`, the Phone result line green `rgb(0,255,176)` for a
    success and red `rgb(255,61,90)` for a failure, no script errors.
  - No old grey-blue text colour left.
  - `node --check` on the page JavaScript.

## 9.3.71.17-pi02w (2026-10-13)

Phone fixes from an audit of the Phone tab and the Edit page's Phone section,
and the "Node Controller" naming. Pi Zero 2 W build only; the full build is
unchanged.

- Edit page, network cards: each card shows only its own hints.
  - The router hint ("SIP needs UDP 5060 and UDP 10000-20000 forwarded") was
    the `else` of the Hams Over IP check, so IAX2 cards showed it too. It now
    shows only on SIP-type cards, and no longer tells everyone to forward ports:
    signing in usually keeps calls working with nothing forwarded; forward UDP
    5060 only if incoming calls don't arrive, and the audio ports if audio is
    one-way. A "SIP by IP address" network, which doesn't sign in, is told it
    needs the forward for incoming calls.
  - AmateurWire cards no longer show the Hams Over IP port hint ("SIP on UDP
    5160, audio on 10000-15000"); they get their own Voicemail Access note.
- A favorite's saved tones (Straight to the provider and As sound routes) are
  sent if the call answers any time within the 65-second ring time. Before, the
  dashboard waited only the `*61` digit timeout plus 15 s (35 s by default) and
  dropped the tones on a later answer.
- Wording:
  - "Dial timeout (ms)" is now "*61 digit timeout (ms)", with a tooltip: it is
    how long `*61` from the radio waits for the next digit, not how long a call
    rings. The setting and its saved value are unchanged.
  - Incoming-call status: an open network with trusted numbers says "trusted
    numbers only" (others get busy), and a PIN network with trusted numbers says
    "waiting for PIN (trusted numbers skip it)".
  - Send keypad tones choices drop the "(v9.3.13 way)" and "(test)" tags:
    "Straight to the provider", "Through the call", "As sound (tone recordings)".
- Naming: the page title, logo and login heading say "Node Control" (no
  "ASL-DVS"); so does the console banner. The service description, the phone
  report and the config files the dashboard writes are unchanged.
- Tested: page in headless Chromium (each network type's hints, the four
  incoming-status cases, title, logo and labels, no script errors); saved-tones
  wait with a simulated clock (answered at 50 s: sent at 51 s; 9.3.71.16 gave up
  at 35 s).

## 9.3.71.16-pi02w (2026-10-12)

The USRP2M17 quick-link button is now an **InstMon** button. The same change is in the full build (9.3.77).

- The right-hand quick links are now InstMon, WiFiMon and SysMon. InstMon has
  the same look as the other quick-link buttons and opens instmon
  (`http://<host>:8990/`) in a new tab.
- The M17 tab is unchanged.
- File: `nodecontrol_pi02w_v9_3_71_16_20261012.py`.

## 9.3.71.15-pi02w (2026-10-12)

The Dashboard is now named **nodecontrol**. The same change is in the full build (9.3.76).
Needs instmon 2.43.0 or later to show it under the new name.

- File: `nodecontrol_pi02w_v9_3_71_15_20261012.py` (was `asl_dvs_dashboard…`).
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
- Launcher version 3 (the same text in every tool that writes it): a tool file
  whose name starts with a digit, like `44helper_v….py`, is loaded through
  `importlib`, so its compiled copy in `__pycache__` is used instead of being
  recompiled on every start.
- Tested with mocks against a temporary root: a fresh node, a node on the old
  service with the file in the old flat folder or in `dashboard/`, the new
  layout, installing through either link, and uninstall with a stray old unit;
  another tool's folder survives each time.

## 9.3.71.14-pi02w (2026-10-12)

Standard install layout (same as instmon 2.40.0, wifimon 5.29, 44helper 0.0.180
and SysMon). The same change is in the full build (9.3.75).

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

## 9.3.71.13-pi02w (2026-10-07)

- M17 favorites: the module drop-down on each reflector row clipped "All Modules"
  to "All Modu" (the box was 88 px wide, the text needs about 71 px plus padding
  and the arrow). It is now 7.6 rem wide on the M17 grid and the M17 quick bar.
  The rows were already identical to each other at 390, 800, 980 and 1280 px;
  the drop-down clip was the only difference. Other pages (D-STAR, XLX) keep the
  narrow box because their modules are one letter.

## 9.3.71.12-pi02w (2026-10-07)

- Edit, Phone tab: the network cards lined up wrongly on tablet-width screens
  (about 560 to 1200 px; found on a Galaxy Tab S6 Lite in Vivaldi, where turning
  on "Desktop site" hid it). Phones use one column and were fine.
  - A field whose label wraps to two lines (for example "SIP server / proxy /
    registrar") pushed its box lower than the boxes beside it. Fields in a row
    now sit on a common bottom line, so every box lines up.
  - The checkbox rows ("E911 is set up", "Allow international") sat at label
    height, above the box next to them. They now have the height of a box and
    sit level with it.
  - The favorites rows used their own column widths and gap, so Name, Number and
    "Then send" did not sit under the field columns above them. They now use the
    same columns and gap as the field grid at every width. The clear (✕) button
    sits inside the "Then send" cell. Phone layout is unchanged.
  - Measured in headless Chromium at 390, 560, 561, 700, 800, 900, 1000 and
    1200 px: the old build had misaligned rows at every width from 560 up, the new
    build has none, and the favorites columns match the field columns.
- No change to what is saved: names, numbers and tones sync as before, and the
  clear button still works.

## 9.3.71.11-pi02w (2026-10-07)

- M17: USRP2M17 now listens on UDP 17010 for reflector traffic (`LocalPort` in
  `[M17 Network]` of `USRP2M17.ini`), was 32010. MMDVM_Bridge's stock
  `[P25 Network]` also listens on 32010, and on node 652702 both programs held it
  at once (`ss -ulpn`), so reflector packets could reach MMDVM_Bridge instead of
  USRP2M17. The new port is written the next time the dashboard connects or
  disconnects an M17 reflector. Reflectors answer the port USRP2M17 sends from,
  so nothing else needs to change.

## 9.3.71.10-pi02w (2026-10-06)

- Phone: `*65` from the radio hangs up again. Since 9.3.71.8/9.3.71.9 no call uses
  autopatch, so `65 = autopatchdn` did nothing. `*65` now runs the same hang-up
  script as `*62` (`65 = cmd,/var/lib/asterisk/dvs_phone_hangup`), and both end any
  call. This corrects the 9.3.71.8 note that `*65` hangs up radio-dialed calls.
- Phone: the dashboard's Hang up now also cancels a radio dial that is still
  collecting digits (`rpt cmd <node> autopatchdn`), instead of keying `*65`.
- Edit page, Phone section: new "How calls from the radio work (show/hide)" note
  explaining `*61` dialing through the dashboard, why it avoids the dead key, and
  hanging up with `*62`/`*65`.
- The start-up refresh rewrites the phone nodes in `rpt.conf` on the first start.

## 9.3.71.9-pi02w (2026-10-06)

- Phone: calls dialed from the radio (`*61<number>`) now place the call the same way
  as the dashboard's Dial button (9.3.71.8), so they don't dead-key the radio either.
  - `*61` stays an autopatch code, but it now points at a new context,
    `dvs-radio-<network>` (`dvs-radio-out` for the Phone Bridge node). That context
    runs `/var/lib/asterisk/dvs_phone_dialreq <number> <network>` and hangs up, which
    ends the autopatch at once.
  - The script only accepts digits (up to 20) and a network id. It leaves a request
    file in `/run/asl_dvs_tones/req`, like the `*980`-`*982` tone codes.
  - The dashboard picks it up within about 2 seconds and dials it as if Dial were
    pressed: AMI `Originate` into `rpt(<node>,Pv)`, with the same checks (phone tab
    open, patch on, number rules, E911). The result shows as a notice on the Phone
    tab. A request from a network that isn't the picked one is ignored.
- `app_system.so` joins the phone modules, for the dialplan's `System()`.
- The start-up refresh rewrites `rpt.conf`, the dialplan and the new script on the
  first start of this build. Revert removes the script with the others.

## 9.3.71.8-pi02w (2026-10-06)

- Phone: calls dialed from the dashboard (numbers, favorites, Test call, Voicemail)
  no longer use autopatch (`rpt fun <node> *61<number>`). The dashboard has Asterisk
  place the call (AMI `Originate`, `Local/<number>@dvs-node-<network>/n`), and when
  it is answered the call joins the phone node with `rpt(<node>,Pv)`, the same way
  incoming calls already do.
- Why: during an autopatch call app_rpt keeps every linked node keyed for the whole
  call, so a simplex hotspot transmits nonstop and can't hear your radio. Joined
  with `Pv` (phone mode with VOX), the radio keys only while the far end is talking.
- The dialing rules are unchanged: the same `dvs-node-<network>` context, number
  checks, caller ID, saved tones and the phone patch on/off switch. Calls ring for up
  to 65 seconds.
- Differences from autopatch: the radio hears nothing until the far end answers (no
  ringback over the air). Long nonstop far-end talk is cut for 2 s every 10 s
  (`voxtimeout` / `voxrecover`), as on incoming calls.
- `*61<number>` dialed from the radio still uses autopatch (rpt.conf unchanged).
  From the radio, `*62` hangs up any call and `*65` hangs up radio-dialed calls.

## 9.3.71.7-pi02w (2026-10-06)

- Phone tab: the favorite in use lights up like the active row on the ASL, Echo
  and digital tabs (green bar and tint). It lights while dialing and while ringing
  in, and its dot turns on once the call is connected. It clears when the call ends.
  - Calls you dial light the favorite with the dialed number. A leading 1 on an
    11-digit number is ignored, so 5551234567 and 15551234567 match.
  - Incoming calls light the favorite whose number matches the caller ID.
  - The Test call and Voicemail rows light up for those calls.
  - The name turns gold while the radio is keyed, as on the other tabs.
- Page-only change: the Phone status already carries the call state and number.
  The highlight is switched on the rows already shown on each status refresh, so
  the list isn't redrawn.

## 9.3.71.6-pi02w (2026-10-06)

- Phone: new "Listen only (the radio never transmits into calls)" box in the Edit
  page's Phone section, off by default, one setting for all phone networks. Saved as
  `listen_only` in `/etc/asl_dvs/phone.json`.
- When it is on, the phone nodes are linked to the radio node as monitor links
  (`rpt cmd <radio node> ilink 2 <phone node>`) instead of two-way (`ilink 3`). You
  hear calls on the radio, and nothing from the radio (audio, keying or DTMF) goes
  into the call. Dialing, hang-up and keypad tones from the dashboard still work.
  Codes keyed on the radio (*61, *65, *980-*982) don't reach the phone node.
- The link watchdog reads each link's mode from `RPT_ALINKS` and relinks the phone
  node in the right mode when it is linked the other way, so the change takes effect
  a few seconds after Save Phone, after a network switch and after a restart. Other
  bridges are unchanged.
- The Phone tab shows "Listen only" next to the call status while it is on.

## 9.3.71.5-pi02w (2026-10-06)

- Phone: keypad tones on every SIP network (SIP with login, SIP by IP, Hams Over IP,
  AmateurWire) always go as tone packets (RFC 2833): `dtmf_mode=rfc4733` in
  `dvs_phone_pjsip.conf`. The Tone mode picker, its hints and the Hams Over IP
  tone-mode warning are gone from the Edit page. Saved `tone_mode` values in
  `/etc/asl_dvs/phone.json` are ignored and dropped on the next save. The phone
  report still compares what Asterisk has loaded against RFC 2833.
- Phone: the Hams Over IP AllStar Link card and everything behind it are removed:
  the Edit page card (Turn on, username, password, internet name, port, landing
  node, dial string), the HOIP AllStar caller row on the Phone tab, the incoming
  IAX2 account in `dvs_phone_iax.conf`, the `[dvs-hoiplink]` dialplan, the
  `phone-hl-dialstring` action, the port notes on save and the report section. The
  Phone tab status no longer looks up HOIP AllStar callers on each poll. The saved
  `hoip_link` block is dropped on the next save. With no IAX2 phone networks, the
  IAX2 include lines come out of `iax.conf` too.
- Phone: sign-in is always "Picked network only". The Sign in picker and each
  network's "Sign in (register) with this network" box are gone. Every network with
  a login (SIP with login, Hams Over IP, AmateurWire, IAX2) signs in while it is
  the picked network. `phone.json` keeps `signin_mode: "picked"` and `register: true`
  on those networks, which sysmon's Phone checks read.
- The start-up refresh rewrites the SIP, IAX2 and dialplan files on the first
  start of this build and reloads them.

## 9.3.71.4-pi02w (2026-10-06)

- Phone: fixes choppy receive audio on calls since 9.3.71.3. Removing the Simplex
  setting also removed `duplex = 1` and the VOX lines from the phone nodes, so they
  took `duplex` from `[node-main]` (2, full duplex, on an ASL3 install). The phone
  nodes in `rpt.conf` now always get simplex mode with the default VOX values:
  `duplex = 1`, `voxtimeout = 10000`, `voxrecover = 2000`, `simplexpatchdelay = 25`,
  `simplexphonedelay = 25`. This is what 9.3.71.2 wrote with Simplex on. There is
  still no setting for it on the Edit page. The start-up refresh rewrites the phone
  nodes on the first start of this build. Hang time still comes from `[node-main]`.

## 9.3.71.3-pi02w (2026-10-06)

- Phone: simplex and hang time always use the defaults. The Edit page's
  "Simplex radio (use VOX for calls)" box, VOX timeout, VOX recovery, Radio delay,
  Phone delay and Hang time fields are gone, and saved `simplex` / `hangtime`
  values in `/etc/asl_dvs/phone.json` are ignored and dropped on the next save. The
  phone nodes in `rpt.conf` no longer get `duplex = 1`, the VOX lines or
  `hangtime =`; the start-up refresh rewrites them on the first start of this build.
- Phone: the five programmable tone buttons are gone: the Edit page fields, the
  buttons beside the call status on the Phone tab, the saved `buttons` per network,
  and the radio codes *983 to *987. *980 (*), *981 (#) and *982 (*99) stay, and the
  Phone tab keeps its *99 and # buttons.
- Phone: the keypad pop-up is now the keys, the tones sent and the call check.
  "Send keypad tones" (the tone route) moved to the Edit page's Phone section, with
  the radio codes as a hint below it. The per-call tone mode picker and "Keep this"
  are gone (each SIP network's Tone mode on the Edit page is the setting), and with
  them the `phone-tone-mode` and `phone-tone-keep` actions and the tone-mode lookup
  the Phone tab status did on every poll during a call.

## 9.3.71.2-pi02w (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### asl_dvs_dashboard_pi02w_v9_3_71_2_20261006.py (header comments)

```text
ASL-DVS Node Control  —  asl_dvs_dashboard.py  —  v9.3.71.2-pi02w  —  2026-10-06
KD8PGK / Claude AI (Anthropic)  —  CC BY-NC 4.0
Build: Pi Zero 2 W fork of v9.3.71

Same tabs and features as v9.3.71 (Phone
and every digital mode); lighter on memory and CPU for a 512 MB Pi:
  - ASL node search reads /var/lib/asterisk/astdb.txt from disk on each
    search instead of holding ~40,000 nodes in memory (was ~16 MB, 32 MB
    while the file was re-read).  One pass per file version records the
    node count, repeated nodes and lines with control characters, so a
    search only fully parses lines that could match (~30 ms here).
  - EchoLink station search: the `echolink dbdump` list is written to
    /run/asl_dvs_dashboard/echodb.txt (about 300 KB for 20,000 stations)
    and searched the same way, instead of a 2-5 MB in-memory list rebuilt
    every 5 minutes.  Refreshed on use when older than 5 minutes; a failed
    refresh keeps the last good file.
  Results are identical to v9.3.71 (same parsing, first line for a node
  wins, same order, same counts and totals).
  - Slower polling: the link/keyed poll of Asterisk runs every 2 s (was
    1 s; bridge up/down now after 2 polls, ~4 s, was 3 polls, ~3 s); the
    page refreshes every 5 s when idle (was 3 s; 1 s while busy is
    unchanged) and checks the TX/RX light every 1 s (was 0.5 s).
  - Launcher: the service starts through /usr/local/bin/asl_dvs_launch.py
    (shared with the Pi02w sysmon), which imports this file instead of
    running it, so Python keeps the compiled copy in __pycache__ and
    reuses it: about 25 MB settled instead of 45 MB, twice as fast to
    start.  --install clears compiled copies of older versions;
    --uninstall removes this one and, when unused, the launcher.
  v9.3.71.2-pi02w: Launcher version 2 (the same file every ASL-DVS
    --install writes): three memory savers, each with an off switch --
    python3 -OO (drops docstrings from the loaded code; off:
    /etc/asl_dvs/launch_no_optimize), MALLOC_ARENA_MAX=2 (at most 2
    malloc pools instead of up to 8 per CPU core; off:
    /etc/asl_dvs/launch_no_arena_cap) and malloc_trim every 5 minutes
    (freed memory handed back to Linux; off:
    /etc/asl_dvs/launch_no_trim).  Create the file and restart the
    service to turn one off.  The service files are unchanged; the
    launcher starts Python once more with -OO and MALLOC_ARENA_MAX (same
    PID).
  v9.3.71.1-pi02w: --uninstall also removes the EchoLink cache folder
    /run/asl_dvs_dashboard, and no longer stops part-way if a compiled
    copy or the launcher is already gone.
```
