# SysMon, full build changelog

Current file: `sysmon_v6_14_7_20261227.py`. Newest entries first.

## 6.14.7 (2026-12-27)

The **New group** button works in Node Controller Desktop, and failed installs have a **Reset**. This is a release: new buttons and actions.

- **Pin to a new group** asks for the name in a box on the page. It used the browser's own `prompt()`, which Node Controller Desktop does not have, so the button did nothing there. Enter adds, Escape or Cancel leaves everything as it was.
- **Reset** for the name announcer (Net tab), the same as in SysMon for the Pi Zero 2 W 6.13.117. Shown after a failed or stopped install. It asks first, then takes away only what that install added: its packages, its start at boot and its firewall opening. A running announcer, programs that were there before and the hostname are left alone.
- **Reset** for **Install mtr**. It takes away a half-installed `mtr-tiny` and nothing else. The card also stays in view while mtr is only half installed, and **Install** can be pressed again.
- `POST /api/net/run` takes `host_reset` and `mtr_reset` (login and root needed, as for the installs).
- Not yet tried on a real node.

## 6.14.6 (2026-12-25)

Net tab, **Hostname & name announcer**: `.local` names work with firewalld on. This is a release: the step does more.

- **Step 2 allows mDNS in the firewall** (firewalld or ufw). firewalld's default zone blocks it, so phones could find the name only for a moment after the announcer started.
- **A warning and a red "Firewall" mark** on a node whose announcer is on but blocked: run step 2 again.
- Step 2 refreshes apt's package list before it installs, and says so if the announcer does not stay running.
- The test's text says it only checks the node itself.

## 6.14.5 (2026-12-24)

Package installs show a progress bar and say when they stop moving. This is a release: how apt is run changed.

- **Installs from SysMon** (module reinstall, name announcer, mtr): the output ends with apt's percentage as a bar, and after 20 s with nothing new "No data for N s. It may have stalled." Nothing is stopped by the warning.
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 6.14.4 (2026-12-22)

Bluetooth card on the Hardware tab. This is a release: a new card and route.

- **Bluetooth card:** shows the adapter and devices; scan, pair and connect, disconnect, forget, audio mode (headset or music) and adapter on/off. It does not install anything: when packages or setup are missing it points to 44helper's Bluetooth tab.
- New route `GET` and `POST /api/bluetooth` (login required; changes need root).
- The pairing code is the shared `bt_*` set in `shared/confio.py`, the same as 44helper's.
- Not yet tried with a real adapter or headset.

## 6.14.3 (2026-12-15)

A whole-log download and a copy button for the last 200 lines on every log, next to 6.14.2's **⤓ Download .txt** of the lines shown. This is a release: new route and page logic.

- **Logs:**
  - **Journal tab, DV Gateway Logs:** each log row gets **⤓ Whole log** (the whole file with its rotated and `.gz` copies, or the whole journal); its copy button reads **⎘ Copy last 200**; 6.14.2's **⤓ .txt** stays. The row grid has a column for the new button.
  - **Journal pop-up** (services and file logs): **⤓ Whole log** saves the whole journal or file from the node; **⎘ Copy last 200** copies the last 200 lines that pass the filter, under a header line; **⤓ Download .txt** still saves every line shown.
  - **SD Card, Kernel storage log:** **⤓ Download kernel log** (`journalctl -k`); **⎘ Copy last 200**.
  - **SvxLink log card:** 6.14.2's **⤓ Full file** becomes **⤓ Whole log**: the whole `/var/log/svxlink` with its rotated copies (newest 20 MB, not 2 MB), from the new route, passwords and keys shown as `<hidden>`. The `full` option of `POST /api/svx` stays for older pages. **⎘ Copy last 200**; **⤓ Download .txt** still saves every line shown.
  - **Zello log card:** **⤓ Whole log** (the whole `asl-zello-bridge` journal, passwords and keys hidden); **⎘ Copy last 200**; **⤓ Download .txt** as in 6.14.2.
  - New route `GET /api/logs/download?id=…|unit=…|kernel=1|which=svx|zello` (login required), gzip when the browser takes it.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 6.14.2 (2026-12-15)

Download buttons on the log views, so a long log no longer has to go through the clipboard. This is a release: new page logic and a new option on the SVX log action.

- **SVX tab, SvxLink log:** **⤓ Download .txt** saves the lines shown (the 100, 200 or 500 picked, reflector lines only when ticked) with SysMon's header at the top, the same text Copy gives. **⤓ Full file** saves the whole `/var/log/svxlink` (the last 2 MB at most, said in the header when cut), read by the existing `POST /api/svx` `log` action with `full: true`; no new route, the same login and root check. Passwords and keys are shown as `<hidden>` in both, as on screen.
- **Zello tab, bridge log:** **⤓ Download .txt** for the lines shown.
- **Journal and log viewer:** **⤓ Download .txt** saves the lines shown after the filter, with the viewer's time zone and line count line.
- **Journal tab, DV Gateway Logs:** each log row has **⤓ .txt** (the last 200 lines, the same text as its Copy button).
- Files are made in the browser and named after the log, the node's host name and the local time, for example `svxlink_mynode_20261215-1359.txt`, so downloads do not overwrite each other. The bundle's own **Download .txt** is unchanged.
- Tests: `ci/test_sysmon_svx.py` checks the whole-file read (cut at 2 MB, a missing log, root only).

## 6.14.1 (2026-12-15)

A clear answer when the AI account has no credit, as in 6.13.110-pi02w. This is a release: how API errors are read changed.

- **AI tab, Connect the node by API:** a call refused because the account has no credit now says the account has no credit yet, that the key was accepted, and to add credit on the provider's billing page (step 2 of the checklist). This covers Anthropic's "credit balance is too low", OpenAI's `insufficient_quota`, a 402, and a 400/403/429 that mentions credit, quota or billing. Before, it read "HTTP 400" or "rate limit or no credit left". A plain rate limit still says so.
- Tests: the no-credit check in `ci/test_sysmon_ai.py` now runs on both builds.

## 6.14.0 (2026-12-14)

A new AI tab. This is a release: new routes, a new tab and page logic.

- **AI tab** (full build only), between SD Card and Edit, with a checkbox on the Edit page like the other tabs. A node that saved its visible tabs before this release shows it once (`ui.ai_tab` marks that the list has been saved since).
- **AI card.** A drop-down of AI sites with **Open AI ↗**, and up to 6 links you can name and edit (Claude, ChatGPT and Gemini to start; `https://` only). Below it, one **send** button per tab (Overview, Services, Ports, Firewall, Journal, ASL-DVS, Reg, Phone, Tune, Hardware, Net, STFU, M17, Zello, SVX, SD Card); a hidden tab's button is hidden too, and Zello's only shows while the bridge is installed.
- **What a send button does.** The node builds a plain-text report of that tab from the same routes the tab reads (`GET /api/ai/snapshot?tab=`), at most 48 KB (the Journal report is the last 24 hours of warnings and errors, newest kept). Passwords, keys, tokens, sign-ins in links, register secrets, private keys and API keys are always taken out, by field name (a `masked` value too) and inside text; SysMon's own `key` and `pass` labels are kept. Public IP addresses are hidden too while **Hide public IP addresses** is ticked (the default); private, CGNAT and link-local addresses stay. A box shows exactly that text and an optional question before anything leaves the node: **Copy and open AI** copies it and opens the chosen site (Claude and ChatGPT get it filled in when it is short), **Send by API** sends it from the node.
- **Connect the node by API**, step by step with a checklist, for Anthropic (Claude), OpenAI, Google Gemini, Mistral, xAI, and a custom server that speaks the OpenAI chat API (Ollama, LM Studio, OpenRouter). Steps: choose a provider; make an account and add credit; set a spending limit; create a key (the last three you tick, with links to the provider's pages); the node can reach the provider (name lookup, connection and TLS from the node, `POST /api/ai/reach`); save the key; choose a model (listed from the provider, `GET /api/ai/models`); a test call (`POST /api/ai/test`); ready. Each provider keeps its own key, model and ticks.
- **The key stays on the node**, in `/etc/sysmon/ai.json` (0600), saved by `POST /api/ai/key` and removed by `POST /api/ai/key/forget`. `GET /api/ai/config` returns only its last four characters. A new key or model clears the test, so **Send by API** waits for a new test call.
- **Calls from the node** use only Python's standard library: one at a time, at most 10 a minute, 60 s each, redirects not followed. **Send by API** (`POST /api/ai/ask`) takes only the tab name and the question; the node builds the report itself, asks first, and shows the answer as plain text without saving it. Claude's default model is **Sonnet** (`claude-sonnet-5-5`), with the server-side fallback on and effort medium for Claude's current models. A refusal, a refused key or no credit is said in plain words.
- **Popups stay on screen** (the owner's rule of 2026-12-13): the AI box, the confirm box, the radio preset box, the wifimon shutdown notice, the journal and all-configs viewers and the service detail panel are kept 8 px inside the window and scroll when too tall, measured again when the window changes size. The file editor stays a full-window page by design. A browser test checks each of them at 320×480, 900×560 and 1280×800.
- `--help` names the tool "SysMon".
- Tests: `ci/test_sysmon_ai.py` (hiding rules, the reports, the settings file, key handling, each provider's request against fake replies and a local fake server, the rate limit, and the page in headless Chromium).

## 6.13.124 (2026-12-12)

SVX tab: smaller checks, a private node check and the callsign suffix. This is a release: new checks, fixes and page logic.

- **Grouped checks.** The SVX tab's checks are in four groups: SvxLink, Reflector login step by step, Private node (the bridge in Asterisk), and Control, ports and log. The copied report shows the groups too.
- **Reflector login, step by step.** The one "logged in" row is now a row per step: callsign, password set, host and port set, host name found, reachable, SvxLink uses the saved host (an old misspelled host still in the log means a restart is needed), encrypted link, the certificate files for the callsign, logged in, and a signature still pending. "Access denied" right after the certificate request says the reflector has no account for that callsign with that password, and with a suffix that CALL-M is a login of its own apart from CALL.
- **Private node check, modeled on node 652703.** The bridge node (found by its USRP channel matching SvxLink's ports, then nodemon's bridge list, then 1900) is checked one setting at a time against 652703's working private node: the rpt.conf section and its template, text after the header, rxchannel, duplex, hangtime, althangtime, holdofftelem, telemdefault, telemdynamic, linktolink, nounkeyct and tx_timeout (a value from the template is shown as such), the `[nodes]` line on iax.conf's bindport, the dialplan line in the context iax.conf's `[radio]` uses, chan_usrp in modules.conf and running, the node running in Asterisk, and linked to the main node.
- **A fix button per row.** Each failed row has its own fix (Set, Set all, Add node, Add, Tidy, Load, Restart Asterisk, Link now), asked first. Files are backed up to `.sysmon-bak` and written whole; comments after a changed value are kept. A fix that needs Asterisk restarted offers the restart.
- **The header text is no longer a fail.** `[1900](node-main) SVXLink` (text after the header) used to fail the USRP check; Asterisk ignores the text, so it is now an info row with **Tidy**, which turns it into a comment.
- **Callsign suffix.** The SVX Callsign card takes a suffix (KD8PGK-M) or none; the suffix goes to the SvxLink logics and the EchoLink module keeps its own callsign form with the base callsign. A suffix is 1 to 4 letters or digits; a bare trailing dash counts as none. The shared identity helpers (`_cfgr_id_parse`, `_cfgr_id_render`) know a `svx` form that keeps a suffix already in the file when the callsign is set everywhere.

## 6.13.123 (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed, and page logic.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.
- **Page:** on load, only a 401 shows the login screen. When the node is busy or does not answer, the page says so and asks again up to five times before showing the login. After a good password the page checks that the login holds before it starts; if it does not, it says so instead of looping back to the login screen.

## 6.13.122 (2026-12-10)

Log cards no longer hide who keyed up. This is a release: the page's log filter changed.

- The Zello log card hid the callsign on every key-up line (`Keyed:<hidden>`, `UnKeyed:<hidden> (4.2s)`), and Live Status above it showed it. The secret filter took any word with KEY, PASS, PASSWORD or SECRET in it as a setting name, so `Keyed:` matched, and so did words like `passed:`.
- The filter now hides the value only when the name ends in the secret word, or has it followed by `_` and more of the name: `ZELLO_PASSWORD=`, `password:`, `AUTH_KEY=`, `api_key:`, `apiKey=`, `SECRET_TOKEN=`, `secrets:` are still hidden; `Keyed:`, `UnKeyed:` and `passed:` are not.
- The same filter serves the SVX tab's SvxLink log card and the Copy and Copy all text of both tabs, so they change the same way. The editor's own secret filter is unchanged.
- Tests in `ci/test_sysmon_zello.py` run the page's filter in Node: key-up lines keep the callsign; secrets are still hidden.

## 6.13.121 (2026-12-10)

Zello tab, stage 5 of 5: the Zello password is never sent to the page. This is a release: what the Zello route returns and how a save treats the password changed.

- **Configuration card:** the password row shows that it is set (●●●●●●●●) with no reveal or copy button; the value stays on the node. Change it on 44helper's Zello account card or in the editor. STFU, M17 and SVX are unchanged.
- **Sample Override:** a saved password shows as `<hidden>` (it used to show the real value).
- **Edit Override:** the editor gets the file with the password's value replaced by `<redacted:…>`. Saving with the placeholder still there keeps the saved password; typing a new value saves the new one; a placeholder with no saved password is refused with "type the password". The same applies to the `save_override` action. Other keys are unchanged.
- Closes, for the Zello tab, the 6.5.32 audit finding that secrets were served in plaintext.
- Tests in `ci/test_sysmon_zello.py`: nothing in the Zello payload carries the password (fields, sample, editor text); saving the redacted editor text keeps it; a typed password replaces it; a placeholder without a saved password is refused.

## 6.13.120 (2026-12-10)

Zello tab, stage 4 of 5: **Copy all**, and Zello in the default pinned services. This is a release: new page logic and a changed default.

- A **⎘ Copy all** button beside Refresh copies every card on the Zello tab as text, built from the last load, not from the screen: Installation, Live status (with the G4ZWH status page when there is one), Configuration (the password shows as `<hidden>`), the Checks with their status, value and fix lines, and the last 50 lines of the Zello log (secrets hidden as on the log card). It has the same header (title, SysMon version, time) as the other Copy all buttons.
- **Pinned services:** a new **Zello** group with `asl-zello-bridge.service` in the default list, after M17. Only nodes without a saved pinned list get it; a saved list is left as it is.

## 6.13.119 (2026-12-10)

Zello tab, stage 3 of 5: a **Zello log** card. This is a release: new page logic and a new action.

- A card under Live Status shows the last lines of the bridge's journal (100, 200 or 500), newest at the bottom, with **↻ Refresh** and **⎘ Copy**, like the SVX tab's SvxLink log. It loads with the tab.
- `Logged in!` and `Channel is ready` show in green; `ERROR`, `Kicked from channel`, `not authorized`, `Authentication failed` and tracebacks in red; `WARNING`, woodpecker, `Channel not ready`, `Websocket closed` and `Authentication timeout` in amber. The badge counts the red lines.
- On screen and in Copy, the value after any `NAME=` or `NAME:` with KEY, PASS, PASSWORD or SECRET in its name shows `<hidden>` (the bridge already redacts its password; this is a second guard).
- The server side is a `log` action on the existing `POST /api/zello` (root only, like the others there). It runs only `journalctl -u asl-zello-bridge` and takes only 100, 200 or 500 as the count.
- Test in `ci/test_sysmon_zello.py`.

## 6.13.118 (2026-12-10)

Zello tab, stage 2 of 5: six more checks on the Compatibility card. This is a release: new checks.

- **Restarts after a crash:** `RestartUSec` and `StartLimitIntervalUSec` of asl-zello-bridge. Upstream's unit restarts with no delay, so a few quick crashes make systemd give up ("start request repeated too quickly"); the fix points at 44helper's Zello step 6 (or a drop-in with `RestartSec=2` and `StartLimitIntervalSec=0`).
- **Clock synced:** Zello refuses a login token made with the wrong time (not authorized).
- **Private key private and valid** (Friends & Family): the key file is readable by root only and openssl can read it.
- **PyOgg loads** in the bridge's own Python (only when the venv is there).
- **Bridge node linked to the main node:** the node found by its ports in the main node's `rpt lstats`. Not linked is a note, not a failure (Node Controller links it while its Zello tab is open).
- **chan_usrp receive queue:** counts `Receive queue exceeds the threshold` lines in the Asterisk log. A warning, explained as a known AllStarLink limit (chan_usrp's queue of 25 packets against Zello's bursts, app_rpt issue #1223), not a setup error.
- Tests in `ci/test_sysmon_zello.py` (all passing, and each problem named with its fix).

## 6.13.117 (2026-12-10)

Zello tab, stage 1 of 5: reads the bridge settings the way 44helper writes them, and finds the bridge node by its ports. This is a release: how the Zello settings are read and written changed, and a new shared reader.

- **Settings read and written like 44helper.** The settings file (`override.conf`) is now read with systemd's own quoting rules: `KEY="value"`, `"KEY=value"`, several assignments on one line, `%%` for `%`, `\"` and `\\`. Saving from the editor writes every value quoted, with `%` doubled and quote marks and backslashes escaped, so a password with those characters is no longer changed by a save. The `systemctl show` fallback uses the same reader (a channel name with spaces no longer splits).
- **The G4ZWH fork's settings are accepted.** `HEALTH_BIND`, `HEALTH_PORT`, `ZELLO_TX_MAX_SEC`, `ZELLO_RX_MAX_SEC`, `USRP_PREKEY_MS`, `ZELLO_WS_HEARTBEAT_SEC`, `ZELLO_RECONNECT_BASE_SEC` and `ZELLO_LOGIN_WEDGE_EXIT_SEC` were refused as unknown, so saving a file 44helper wrote for the fork failed. They are kept, in their own group.
- **The bridge node is found by its ports.** The checks look for the USRP node whose `rxchannel` matches the bridge's `USRP_RXPORT`/`USRP_TXPORT` (44helper moves to the next free node and ports when 1918 or 34012/32012 are taken), and fall back to node 1918. **USRP ports match scheme** is now **USRP ports match a node** and names the node.
- **Zello in the USRP pairing scan:** the bridge's ports pair with its node as `asl-zello-bridge` instead of showing the node as having no bridge.
- **Shared reader** `zello_bridge_state` (`shared/confio.py`, used by SysMon now and by Node Controller, Node Talker and Node Recorder in their Zello releases): reads the bridge's journal for the login, channel, who is talking (a Zello user or the radio side, `Keyed:USRP`), the last activity and the last warning or error (not authorized, kicked, woodpecker, channel not ready; the fork's `UnKeyed:user (no audio …)` lines too), and with the G4ZWH fork its status page on `HEALTH_PORT`. Live Status uses it.
- Tests: `ci/test_sysmon_zello.py` (44helper's escaped form read back, the writer's form round trips, whole-assignment quotes, fork keys accepted, node found by its ports, the shared reader on sample journal lines).

## 6.13.116 (2026-12-08)

SVX tab: a **SvxLink log** card, and a check and a card with a fix for an out-of-date CA bundle. This is a release: new page logic, a new request and a new check.

- A card under Checks shows the last lines of `/var/log/svxlink` (100, 200 or 500), newest at the bottom, with **↻ Refresh** and **⎘ Copy**. It loads with the tab.
- **Reflector lines only** keeps the `ReflectorLogic` lines and the `SvxLink v…` start line, so a login, a drop and the version that was running read in order.
- Lines with ERROR, `***` or `Disconnected from` show in red, WARNING in amber and `Authentication OK` in green; the badge counts the red ones.
- **Copy** copies the lines as loaded, with the usual header (title, SysMon version, time). **Copy all** adds a `[SvxLink log]` section with the last 50 of them. In both, and on screen, the value after any `NAME=` or `NAME:` whose name has KEY, PASS, PASSWORD or SECRET in it shows `<hidden>`, wherever it is in the line (log lines start with the time).
- **New check: "Reflector's certificate trusted".** It reads the lines since SvxLink last connected to the reflector; when they say `Certificate verification failed` or `update your CA bundle`, it fails and gives the fix: SvxLink downloads the reflector's CA bundle only when it has none, and never replaces one that differs, so the old `ca-bundle.crt` is moved aside (the path comes from `CERT_CAFILE`, else `CERT_PKI_DIR`, else the `pki` folder that holds one) and `svxlink-usrp` restarted. "Logged in to the reflector" then points at it instead of a version mismatch: SvxLink reports a failed certificate check as `Protocol error`, so 6.13.115's hint was wrong for this case.
- **Reflector CA bundle card** with a button for the fix. It shows the bundle SvxLink uses (the same path as the check), its date, any `.old` copy, whether downloading is on, and a verdict from the lines since the last connect. **Move old bundle aside and restart** renames it to `.old` (or `.old-<time>` when one is there), after a question, and restarts `svxlink-usrp`; **Put old back** undoes it, keeping a current one as `.new-<time>`. Both are `ca_fix` / `ca_undo` actions on `POST /api/svx`: the path comes only from `svxlink.conf` and the default pki folders, never from the page, must be a full `.crt` or `.pem` path, and a link is never moved. The fix refuses when `CERT_DOWNLOAD_CA_BUNDLE` is off. Copy all adds a `[Reflector CA bundle]` section.
- The server side is a `log` action on the existing `POST /api/svx` (root only, like the others there). It reads only `/var/log/svxlink`, only its last 128 KB, and takes only 100, 200 or 500 as the count; nothing the page sends reaches a path.

## 6.13.115 (2026-12-08)

SVX tab: the bridge node is found again. This is a release: a fix in what the checks read.

- **"USRP ports mirror rpt.conf" failed on a working node.** The SVX tab's reader of `rpt.conf` took only a bare section header (`[1900]`), so a node with a template (`[1900](node-main)`, the ASL3 form and the one 44helper's **Add SvxLink bridge node** writes) was never seen, and its `rxchannel` line was counted under the section before it. Headers with a template are read now. The three checks that run only once the bridge node is found (loaded in Asterisk, the dialplan line, the `[nodes]` line) show again.
- **"Logged in to the reflector": a hint for `Protocol error`.** When SvxLink's last disconnect says `Protocol error`, the fix line says the two ends most likely run different protocol versions, instead of the wrong password, port or certificate hint.

## 6.13.114 (2026-12-07)

SVX tab: **Copy all**. This is a release: new page logic.

- A **⎘ Copy all** button beside Refresh copies every card on the SVX tab as text, built from the last load and the form, not from the screen: the Checks (status, check, detail and each fix line, with the counts), the Callsign card (the callsign in `svxlink.conf`, a callsign typed but not set, and the last result shown), Connect to a reflector (the reflector now set, whether a password is set, and what is in the form) and the Config editor (the open file, with "unsaved changes" when it differs from the saved one, or the list of files when none is open).
- **Passwords are never copied.** The password field is left out, and in the editor's text every `NAME=value` line whose name has KEY, PASS, PASSWD, PASSWORD or SECRET in it (`AUTH_KEY`, EchoLink's `PASSWORD`) and every JSON value with such a name shows `<hidden>`. The editor's own Copy still copies the file as it is.
- The copy has the same header (title, SysMon version, time) as the Ports, Services, Overview and Hardware copies.

## 6.13.113 (2026-12-07)

Clean-up after 6.13.112. This is a release: code that nothing could reach any more is removed. Result: 31,550 -> 27,504 lines.

- **The rest of the console is gone.** The Console tab's troubleshooting checks (`_ts_*`, about 60 checks) and its screen summaries (`_cs_*`) put themselves in lists through the `_ts` and `_con_sum` decorators, so they stayed when the tab went: nothing read those lists any more. They are removed with the decorators, the lists and the code only they used: the page self-check (`_selfcheck_one`, `_SELFCHECK_ROUTES`, `_SelfCheckHandler`), the dialplan explorer (`_dpx_*`) and the `iax.conf` readers (`_iax_*`, `_dvsm_read_iax_conf`). They are added to `archive/sysmon/full/console/server.py.txt`.
- **Two unused helpers** that nothing called removed: `_process_umask` and `_TEMPLATE_SECTION_RE`.
- Unused imports `ast` and `timedelta` removed.
- Nothing a user sees changes.

## 6.13.112 (2026-12-07)

DVSM, Security and Console tabs removed (full build). This is a release: three tabs, their routes and `--selftest` are gone. Result: 37,869 -> 31,550 lines.

- **DVSM tab removed:** the tab, its Edit-page checkbox, route `/api/dvsm` and the code only it used (the four account cards and the compatibility checks). The DVSM card helpers that STFU, M17, SVX and Zello also use are kept.
- **Security tab removed:** the tab, its Edit-page checkbox, the 14 checks, route `/api/security/checks`, and `--selftest` (which ran only those checks). On Overview, the owner and unit-mode cells no longer link to it; their hover text is unchanged.
- **Console tab removed:** the tab, its Edit-page checkbox, the Asterisk console and its WebSocket, the troubleshooting buttons, the bundled terminal (`/static/xterm.js`, `/static/xterm.css`, `/static/addon-fit.js`) and routes `/api/console/*`. A node set up earlier keeps `/etc/sysmon/console.enable` and `/var/lib/sysmon/console-home` on disk; nothing reads them now.
- **The removed code is kept** in `archive/sysmon/full/` (`dvsm/`, `security/`, `console/`): the panel, styles, page script and server code of each, as they were in 6.13.111.
- **Saved tab lists:** a Visible Tabs list from an older version that names these tabs still loads; the names are dropped. The self-check (`_SELFCHECK_ROUTES`) no longer calls the three routes.
- SysMon no longer carries `_ws_frame` and `_WSProtocolError` (they served only the console), so `USED_BY` in `shared/confio.py` lists 44helper alone for them. Unused imports (`base64`, `fcntl`, `hashlib`, `hmac`, `select`, `stat`) are gone.

## 6.13.111 (2026-12-07)

SVX and M17 tabs follow 44helper. This is a release: a route gains an action and the page logic changed.

- **SVX, Connect to a reflector now matches 44helper's step 11 again.** When 44helper set SvxLink up with its own radio and "Radio also joins the reflector" (`/etc/44helper/44helper.conf`, `[svxlink]` `use=radio`, `radio_reflector=yes`), `[ReflectorLink]` `CONNECT_LOGICS` now keeps that radio logic (`<logic>:9:TG`) as 44helper writes it. Before, a connect from SysMon took the radio out of the reflector link. A node with no such answer is a bridge, as before. The callsign is still read from `svxlink.conf` the same way as 44helper does it; the "no callsign" message now points at the new Callsign card and at 44helper's step 8 and Set everywhere.
- **New Callsign card on the SVX tab.** It writes a callsign the same way as 44helper's Identity card, Set everywhere: `CALLSIGN` in `[SimplexLogic]`, `[RepeaterLogic]` and `[ReflectorLogic]`, `CALL` in `[UsrpLogic]` of `svxlink.conf` and of `svxlink.d/UsrpLogic.conf`, and the EchoLink callsign in `svxlink.d/ModuleEchoLink.conf` (its `-L` or `-R` kept). Only lines that are already there change, quotes are kept, and commented lines are left alone. It lists the changes first and asks; each written file keeps its previous version, so the Config editor's Restore previous can undo it. `svxlink-usrp` is not restarted.
- **New Callsign card on the M17 tab.** The same for `USRP2M17.ini` `[M17 Network]` `Callsign`, keeping anything after the call (the module letter). `usrp2m17` is not restarted. Node Controller writes its own callsign into this line on its next M17 connect or disconnect, and the card says so.
- The functions that find and rewrite the callsign lines (`_cfgr_managed_mask`, `_cfgr_id_parse`, `_cfgr_id_render`, `_cfgr_setcall_new`, `_cfgr_setcall_file`, `_cfgr_set_callsign_value`) are exact copies of 44helper's, listed in `PY_COPIES` in `ci/check_repo.py`, so a change to one fails CI until the other matches. A callsign is 3 to 7 letters and digits with at least one digit, as in 44helper.
- The M17 "Callsign configured" check's fix text no longer points at the old ASL-DVS-M17 dashboard.
- `/api/svx` and `/api/m17` take `{"action": "callsign", "callsign": "...", "apply": false|true}` (root login, like the other actions): `apply: false` returns the list of changes, `apply: true` writes them.

## 6.13.110 (2026-12-02)

Shared-code tidy-up. This is a release: functions were renamed (no change in behaviour).

- **`_ts_udp_listeners` renamed to `_udp_listeners`**, the name the Pi Zero 2 W build uses for the same code. Nothing a user sees changes.

## 6.13.109 (2026-12-01)

Shared login sessions. This is a release: the session code changed.

- **The shared session code.** Logins, session checks, sign-out and the failed-login wait now go through the shared `auth_*` functions in `shared/confio.py`, the same code Node Talker and Node Monitor use for `/run/asl_dvs/auth_session.json`. The old local copies (`_shared_auth_mutate`, `_sess_load`, `_sess_save`, `_lock_wait_for`) are gone. The file's layout, the cookie, the 5 s doubling to 300 s wait and the session tiers are unchanged, so nodes running older versions still read the same file.
- **A session store that cannot be written** (for example `/run/asl_dvs` not writable) now keeps sessions in memory for this tool and logs it once. Before, every check started from an empty store, so no login could last.
- The extra in-process lock is gone: each call opens its own handle on the file and `flock` already makes them wait for each other.
- The console's alive probe still never extends a session (`touch=False`).

## 6.13.108 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 6.13.107 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc`, `_pyc_for`, `_read_wifimon_shutdown_state`, `_ws_frame` and `_WSProtocolError` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour), and the firewall functions are now checked against it too.

## 6.13.106 (2026-11-23)

Status dots on the Tunnel card. This is a release: a route gains a field and the page logic changed.

- **Status dots on the Tunnel card.** The `wg0` line is green when the interface is present and red when it is not. The Handshake line is green up to 3 minutes old, amber up to 15 minutes, red when older or when there has been none (it then reads `Handshake: none`). Address and Transfer carry no dot.
- `/api/overview` `tunnel` gains `handshake_age` (seconds, or `null`).

## 6.13.105 (2026-11-23)

A Tunnel card on the Overview tab, asked for by name for the full build. This is a release: a route gains a field and the page logic changed.

- **New Tunnel card on the Overview tab**, below the Pinned Services cards. It shows only the connection state, as 44helper's Tunnel / wg0 card does: `wg0 interface present` (or `not present`), `Address`, `Handshake` and `Transfer`. It is left out when the node has no WireGuard (no `wg0` interface and no `/etc/wireguard/wg0.conf`).
- `/api/overview` carries one new key, `tunnel` (`null` without WireGuard). Nothing else changes.

## 6.13.104 (2026-11-23)

Faster page and fewer processes (full build). This is a release: replies carry a new header and two Asterisk reads take another route.

- **No process for the registration and link checks.** `rpt show registrations` and `rpt lstats` go through one kept Asterisk manager (AMI) connection instead of starting `asterisk -rx` each time, with the command line as the fallback. The code is the shared one in `shared/confio.py`.
- **The page is cached by tag.** `/` carries an ETag and `Cache-Control: no-cache` and answers 304.
- **`X-Work-Ms`** on every GET reply, the server's own time.
- Nothing else changes.

## 6.13.103 (2026-11-22)

The **Cockpit** quick link opens **https**, like Node Mon. This is a release: the address a link opens changed.

- Cockpit opens `https://<host>:9090/`. The other quick links are unchanged (Node Controller stays on http, DVSwitch and USRP2M17 are on port 80).
- This is the SysMon full build; the other build got the same change in its own release.
- Nothing else changes.

## 6.13.102 (2026-11-21)

The Node Mon quick link opens **https**, because Node Monitor serves TLS only from 0.7.0. This is a release: the link's address changed.

- **Node Mon** opens `https://<host>:7777/`. The other quick links are unchanged.
- Node Monitor's certificate is self-signed unless the node has a CA-signed one, so the browser shows a warning the first time.

## 6.13.101.1 (2026-11-16)

The Node Monitor quick-link button reads **Node Mon** instead of Nodemon. This is a cosmetic build: the button's text changed and nothing else, so the file name stays and it does not go to stable on its own.

- The button still opens Node Monitor on port 7777, in the same place. Node Monitor's own title stays "Node Monitor".
- Nothing else changes.

## 6.13.101 (2026-11-16)

A new **SVX** tab for SvxLink, the bridge between the node and a reflector. Full build only. This is a release: a tab, a route and page logic are new.

- **Checks** card. Each row is PASS, FAIL, WARN or INFO with one line on what to do. It runs when the tab opens and on Refresh, not in the background. The header shows the count. Rows: the SvxLink build and `svxlink-usrp` running; `svxlink.conf` reads cleanly; the reflector settings; the reflector reachable (a short TCP connection to its port); logged in (from the SvxLink log); the SvxLink USRP ports mirroring a node in `rpt.conf`; that node loaded in Asterisk; its `exten => N,1,Rpt(N)` line (the old `rpt,N` form fails); its `[nodes]` line has a host and the port Asterisk really uses; the control device Node Controller's SVX tab needs; the bridge UDP ports closed to the network; warnings in the log; the talkgroup now selected.
- **Connect to a reflector** card, the same change as 44helper's SvxLink step 11. It sets `[ReflectorLogic]` (host, port, the callsign already in the file, the password, default talkgroup, monitored talkgroups), adds `[SvxCtrlLogic]` and `[ReflectorLink]` and the `LOGICS` and `LINKS` entries, and restarts `svxlink-usrp`. A blank password keeps the one already set. A copy of the first version is kept as `svxlink.conf.44helper-bak`. Safe to run again.
- **Config editor** card. A plain text editor for the SvxLink files (`svxlink.conf`, `svxlink.d/*.conf`, the other `.conf` and `.json` files next to it). Save checks the file first and refuses one with a comment after a value, a name in `LOGICS` or `LINKS` with no section, a port that is not a number, bad JSON, Windows line endings or an empty file. Each save keeps the previous version; **Restore previous** swaps it back, and again to undo that. It never restarts the service by itself.
- The tab is listed like STFU, M17 and Zello and can be hidden on the Edit tab. Nodes that saved a tab list before this release get it once; after the next Edit save the choice is theirs.
- All three need the root login to change anything. Routes: `/api/svx` (read the checks), and the same path for read, save, restore, restart and connect.
- The Pi Zero 2 W build is unchanged. Manuals are unchanged.

## 6.13.100 (2026-11-16)

The Allmon3 quick-link button in the bar under the header is replaced by **Nodemon**, which opens Node Monitor (port 7777). This is a release: the page's link table changed.

- **Nodemon** takes the first place in the bar and opens `http://<this node>:7777/`, like WifiMon and Cockpit, which are fixed buttons too. It does not check whether Node Monitor is running first.
- **Allmon3** is no longer offered in this bar. SysMon's Allmon3 settings editor is unchanged.
- The DVSwitch, Cockpit, USRP2M17, WifiMon and Node Controller buttons are unchanged.
- Nothing else changes.

## 6.13.99 (2026-11-13)

SysMon (full build) is served over HTTPS, the way Node Talker and the Pi Zero 2 W build are. This is a release: the server and the Edit page changed.

- **HTTPS is on by default.** SysMon makes a self-signed certificate on first start (kept in `/etc/asl_dvs/sysmon_tls`, valid 10 years, for this node's name and addresses). The browser shows a certificate warning once.
- **One port.** An `http://` address on the same port is sent on to `https://`, so old bookmarks and links from the other tools keep working. Plain HTTP from the node itself (the health check, scripts, tunnels) is answered as before.
- **Edit page, Server: "Use https".** Untick it to go back to plain HTTP; the page asks for a restart of sysmon to apply it. The setting is `https` under `[server]` in `/etc/sysmon/sysmon.conf`.
- **If the certificate cannot be made or loaded** (for example openssl is missing) SysMon serves plain HTTP and the login page says so.
- **Safer cookie.** Over https the login cookie is Secure and named with `__Host-` in front.
- **A refused request no longer drops the connection.** When SysMon answered a POST without reading its body (not logged in, locked out), the unread bytes made the closing connection reset on https. SysMon now reads the rest of a small body before it closes.
- **The health check follows https.** The check that keeps systemd's watchdog fed connects to the address SysMon is bound to, which is not always this node's loopback; over plain HTTP it would have been sent on to https and read as a dead server. It now uses https when SysMon does.
- **Common code.** The HTTPS handling is the `tls_*` code in `shared/confio.py`.

## 6.13.98 (2026-11-13)

The full build's login sessions and lockout follow the common model (`shared/confio.py`), the same as the Pi Zero 2 W builds (Node Controller 9.3.116-pi02w, SysMon 6.13.87-pi02w). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use (before, its life was fixed at the login).
- **Any Log Out ends every session**, on Node Controller and SysMon alike (they share one login).
- **A root password change ends every session.**
- **Only a hash of each session's key is kept** in `/run/asl_dvs/auth_session.json` (at most 50 sessions).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s (before, a flat 15 minutes after 5 mistakes in 5 minutes); a login that works clears it. The lock is shared by Node Controller and SysMon.
- **The Console's alive check no longer extends a session.** The Console tab asks the server every few seconds whether the login is still good; that probe used to count as use, so an open Console tab kept a login alive for ever. It now only looks.
- **Mixed versions keep working.** The shared file keeps its three old parts (`sessions` with a number for every entry, `failures`, `locked`) and adds `meta` and `lock`. A session written by an older build is accepted once and moved to a hashed entry; a lock written by an older build is honoured; an older build does not recognise a session issued by this one, so on a mixed node each page asks for the password once.
- **Names kept** for SysMon's Security tab: `_SESSION_COOKIE_NAME`, `_require_auth` and `/api/login`.
- **Nothing else changes.** Same password, same login request.

## 6.13.97 (2026-11-13)

The login screen is the same as in the other tools and has an eye button in the password field. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". The style comes from one shared block of code, the same as in the pi02w builds and the common tools; the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before.

## 6.13.96 (2026-11-11)

A fact check of the text on every tab, against the code and against the AllStarLink, Asterisk and Raspberry Pi documentation. The full build already has everything the Pi Zero 2 W build has; nothing needed porting.
- **Security: `/etc/asterisk` owned by `asterisk` passes.** The `/etc/asterisk` permissions check warned when the folder's owner was not root. ASL3 runs Asterisk as the `asterisk` user, which saves tune settings into that folder itself, so an owner of `root` or `asterisk` now passes. The fix text no longer says `chown root:asterisk`, which would stop Asterisk saving there.
- **Security: ASL3 is on Asterisk 22.** The AMI and chan_sip explanations said ASL3 is built on Asterisk 20. It was until March 2025 and has been on Asterisk 22 since, so CVE-2024-42365 and chan_sip only concern a node that has not been updated.
- **Security: AMI sample settings.** ASL3 ships `manager.conf` with `enabled=yes` and `bindaddr=127.0.0.1`. The text said the shipped sample binds `0.0.0.0` with AMI on; that is Asterisk's own sample, and it has `enabled=no`.
- **Security: USRP port order.** The fix text for an exposed USRP port wrote the `rxchannel` ports as `<local>:<dst>`, using USRP2M17.ini's names, which reads the wrong way round for Asterisk. It now says `USRP/127.0.0.1:<bridge port>:<Asterisk port>`, with the stock `34001:32001` as the example.
- **Security: why Asterisk is exempt.** The non-root check said Asterisk needs root on ASL3. It does not: systemd starts it as root and it drops to the `asterisk` user by itself, so its unit has no `User=` line. The exemption stays; the reason is corrected.
- **Security: what the tab reads.** The note under the checks now also names the local `asterisk -rx` and `fail2ban-client` commands, which two checks run.
- **Firewall guide.** ufw is not the Debian or Raspberry Pi OS default (it is Ubuntu's; on those it is not installed until you add it). The ASL3 Pi appliance image runs firewalld with its own `allstarlink` zone and already allows IAX2; only an `apt` install on plain Debian or Raspberry Pi OS has no firewall. IAX2 `4569/udp` is for links between nodes; registration goes out over HTTPS and needs no open port.
- **Hardware: ALSA Cards note.** The Playback note said to set `devusb = hw:CARD,0` in `chan_simpleusb.conf`. There is no such setting or file: chan_simpleusb finds its card by USB port (`devstr` in `simpleusb.conf`).
- **Hardware: Clock note.** Reads "A Raspberry Pi has no clock battery unless one is added" (was "The Pi Zero 2 W", which the full build may not be running on).
- **DVSM: USRP card.** The notes named `analog_bridge.cfg`; the file read is `Analog_Bridge.ini`. "Host (local)" said to use it when DVSM runs on this node; it is the address Analog_Bridge sends its audio to. The ports are Analog_Bridge's, not Asterisk's.
- **DVSM: Compatibility Checks.** `remote_dtmf_allowed` and `phonesendlinks` are HamVoIP settings that ASL3 does not read (their rows are removed, below). `propagate_phonedtmf` is an ASL3 setting too (the row said HamVoIP). The `requirecalltoken` row no longer says DVSM handles call tokens automatically, which could not be confirmed; it says what applies when the line is not set.
- **DVSM: Node Mode.** The Username note says the number shown is this node's own, for reference; DVSM needs a different, unused one.
- **STFU: port.** The BM Port default shown, and written into the sample stanza, was 62031, the MMDVM hotspot port. STFU uses BrandMeister's Open DMR Terminal port, 54006.
- **STFU: ports are AMBE, not USRP.** The port group is named "AMBE Ports (Analog_Bridge)": STFU exchanges AMBE frames with Analog_Bridge. The sample stanza uses DVSwitch's own spelling (`txPort`, `rxPort`) and defaults (36100, 36103).
- **STFU: Talker Alias and Log Level.** Talker Alias is text sent with each transmission (27 characters at most), not a 1/0 switch. Log Level is 0 none, 1 debug, 2 message, 3 info, 4 warning, 5 error, with 3 the default (the tab said 1 normal, 2 debug).
- **STFU: no subscriber file.** STFU has no `subscriberFile` setting (the DMR ID list belongs to Analog_Bridge), so the Subscriber File row, its check (which warned on every node) and the line in the sample stanza are removed.
- **STFU: install.** The fix text says to install the `stfu` package (`sudo apt install stfu`); it described downloading `STFU.armhf` and copying a unit file by hand.
- **IAX users are found: templates and included files.** `iax.conf` stanzas such as `[iaxrpt](!)` and `[KD8PGK](iaxrpt)` did not match the section reader, so their settings were attached to the stanza above, and the `#tryinclude` files ASL3 keeps its IAXRpt users in were never read. The DVSM IAXRpt and IAX2 Direct cards then said "No user section with secret= found", and the IAX2 secret check never graded those secrets. Sections with a template list are now read, templates are inherited, and `#include` / `#tryinclude` files are followed (up to three deep, only inside `/etc/asterisk`).
- **DVSM: `requirecalltoken`** is read from the user section the cards use (template included), not only from `[general]`.
- **DVSM: Node Mode** no longer shows this node's own number and registration password as the account to enter. It says to use a separate unused node and its own password, and the badge is INFO.
- **DVSM: the `remote_dtmf_allowed` and `phonesendlinks` rows are removed.** They are HamVoIP settings that ASL3 does not read.
- **DVSM: the USRP note** no longer says DVSM and the node's Asterisk link cannot share Analog_Bridge's ports; that could not be confirmed.
- **STFU: new checks.** A warning when BMPort is 62030 or 62031 (hotspot ports), and when TalkerAlias is longer than 27 characters.
- **Security: Asterisk version.** The AMI check notes the installed Asterisk version and whether CVE-2024-42365 applies to it (`asterisk -V`).
- **Zello: Work mode.** The "Private key readable" and "Issuer set" checks failed in Zello Work mode, which does not use them. They now pass with "not needed for Zello Work", the group is labelled "Zello Free only", and no Free WebSocket address is shown as the default in Work mode.
- The tab colour table gains `m17`, `security` and `console`, so closing a detail panel returns to those tabs with their colour.
- A second, unused `loadTab_journal` line is removed.

## 6.13.95 (2026-10-28)

The full-build port of the Pi Zero 2 W SysMon's upgrades that were not in the full build yet (6.13.68, 6.13.71 to 6.13.73 and 6.13.76-pi02w), and a theme switch. The full build keeps its Console, Net, Firewall, Zello and Security tabs.
- **DV Gateway Logs card** on the Journal tab (6.13.68-pi02w): the ircDDBGateway, MMDVM_Bridge, YSFGateway, P25Gateway, NXDNGateway and USRP2M17 log files (from each `.ini`'s `[Log]` settings, under `/var/log` only), and the Analog_Bridge, STFU, netcheck and ircddbgatewayd journals, each with Open and Copy; Copy for agent and Download .txt for the last 50 lines of every log. The journal pop-up opens files too. The service panel's Status box gets Copy. New routes `/api/logs/list`, `/api/logs/read` and `/api/logs/agent` (login needed, read only).
- **ASL field in the header** (6.13.71-pi02w), next to Pwr: `REG`, `WAIT`, `NOT REG`, `ASL DOWN` or `—`, with how long it has been in that state; hover for each node, click for the Reg tab. While not registered the background poll checks `rpt show registrations` every 10 s instead of 30 s. The Reg tab refreshes itself every 15 s while it is open, and its live rows say how long a node has not been registered.
- **Registered as** (6.13.72 and 6.13.73-pi02w): the Reg tab shows the address and port the AllStarLink server sees each registered node at (the Perceived column), and whether that is the 44Net tunnel, your public address or a private one.
- **Node Talker under either name** (6.13.76-pi02w): the Node Talker card finds `nodetalker` or `nodelisten` (service, program, settings, `rpt.conf` audio line, feeder process), and Restart restarts whichever is installed.
- **Shared launcher.** The service starts through `/usr/local/bin/asl_dvs_launch.py` (as in 6.13.67.3-pi02w and the other tools), and stale `.pyc` files are cleaned up on install and uninstall.
- **Dark and light mode.** A Dark / Light switch at the bottom of the Edit tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 6.13.94 (2026-10-28)

- **Find in every editor.** The file editor (Asterisk, Allmon3, DVSwitch and app config files, and unit files) has a Find bar in its header, next to Save. The All Visible Config Files view (ASL and DVS AllConf) has one next to Copy All. The Edit tab's Pinned Services box, the DVSwitch.ini (STFU) editor, the M17 editor and the Zello editor have one under the text. Type to search; Enter and Shift+Enter (or ▲ Prev and ▼ Next) step through matches; the count shows "2 of 5" or "No matches"; Escape clears it. The bar clears each time a file opens.
- **Find scrolls to the match.** The first match, and each Next or Prev match, scrolls into view. The position is measured from the text, so wrapped lines and the padding above the file text do not put the match off screen.
- **File editor on top.** The editor does not scroll as a whole, so the header with the file name, Find, Save and Copy stays pinned above the path bar and the file text, and opens above the offline bar and the other panels. Toast messages still show above it.

## 6.13.93 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that SysMon's port (9999, or the port in its config) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 6.13.92 (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.

## 6.13.91 (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK System Monitor" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 6.13.90 (2026-10-27)

- **Log Out in the header.** A Log Out button sits beside the uptime, as in Node Controller. It signs out the same way as the Logout button on the command bar.
- **Node Controller.** The nav button that opens Node Controller reads "Node Controller" (was "Node Control").

## 6.13.89 (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK System Monitor" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 6.13.88.2 (2026-10-27)

- **Header and page names.** The header, the login card and the page title read "System Monitor". Cosmetic only; no change in behaviour.
- The header sub-line drops "Node Control". The ASL-DVS tab keeps its name.

## 6.13.88.1 (2026-10-27)

- **Smaller type and the shared look.** The text is set in Readex Pro (built into the page), with one size scale for the whole page, so the tabs, buttons and cards fit more on screen. The header matches Node Control: the sub-line now starts with "Node Control". The Global Actions bar wraps on a phone instead of running off the right edge. The ASL-DVS tab keeps its name. Cosmetic only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 6.13.88 (2026-10-19)

- **Code cleanup, no change in behaviour.** Reboot and Shut down share one
  handler instead of two copies of the same code, and the troubleshooting checks run their
  commands through the same helper as the rest of SysMon instead of its own
  identical copy.

## 6.13.87 (2026-10-19)

The full-build port of 6.13.74-pi02w: a **Node Listen** card at the bottom of the
ASL-DVS tab. The code is the same as the fork's. SysMon does all the checks itself;
Node Listen is not changed and any version of it works.

- **Service:** whether `nodelisten.service` is running, and the version from its
  `/api/health` page (no login needed).
- **Listen ports** (from `ss`), with the ports read from
  `/etc/asl_dvs/nodelisten.conf` (Node Listen's defaults when it is missing): the web
  port (8993/tcp), node audio in (6200/udp on 127.0.0.1), push-to-talk audio back
  from node 1921 (34018/udp), and, when push-to-talk is on, Asterisk's 32018/udp. A
  port held by another program shows as a port conflict.
- **Connection checks:** the web page answers on 127.0.0.1 (and on HTTPS when HTTPS
  is set); the main node's `outstreamcmd` hook points at Node Listen's UDP port; the
  feeder process is running; node 1921's `rxchannel` and whether it is linked to the
  main node (`rpt lstats`); internet access (`allow_wan`), with a warning when it is
  on without HTTPS.
- **Connected browsers:** each address connected to the web port, marked LAN,
  internet or this Pi, with a **Disconnect** button (`ss -K`; their page tries again
  in 3 s if they are still listening).
- **Buttons:** Restart nodelisten, Unlink 1921 (Node Listen links it again within
  20 s while it runs), Open Node Listen, Refresh and Copy. A node without Node
  Listen shows "not installed".
- The Self-check covers `/api/nodelisten` too.

## 6.13.86 (2026-10-14)

The full-build port of Pi Zero 2 W SysMons 6.13.69-pi02w and 6.13.70-pi02w
(reliability plan, Stages 3 and 6). The code is the same as the fork's.

- **Connection limits that refuse instead of queue.** Past 24 open
  connections, or 12 from one address, a new connection is refused at once,
  with no thread. Before, each extra connection got a thread that waited on a
  semaphore. Refusals are logged at most once a minute.
- **Node Health card** at the top of the Hardware tab (`/api/health`, login
  needed, cached 30 s), included in "Copy hardware report":
  - **Clock sync.** The Troubleshoot tab's Clock check stays; this one keeps
    both builds alike.
  - **Out-of-memory kills** since boot, with the last victims.
  - **Memory:** available and swap.
  - **Disk and logs:** root free space, journal size, `/var/log` size.
  - **Memory per service:** state, memory and restart count for the suite,
    Asterisk and the bridges.
  - Thresholds as in 6.13.70-pi02w. They fit the larger Pis too: the memory
    limits are absolute (64 MB / 32 MB), so they warn only when memory is
    really short.
- **A systemd watchdog that checks the web server.** "ready" is sent once the
  web server listens. "alive" is sent only while the background poll ran in
  the last 180 s and SysMon's own new `/healthz` (no login) answered in the
  last 25 s. Before, the poll sent both, so a hung web server went unnoticed,
  and one poll pass slower than 30 s got SysMon killed.
- Ported with the fork's own diff. Nine of ten parts applied as they were;
  the route table had different neighbours (the Reg routes), so those two
  lines were placed by hand.
- Tested: the fork's tests run against this file:
  - connection limits (4)
  - health checks and heartbeat (9), with a real server and a real notify
    socket
  - the Hardware tab in headless Chromium: the card first, no script errors,
    no horizontal scroll at 390 px
  - `ci/check_repo.py`

## 6.13.85 (2026-10-14)

Text only. Two hints in the Console's **Half tunnel** checks said "Use Undo now on
44helper's Firewall tab". 44helper 0.0.196 moved the half tunnel card to its Full
Tunnel tab, so the hints now say that. Nothing else changes.

## 6.13.84 (2026-10-13)

Console -> Troubleshooting: a new **Half tunnel** group, between Network and
Dashboard. It has the outside-view checks from 44helper's half-tunnel card (checks
1, 4, 5, 6 and 11–14), so a node with the half tunnel on can be checked from
SysMon. They are read-only and need no 44helper. Run all and Copy report include
them.

- Each result shows the half-tunnel state (not set up, test running, or on)
  and the 44 address from wg0.conf.
- **Tunnel is up:** the last WireGuard handshake. Under 3 minutes passes, never
  is a warning, older fails. No wg0.conf at all is info.
- **Internet uses the normal link:** where `ip route get 1.1.1.1` goes. Into wg0
  fails with the half tunnel on, and is info without it (a full tunnel).
- **DNS works:** looks up allstarlink.org and register.allstarlink.org.
- **LAN tools respond:** the Dashboard, SysMon, instmon and 44helper ports that are
  listening must answer, and their replies to the LAN gateway must leave by the
  LAN link, not wg0.
- **DVSwitch connected:** MMDVM_Bridge / Analog_Bridge running, and the DMR login
  lines in the newest MMDVM_Bridge log.
- **usrp2m17 connected:** the service is running.
- **ASL registration shows your 44 address:** `rpt show registrations` (or `iax2
  show registry`). A missing 44 address is a warning, since it can take a few
  minutes. Without a half tunnel it is info.
- **EchoLink logged in:** the directory list from `echolink dbdump`. Empty is a
  warning. EchoLink off is info.
- 44helper's own wait state shows as a warning here, and its skip as info.
- Tested: mocked unit tests for every result of each check (pass, warn, fail,
  info), the three half-tunnel states and the catalog order. `py_compile` and
  `pyflakes` are clean.

## 6.13.83 (2026-10-13)

Easier to read: the grey-blue text is white, successes are green and failures are
red, from the Pi Zero 2 W build (6.13.67.17-pi02w), plus the tabs only the full
build has. Only text colours change. The ASL-DVS tab is unchanged.

- **Grey-blue to white `#ffffff`:**
  - `--text` (was `#d0dff0`)
  - the typed-in `#9fb4cc`, `#c8d8e8`, `#5a7898`, `#3a5278`, `#cfe3ff`,
    `#2a4060` and `#c98a92`
  - on the full-only tabs: the network console text (was `#d8e0f0`) and its
    pills (was `#8aa0c0`)
- **Failures to bright red `--red`:**
  - the radio dialog errors, panel load errors, the alert bar and the shutdown
    message (they were `#f88`, `#ff6b6b` or `#ffb0b8`)
  - the network console's error line (was `#ff6b6b`)
- **Hardware checks and Security rows:** the dark detail text is bright green,
  amber and red (was `#007a50`, `#7a5800` and `#7a2030`).
- **Network console results** use the standard colours: pass is green (was
  `#3ddc84`), warn is amber (was `#ffb020`) and fail is red (was `#ff5c5c`).
- Results that were already green or red are unchanged.
- **Tested:**
  - The page in headless Chromium, before and after: body text
    `rgb(255,255,255)`; success details and console pass `rgb(0,255,176)`; failure
    details and console errors `rgb(255,61,90)`; no script errors.
  - The ASL-DVS mentions are unchanged in number.
  - `node --check` on the page JavaScript.

## 6.13.82 (2026-10-13)

SysMon checks the USRP pairs on its own, as the Pi Zero 2 W build does since
6.13.67.16-pi02w. 44helper's Port check can now be verified on a full-build node.

- **DVSwitch tab**, Analog_Bridge card: a new **USRP pair with rpt.conf** row.
  - Pass when an rpt.conf node has `rxchannel = USRP/127.0.0.1:rxPort:txPort`.
  - Fail when the node's ports don't mirror `[USRP]`, or no node uses them.
- **New command-line flag** `--usrp-pairs`: prints the pairing of rpt.conf,
  Analog_Bridge.ini and USRP2M17.ini as one `USRP-PAIRS-JSON:` line, then exits.
  44helper's **Verify with SysMon** button runs it.
- The code is the same as the Pi Zero 2 W build's.
- Tested:
  - The same mock cases as the Pi Zero 2 W build: SysMon and 44helper agreed in
    every case.
  - The new DVSwitch row.
  - The flag with no config files.

## 6.13.81 (2026-10-13)

SysMon's ASL-DVS tab is named **ASL-DVS** again (it was "Node Controller" in
6.13.80): the tab button, its Edit-page checkbox and the "Hide from ASL-DVS tab"
labels. The tab is an exception to the "Node Controller" naming. Nothing else
changes. The same change is in the Pi Zero 2 W build (6.13.67.15-pi02w).

## 6.13.80 (2026-10-13)

The Phone tab and D-Star card fixes from an audit against Dashboard 9.3.77 and
ircDDBGateway's source, and the "Node Controller" naming. The same change is in the Pi Zero 2 W build (6.13.67.14-pi02w).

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
- Tested against the files Dashboard 9.3.77 writes for a Hams Over IP and a
  VoIP.ms network (helper scripts missing, present and world-writable), four
  `/etc/ircddbgateway` cases (keys left out, DExtra off, ircDDB off, only
  ircDDB 2 on), and the page in headless Chromium (no script errors).

## 6.13.79 (2026-10-12)

Knows the Dashboard by its new name, `nodecontrol`, as well as the old
`asl_dvs_dashboard`. The same change is in the Pi Zero 2 W build (6.13.67.13-pi02w).

- Services tab: the pinned Dashboard row follows whichever unit is installed.
  A saved list that still says `asl_dvs_dashboard.service` keeps working; it
  shows `nodecontrol.service` once the Dashboard has been renamed (on SysMon's
  next start; Full Update restarts SysMon after the Dashboard). The default list
  for a new node names `nodecontrol.service`.
- Security tab: the Dashboard login check finds the Dashboard through
  `nodecontrol.service` or `/usr/local/bin/nodecontrol.py` first, and the
  root/non-root unit lists include both names.
- Troubleshoot tab: the Dashboard's file and version are found at
  `/usr/local/bin/nodecontrol.py` and through whichever unit is installed.
- Tested with mocks: the pinned row with neither unit, the old one, the new
  one and both; the default list.

## 6.13.78 (2026-10-12)

Standard install layout (same as instmon 2.40.0, wifimon 5.29 and 44helper
0.0.180). The same change is in the Pi Zero 2 W build (6.13.67.12-pi02w).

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

## 6.13.77 (2026-10-11)

- M17 tab, sample `USRP2M17.ini` stanza: when `[M17 Network]` has no `LocalPort`,
  the sample now fills in `17010`, the port the full Dashboard writes from 9.3.74.
  It used to fill in `32010`, which is the P25 bridge's port. Same fix as SysMon
  Pi02w 6.13.67.10.
- Tested: the sample stanza with an empty config and with a set `LocalPort`.

## 6.13.76 (2026-10-11)

- Config editor **Thresholds**: "CPU warn %" and "RSS warn MiB" now do
  something. In a service's detail panel the CPU and memory badges turn amber
  with a ⚠ when the service is at or over them. Before, both were saved but
  never read, and the badges were always plain.
- All four thresholds (with NRestart warn and crit) now load from the saved
  config when the page opens. Before, NRestart warn and crit were only picked up
  after a Save in the editor, so after a reload the badges used the built-in
  3 and 10 whatever was saved. A blank or non-numeric value keeps the default.
- Same fix as SysMon Pi02w 6.13.67.11.
- Tested in headless Chromium with the API mocked: badges below, at and over each
  threshold, loaded from config on page start, and changed by a Save.

## 6.13.75 (2026-10-11)

- Firewall tab, **Enable ufw** now asks first, like Disable ufw. The prompt says
  that incoming traffic without an allow rule will be blocked, this page and the
  Dashboard included.
- Before it turns ufw on, SysMon checks the rules ufw has (`ufw show added`) for
  an allow or limit rule on the SSH port (from `sshd_config`, 22 if unset; `ssh`
  and `OpenSSH` count for 22). If there is none it adds `ufw allow <port>/tcp`
  first, and says so in the result. If adding that rule fails, ufw is not
  enabled. Before, Enable ran `ufw --force enable` straight away, which could
  shut out SSH on a node with no rules.
- Tested: 14 checks of the rule matching (port, profile names, `from ... port`,
  udp-only and deny rules, a non-default SSH port) and the enable flow with
  `ufw` mocked.

## 6.13.74 (2026-10-07)

- Hardware tab video options now survive an update, same as SysMon Pi02w
  6.13.67.9. `--uninstall` saves which of "Disable HDMI and video driver" and
  "Lower GPU memory" were on, in `/etc/sysmon/boot_restore.json` (mode 600, with the
  time), and still restores the stock `config.txt`. `--install` puts them back if
  that file is under 30 minutes old, then deletes it. The first update from an
  older SysMon falls back to SysMon's own `config.txt.asl_dvs.bak` when it is under
  30 minutes old and the service file is gone (an install after an uninstall, never
  an install over a running SysMon). Covers instmon's Full Update and Update, a
  manual reinstall, and the 44helper reinstall job.
- Tested: 17 checks of the save and put-back logic and 6 end-to-end checks that
  run the real `install_service` and `uninstall_service` against a sandbox.

## 6.13.73 (2026-10-07)

- Screen-size fixes, same as SysMon Pi02w 6.13.67.8, found sweeping every tab at the Galaxy Tab S6 Lite's widths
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

## 6.13.72 (2026-10-07)

- Copy buttons that copy the full desktop layout, whatever the screen size,
  same as SysMon Pi02w 6.13.67.7. Text is built from the page's data, not from
  what is on screen, so a phone and a desktop copy the same text.
- **Ports tab:** `Copy table` (current All/TCP/UDP filter), `Copy all` (every
  open port) and `Copy port details`. Columns: port, proto, process, PID, listen
  address, service, conflict (OK/DUP) and the full command line (new, from
  `/proc/<pid>/cmdline`, up to 300 chars). The page reads the full port list
  once and filters All/TCP/UDP in the page.
- **Services, Overview, Hardware and Security tabs:** a Copy button on each.
  Hardware copies the whole tab; Security copies every check with its result and,
  for warnings and failures, what it means and how to fix it.
- The Journal tab already copies from its popup; unchanged.

## 6.13.71 (2026-10-07)

- Copy buttons on the DVSwitch / M17 / STFU cards work again (Copy Stanza on
  the sample USRP2M17.ini and DVSwitch.ini cards, and the copy buttons for
  values and secrets). They used only `navigator.clipboard`, which browsers
  provide on https or localhost but not on `http://<node-ip>`, so nothing was
  copied. They now copy through a hidden text box first (works on plain http,
  iOS too) and use `navigator.clipboard` only where it exists. A failed copy
  says so ("Copy failed" and a message) instead of showing a tick.
- Copy Stanza no longer leaves its button stuck on "✓". Same fix as SysMon
  Pi02w 6.13.67.6.

## 6.13.70 (2026-10-07)

Hardware tab: the **Video & GPU Memory** card from SysMon Pi02w 6.13.67.5.

- Two checkboxes that edit `/boot/firmware/config.txt` (Bookworm and Trixie), applied
  after a reboot. Unchecking puts the file back the way it was.
  - **Disable HDMI and video driver (headless):** comments out `dtoverlay=vc4-kms-v3d`
    as `#ASL-DVS-VIDEO-OFF# dtoverlay=vc4-kms-v3d`. Refused when there is no such line.
  - **Lower GPU memory to 16 MB:** adds a marked block at the end
    (`#ASL-DVS-GPUMEM-BEGIN`, `[all]`, `gpu_mem=16`, `#ASL-DVS-GPUMEM-END`). Camera and
    video decoding stop working. Greyed out on a Raspberry Pi 5, where `gpu_mem` has no
    effect.
- Headless-only warning on the card and in the confirm dialog: on a laptop or a computer
  with a monitor you use, don't turn off video, since the screen goes blank after the
  reboot. A red warning appears when a monitor is connected or the system boots to a
  desktop (`graphical.target`). On a laptop or PC with no `config.txt`, the card says it
  does nothing there.
- Shows the running state (vc4 loaded, HDMI outputs, GPU memory, CMA reserved), a
  "Reboot required" badge with a Reboot now button, the HDMI sound cards that go away,
  and settings that name a sound card by number.
- Each change writes `config.txt.asl_dvs.bak` first and replaces config.txt in one step.
  `--uninstall` and the uninstaller (1.3) put both settings back.

## 6.13.69 (2026-10-06)

Phone tab brought level with SysMon Pi02w 6.13.67.4, for Dashboard 9.3.73.

- Dialing rules card: starts from each phone node's own `context =` as well as the
  `*61` autopatch context, so it shows the dialing rules past the new short
  `dvs-radio-<network>` step. The HOIP voicemail check reading the same list keeps
  working.
- "Why there's a short dvs-radio context (show/hide)" note on the card.
- Autopatch modules card lists `app_system.so` when the dialplan uses `System()`.

## 6.13.68 (2026-10-06)

- No code change from 6.13.67. Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### sysmon_v6_13_69_20261006.py (module docstring, as of 6.13.67)

```text
ASL-DVS SYSMON  --  sysmon.py
Version : 6.13.68  (20261006)
Authors : Claude AI (Anthropic) / KD8PGK
License : CC BY-NC 4.0
Nodes   : KD8PGK 652701 / 652702 / 652703

Changelog: the last 10 versions are below.  Older entries (v6.13.55 and
earlier) are in sysmon_changelog_v6_13_65_20261004.txt.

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

### sysmon_v6_5_18_20260823.py (older copy kept in the repo, stripped in place)

```text
ASL-DVS SYSMON  --  sysmon.py
Version : 6.5.18  (20260823)
Authors : Claude AI (Anthropic) / KD8PGK
License : CC BY-NC 4.0
Nodes   : KD8PGK 652701 / 652702 / 652703
```
