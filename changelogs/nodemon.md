# Node Monitor (nodemon) changelog

Current file: `nodemon_v0_12_1_20261227.py`. Newest entries first.

## 0.12.1 (2026-12-27)

**The log no longer shows normal things as errors.** This is a release: what is logged changed.

- **A page that is closed** while it waits for the next status was logged in red (`Request GET /api/status?since=… failed: SSLEOFError`). It is no longer logged. A real error in a request still is.
- **The certificate line in plain words.** `[SSL: SSLV3_ALERT_CERTIFICATE_UNKNOWN]` is now an information line that says which device it was and that it is normal: a browser or Node Controller Desktop causes one each time it starts, also when the certificate is already trusted there.
- A device that asks with http where the page is https is said in plain words too.
- The wording is in `shared/confio.py` (`tls_refusal_text`), for the other tools to take in their next releases.
- Tests: `ci/test_nodemon.py`, over a real TLS connection.

## 0.12.0 (2026-12-27)

**Reboot and Shutdown ask for the password in a box on the page.** They used the browser's own question, which Node Controller Desktop does not have, so the buttons did nothing there.

- **One box** in place of two questions: it says what will happen and asks for the root password.
- **The password is hidden** while it is typed. The browser's own question showed it. It is cleared when the box closes, and the box closes when you are logged out.
- **Login focus.** The cursor goes to the password box whenever the login screen shows (shared `login_focus_inject`).
- The box stays 8 px inside the window.
- Tests: new `ci/test_text_boxes.py`.

## 0.11.7 (2026-12-24)

The DVSwitch node is found and shows what it is tuned to, and disconnecting it clears the tune. This is a release: page logic, what is read and what disconnect does changed.

- **DVSwitch node found** by the USRP ports in `Analog_Bridge.ini`, in either order (32001 and 34001 when the file cannot be read). A node listed as `34001` in `bridge_nodes` is kept as DVSwitch on other ports. It was found only when `rxchannel` named port 34001 first, so it showed as "Private node" with no talkgroup.
- **Disconnect** on the DVSwitch node, and **Disconnect All**, also send `dvswitch.sh tune disconnect` (with the D-Star unlink first in D-Star), so the last talkgroup is not left tuned. Nothing is sent if the links could not be dropped. Disconnecting any other way does not retune DVSwitch.
- **Notes** shows the DVSwitch talkgroup or reflector only while the node has a link, otherwise `-`.
- A `last_tune` of `0` uses the talkgroup from the status file; `disconnect`, `4000` and `*88` read as nothing tuned.

## 0.11.6 (2026-12-23)

The Overview's Notes column shows outside connections and the primary link. This is a release: page logic and what is read changed.

- **Notes** no longer says "transmitting" or "receiving" (the row still lights). A node that is down now shows the reason in **State**. A gateway appears in Notes only when it is connected.
- **DVSwitch** shows the talkgroup or reflector: `DMR TG 3100`, the YSF reflector's name, FCS rooms, `P25 TG 10200`. A talkgroup set without a tune command is read from the status file too.
- **Passwords:** a network tune (`password@server`) is never shown; only the talkgroup, or the server name.
- **Phone nodes** (found by their `dvs-node-*` or `dvs-phone-out` context in `rpt.conf`) show the call: network name, dialing, in call or incoming, and the number or caller. Only network names are read from `/etc/asl_dvs/phone.json`. A node running a plain ASL autopatch shows "autopatch call".
- Phone channels are asked from Asterisk (`core show channels concise`) only when the node has a phone node.

## 0.11.5 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Log tab:**
  - **Download log** saves the whole log: the service journal (`journalctl -u nodemon.service`), or the in-memory lines when there is no journal. New route `GET /api/log/download` (login required).
  - **Copy last 200** copies the last 200 lines under a header line with the tool, version, node and time.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.11.4 (2026-12-11)

One shared login, and sessions that hold. This is a release: how sessions are read, written and checked changed.

- **One shared login.** Node Controller, SysMon, Node Talker and Node Monitor share one session list, but the browser could hold two login cookies for the node: `asl_dvs_session` from a page on http (Node Controller) and `__Host-asl_dvs_session` from a page on https. The tool read only the first one the browser sent, usually the older one, so a stale cookie kept the page at the login screen even right after a good login, until you logged in on the other tool. Every cookie of that name is now tried and the first valid one is used (shared `sess_tokens_from`). A tool on https now writes the same token into both cookies at login and at each hourly refresh (shared `sess_cookies_set`), so one login covers the tools on http and https alike; logout clears both. When the browser sends two different tokens, the good one is written over the stale one at once. A login from the internet or through a proxy writes only the https cookie.
- **A failed read of `/etc/shadow` no longer ends sessions.** Sessions are tied to the root password, and a read that failed for a moment (for example too many open files) counted as a password change for 5 s, deleting every session checked in that time. The last good reading is kept; before the first one, the password check is skipped.
- **The shared session file is written safely** (shared `auth_shared_mutate`): the whole file is written and checked, a file error is tried once more before the tool falls back to its own memory (and it goes back to the file as soon as that works), a damaged file or a field of the wrong type is reset on its own instead of making every call fail, and a change is never applied twice.
- **A full session list drops the least recently used login** (shared `auth_issue`), not the oldest one, which was usually the one in use.
- **Refused logins are logged**, at most once every 5 min per address: how many session cookies were sent and refused.

## 0.11.3 (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/nodemon.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- Uses the ports registry (shared `tool_ports`): the quick links use a tool's registered port and scheme when it has one.

## 0.11.2 (2026-12-11)

Shared node certificate. This is a release: which certificate the tool serves changed.

- **One HTTPS certificate for the whole node.** At install or update, when Node Monitor uses the certificate it made itself (or none), `cert_file` and `key_file` now point at the node's shared certificate in `/etc/asl_dvs/tls/node/` (shared `tls_node_dir`, `shared/confio.py`), taking Node Talker's certificate if the folder is new. A certificate you set yourself is left alone. If the folder cannot be made, the old self-made certificate is made or kept as before. `ASL_DVS_NODE_TLS` sets another folder.

## 0.11.1 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Saving settings keeps what it does not know.** The settings file is now updated in place with the shared `ini_update` (`shared/confio.py`): the tool's own keys get their new values and any missing key is added at the end of its section, while comments, other sections and keys this version does not know are left as they were. A key that a newer version wrote is no longer dropped when an older version saves. A file that cannot be read as settings at all is still written fresh. A line break in a value is folded onto one line, so a value can never add a key or a section.
- **On/off settings are written `true` or `false`,** like the other tools (they were `on` and `off`). Both spellings are still read.

## 0.11.0 (2026-12-06)

SvxLink talk group on node 1900, DVSwitch tune on node 1999. This is a release: how both gateways are read changed.

- **Shared reader** `svx_log_state` (`shared/confio.py`, copied unchanged into Node Talker, Node Monitor and the full Node Controller). It reads `/var/log/svxlink` from the end backward, in chunks, up to 4 MB, until it has both the latest login state and the latest `Selecting TG`; when the log was just rotated it carries on into `/var/log/svxlink.1`. Before, only the last 256 KB was read, so on a busy reflector the two lines scrolled out and the TG showed as unknown.
- **Node 1900** uses it. The gateway shows `TG n` with the reflector host as its detail, and no longer falls back to "no reflector login in the log yet" on a busy or freshly rotated log.
- **Custom USRP ports.** The SvxLink node is also recognised by the port pair in `UsrpLogic.conf` (`USRP_TX_PORT`, `USRP_RX_PORT`), not only by 34000. Set `NODEMON_SVX_USRP_CONF` to read another file.
- **Node 1999** (the DVSwitch bridge) now shows the mode with the tune, read from the Analog_Bridge status file (`tlv.ambe_mode`: DMR, YSF, P25, NXDN, D-Star), for example `YSF US-Kansas`; the digital TG is the detail when it differs. A tune of 0 or 4000 still reads "nothing tuned".

## 0.10.2 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the login is refused, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. Same behaviour as before; it is now the shared copy.
- **Launcher** writes go through the shared `launcher_write`, the shared atomic write, as before; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.10.1 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **One password check for every tool.** The check already held a lock around `crypt(3)` and warned once about an unknown hash type; it is now the shared `CryptCheck` from `shared/confio.py`, the same code as the other tools.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_parse_ip` and `page_answers` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 0.10.0 (2026-11-24)

Node Monitor joins the shared login. This is a release: the login cookie and where sessions are kept change.

- **One login for four tools.** Node Monitor now uses the `asl_dvs_session` cookie and the shared `/run/asl_dvs/auth_session.json` that Node Controller and SysMon already use, so a login on any of them opens the others, and any logout or a root password change ends every session.
- **Shared lockout.** Failed logins are counted in the same shared file, so a wrong password tried on one tool counts on all of them (5 s doubling to 300 s after 5 mistakes). Internet logins keep their own 20-in-10-minutes limit.
- **Sessions survive a restart.** They were kept in memory before; the shared file lives in `/run`, so they last until the node reboots.
- **Session binding to an address (`session_bind_ip`).** It still applies to sessions Node Monitor issues. A session another tool issued carries no address, so it is not bound.
- **Mixed versions.** An older Node Monitor keeps its own `nodemon_session` cookie and its own memory store; the two do not interfere. Log in again once after the update.
- **Shared code.** The `auth_*` helpers are copied from `shared/confio.py`.
- **No shared folder.** If `/run/asl_dvs` cannot be written (a test run as a normal user), the tool keeps its sessions and lockout in memory for itself, as it did before, and logs it once.

## 0.9.2 (2026-11-23)

The Overview is tidier and the Linked Nodes tab shows every outside node. This is a release: the page logic changed.

- **Notes column.** It no longer says the node is registered. It names the node's primary link: its first established direct link, preferring one that is not a private node on this machine.
- **Linked to column.** The expandable "Other nodes on the links" list is gone from it; the column shows the direct links only.
- **Linked Nodes tab.** A new card, "Other nodes on the links", lists all the outside nodes linked beyond the main node's direct links. The Main node and Private node cards keep their own lists.

## 0.9.1 (2026-11-23)

Every GET reply says how long the server worked. This is a release: replies carry a new header.

- **`X-Work-Ms`.** Every GET reply carries the server's own time, so a page can tell a busy node from a slow network.
- **Shared code.** The AMI helpers (`ami_msg`, `ami_read`, `ami_read_for`, `ami_read_many`, `ami_output`), `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`; the private `_ami_*` copies are gone.
- Nothing else changes.

## 0.9.0 (2026-11-23)

The page feels faster: changes are pushed to it as they happen, commands show their result at once, and the slow reads moved out of the request. This is a release: the page logic and the status route changed.

- **Push, not poll.** The page asks `/api/status?since=<n>` and the server answers as soon as anything changes (or after 20 s with a short "unchanged" reply). The old stacked delay of one refresh on the server plus one on the page is gone. `/api/wake` is no longer used by the page; it stays for older pages.
- **Commands show at once.** After a command or a Disconnect, the server polls Asterisk again right away, then 0.35 s and 1.5 s later, and the page fetches once. The page no longer shows the old state for a few seconds.
- **One round trip.** The Asterisk questions for a refresh (`rpt localnodes`, registrations and one `XStat` per node) are sent together and the replies read as they arrive, not one by one.
- **No cold start.** When the last page closes, the Asterisk connection stays open (up to 15 min) and nothing is polled. The next page wakes it and gets fresh data in a fraction of a second, without a new login. A connection that died while parked is replaced quietly.
- **Slow reads off the request.** A background thread keeps the gateway states (DVSwitch, M17, SvxLink, including the `systemctl is-active` checks) and the Links card current while a page is open, so a status request no longer waits on a subprocess or a port probe. The SvxLink log is read again only when it changes, and `rpt.conf` is parsed again only when its text changes.
- **Lighter page.** Only the open tab is drawn; the others are drawn when opened. A status that did not change is not drawn again. While a command bar has focus the update waits and is drawn when focus leaves, instead of being dropped.
- **Smaller costs.** The snapshot is no longer deep-copied through JSON on every request. A browser tab that closes or goes to the background drops its waiting request.
- Nothing else changes: the same login, the same status fields (plus `seq`), the same commands.

## 0.8.1 (2026-11-22)

The Links card opens **https** for the tools that serve TLS. This is a release: the address a link opens changed.

- SysMon, Node Talker and Node Recorder open `https://<host>:<port>/`. Terminal Monitor and Cockpit already did. Node Controller, instmon, wifimon, 44helper and Pibrary stay on http.
- The console message after `--install` says `https://`.
- Nothing else changes.

## 0.8.0 (2026-11-18)

A new **Linked Nodes** tab lists the main node and every link it has. This is a release: the page has a new tab.

- **Linked Nodes tab**, after Main node. The card shows the main node's state, then one row per link: node, type, tuned to, state, mode, direction, time connected and audio.
- **Private nodes are included.** A link to a private node (1000 to 1999) is marked `(local)`, so it is easy to tell apart from an outside link.
- **Nothing else changes.** The Main node and Private nodes tabs and the status reply are as in 0.7.0.
- **Phone, held upright:** the Nodes table on Overview hides the State column (UP and DOWN badges) and shows the Linked to column in its place. Notes stays hidden. Landscape is unchanged.
- **Palette:** the colour tokens match Node Controller's dark palette (purple, pink, FCS teal, muted and the dim variants are added). The Linked Nodes tab uses its pink.

## 0.7.0 (2026-11-17)

The page is served over TLS only, login sessions are bound to the client's address, and the power buttons need the root password again. This is a release: a node must be given a certificate or a TLS proxy, and a proxy must be listed in `trusted_proxies`.

- **TLS is required.** The server does not start without `cert_file` and `key_file`, or with `https = on` on any address but loopback (a TLS proxy). It exits with code 78, which systemd does not restart. Plain HTTP is no longer served.
- **Install makes a certificate.** When no TLS is configured, `--install` creates a self-signed certificate in `/etc/asl_dvs/tls` (10 years) and writes the paths to `nodemon.conf`.
- **Sessions are bound to the client's address.** A session presented from another address is refused and dropped. `session_bind_ip = off` turns this off.
- **Proxy headers only from `trusted_proxies`.** `CF-Connecting-IP`, `X-Real-IP` and `X-Forwarded-For` count only from a listed address. Any other request carrying them is treated as internet traffic.
- **Logout ends every session**, as in every tool (shared policy). Each address is limited to 10 sessions.
- **Reboot and Shutdown ask for the root password** and are hidden from users who are not root. A wrong password returns 403.
- **Nothing sensitive without login.** `/api/health` and `/api/whoami` give only `{"ok": true}` (and `authed` in whoami) before login.
- **AMI.** The account chosen for the manager interface must have write rights (`write = all` or `system`). Commands are cut off after 15 s, so a stalled Asterisk cannot hold the command lock.
- **Page.** The page calls `POST /api/wake` to keep AMI polling alive. `GET /api/status` no longer changes state.
- **Firewall.** Opening and closing the port handle a ufw IPv6 rule and a timed-out firewall command.
- **Config.** `bridge_nodes` sets the node-number-to-bridge map (default `1999:34001,1917:34008,1900:34000,1921:34018`). `save_config` refuses a non-numeric `main_node`, a port outside 1024–65535, and a non-IPv4 `bind_addr`.
- **Password hash.** A root hash that libcrypt cannot check is logged once by type (for example `$y$` needs libxcrypt 4.4 or later). The hash itself is never logged.
- **A failed request answers 500.** If a handler raises, the reply is a 500 with a message, and the reason is written to the log. The connection is no longer dropped without a word.
- The version is 0.7.0. Existing nodes need the new config keys above before the upgrade, or the install creates them.

## 0.6.0 (2026-11-16)

A node linked to a hub no longer lists the hub's whole roster as its own links, and the Connections tab is gone. This is a release: what the status reply and the page count as a link changed.

- **Only direct links are links.** A link is a node Asterisk reports with a `Conn:` line (and one still connecting). Before, every other node in Asterisk's `LinkedNodes` line, which for a hub such as the East Coast Reflector is every node on it, was added as a link with the state UNKNOWN. A node linked to a hub showed over a hundred links, and Node Talker's transmit node showed the same list again because it is linked to the main node.
- **The nodes behind the links are collapsed.** Under the Linked to column and on the Main node and Private node cards a closed line reads "Other nodes on the links (N)" and opens to the list of node numbers. Asterisk does not say which link each one is behind, so they are not grouped.
- **The counts follow.** "Links on the nodes" on the Overview card counts direct links only, so it no longer counts the same hub nodes once for every node that can see them.
- **Disconnect and Disconnect All are unchanged.** They drop the node's direct links, as before. The status reply gets an `others` list for each node beside `links`.
- **The Connections tab is removed.** It repeated the main node's link table and the gateways, which the Main node tab already shows. The tabs are Overview, Main node, Private nodes and Log.
- Nothing else changes.

## 0.5.1 (2026-11-16)

The look of the Nodes card rows on the Overview tab, in three states. This is a release: the State column's text changed.

- **Up:** the light gold of 0.4.0: a gold edge, an amber glowing node number and a pale gold row.
- **Transmitting or receiving:** a bright red background with amber text and an amber edge, as on Node Controller's favorites, instead of 0.5.0's pale red.
- **Down or not loaded:** clear, with no colour and no button, as before.
- **A short State badge:** a node that is down shows **DOWN** and the reason (not loaded in Asterisk, or what Asterisk said) moves into the Notes column. The long text in the badge pushed the DisCon button off a portrait phone. The Main node and Private nodes tabs still give the full reason in their headings.
- The Status boxes are unchanged.

## 0.5.0 (2026-11-16)

A **DisCon** button for every node on the Overview tab. This is a release: there is a new action.

- **DisCon column**, right-justified, on the Nodes card. Every node that is up has a button; a node that is down or not loaded has none. It acts at once and asks nothing.
- **A private node's button** drops every link on that node (ilink 6). It does not touch the gateway behind the node: a SvxLink talkgroup or a DVSwitch tuning stays as it was.
- **The main node's button, "Disconnect All", does all.** It drops every link on each private node that is loaded, then every link on the main node, then links Node Talker's transmit node again if it was linked, so Node Talker keeps working.
- **Node Talker's transmit node** (1921 by default): its own button drops its links, and the result line says its transmit link stays down until Node Talker links it again.
- **The System bar's Disconnect All** now does the same as the main node's button, and no longer asks first. Reboot and Shutdown still ask.
- **The result** shows under the table (on the System bar when the button on it is used from another tab) for a few seconds, in green or red. If a step fails the others still run, and the message names what did not work. A button turns off while its command is running.
- **Active nodes look like Node Controller's favorites:** an active node's row on the Nodes card has the red background and amber text of Node Controller's quick-link and favorite buttons, instead of 0.4.0's gold edge and glow. A node that is transmitting or receiving has a deeper red. A node that is down or not loaded keeps the plain look. The Status boxes are unchanged.
- **Phone, portrait:** the Nodes card shows only Node, What, State and DisCon, so the button is always on screen. Landscape and wider screens show every column.
- **The Allmon3 button is gone** from the Links card, which now lists the other tools and DVSwitch. The Nodemon buttons in the other tools come in their own releases.
- Every press is written to the Log tab and the journal with the address that pressed it.

## 0.4.0 (2026-11-16)

An **Overview** tab, first and the one the page opens on. This is a release: the status reply has a new field and the page's logic changed.

- **Status card:** whether Asterisk answers, how many of the nodes are up, how many links there are in all, how many gateways are tuned, and the ASL3 registration state.
- **Nodes card:** one line for every node in rpt.conf, the main node first: what it is (the bridge name for a private node), its state (up, not loaded in Asterisk, or no answer), the nodes linked to it, and a note (transmitting or receiving, what its gateway is tuned to, the registration).
- **Links card**, like Node Talker's Setup tab: buttons to the tools on this node that answer right now, which are Node Controller, SysMon, instmon, wifimon, 44helper, Node Talker, Node Recorder, Pibrary, Terminal Monitor, Cockpit, Allmon3 and DVSwitch. A tool that is not running is not shown, and neither is Node Monitor itself. The answer is kept for 15 seconds.
- **Active nodes light up** in Node Controller's amber and gold: a node that is up gets a gold edge, an amber number and a glow, and a node that is transmitting or receiving glows brighter. A node that is not loaded in Asterisk or does not answer stays dim. The same lighting marks the Status boxes that are non-zero.
- **Polling idles when no page is open.** Asterisk is polled only while a logged-in page is asking for the status: the page asks every few seconds while it is on screen and stops when its browser tab is hidden. Thirty seconds after the last request the poller closes its connection to Asterisk and waits; the Log tab says so. The next request wakes it and waits up to 4 seconds for fresh data, so the first view after an idle spell is never stale. A node with no page open now costs Asterisk nothing, and Node Monitor sends no manager commands until the first page asks. The service watchdog's own health check does not wake it.
- The other tabs are unchanged and keep their order after the Overview.

## 0.3.0 (2026-11-16)

A **System** bar at the bottom of the page, like Node Controller's: Disconnect All, Reboot and Shutdown. This is a release: there are three new actions.

- **Disconnect All** drops every link on the main node (ilink 6) and asks first. If Node Talker's transmit node (the one on USRP port 34018, 1921 by default) was linked, it is linked again a second later, as Node Controller does, so Node Talker keeps working. It does not restart any service, unlike Node Controller's Disconnect All; the Command row's "Disconnect all links" does the same without the relinking.
- **Reboot** and **Shutdown** ask first, then run `reboot` or `shutdown -h now` a second after the reply is sent, as Node Recorder does. They need root, and are logged with the address that asked.
- **When the node goes away** the page now says "Node Monitor is not answering" and keeps trying, instead of staying frozen.
- The three buttons need the login and the same guards as every other action.

## 0.2.0 (2026-11-16)

Link commands. Every node card (the main node and each private node that is up) now has a **Command** row of drop-down menus.

- **Every ilink operation of rpt.conf is offered**, in groups, with plain labels:
  - **Connect:** transceive (3), monitor only (2), local monitor only (8).
  - **Disconnect:** a link (1), all links (6), reconnect the links dropped by Disconnect all (16).
  - **Permanent links:** transceive (13), monitor only (12), local monitor only (18), disconnect a permanent link (11).
  - **Other:** enter command mode on a link (4), send a text message to a node or, with 0, to all links (9).
  - **Announce on the air:** system status (5), last node to key up (7), full system status (15), MDC test (17). These make the node transmit, so they ask first.
  - ilink 10 is left out: rpt.conf marks it as unused.
- **The node to link** is typed or picked from a list of the nodes already linked and the other nodes on this server.
- **Asks first** for Disconnect all, the permanent-link commands and the ones that transmit on the air.
- **The result is the next poll, not the command's reply.** Asterisk answers a successful command with nothing, so the page says "Sent" and refreshes the link table at once and again 1.5 seconds later; the table shows what really happened. Asterisk's own text is shown when it refuses (for example an unknown node).
- **Checked before Asterisk sees it.** The server builds the command line only from a node on this server, a listed operation number, a numeric target and a plain-text message, and refuses a node linking to itself. Commands need the login, the same X-Requested-With guard as every other action, and are not open to the internet.
- **Every command is written to the Log tab** and the journal with the address it came from and the exact line sent.
- Not changed: the text message (ilink 9) is sent as the rpt command line, but Asterisk gives no reply to it, so Node Monitor cannot show that the other node got it.

## 0.1.0 (2026-11-16)

- **New tool.** Node Monitor is an Allmon3-style status page for the node, in Node Controller's look. It is read-only in this version. It stands alone for now: the installer and instmon do not know it yet, so install it with `sudo python3 nodemon_v0_1_0_20261116.py --install`.
- **Port 7777**, plain HTTP, LAN only. Log in with the root password. Sessions follow the common standard model (12 hours idle).
- **Main node tab:** whether the node is up and loaded in Asterisk, its **ASL3 registration** (from `rpt show registrations`), and every link on the node with its state, mode (transceive or monitor), direction and time connected.
- **Connections tab:** the main node's links in one table, and a table of the gateways.
- **Private nodes tab:** one card for each private node (1000 to 1999) in rpt.conf, with its links and, for the bridge nodes, what the gateway behind it is tuned to. A node that is in rpt.conf but not loaded in Asterisk says so.
- **Log tab:** Node Monitor's own events.
- **Link state comes from Asterisk's manager interface (AMI).** It reads the login from `/etc/asterisk/manager.conf` and polls the loaded nodes, the registrations and each node's links every 3 seconds (`poll_sec` in `/etc/asl_dvs/nodemon.conf`, 1 to 30). If Asterisk cannot be read, the page says so and shows nothing as connected.
- **Gateways are read from their own status, never guessed.** DVSwitch from Analog_Bridge's status file (`/tmp/ABInfo_*.json`), M17 from USRP2M17's settings and its unit, SvxLink from its log (reflector login, selected talkgroup, link on or off). When a source cannot be read the row says "unknown", not "not connected".
- **Nodes** are told apart by the USRP ports in rpt.conf: 34001 DVSwitch, 34008 M17, 34000 SvxLink, 34018 Node Talker's transmit node.
- Settings in `/etc/asl_dvs/nodemon.conf`: `port`, `poll_sec`, `allow_wan` (off) and `main_node` (blank: the first public node in rpt.conf).
- Not in this version: link commands (the drop-down menus), the installer and instmon entries, and HTTPS.
