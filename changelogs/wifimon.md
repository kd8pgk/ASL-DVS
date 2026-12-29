# wifimon changelog

Current file: `wifimon_v5_72_0_20261229.py`. Newest entries first.

## 5.72.0 (2026-12-29)

**Faster replies.** Every request the page makes on an open connection was answered about 44 ms late.

- **The cause:** a reply goes out in two pieces, the headers and then the content. The system held the second piece back until the browser had confirmed the first, which takes about 44 ms. The server now sends both at once (`disable_nagle_algorithm`), as Node Talker, Node Recorder and Node Monitor already do.
- Tests: `ci/test_servers.py` now fails for any tool whose replies all wait on an open connection.
- Not yet tried on a real node.

## 5.71.0 (2026-12-26)

- **Aim the antenna** (Status tab). Start shows the signal once a second in large figures while an antenna is turned, with a bar, a mark at the best reading so far, the band and channel, and the receive and send speed. When the node is not connected it shows the strongest saved network it hears, starting with the last good one, and updates every few seconds. It stops when you leave the tab, and nothing is kept.
- **5 GHz** (Networks tab). A switch, off by default, that moves the link from 2.4 GHz to 5 GHz when 5 GHz is strong enough here: -65, -70 (default) or -75 dBm. The 5 GHz network can have the same name as now or be another saved network.
  - It listens every 5 minutes, and only while nothing but light traffic is passing. After 3 good checks a minute apart it waits for a quiet moment, moves, and tests the link for a minute.
  - It goes back to 2.4 GHz when 5 GHz does not join, is slower, loses checks, or fades 10 dB below the chosen level for 30 seconds. The next try waits 30 minutes, doubling up to 4 hours.
  - The saved networks are not changed. The move uses a temporary copy of the NetworkManager profile that is kept in memory, does not join by itself, and is gone after a reboot; if anything goes wrong NetworkManager uses the saved profile. The copies are left out of the list of saved networks.
  - A network set to 2.4 GHz only in its Options is left alone. It keeps out of the way of a connect, a reconnect, a change waiting to be kept, the hotspot and aiming.
  - **Check now** only listens, and says what it hears.
  - It needs NetworkManager and an adapter that can use 5 GHz. The Pi Zero 2 W's own WiFi is 2.4 GHz only, and there the card says so.
- **Reset** on the System tools and Driver check cards, shown when an install or a driver job failed or was cut off. It asks first, finishes or removes what was left half done, deletes partly downloaded packages and clears the output. Installed tools stay, and a firmware package is never removed. Before this, a broken install made every later one refuse to start.
- The two package jobs share one runner and one watcher.
- New tests: `ci/test_wifimon_band.py` and `ci/test_wifimon_reset.py`.

## 5.70.0 (2026-12-24)

Installs and driver updates show a progress bar and say when they stop moving. This is a release: how apt is run changed.

- **Install tools** and **driver updates:** apt's percentage as a bar, the seconds elapsed, and after 20 s with nothing new "No data for N s. It may have stalled." Nothing is stopped by the warning.
- `apt-get update` is no longer run with `-qq` for installs, so its lines appear in the output.
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 5.69.0 (2026-12-23)

A setting stays as you set it, and WifiMon no longer asks about it. This is a release: page logic and saved settings.

- **"Turn the watchdogs on?" is gone.** It came back in every new browser session, also after you had chosen Off. A watchdog that is off is now shown by the red dot on the **Watchdogs** tab and by the amber **Off** in its card.
- **"Change undone" is a line on the page**, with an **OK** button and the red dot on **Devices**, instead of a popup that vanished after 8 seconds. A change you undo yourself shows no line.
- **Adapter settings that cannot cut you off are kept at once:** Auto, Keep on, and Keep off on an adapter that is not connected. They used to undo themselves when the page was closed within a minute. Changes that can cut you off (radio off, disconnect, another WiFi device, country, network options, Keep off on a connected adapter) keep that safety net.
- **One unreadable saved watchdog setting no longer resets the others.** Before, a single value this version did not know (after going back to an older version, for example) put every watchdog setting back to its default. The others are used, and the odd one stays saved.
- The questions before an action you start yourself (reboot, delete, disconnect and the like) are unchanged.
- Messages in the middle of the page stay inside the window and scroll when they are too long.

## 5.68.0 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Logs:**
  - **Activity log:** **Download log** saves the whole `wifimon.service` journal (the in-memory events when there is none); **Copy last 200** (was Copy) copies oldest first, under a header line.
  - **Driver check** and **Install output:** new **Download log** (the whole `drivers.log` / `install.log`) and **Copy last 200** buttons.
  - New route `GET /api/log/download?which=activity|drivers|install` (login required).
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 5.67.0 (2026-12-12)

Network tidy-up. This is a release: how wifimon changes saved networks changed, and a new card.

- **No more piles of saved WiFi copies.** At start (and after the reconnect list changes) wifimon sets each saved network's join order to match its list, and with **Keep WiFi power save off** it turns power save off in each profile. On a node whose network comes from netplan (Armbian, for example), netplan writes the profile fresh under `/run/NetworkManager/system-connections/` at every boot, and each change made NetworkManager save a whole new copy in `/etc/NetworkManager/system-connections/` (`netplan-wlan0-NAME-UUID-1.nmconnection`, `-2`, and so on, one per boot). These automatic changes are now made with `nmcli connection modify --temporary` when the profile lives in `/run`, so nothing is written; wifimon sets them again at the next start. Profiles saved in `/etc`, and every change made on the page, are saved as before.
- **Network tidy-up card** (Devices tab). **Check** lists, without changing anything:
  - extra saved copies of the same profile (same profile ID) in `/etc/NetworkManager/system-connections/`; it keeps the copy NetworkManager uses (or, when that one is netplan's in `/run`, the newest copy),
  - empty profile files,
  - leftover temporary files (`NAME.nmconnection.XXXXXX`) that a reset or power cut left behind while NetworkManager wrote a file.
  **Remove these files** asks first, removes only files on that list (regular files only, older than 10 minutes, never a link), and reloads NetworkManager.
- **Idle systemd-networkd.** The same card says when systemd-networkd runs next to NetworkManager but manages no link. apt's `wait-online` (run by `apt-daily-upgrade.service` and `apt-daily.service`) then waits for it and fails. **Turn systemd-networkd off** (asks first) disables and stops its enabled units and sockets and records them in `/var/lib/asl_dvs/wifimon/networkd_off.json`; **Turn systemd-networkd back on** enables and starts the same units again. When systemd-networkd does manage a link, the card only describes it.
- New routes: `POST /api/tidy` (read only), and `/api/tidy/clean`, `/api/netwait/fix`, `/api/netwait/undo` (logged in, confirmation, local network only like the other system changes).

## 5.66.0 (2026-12-11)

Files reorganized (phase 3). This is a release: where wifimon keeps its settings changed.

- **Settings in `wifimon.conf`.** The chosen device, adapter and watchdog settings (`[settings]`), alerts (`[alerts]`) and the tunnel watchdog (`[tunnel_guard]`) are now kept in `wifimon.conf` (0600) next to the `[network_N]` sections, one JSON value per key. Saving the networks keeps those sections (it used to rewrite the file with networks only). `state.json`, `alerts.json` and `tunnel_guard.json` are still written for older versions; when one of them is newer than `wifimon.conf`, it is read.
- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/wifimon.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- **Owned system files.** At start (as root) the tool lists the system drop-in files it may write, as patterns, in `/var/lib/asl_dvs/owned_files.json` with the files that exist now (shared `owned_record`). The uninstaller 1.12.0 removes what is left of them.

## 5.65.0 (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Settings folder moved to `/etc/asl_dvs/wifimon/`** (was `/etc/wifimon/`, a new one is made 0700) and **working data to `/var/lib/asl_dvs/wifimon/`** (was `/var/lib/wifimon/`: `running.json`, `net_reboots.json`, `alerts_queue.json`). Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. 44helper reads `net_reboots.json` through the link.

## 5.64.0 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Every state and settings file is written with the shared `atomic_write`:** `roam_restore.json` (it was written in place), `shutdown_state.json`, `net_reboots.json`, `health.json`, `state.json`, `hotspot.json`, the reports and every file `_durable_write` and `_write_if_changed` write. The temporary file now gets a random name and is never followed through a link. Each file keeps the mode it had before (0600 or 0644).
- **A hidden WiFi network is saved as `hidden = true`** (it was `yes`). Both are still read.

## 5.63.0 (2026-12-02)

Shared-code tidy-up. This is a release: functions were renamed (no change in behaviour).

- **Session functions renamed** to the names the other tools use: `_session_new` is `_issue_session` and `_session_touch` is `_check_session`. The code is the same as Pibrary's; nothing a user sees changes.

## 5.62.0 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.
- The login check is unchanged: wifimon keeps its own PAM call (service `wifimon`) before the shared `/etc/shadow` check.

## 5.61.0 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **One password check for every tool.** The `/etc/shadow` fallback (used when PAM gives no answer) already held a lock around `crypt(3)`, but loaded libcrypt again for every login and tried only one library name. It now uses the shared `CryptCheck` from `shared/confio.py`, the same code as the other tools.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc` and `_pyc_for` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 5.60.0 (2026-11-30)

The Driver check card can now update firmware and refresh the package lists. This is a release: there are new routes and new page script. The kernel and DKMS drivers stay report-only.

- **Update firmware.** An adapter marked "update available" with a firmware package waiting gets an **Update firmware** button. It runs `apt-get install --only-upgrade` on that adapter's pending firmware packages only. The names are worked out on the node from the check and must be on a fixed list (brcm80211, realtek, atheros, iwlwifi, mediatek, ralink, misc-nonfree); the page never sends a package name. New firmware loads at the next reboot, and the card says so. Nothing reboots by itself.
- **Refresh package lists.** A separate button runs `apt-get update` (after a confirmation, since it uses the node's internet link), then the check runs again.
- **Refused when.** The supply voltage is low, another apt or dpkg job holds its lock, the package system has broken packages (`dpkg --audit`), another wifimon change is running or waiting to be kept, or no firmware update is waiting. When the adapter carries the node's only network link, the page asks a second time.
- **Safe for the watchdog.** The no-connection shutdown timer is paused while the job runs, the same pause wifimon uses for its own network changes.
- **How it runs.** A one-at-a-time systemd job (`wifimon-drivers`) like the Install card, with its output shown under the card and the check re-run when it ends. Routes: `POST /api/drivers/start` (login, confirm required, local network only) and `POST /api/drivers/status` (login).
- **Not in this release.** A kernel update button (planned as its own button later) and any DKMS update.

## 5.59.0 (2026-11-30)

New **Driver check** card on the Devices tab. This is a release: there is a new route and a new page script. It only reads; nothing is installed or changed.

- **What it does.** The Check drivers button looks at each WiFi adapter and says "up to date", "update available" or "can't tell". For each adapter it shows where the driver comes from (the kernel, or an add-on built with DKMS), the driver version where the module reports one, and the firmware package that belongs to it (brcm80211, realtek, atheros, iwlwifi, mediatek, ralink) with its installed version and the newer one when there is one.
- **How it decides.** It asks apt for a simulated upgrade (`apt-get -s dist-upgrade`, no lock, nothing downloaded) and reads which firmware or kernel packages it would change. A driver in the kernel counts as behind when a kernel update is waiting. A DKMS driver counts as behind when it is not built for the running kernel; DKMS drivers have no source to compare with, and the card says so.
- **Honest limits.** It compares with the package lists the node last downloaded and shows how old they are, with a note to run `apt update` when they are over a week old. It does not go to the internet itself. It also says when a newer kernel is installed and a reboot is needed.
- **Route.** `POST /api/drivers` (login). The answer is kept for 60 seconds so a second click is free.
- **Nothing else changes.** Older tools ignore the new route.

## 5.58.0 (2026-11-23)

New **Find nodes on the network** card on the Devices tab. This is a release: there are new routes and a new page script.

- **What it does.** The Scan network button checks every address on the node's own network for the tool ports (Node Controller 8989, SysMon 9999, instmon 8990, wifimon 8991, 44helper 9997, Node Talker 8993, Node Recorder 8995, Pibrary 9000, Node Monitor 7777, Pi-Piper TTS 8765, Terminal Monitor 7878). Each host that answers is listed with the tools found on it and, where the tool answers `/api/whoami`, its version and an Open link. The node itself is marked "(this node)".
- **Kept small and local.** Only a private network is scanned: the subnet of the interface that holds the default route, cut down to its /24 when it is larger than about 1000 addresses. VPN (`wg*`) interfaces are skipped. It makes plain TCP connections (no raw packets, nothing installed), 16 at a time with a 0.5 s timeout, one scan at a time, and the version check never uses a proxy.
- **Routes.** `POST /api/lanscan/start` (login, and from this machine or the local network only, like the other control routes) and `POST /api/lanscan/status` (login).
- **Node address for Node Talker Mobile.** The Wi-Fi link file (`/run/asl_dvs/wifi_link.json`) now also carries `ips`, the node's private IPv4 addresses (VPN and container interfaces left out, at most 4, read every 30 s). Node Talker passes them on to the app, which can then reach the node by address when the host name does not resolve. Older Node Talker versions ignore the new key.
- **Nothing else changes.**

## 5.57.0 (2026-11-15)

Error replies (status 400 and up) now carry a `message` key, the same text as `error`, like the other tools. `error` stays, so a page or tool from an older version keeps working. This is a release: what the server sends changed.

## 5.56.0 (2026-11-13)

Fixes a login that succeeded and then was refused on an https page. This is a release: the server's cookie reading changed.

- **The cause.** Since the session rules moved onto the common model, the cookie on an https page is named with `__Host-` in front. A browser that still held the old cookie of the same name without the prefix (written by an earlier version, good for 12 hours) sent both, and the server read the old one first, so the new login was thrown away: the password was accepted, then every request got 401 and the login screen came back.
- **The fix.** The server now reads the `__Host-` cookie first and uses the old name only when there is no prefixed one. Nothing needs clearing in the browser.
- **Nothing else changes.**

## 5.55.0 (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as Node Talker, Node Recorder and instmon). This is a release: the server's session rules changed.

- **Tier: standard.** A session ends after 12 hours without use; there is no hard cap. Using the page keeps it alive, and the cookie is renewed about once an hour while in use.
- **Any Log Out ends every session.** There is no separate "log out everywhere"; the one Log Out button signs out all browsers.
- **A password change ends every session.** When the root password changes, every login stops working and the page asks again.
- **Safer cookie.** Only a hash of each session's key is kept (at most 50 sessions); on an https page the cookie name starts with `__Host-` and is Secure.
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s; a login that works clears it.
- **Nothing else changes.** Same password, same login request.

## 5.54.0 (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 5.53.0 (2026-11-11)

- **The network name is found without `iwgetid`.** When wireless-tools is not installed, wifimon reads it from `iw dev <device> link`, then from wpa_supplicant (`wpa_cli status`, only when it reports connected), then from NetworkManager. Before, a wpa_supplicant node without `iwgetid` never knew its network, so the last good network, Known good tagging and the In use mark did not work there. The NetworkManager lookup now asks only about the watched adapter; before, it could return the network of another adapter.
- **Keep off on a connected adapter disconnects it first.** Setting a WiFi or wired adapter to Keep off now turns auto-connect off and disconnects it while NetworkManager still manages it, and only then saves the setting (which tells NetworkManager to stop managing it). Before, the setting was saved first, so NetworkManager stopped managing the adapter before the disconnect, which could make the change fail and revert. If the disconnect fails, the adapter's previous auto-connect setting is put back and nothing is saved.
- **`--setup-wifi` imports network names, not profile names.** Importing from NetworkManager now takes each profile's network name (SSID), password and hidden flag, one entry per network. Before, it used the profile name, which differs when a profile was renamed or has a suffix, and split on ":", so a name with a colon was cut short. The list shows the profile name when it differs.
- This is a release, not a cosmetic build.

## 5.52.0 (2026-11-11)

- **The page is split into tabs.** Five tabs sit under the header:
  - **Status:** the link, signal, address, internet check, today's WiFi health, and More details.
  - **Networks:** Saved networks (with Add and Options) and Nearby networks.
  - **Devices:** the Radio & device card is split into **Radio**, **WiFi devices**, **Wired (Ethernet)** and **Emergency hotspot** cards, and the WiFi country code and chip roaming move into a **Country & roaming** card. Those two are no longer hidden behind More details.
  - **Watchdogs:** Watchdog, Tunnel watchdog and Alerts.
  - **System & log:** Service, System tools, and the Activity log with Shutdown reports.
- **Banners stay above the tabs**, so a pending change with its Undo, a connect job, the hotspot timer and a new shutdown report show whichever tab is open.
- **A red dot marks a tab that needs you:** Devices when the radio is off, the hotspot is on or no country code is set; Watchdogs during a shutdown countdown or when the tunnel watchdog is acting or gave up; System & log when a required tool is missing, root has no password, or there is a new shutdown report.
- **Links move you to the right tab:** Fix (country code) opens Devices, and View report opens System & log.
- **The open tab is remembered** in this browser. Left and right arrow keys move between tabs.
- **Only the open tab's cards are redrawn** on each 5-second refresh, with less work for a Pi Zero and a phone. The header, banners and dots still update on every tab.
- No server changes.
- This is a release, not a cosmetic build.

## 5.51.0 (2026-11-11)

- **Dashboard changes are on by default.** The `/etc/wifimon/install.enable` file is no longer needed, so radio, disconnect, switch, adapter mode, forget, restart and installs work as soon as you log in. The other guards stay: the root-password login, requests only from this machine or a private LAN address, and none through a proxy. `--enable-changes` and `--disable-changes` still run but do nothing and say so. An old `install.enable` file is ignored and can be deleted.
- **The Wi-Fi management tools card is now System tools.** It checks every program wifimon uses and shows Installed or Missing for each, in groups:
  - **Required:** iproute2, iputils-ping, iw.
  - **WiFi manager (at least one):** NetworkManager, wpa_supplicant. Each is marked Missing only when neither is present. NetworkManager's confirm warns that installing it on a node that gets its network another way can cut you off.
  - **Recommended:** rfkill, wireless-tools (iwgetid), libraspberrypi-bin (vcgencmd, on a Pi).
  - **Optional:** dnsmasq-base (hotspot), wireguard-tools (tunnel watchdog), openssl, raspi-config (on a Pi).
  - **Checked only** (no Install button): systemd, the PAM and crypt libraries, and which firewall is active.
- **Install buttons.** Each missing tool has an Install button, and **Install missing required and recommended** installs them in one apt run. It never installs a WiFi manager. The page sends tool ids from a fixed list, never package names. The existing refusals remain: unfinished packages (`dpkg --audit`), another change running, or a change waiting to be kept or undone. On a system without dpkg, apt-get or systemd-run the card says so and disables the buttons.
- NetworkManager is now detected by `nmcli` (it was `nmtui`).
- Messages that told you to install rfkill, a WiFi tool or dnsmasq now point at the System tools card.
- This is a release, not a cosmetic build.

## 5.50.0 (2026-11-11)

- **Wired (Ethernet) adapters have Auto, Keep on and Keep off.** A new **Wired (Ethernet)** list under WiFi devices in the Radio & device card shows each Ethernet adapter with its cable state and the same three settings as a WiFi adapter. Auto (the default) leaves it to NetworkManager. Keep on turns auto-connect on and brings the connection up again when it drops (when a cable is plugged in). Keep off turns auto-connect off, disconnects it, and keeps NetworkManager from managing it at boot. The setting follows the adapter by its hardware address and shares the WiFi adapters' saved settings, forget button and 60-second undo. The page warns when Keep off is for the adapter you are reaching it through. Wired settings need NetworkManager; without it the list is read-only. Switch and Disconnect still apply to WiFi devices only, and the watchdog never moves to a wired adapter.
- **Dashboard changes work on a wpa_supplicant node.** Radio, disconnect, switch, connect, reconnect, delete and country now run when only wpa_supplicant (`wpa_cli`) is present. Before, every one was refused as "needs NetworkManager", and the page locked its controls, including Rescan. Keep on/off, adding and editing networks, network options, Auto-join and the hotspot still need NetworkManager, and the page says so.
- **Voltage watchdog reads the Pi's own under-voltage flag.** It reads the alarm from whichever hwmon device is `rpi_volt` (not always `hwmon0`) and also the live under-voltage bit of `vcgencmd get_throttled`. The core-voltage threshold is used only when neither flag can be read; before, a Pi that idles with a core voltage under the threshold could be shut down while healthy, and one that sits above it was never caught if the alarm file was elsewhere.
- **WiFi scan on wpa_supplicant shows a percentage** (from the dBm level) instead of a negative number.
- **Fewer ways to get stuck.** A reconnect pass that hits an error no longer leaves the reconnect flag set, and a hotspot stop that fails no longer leaves the change lock held. Joining through `wpa_cli` now reports a failed join instead of success. Saves to `state.json` are serialized so two threads cannot lose each other's change.
- This is a release, not a cosmetic build.

## 5.49.0 (2026-11-07)

- **Dashboard changes can be switched on from the command line.** Adapter on and off, radio, switch and restart stay blocked until changes are enabled. `sudo wifimon --enable-changes` turns them on by creating the root-owned `/etc/wifimon/install.enable` file, and `sudo wifimon --disable-changes` turns them off again. Before, the file had to be made by hand. Login is still the root password, and only this machine and private LAN addresses are accepted.
- This is a release, not a cosmetic build.

## 5.48.0 (2026-11-02)

- **Wi-Fi link file for other tools.** Every 5 seconds wifimon also writes `/run/asl_dvs/wifi_link.json` (world-readable, in memory only, nothing on the SD card). It holds the numbers wifimon already collects: signal and noise, send bitrate, packets sent, retries, failed sends, beacon loss, time since the link was made, a short id of the access point (a hash, not the address), the band and channel, power save, and today's link blips, drops and chip stalls. It has no network name, address, password or MAC. Node Talker 0.10.4 reads it to tell the Pi's own Wi-Fi from the internet and the phone; nothing else changes in wifimon, and it works the same when nothing reads the file.
- The station dump now also reads `tx packets`, so retries can be shown as a share of packets sent.
- This is a release, not a cosmetic build.

## 5.47.0 (2026-11-01)

- **Joining a saved network works without NetworkManager.** Connect and the automatic fallback to another saved network now join through wpa_supplicant (`wpa_cli`) when NetworkManager is not running, and the network is saved to the supplicant's config. Before, the join always went through NetworkManager, so it could not succeed on Debian's ifupdown or systemd-networkd setups.
- **The visible-network check uses the wpa_supplicant scan** when NetworkManager is not running, so fallback decisions use the networks the adapter actually sees.
- Keep on and Keep off still need NetworkManager.

## 5.46.0 (2026-11-01)

- **A clear message when wpa_supplicant isn't running for an adapter.** Without NetworkManager, the device list shows an adapter with no wpa_supplicant control socket as **no supplicant**, and its controls say how to start it on Debian: the config file, or the `wpa-conf` line in `/etc/network/interfaces`, then `systemctl enable --now wpa_supplicant@<device>`. Before, the control failed with a generic error.

## 5.45.0 (2026-11-01)

- **Debian 12 and 13 without NetworkManager.** Debian's standard setups without NetworkManager (ifupdown or systemd-networkd, with wpa_supplicant running per device) now get full WiFi control. The device list reads each device's state and network from `wpa_cli status`, so a connected adapter shows its network name. Before, it showed only the kernel's up or down state.
- **Radio, disconnect and connect work through wpa_supplicant.** Radio off and on use `rfkill block wlan` and `rfkill unblock wlan`, which need the `rfkill` package (the Wi-Fi management tools card installs it). Disconnect and Use this device use `wpa_cli -i <device> disconnect` and `reconnect`. Undo uses the same calls.
- **Clear messages where NetworkManager is required.** Keep on and Keep off still need NetworkManager. On a wpa_supplicant node the page says so, instead of failing. With no WiFi tool at all, controls say which tool is missing.
- With NetworkManager running, nothing changes.

## 5.44.0 (2026-11-01)

- **Install card.** A new **Wi-Fi management tools** card lists iw, rfkill, wpa_supplicant (wpa_cli) and NetworkManager (nmcli and nmtui), each Installed or Missing, with an Install button on each missing one. Each install asks for confirmation, then runs apt in a systemd transient unit, so it keeps going if the page reloads. Its output is kept in `/run/wifimon` (RAM), not on the SD card. Nothing is installed until you press Install and confirm. An install is refused when another change is running, a change is waiting to be kept or undone, or `dpkg --audit` reports broken packages.
- **Changes need an explicit switch.** The actions that change the node (radio, disconnect, device switch, mode, forget, service restart and install) now only work when `/etc/wifimon/install.enable` exists, is a regular file owned by root and is not writable by group or others. They also need a login, and they only work from this machine or the local network, not through a proxy. Without the file the page says changes are switched off and names the file to create. Reading status, scans and the watchdog are unchanged.
- **Scans work on wpa_supplicant.** When NetworkManager is not running and `wpa_cli` is in use, Scan runs `wpa_cli scan` and lists the results in the same table as nmcli's.
- **Adapter details.** Each WiFi device shows its driver, bus, USB id, maker and product from sysfs when the device exposes them.
- **The working adapter is picked by state.** With no saved device, wifimon takes the first adapter that is up, then `wlan0`, then the first WiFi device. A saved device is used only when it is a WiFi device on this machine.
- **Adapters can be plugged in later.** If the watched USB adapter is unplugged, wifimon picks another WiFi device; the device list is rebuilt the same way.
- **The voltage watchdog is for the Raspberry Pi only.** On other boards it stays off; the Pi journal fallback for the chip temperature also runs on Broadcom-driven boards.

## 5.43.0 (2026-10-29)

- **Detects the system it runs on.** A shared `system_profile` in `shared/confio.py` (kept identical in wifimon and 44helper and checked by the repo check) reads the board (Raspberry Pi or not), the OS (`/etc/os-release`), the processor type, which WiFi manager is running (NetworkManager, wpa_supplicant, systemd-networkd, or unknown) and the WiFi devices present. The page's Service card shows it on a new **System** line.
- **Works on Debian, not only Raspberry Pi OS.** The WiFi tool follows the manager that is running, not just the tools that are installed: `nmcli` only when NetworkManager is running, `wpa_cli` for wpa_supplicant, and when the manager can't be told it tries `nmcli`, then `wpa_cli`, as before. On systemd-networkd, with no tool wifimon can drive, it is monitor only: the watchdog, signal, scan and device information keep working and reconnect is skipped, and the System line says so. The NetworkManager monitor, Keep on/off, saved-network and hotspot features stay off when NetworkManager is not running.
- **Finds the WiFi device on its own.** With no saved device and no `wlan0` (for example `wlp2s0` on a PC), wifimon starts on the first WiFi device it finds. A saved device still wins, and `wlan0` is still the default when it exists.
- **No voltage error without `vcgencmd`.** The low-voltage check returns nothing when `vcgencmd` is missing or cannot run; before, a machine without it raised a `FileNotFoundError` that `_check_voltage` did not catch.

## 5.42.0 (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the page, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 5.41.0 (2026-10-28)

- **The built-in font loads.** The page's Content-Security-Policy now allows the font built into the page (`font-src 'self' data:`). Without it the browser blocked Readex Pro and showed the fallback font, so the Node Control look was not applied. Nothing else changes.

## 5.40.0 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that wifimon's port (8991) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 5.39.4 (2026-10-27)

- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.
- **WiFi Monitor's config is written atomically**, fsynced, with a random temp name.

## 5.39.3 (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK WiFi Monitor" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 5.39.2 (2026-10-27)

- **Log Out in the header.** The header has a Log Out button, the same as the Service card's, and it signs out the same way.

## 5.39.1 (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK WiFi Monitor" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 5.39.0.3 (2026-10-27)

- **Header and page names.** The header, the login card and the page title read "WiFi Monitor". Cosmetic only; no change in behaviour.
- The header sub-line drops "Node Control".

## 5.39.0.2 (2026-10-27)

- **The Node Control look.** wifimon now uses the Node Control colours, with amber, blue, green and red matched to the other tools. The text is Readex Pro (built into the page), not the system font. The header has the Node Control logo and sub-line, buttons are uppercase on the shared size scale, and cards have the same corners. The login page follows the same look. Cosmetic only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 5.39.0.1 (2026-10-19)

- **The login screen matches instmon's.** A centered card over a dark,
  blurred background, an amber "wifimon Login" title, a "Root password"
  field and a LOG IN button, with errors in red under it. The Service card's
  button now reads "Log Out". Cosmetic only: the login itself works as before.

## 5.39.0 (2026-10-19)

- **Code cleanup, no change in behaviour.** The WiFi country is read by one
  helper instead of two identical copies.

## 5.38.0 (2026-10-18)

Phase 1 of the boot audit. wifimon serves both builds.

- **Keep off through NetworkManager.** 5.37.0's boot unit raced NetworkManager: it
  started at the same moment NetworkManager began connecting, so it mostly undid a
  connection instead of preventing it (magicbox: NetworkManager joined KD8PGK004 on wlan0
  at 33 s, "network online" was reached on it, and wifimon dropped it at 36 s). Now a
  Keep-off adapter is listed in `/etc/NetworkManager/conf.d/90-wifimon-keepoff.conf`
  (`[keyfile] unmanaged-devices+=mac:<permanent MAC>`, or `interface-name:` for an adapter
  without one), so NetworkManager never uses it, from the start of every boot, and
  "network online" waits for the adapter you use. The setting applies at once
  (`nmcli general reload conf`, `device set … managed no`) and is removed when the
  adapter goes back to Auto or Keep on. The 5.37.0 unit is removed. If a Keep-off adapter
  is the only WiFi adapter left, wifimon lets NetworkManager use it until the next boot.
  Uninstall removes the file.
- **The adapter you use connects at once.** wifimon waited 30 s for NetworkManager to
  rejoin by itself even at boot; NetworkManager didn't, so wlan1 came up only at 66-72 s.
  In the first 10 minutes after boot, when the watched adapter is idle (disconnected, not
  connecting), wifimon now reconnects straight away. After a runtime Keep-off disconnect
  it asks NetworkManager to connect the watched adapter at once. At start it waits up to
  10 s for the saved adapter to appear before falling back to another.
- **No false "Network lost" at boot.** Until the first connection after boot it logs
  "No network yet after boot -- waiting" and doesn't count a drop (the shutdown/reboot
  grace is unchanged).
- **Tunnel watchdog:** while 44helper's late follow-up (`44helper-netready-late`) is
  running it leaves the DVSwitch restart to it (no double restart); a tunnel restart may
  take up to 240 s (the clock wait alone can take 90 s), so it isn't counted as failed
  too early.
- Tested: the watchdog suite and new checks (45): Keep off writes, reads back, reloads
  and unmanages; same mode again does nothing; Auto removes it and manages the adapter;
  `if:` keys; the 5.37.0 unit removed; the only adapter is managed again; a kept-off
  adapter is left alone; runtime disconnect then immediate connect; the boot head start
  skip; no double DV restart during the late follow-up.

## 5.37.0 (2026-10-18)

From magicbox's boot report. wifimon serves both builds.

- **Keep off holds from the start of the boot.** Keep off used
  `nmcli device set … autoconnect no`, which NetworkManager forgets at a reboot, so at
  boot NetworkManager brought the Keep-off adapter up, the tunnel started through it,
  and wifimon disconnected it 13 s later, which took the tunnel server's route with it
  (a routing loop). While any adapter is set to Keep off, wifimon now installs
  `wifimon-keepoff.service` (`/usr/local/sbin/wifimon-keepoff`). It runs right after
  NetworkManager starts and before `network-online.target`, so before the tunnel:
  for each Keep-off adapter (found by its permanent MAC, as wifimon does) it sets
  autoconnect off and disconnects it if it is connecting. It waits up to 20 s for the
  adapters to appear, and leaves an adapter alone when it is the only one. When no
  adapter is set to Keep off any more, the unit is removed. Uninstall removes it too.
- **Tunnel watchdog: a routing loop is fixed at once.** A loop (the tunnel server
  routed into wg0) is definite and the fix only adds a route, so the watchdog no longer
  waits for 3 bad checks: it re-adds the route at the first check. During the wait
  after boot it also fixes a loop (route only; nothing restarted), then leaves the
  rest to the boot order.
- Tested: the Keep-off script against a fake `/sys/class/net` with a stub nmcli
  (connecting adapter disconnected, missing adapter waited for, only adapter left
  alone), the unit written, enabled and removed as modes change, and the watchdog
  suite (35 checks: loop at the first check, loop during the boot wait, no LAN
  route).

## 5.36.0 (2026-10-18)

Fixes from a boot audit. wifimon serves both builds.

- **Fix: false routing loop on every full tunnel.** The tunnel watchdog's loop check
  ran `ip -4 route get <server>` without WireGuard's firewall mark. With a full
  tunnel, wg-quick's rules send every unmarked lookup to wg0, so a healthy tunnel
  looked like a loop. About 8 minutes after each boot the watchdog would add a
  stray route, send a false "Tunnel has no handshake" alert and restart all the
  DVSwitch services. The check now adds `mark <fwmark>` (from
  `wg show wg0 fwmark`) when the tunnel has one, which is how WireGuard's own
  packets are routed.
- **No keepalive: probe before acting.** A tunnel without `PersistentKeepalive` only
  handshakes when something sends traffic, so an idle split tunnel could show "no
  handshake yet" or an old handshake while working fine. The watchdog now sends one
  ping into the tunnel (to 44.0.0.1), waits 6 s and checks again; only if there's
  still no fresh handshake does it count as bad. With a keepalive set, nothing
  changes.
- **Lost-network shutdown/reboot waits 10 minutes after boot.** After a power cut the
  router can take longer to start than the Pi, and the WiFi watchdog could shut down
  or reboot the Pi while the router was still booting. Now it doesn't act until the
  Pi has been up 600 s (logged once).
- Tested: the 5.35.0 suite plus full tunnel healthy (no loop, lookup uses the mark),
  no keepalive with a probe that brings a handshake (no restart) and one that
  doesn't (restart), an old handshake without keepalive, and the boot grace.

## 5.35.0 (2026-10-18)

**Tunnel watchdog.** A node's 44Net tunnel (set up by 44helper) could come up after a
reboot with no handshake (for example a routing loop), and the DVSwitch services
then had no connection, until someone fixed it by hand. wifimon now watches the
tunnel and fixes it. wifimon serves both builds.

- **On by default.** A new **Tunnel watchdog** card shows the state, the last
  handshake, tries this boot, the next try and the last action. **Settings**: on/off,
  failed checks before acting (2–10, default 3), wait after boot (60–1800 s,
  default 300), and restarting the DVSwitch services after a fix (default on).
  Saved in `/etc/wifimon/tunnel_guard.json`; the state is also written to
  `/run/asl_dvs/tunnel_guard.json` for other tools.
- **Checks every minute**, only when `/etc/wireguard/wg0.conf` exists and
  `wg-quick@wg0` is enabled, the Pi has been up longer than the wait after boot,
  there's a normal (non-wg) default route, and no 44helper half-tunnel or
  exceptions test is running. A tunnel you stopped is left alone; one that systemd
  is still starting or retrying is waited for.
- **Counts as bad:** the unit failed; wg0 missing; no handshake ever; a handshake
  older than 3 minutes when a keepalive is set (without one a quiet tunnel can just
  be idle); or the tunnel server routed into wg0.
- **After the failed checks:**
  1. A routing loop: re-adds the tunnel server's /32 on the normal route (a live
     route only; wg0.conf is never edited) and waits a minute for a handshake.
  2. Otherwise, or if that didn't help: `systemctl restart wg-quick@wg0` (90 s
     limit) and waits a minute for a handshake.
  3. Handshake back: restarts netcheck, the bridges, md380-emu, STFU, the gateways,
     ircDDBGateway and webproxy that are enabled, in that order, so services that
     started without the tunnel reconnect.
  4. Still down: tries again after 10 min, 30 min, then hourly; at most 6 tries per
     boot. It never reboots.
- **Alerts:** a new "tunnel" event (in the Alerts card): "Tunnel has no handshake"
  (with a note that a remote session over a full tunnel may drop), "Tunnel is back",
  and "Tunnel watchdog gave up".
- Tested:
  - Unit tests (22) against a simulated system:
    - healthy: no action; no handshake: 2 checks watching, then a tunnel restart
      and the enabled DVSwitch services in order;
    - an old handshake without keepalive: no action; a loop: route fixed with no
      tunnel restart;
    - a restart that doesn't help: back-off, and it gives up after 6;
    - no action when stopped by hand, while systemd retries, during the wait after
      boot, without a network route, when not enabled, during a 44helper test, or
      when off;
    - a failed unit restarted after 2 checks with DVSwitch restart off;
    - the settings validation, defaults and alerts.
  - The settings handler: confirmation required, bad values refused, file mode 600.
  - The card in headless Chromium at 390 px: state and details, the settings form
    filled from the defaults, a bad value refused, a good one saved; no script
    errors, no horizontal scroll.

## 5.34.0 (2026-10-14)

Alerts: the node tells you when something goes wrong, instead of waiting for
you to open a page (reliability plan, Stage 7). wifimon serves both builds.

- **New Alerts card**, off until you turn it on.
  - Set up alerts -> Send with **ntfy** (the ntfy phone app; use a topic only
    you know, for example `https://ntfy.sh/<your-secret-topic>`) or a
    **webhook** (wifimon POSTs JSON: host, event, title, message, level, at).
  - An optional access token is sent as `Authorization: Bearer ...`. It is
    stored in `/etc/wifimon/alerts.json` (root only) and never shown again.
  - **Send test** sends one at once and says whether it got through.
  - The card shows whether alerts are on, how many are waiting, and the last
    send.
- **What sends an alert** (each can be turned off):
  - **Shutdown or reboot by wifimon.**
    - Low voltage: sent right away, with 5 s to try, before power-off.
    - Lost network: queued and sent after the reboot or the next power-on.
  - **Unclean stop:** after a power loss or a wifimon crash, sent once the node
    is back online.
  - **A service keeps restarting:** systemd restarted it 3 times in 10
    minutes. Covers the Dashboard, SysMon, instmon, 44helper, Asterisk,
    Analog_Bridge, MMDVM_Bridge and USRP2M17.
  - **Out-of-memory kill:** the kernel's kill counter went up; names the
    process when the kernel log has it.
  - **AllStarLink registration** lost for 5 minutes, and a "registered
    again" when it comes back. Read from the Dashboard's
    `/run/asl_dvs/asl_reg.json` (Pi Zero 2 W Dashboard 9.3.75 and later). On a
    node without that file the alert never fires, and nothing else changes.
- **Sending:** alerts made while offline wait in
  `/var/lib/wifimon/alerts_queue.json` (up to 50, for up to 24 hours) and go
  out once the node is online. At most one alert of each kind per 30 minutes
  (per service for restarts).
- Tested:
  - Unit tests (17), against a real HTTP receiver where sending is involved:
    - settings validation; the token kept, cleared, never in the page data;
      file mode 600
    - nothing sent while off or for a switched-off event
    - ntfy: title, priority, bearer token, UTF-8 text; webhook JSON
    - offline -> queued; server error -> stays queued; back -> sent and
      cleared
    - 30-minute repeat limit; the test alert bypasses it
    - old entries dropped, queue capped
    - restart loop: 3 in 10 minutes alerts, 3 spread over 20 minutes doesn't
    - OOM with the victim's name
    - registration: not before 5 minutes, then once, then "registered again";
      a stale or missing file is ignored
    - `systemctl show` parsing
    - low-voltage shutdown sends at once, a lost-network reboot queues
  - The card in headless Chromium:
    - off by default, Send test greyed out
    - saving with no address is refused
    - save with a token and one event off: the token never comes back to the
      page
    - Send test reached the local receiver with the token
    - no horizontal scroll at 390 px, no script errors
  - `ci/check_repo.py`

## 5.33.0 (2026-10-14)

Choose what happens when the network is lost: reboot (new, the default) or
power off (reliability plan, Stage 4). wifimon serves both builds.

- **New setting on the Watchdog card:** Change settings -> **When the network
  is lost**: Reboot or Power off.
  - **Default is Reboot**, also for nodes updating from an older wifimon. Before,
    a lost network always powered the node off, so a router that took more
    than 3 minutes to come back left a remote node off until someone visited
    it.
  - **Reboot** happens at most 3 times in 6 hours. After that the node stays
    up and keeps trying to reconnect; the timer reads "Reboot limit reached,
    still trying". When the oldest reboot is more than 6 hours old, one more
    reboot is allowed. The count is kept in
    `/var/lib/wifimon/net_reboots.json`, so it survives the reboots. On a Pi
    whose clock is behind after a reboot (no network, no real-time clock), the
    reboots still count, so it errs toward staying up.
  - **Power off** works as before (for battery or hotspot nodes).
  - **Low voltage** always powers off; this setting doesn't change that.
  - The time limit ("Reboot or power off after no connection for") is the
    same setting as before. Changing the action doesn't restart a countdown
    that is running.
- **On the card:**
  - the rules line says which action applies;
  - new row **Reboots for a lost network**: "1 of 3 in the last 6 hours (one
    frees up 14:05:10)";
  - the red banner says "This node is rebooting" for a reboot.
- The shutdown state and the shutdown report record the action. The report
  reason says "rebooting (reboot n of 3 allowed in 6 h)".
- Tested:
  - Unit tests with mocks (12):
    - the reboot record: the 6-hour window, a clock that is behind, bad files
    - Power off; Reboot counting 1, 2, 3, then refusing the 4th
    - `do_shutdown` runs `systemctl reboot` / `reboot -f`, or `poweroff` for
      low voltage
    - the setting validates, defaults to Reboot, and doesn't restart the
      countdown
    - the real monitor loop with the network down: reboots; powers off; at
      the limit it stays up and clears the hold on reconnect; it reboots
      again once the oldest reboot leaves the window
  - The page in headless Chromium: the rules line for both actions, the
    reboot-count row, the dropdown with its hint, Save writes
    `network_loss_action`, the held timer text, the reboot banner, no
    horizontal scroll at 390 px, no script errors.
  - `ci/check_repo.py`

## 5.32.0 (2026-10-14)

Two watchdogs over wifimon itself and the whole Pi (reliability plan, Stage 1).
wifimon serves both builds; nothing changes in the full build's files.

- **Hardware watchdog (new setting, default on).** The Pi's watchdog chip
  reboots the node if Linux freezes for 15 seconds. systemd feeds the chip
  while the system runs; wifimon only switches this on or off.
  - wifimon writes `/etc/systemd/system.conf.d/90-asl_dvs-hwwatchdog.conf`
    (`RuntimeWatchdogSec=15s`, `RebootWatchdogSec=2min`) and runs
    `systemctl daemon-reexec` so it takes effect at once. It runs it only
    when the file changed.
  - Watchdog card -> Change settings -> **Reboot the Pi if it freezes
    (hardware watchdog)**. Off removes the file (only if wifimon wrote it).
  - The Watchdog card shows **Hardware watchdog**: on (with the time), off,
    "not found on this Pi" (no `/dev/watchdog`), or "run by
    watchdog.service" (wifimon then leaves the chip alone).
  - `--install` applies the saved choice (on when never set); `--uninstall`
    removes the file. The startup of the service applies it too, so it stays
    in step with the setting.
- **wifimon has its own systemd watchdog.** The unit is now `Type=notify`
  with `WatchdogSec=60`. A small thread tells systemd "alive" every 15 s,
  but only while the monitor loop has started a pass in the last 180 s. If
  the loop hangs, the web page may still answer, but systemd restarts
  wifimon within about 4 minutes. Before, a hung loop went unnoticed. The
  activity log says when the loop stalls.
- Tested:
  - Unit tests with mocks (14): the file is written once and `daemon-reexec`
    runs once; off removes it; a file wifimon didn't write is left alone; no
    `/dev/watchdog`; watchdog.service running; a failed reexec is reported;
    the time parser; the setting validates, saves, resets to on and does
    not restart the countdowns; the unit lines; the "alive" messages stop
    while the loop is stale and resume when it runs again (real Unix
    socket); the loop's heartbeat stops while a check blocks.
  - The page in headless Chromium: the four Hardware watchdog states, the
    new checkbox (checked by default, with its hint), no horizontal scroll
    at 390 px, no script errors.
  - `node --check` on the page JavaScript, `py_compile`, `pyflakes`,
    `ci/check_repo.py`.
- Not testable here: a real freeze on a Pi. On the node: `wdctl` shows the
  timeout, and `systemctl show -p RuntimeWatchdogUSec` shows `15s`.

## 5.31.0 (2026-10-13)

Easier to read: the grey-blue text is white, successes are green and failures are
red, as in 44helper, SysMon and the Dashboard. wifimon serves both builds. Only
colours change.

- **Versions:** from now on, three-part numbers (5.30 -> 5.31.0).
- **Grey-blue text is now plain white `#ffffff`:**
  - `--text` (was `#e8eef5`) and `--muted` (was `#c6d3e0`)
  - the job banner (was `#dff7fd`)
  - the Disconnect / danger buttons (was `#ffdede`)
- **Bright green and red, the same shades as the other tools:**
  - success `--good` (was `#52d17f`) -> `#00ffb0`
  - failure `--bad` (was `#f06464`) -> `#ff3d5a`

  This colours the signal and status values, badges, the timer, log errors and
  the meter.
- **Pop-up messages:** green text and border on success; red text and border on
  failure. Before, every pop-up had white text and only the border changed.
- **The red alert banner:** its text is now red (was pale pink).
- Warnings and the pending banner stay amber.
- Tested:
  - The page in headless Chromium, before and after: body text
    `rgb(255,255,255)`; success and success pop-up `rgb(0,255,176)`; failure,
    failure pop-up and alert banner `rgb(255,61,90)`; no script errors.
  - `node --check` on the page JavaScript.

## 5.30 (2026-10-12)

- Launcher version 3, the same text instmon 2.43.0, 44helper 0.0.181, SysMon
  Pi02w 6.13.67.13 and Dashboard Pi02w 9.3.71.15 write: a tool file whose name
  starts with a digit (`44helper_v….py`) is loaded through `importlib`, so its
  compiled copy in `__pycache__` is used instead of being recompiled each start.
  Nothing else changed in wifimon.

## 5.29 (2026-10-12)

Standard install layout (same as instmon 2.40.0): the program lives in
`/usr/local/lib/asl_dvs/wifimon/` under its own versioned name, and
`/usr/local/bin/wifimon.py` is a symlink to it. The unit and its `ExecStart`
are unchanged.

- `--install` copies the file to `/usr/local/lib/asl_dvs/wifimon/` and points
  `/usr/local/bin/wifimon.py` at it. An old plain copy at that path is replaced
  in one rename, so the path is never missing, and any other version left in the
  lib folder is removed. Running `--install` through the link changes nothing.
- `--uninstall` removes the link, the lib file, and the lib folder (and
  `/usr/local/lib/asl_dvs/` if that is then empty). Configs, shutdown reports and
  the 30-minute "Stop chip roaming" carry-over work as before.
- Rolling back to 5.28 or older: run this version's `--uninstall` first, as
  Full Update does. instmon 2.40.0 also turns the link into a plain file before
  any older `--install`, so an older copy never lands inside the lib file.
- Tested with mocks against a temporary root: a fresh install, an install over
  an old plain copy and over a newer layout, reinstall through the link, and
  uninstall.

## 5.28 (2026-10-07)

- More details: the groups (Connection, Signal, Network and so on) each sized
  their own key column, so on a two or three column screen the values started at
  different places (200, 193 and 182 px down one column). Every group now uses the
  same key column, so all the values line up. Long keys wrap inside it.
- "Stop chip roaming" survives an update. Uninstalling wifimon removes
  `/etc/modprobe.d/wifimon-brcmfmac.conf`, and instmon's Full Update and Update
  uninstall before they install, so an update silently undid the setting (the
  watchdog's power-save and login-page settings were already re-applied at every
  start from `wifimon.conf`).
  - `--uninstall` saves the file's text in `/etc/wifimon/roam_restore.json` (mode
    600, with the time) and still removes the file.
  - `--install` writes it back if that copy is under 30 minutes old and no roaming
    file exists, then deletes the copy. A real removal, or a fresh install much
    later, does not bring it back by surprise. Only a file wifimon wrote is ever
    saved or written.
  - The first update from 5.27 or older still runs the old uninstall, which saves
    nothing, so it applies from the update after this one. The 44helper reinstall
    job never uninstalls, so it was never affected.
- Tested: 11 checks of the save and put-back logic against the real
  `install_service` and `uninstall_service`; the real installers of every tool
  and the real reinstall job run end to end in a sandbox with `systemctl` stubbed.

## 5.27 (2026-10-07)

- Page layout, found checking the grid on a Galaxy Tab S6 Lite:
  - **Saved networks:** a network that is not in the watchdog's reconnect list has
    no up and down arrows, so its number and name started about 80 px to the left
    of the other rows. It now keeps the same space (hidden arrows), so the number
    and name line up on every row.
  - **Cards:** the full-width Activity log sat between Watchdog and Service, which
    left each of them alone in a half-empty row on a two-column screen (about
    600 to 960 px). The Service card now comes before the Activity log: Watchdog
    and Service share a row at two columns, and at three columns (964 px and up)
    the Activity log fills the row beside Service. The page reads in the same
    order, with the Activity log last.
- Checked in headless Chromium at 390, 600, 800, 980 and 1280 px with a full
  status (connected, three saved networks, scan list, two adapters): the old page
  fails both checks from 600 px up, the new page passes. No change to what the
  page does.

## 5.26 (2026-10-06)

- The WiFi watchdog only runs while at least one network is saved in its
  reconnect list (`/etc/wifimon/wifimon.conf`). With none, it is on hold even when
  switched on: no shutdown timer, no reconnects. Removing the last network stops a
  timer that is already running (on the next check); adding one starts the watchdog.
  The voltage watchdog is not affected.
- Page: the card reads "On, waiting for a saved network", the No connection timer
  reads "No saved networks", and the rules line says why. The popup and the
  turn-on confirm say the WiFi watchdog waits until a network is added. The status
  API has a new `wifi_active` field (switch on and networks saved).

## 5.25 (2026-10-06)

- Watchdogs off on a first install. A fresh `--install` (no
  `/etc/wifimon/wifimon.conf` and no `state.json` yet) starts wifimon with both
  watchdogs off: it runs, shows status and voltage, but doesn't reconnect the WiFi
  or shut the node down. A reinstall, an update or instmon's Full Update keeps
  the watchdogs as they were (`--uninstall` keeps `/etc/wifimon`), and a node
  that has no saved choice keeps both on, as before.
- Popup to turn them on. After login, while a watchdog is off, the page asks
  "Turn the watchdogs on?" with a tick box for each one that is off, and says
  so when no WiFi networks are saved yet. "Not now" closes it until the next
  browser session.
- On/off switches in the Watchdog card: **WiFi watchdog** (reconnects and the
  no-connection shutdown) and **Voltage watchdog** (the low-voltage shutdown),
  each with a confirm. The timers read "Watchdog off" and the rules line says
  what is off. Saved in `/etc/wifimon/state.json` (`watchdogs`); new API
  `POST /api/watchdogs` (login and same-page check as the other changes);
  each change is logged. "Reset to defaults" in Watchdog settings doesn't
  touch these switches.

## 5.24 (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- The check that a pending change's undo record is a dict no longer uses `assert` (`python3 -OO` skips asserts).

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### wifimon_v5_24_20261006.py (header comments)

```text
"""
wifimon.py — WiFi & Voltage Watchdog + Dashboard for Raspberry Pi Zero 2W
Version: 5.24 (Launcher version 2: memory savers)
Build: common (all nodes, including Pi Zero 2 W)

Monitors wifi connectivity and supply voltage.
Triggers a clean system shutdown on:
 1. Sustained low voltage (undervoltage protection).
 2. Sustained network connection loss.
Serves a web dashboard on port 8991 (plain HTTP by default, root-password login).

v5.24 — Launcher version 2 (the same file every ASL-DVS --install writes): three memory savers, each with an off switch -- python3 -OO (drops docstrings from the loaded code; off: /etc/asl_dvs/launch_no_optimize), MALLOC_ARENA_MAX=2 (at most 2 malloc pools instead of up to 8 per CPU core; off: /etc/asl_dvs/launch_no_arena_cap) and malloc_trim every 5 minutes (freed memory handed back to Linux; off: /etc/asl_dvs/launch_no_trim).  Create the file and restart the service to turn one off.  The service files are unchanged; the launcher starts Python once more with -OO and MALLOC_ARENA_MAX (same PID). The check that a pending change's undo record is a dict no longer uses assert (python3 -OO skips asserts).

v5.23 — --uninstall no longer stops part-way if a compiled copy or the launcher is already gone (removed by another uninstall at the same moment).

v5.22 — Starts through the shared launcher. wifimon.service now runs
 /usr/bin/python3 /usr/local/bin/asl_dvs_launch.py /usr/local/bin/wifimon.py.
 Run directly, Python compiles the whole 363 KB file on every start and
 keeps that memory (about 36 MB); the launcher imports wifimon instead, so
 Python saves the compiled copy in /usr/local/bin/__pycache__ and reuses
 it on later starts (about 22 MB, twice as fast to start). Python checks
 the file's date and size each start and recompiles by itself after an
 update. --install writes the launcher (same file the Pi Zero 2 W sysmon /
 dashboard, instmon and install_asl_dvs v6.5 write); --uninstall removes
 wifimon's compiled copy and the launcher once no unit uses it.

v5.21 — Adapter switches. Each WiFi adapter on the Radio & device card
 gets a 3-way switch: Auto (NetworkManager decides, same as before),
 Keep on, Keep off. Field log showed wlan0 rejoining SpectrumSetup-DD by
 itself after a restart although it had been disconnected earlier
 (`nmcli device disconnect` only lasts until the next reboot/NM restart).
 Keep off: `nmcli device set <dev> autoconnect no`, and disconnect it
 whenever it starts connecting. Keep on: autoconnect yes, and if it sits
 "disconnected" wifimon joins it (at most every RECONNECT_INTERVAL_SECS)
 to the highest-priority saved network that is in range and not already
 active on another adapter (up to 3 tried). For the adapter the watchdog
 uses, Keep on only sets autoconnect -- the watchdog's own reconnect
 logic (v5.16/v5.17) stays in charge. A "dev-mode" thread checks every
 DEVMODE_CHECK_SECS (10) and on every NetworkManager wl* event; it does
 nothing while the hotspot is on, a dashboard change is pending, or
 another change holds the action lock, and Keep on waits while a connect
 job runs or the adapter is unavailable (radio off).
 Settings are keyed by the adapter's factory hardware address
 (ETHTOOL_GPERMADDR; fallback /sys address if not randomized; last resort
 the name), so they follow the adapter if USB adapters swap wlan names.
 Stored in /etc/wifimon/state.json as "device_modes" (compare-before-
 write). Unplugged adapters with a setting are listed as "Not plugged
 in" with a Forget button (POST /api/device/forget {key}).
 Safety: Keep off is refused on the adapter the watchdog is using, and
 "Use this device" is refused on a Keep off adapter. If a reboot renames
 adapters so the watched one is now a Keep off adapter, the watchdog is
 moved to another adapter (Keep on first, then a connected one) with a
 warning, and the shutdown timer paused. Disconnect is refused on a Keep
 on adapter (it would just rejoin). POST /api/device/mode {device, mode,
 confirm} goes through the usual 60 s auto-undo, which restores the old
 setting (and reconnects if Keep off cut it).
 Also: HTTP_PORT back to 8991 (the attached copy had 8992).

v5.20 — Reconnect fixes, stage 5 of 5 (plan complete): WiFi chips on
 both sides. New "WiFi chips" group under More details.
 This Pi: chip model from the kernel's boot lines ("... for chip
 BCM43430/2", "Firmware: BCM43430/2 ...") -- caught by the v5.19 kernel
 log reader, or read once from `journalctl -k -b` if the kernel buffer
 has rolled over; else the SDIO chip ID (0xa9a6 = BCM43430/43436,
 0x4345 = BCM43455) or a USB adapter's own maker/product strings. Driver,
 firmware version and bus from the driver's own report (the ethtool
 "driver info" request, made directly -- ethtool itself isn't needed).
 Router: read from `iw dev <if> scan dump`, which lists what's already
 cached -- it never starts a scan. For the joined access point: maker,
 model, model number and device name if it announces them (its WPS
 info); the chip maker as a best guess from the vendor tags it
 broadcasts (Broadcom, Qualcomm/Atheros, MediaTek/Ralink, Realtek,
 Marvell, Quantenna); and the maker registered for its hardware address,
 if an OUI list is installed (ieee-data or nmap) and the address isn't
 a locally-set one. Missing items show "Not announced by the router".
 Cached per access point (retried every 60 s until found), so the 30 s
 status refresh costs almost nothing.

v5.19 — Reconnect fixes, stage 4 of 5: clearer log + WiFi health check.
 (1) "wlan0: connecting (need authentication)" is logged as INFO with
 "(password handshake)" -- it's a normal step of every join. Only if the
 device still isn't connected AUTH_WARN_SECS (30) later is a warning
 logged that the saved password may be wrong or changed.
 (2) Brief blips: missed checks that clear before counting as a drop
 (v5.16) get one INFO line ("Brief blip: N missed check(s), back without
 a drop") and are counted. Today's counters -- brief blips, real drops,
 WiFi chip stalls -- show on the Status card under the facts and in a
 new "WiFi health (today)" group under More details. Blip/drop counts
 live in /run/wifimon/health.json (tmpfs: survive a service restart, not
 a reboot, no SD writes) and reset at local midnight.
 (3) WiFi chip stalls: a reader thread follows the kernel log
 (/dev/kmsg, root only) for brcmf lines about timeouts (timeout / timed
 out / err=-110 / halted / crashed / firmware trap). Lines within 2 s are
 one stall. At start the kernel buffer is read back to count today's
 stalls since boot. Each stall is logged as a warning (at most one a
 minute, the rest counted). The last 20 chip messages and today's
 counters go into every shutdown/test report ("health" in the JSON, a
 "WiFi health today" line plus a "Recent WiFi chip messages" section in
 the text version).
 (4) "Stop chip roaming" (brcmfmac only), under More details after the
 country code: POST /api/roaming {off, confirm} writes
 /etc/modprobe.d/wifimon-brcmfmac.conf (options brcmfmac roamoff=1) or
 removes it (only if wifimon wrote it). Takes effect after a reboot; the
 box shows the live state and what the next boot will use. --uninstall
 removes the file.

v5.18 — Reconnect fixes, stage 3 of 5: keep power save off. New watchdog
 setting "Keep WiFi power save off (all networks)" (KEEP_POWERSAVE_OFF,
 default off). On, it: (1) writes /etc/NetworkManager/conf.d/
 90-wifimon-powersave.conf (wifi.powersave=2 as the default for every
 WiFi profile, so networks added later are covered too) and runs
 `nmcli general reload conf` -- never a NetworkManager restart;
 (2) sets any saved profile that explicitly asks for power save
 (enable/ignore) to disable, compare-before-modify; (3) turns power save
 off on the live link with iw. Then it keeps it off: after every
 reconnect, every NetworkManager "connected" event, and whenever the 30 s
 status refresh sees it on, the live state is checked and turned off
 again with iw, logged as "Power save had come back on -- turned it off
 again". Not while the hotspot is on. Off removes the file (profiles
 already set to disable stay that way -- the v5.7 per-network control
 changes them back). Reconciled at every start like the login-page
 file; --uninstall removes it. Settings checkboxes now carry their own
 hint text (data-hint), and the settings-save reply joins both notes
 when both NetworkManager files change.

v5.17 — Reconnect fixes, stage 2 of 5: smarter reconnect after a real
 drop. (1) Head start: after a real drop wifimon leaves NetworkManager
 (or wpa_supplicant) alone for NM_HEAD_START_SECS (30), since it rejoins
 by itself, and while NetworkManager reports the WiFi device as
 connecting/deactivating wifimon waits too -- up to NM_BUSY_MAX_SECS (45)
 in a row, so a join stuck forever can't block the watchdog. The same
 busy check runs before each network inside a retry round. (2) In range:
 with nmcli, each retry round scans first and skips saved networks that
 aren't in range (hidden networks are always tried; if the scan finds
 nothing, every network is tried as before). Skipped names are logged
 when the list changes, not every round. This stops the ~25 s stall on an absent network (seen
 with KD8PGK2). (3) Verify: after a join, wifimon now allows up to
 RECONNECT_VERIFY_SECS (15) for the connection check to pass, checking
 every 2 s, instead of one check after 3 s -- a slow DHCP no longer makes
 it move on and break a join that was working.

v5.16 — Reconnect fixes, stage 1 of 5: stop wifimon causing drops.
 Field log showed a single missed ping (every ~30 s) made the watchdog
 run `nmcli connection up` on the network the node was ALREADY on, which
 made NetworkManager disconnect and rejoin (3-5 s outage each time).
 Now: (1) with the WiFi link still up, one missed check is not a drop --
 it takes MISSES_BEFORE_LOST (3) misses in a row (~15 s); the shutdown
 countdown is still dated from the first miss, so shutdown timing is
 unchanged. If the WiFi link itself goes down it counts at once, as
 before. (2) The reconnect never rejoins the network the node is
 currently joined to. (3) Joined to WiFi but no internet: wifimon waits
 STUCK_LINK_SECS (60) before doing anything; after that the current
 network may be rejoined (a genuinely stuck link). The reconnect also
 stops early if the node comes back on its own while it runs.

v5.15 — WiFi country code, stage 2 of 2: the dashboard. Under the Status
 card's More details, right after Pi health, a "WiFi country code" block
 shows the code and country name with a Change button; Change opens a
 country picker (names with codes, sorted by name; preselects the current
 code, or the browser's region when none is set) and Set. The block sits
 outside the part that redraws every 5 s, so an open picker is never
 wiped. On the main Status view, when no country code is set, a one-line
 warning with a Fix button appears; Fix opens More details and the picker.
 The confirm dialog explains the brief-drop / auto-undo behaviour. The
 country list comes from GET /api/countries once per page load.

v5.14 — WiFi country code, stage 1 of 2: setting it. POST /api/country
 {code, confirm}: the code is checked against a built-in ISO 3166 list
 (249 entries). With raspi-config installed it runs `raspi-config nonint
 do_wifi_country XX` (what the Pi OS menu does, including keeping it after
 a reboot). Without it: `iw reg set XX` now, plus
 /etc/modprobe.d/wifimon-country.conf (options cfg80211
 ieee80211_regdom=XX) for the next boot, compare-before-write. On
 wpa_supplicant setups the country= line of wpa_supplicant.conf is updated
 as well. The result is read back with `iw reg get`; if the node still
 reports another code, the reply says so (a reboot may be needed) instead
 of claiming success. A new country can rule out the channel in use, so
 this uses the v5.1 auto-undo (60 s, shutdown timer paused): with no
 check-in the previous code is re-applied the same way; if there was none
 (00), the live setting goes back to 00 and wifimon's own modprobe file is
 removed -- a setting raspi-config already saved stays until changed
 again. Refused while the hotspot is on or another change is waiting.
 Logged in the Activity log.

v5.13 — nmcli additions, stage 4 of 4: emergency hotspot, started by
 hand only (never automatically). "Start hotspot" on the Radio & device
 card: network name (default <hostname>-setup), password (8-63
 characters, a random one offered), auto-stop after 15/30/60/120
 minutes. The hotspot is a NetworkManager profile written as a keyfile
 (0600; the password never goes on a command line): mode=ap, 2.4 GHz,
 WPA2 (CCMP), ipv4.method=shared (NetworkManager hands out addresses with
 dnsmasq -- the button is greyed out with a note when dnsmasq isn't
 installed), autoconnect off, bound to the WiFi device. Each start
 replaces the previous hotspot profile. Hotspot profiles never appear in
 Saved networks, the reconnect list or the join-order sync.
 The Pi has one radio, so the node leaves its WiFi while the hotspot is
 on; the confirm dialog says so and gives the address to open once your
 phone has joined (NetworkManager's shared address, normally
 http://10.42.0.1:8991). While it's on, the no-connection shutdown timer
 and auto-reconnect are paused (the low-voltage timer is not), other
 changes are refused except "Save only" in Add network -- so a hotel
 network can be added from the phone -- and a banner shows the time left.
 "Stop hotspot" (or the auto-stop) takes the hotspot down and runs the
 v5.2 connect job to the chosen network (default: the one the node was on
 before), with the usual known-good fallback. The hotspot state is kept
 in /run/wifimon/hotspot.json, so if wifimon restarts while it's on, the
 hotspot is taken down at start and normal reconnecting resumes.

v5.12 — nmcli additions, stage 3 of 4: per-network options. Saved
 networks that have a NetworkManager profile get an "Options" button:
 IP address (Automatic / Fixed / Automatic with custom DNS -- address +
 prefix, gateway, 1-3 DNS servers; the gateway must be inside the
 address's network), "Use this Pi's real MAC address"
 (802-11-wireless.cloned-mac-address = permanent, for hotels and routers
 that register devices by MAC), and Band: Any / 2.4 GHz only / 5 GHz
 only (802-11-wireless.band; only offered when the WiFi device can do
 5 GHz, checked once with `iw phy` -- a Pi Zero 2W is 2.4 GHz only).
 Change from the plan: these live in their own Options form, not the
 Edit form, because Edit replaces the profile and so refuses the network
 in use, while options use `nmcli connection modify` and do work on it.
 Options changes on the network in use re-activate it, which briefly
 drops the WiFi, so they use the v5.1 auto-undo with a 2-minute window
 (the page may have to be reopened at a new address, and log in again
 there): the previous values are restored and the network re-activated
 if no page checks in. On other networks it just saves the options.
 Only values that actually change are written. Add network gains the
 real-MAC checkbox, and Edit now carries IP / MAC / band options over to
 the replacement profile (as v5.7 did for auto-join and power save).

v5.11 — Shutdown reports, stage 4 of 4: unclean stops. At start wifimon
 writes a small marker (/var/lib/wifimon/running.json: start time, boot
 id, pid, version, fsynced) and removes it on a normal stop. If the
 marker is still there at the next start and no shutdown report was
 saved after that run began, an "unclean stop" report is saved: same
 boot id = wifimon itself stopped unexpectedly (crash / killed) while
 the node kept running; different boot id = the node lost power or
 restarted without a clean shutdown (e.g. a brownout faster than the
 low-voltage timer). It includes the end of the previous boot's journal
 when the journal is kept on disk (otherwise it says so). Cost: one small
 write per start and one delete per stop -- no periodic heartbeat.

v5.10 — Shutdown reports, stage 3 of 4: dashboard. New "Shutdown reports"
 section in the Activity log card: saved reports newest first, View
 (the plain-text version in a scroll box), Download (.txt), Delete (with
 confirmation), and "Save a test report", which writes a full report --
 snapshot, Activity log, diagnostics -- without shutting anything down.
 After a restart, a banner says when and why the node last shut down
 (shutdown and unclean-stop reports from the last 7 days, older than the
 current run), with View and Dismiss (remembered in the browser, so no
 disk write). API, login required: GET /api/reports, GET /api/report
 ?name=&format=text|json[&download=1], POST /api/reports/delete,
 POST /api/reports/test. Report names are checked against a strict
 pattern, so nothing outside the report folder can be read or deleted.

v5.9 — Shutdown reports, stage 2 of 4: save the report. do_shutdown()
 now writes a report to /var/log/wifimon/ (folder 0700, files 0600)
 BEFORE it asks systemd to power off. Correction to the plan: power-off
 starts at once (the 15 s in do_shutdown is only the fallback before
 `poweroff -f`), so the report is finished first, which delays the
 shutdown by at most ~10 s (5 s for low voltage). Order: (1) the reason,
 thresholds in force, the stage-1 snapshots (first, countdown, final) and
 the whole Activity log are written straight away -- temp file, fsync,
 rename, fsync the folder -- so a report exists even if power dies next;
 (2) last-moment diagnostics are gathered within the time budget (WiFi
 link, device list, addresses, routes, rfkill, the last NetworkManager or
 wpa_supplicant log lines, the last kernel messages -- each command
 time-limited, each output capped at 8 KB) and the report is rewritten
 the same safe way. Reports are capped at REPORT_MAX_BYTES (256 KB; when
 over, diagnostics are shortened first, then middle snapshots, then the
 oldest log lines, and the report says it was trimmed) and only the
 newest REPORT_KEEP (10) are kept. Nothing secret goes in: the Activity
 log never holds passwords. --uninstall leaves the reports in place.

v5.8 — Shutdown reports, stage 1 of 4: record the lead-up (memory only;
 nothing is written to the SD card in this stage). As soon as either
 countdown starts (no connection or low voltage), the watchdog starts
 keeping snapshots of everything the Status card's More details shows --
 connection, signal, network, Pi health, watchdog counters -- plus the
 power readings, CPU temperature, the device in use and how old each
 piece of data was. One snapshot when the problem starts (always kept),
 then one every SNAPSHOT_EVERY_SECS (10 s; SNAPSHOT_LOWV_EVERY_SECS = 5 s
 while the voltage is low), keeping the newest SNAPSHOT_KEEP (20). During
 a no-connection countdown each snapshot also asks the status collector
 for an early slow refresh so IP/DNS/network details aren't 30 s old.
 When wifimon decides to shut down it takes one last snapshot from a
 fresh collection (fast values only for low voltage, where time matters),
 ready for stage 2 to save. If the problem clears first, or a dashboard
 change pauses the timer, the recording is thrown away. The Watchdog card
 shows while a recording is running; GET /api/snapshots (login needed)
 returns it in full. Snapshots are copies of data wifimon already
 collects, so the cost is small. (The country code / power save plan
 moves to after the shutdown-report stages.)

v5.7 — nmcli additions, stage 2 of 4 (quick buttons).
 Reconnect now (Status card): runs the v5.2 connect job on the network
 in use, so a reconnect that doesn't come back falls straight through to
 the known-good networks, with the shutdown timer paused as usual. Same
 one-at-a-time rule and confirm:true as every change.
 Power save off: when the Status card sees power save on, it offers
 "Turn off for this network" and "Turn off for all saved networks". This
 sets 802-11-wireless.powersave = 2 (disable) on the NetworkManager
 profile(s) -- so it survives reboots, unlike `iw ... set power_save
 off` -- and, for the network in use, also runs that iw command so it
 takes effect now without dropping the connection. Profiles already set
 are not rewritten. The Edit form gains "Power save: leave as default /
 off".
 Auto-join on/off: a toggle on each saved network that has a
 NetworkManager profile (connection.autoconnect). Off means neither
 NetworkManager nor wifimon joins it by itself: the watchdog's retries
 and the connect job's known-good fallback both skip it. Connect still
 works for it, and a failed switch can still go back to it as the
 network it was just on (that return is part of the switch you asked
 for, not the node choosing a network).
 Edit now keeps a network's auto-join and power-save settings when it
 replaces the profile (v5.3-v5.6 reset them to NetworkManager's defaults).

v5.6 — nmcli additions, stage 1 of 4 (automatic features; no new buttons).
 Join-order sync: whenever the reconnect list changes (arrows, Add,
 Add to list, Take off list, Edit, Delete, or a tag change) and once at
 start, each NetworkManager profile on the list gets
 connection.autoconnect-priority = its place counted from the bottom
 (top of an N-long list = N), so NetworkManager's own choice at boot
 matches wifimon's order. Profiles not on the list are left alone. A
 profile is only modified when its value differs (each modify rewrites
 its file -- SD wear), runs in its own thread with a 1 s pause to batch
 quick arrow clicks, and never touches the live connection.
 NetworkManager events: a background `nmcli monitor` feeds WiFi lines
 into the Activity log -- "wlan0: disconnected", "wlan0: using
 connection 'Home'", "wlan0: connecting (need authentication)" (flagged
 as a possible wrong password), "Connectivity is now 'portal'", primary
 connection changes. Other devices, p2p-dev lines, and connect sub-steps
 are dropped; an identical line within 10 s is skipped and at most 30
 lines a minute are logged. If the monitor exits it restarts itself
 (5 s, doubling to a 5 min ceiling). Runs with LC_ALL=C so the messages
 it matches aren't translated.
 Login-page check: new watchdog setting "Detect login pages" (off by
 default). On, it writes /etc/NetworkManager/conf.d/
 90-wifimon-connectivity.conf (NetworkManager then fetches
 http://nmcheck.gnome.org/check_network_status.txt about every 5 min)
 and runs `nmcli general reload conf` -- never a NetworkManager restart,
 which would drop the WiFi. Off removes the file; wifimon owns that file
 and reconciles it at every start, and --uninstall removes it. While on,
 the page shows a banner when NetworkManager reports "portal" (the
 network wants a login page, which a headless node can't complete), the
 Status card's Internet line says so, and a failed Connect names it as
 the reason (the job's final message and its step list now show each
 failed step's reason). With the setting off wifimon ignores NM's
 connectivity state, because NM then reports "full" regardless.
 Also: changing watchdog settings only restarts running countdowns when
 a timer-related value actually changed.
 Decided for stage 4: the emergency hotspot will be started by hand
 only (no automatic start instead of shutting down).

v5.5 — The dashboard is served over plain HTTP by default, like the rest
 of the suite's web tools: USE_TLS in the CONFIG block now defaults to
 False (set it True to get the v5.0-v5.4 self-signed HTTPS back).
 With HTTPS off by choice, --install no longer makes a certificate and
 prints an http:// address, and the red "Not encrypted" badge and the
 startup warning are gone; they now appear only when HTTPS is switched
 on but can't start. A certificate already made in /etc/wifimon/tls is
 left in place and simply not used. The "come back at ..." hint shown
 before a network switch now uses whichever scheme the page is on.
 Note: with plain HTTP the root password (login, Show password) and any
 WiFi password shown cross the network unencrypted -- use the dashboard
 on a trusted network. The login cookie already drops its HTTPS-only
 flag when HTTPS is off.

v5.4 — Dashboard Stage 5 of 5 (the wifimon + wifi_menu.sh dashboard
 conversion is complete). New "Activity log" card: the last 100 wifimon
 log events at INFO and above -- connection drops and restores, retries,
 voltage warnings, every dashboard action, password Shows, failed
 logins -- kept in memory only (nothing written to the SD card, gone on
 restart; the journal still has the full history). The page fetches only
 entries newer than the last one it has (/api/log?after=N), can show
 warnings and errors only, and has a Copy button.
 Security audit of the whole v5.3 file (same process as the v4.8 audit).
 Fixed:
  A1 Log line forging: text from outside -- network names, nmcli error
     output -- was logged as-is, so a control character or newline in it
     could fake extra journal lines. A filter on the wifimon logger now
     replaces control characters in every message, which also covers
     the new Activity log. (The page itself was already safe: every value
     is inserted as text, never as HTML.)
  A2 Password in exception text: when `nmcli device wifi connect ...
     password <psk>` or `wpa_cli set_network ... psk` timed out, the
     TimeoutExpired message -- which includes the whole command, password
     and all -- was logged (DEBUG only, so off by default). It now logs
     "timed out" without the command; _nmcli_ok() does the same.
  A3 Connection cap was global only: one client holding 16 idle
     keep-alive connections could lock everyone else out of the
     dashboard. Now also capped at MAX_CONNECTIONS_PER_IP (8) per address.
  A4 _IFACE_RE allowed a device name starting with '-', which a command
     could read as an option. Names must now start with a letter or digit
     (they're also still checked against the real device list).
 Checked and fine: every POST needs a session plus the CSRF headers;
 every change needs confirm:true server-side; no shell anywhere (argv
 lists only); config, state, pending, keyfile and TLS key files are
 written 0600 with atomic replace; passwords never appear in /api/status
 or the logs; Show password needs the root password again and shares the
 login lockout; the settings ranges can't produce an instant shutdown.
 Accepted risks, documented, not changed:
  R1 A network with no NetworkManager profile (wifimon.conf-only, or the
     wpa_cli backend) still gets its password on nmcli / wpa_cli's
     command line during a watchdog retry (the v4.8 accepted risk). Any
     network saved from the dashboard has a profile, so it never does.
  R2 Sessions slide with activity and have no absolute lifetime; an open
     dashboard tab stays logged in. They end on logout or restart.
  R3 No Host-header allow-list. A DNS-rebinding page can't use the
     session (the cookie belongs to the node's own name) and, over HTTPS,
     fails the certificate check; it could only try logins, which the
     per-IP lockout limits.
  R4 If openssl is missing the dashboard falls back to plain HTTP (red
     badge + journal warning), and Show password works there too, by
     the user's decision in the Stage 1 plan.
  R5 A slow PAM failure (pam_faildelay) holds a connection thread for a
     couple of seconds; the connection caps bound this, and the watchdog
     runs in its own thread either way.
 Verified off-hardware: new tests for each fix (forged-newline SSID,
 timed-out connect with a password, per-IP cap, dashed device name),
 the Activity log API and card in jsdom, and every earlier stage's
 suite re-run on both copies. Not verified on a real Pi.

v5.3 — Dashboard Stage 4 of 5.
 Saved networks card: up/down arrows set the watchdog's reconnect order
 (priorities are renumbered 1..N on every move). NetworkManager-only
 profiles get "Add to reconnect list", and "Add all" imports every one
 of them at once (this replaces --setup-wifi's import for NM systems;
 names come from each profile's SSID, not its profile name). "Take off
 list" removes a network from wifimon.conf but keeps its NM profile.
 "Edit" changes security, password (blank = keep the current one) and
 hidden: a fresh keyfile profile is loaded first and the old profile(s)
 deleted only after that worked, so a failed edit changes nothing; the
 network is re-tagged Not verified. The network in use can't be edited
 (replacing its profile would drop the connection).
 Watchdog card: "Change settings" edits the shutdown / reconnect
 settings -- no-connection shutdown, low-voltage shutdown, low-voltage
 level, reconnect interval, check interval, internet-check address --
 within fixed safe ranges, plus "Reset to defaults" (the CONFIG block
 values). They apply at once and are saved in /etc/wifimon/state.json
 (merged with the saved device, compare-before-write). Any countdown
 running when settings change starts over, so shortening a limit can
 never trigger an instant shutdown.
 Watchdog reconnect: when a network has a NetworkManager profile, the
 watchdog now starts that profile (`nmcli connection up`) instead of
 `nmcli device wifi connect <ssid> password <psk>`. That keeps the
 password off the command line whenever a profile exists, and stops NM
 from growing duplicate profiles. Networks without a profile still use
 the v4.8 call (the documented accepted risk).

v5.2 — Dashboard Stage 3 of 5. Two new cards.
 "Saved networks": ONE list merging NetworkManager's WiFi profiles with
 wifimon.conf's reconnect list, one row per network name. Each row
 shows its priority (wifimon.conf order; "not in the watchdog list" for
 NM-only profiles), a tag -- Known good (has connected and passed the
 connection check at least once), Not verified, or Failed (last attempt
 didn't connect) -- the password hidden behind Show, and Connect /
 Delete. Show asks for the root password again every time (same per-IP
 lockout as login), is fetched one network at a time, never included
 in /api/status, hides itself after 30 s, and is logged. Delete refuses
 the network in use. "Add network" form: name (typed or picked from the
 scan), Open / WPA2 / WPA3, password, hidden; "Save & connect" or "Save
 only". A new network is written to NetworkManager as a keyfile
 (/etc/NetworkManager/system-connections, 0600) and loaded with
 `nmcli connection load`, so its password never appears on any command
 line; it is also added to wifimon.conf at the bottom of the priority
 order, tagged Not verified.
 "Nearby networks": NM's scan list (strongest entry per name, hidden
 names left out) with a Rescan button; Connect for saved or open
 networks, "Add..." (opens the form pre-filled) for secured unsaved ones.
 Connecting runs as a background job so the page can lose contact
 mid-switch: pause the shutdown timer, remember the current network as
 the return point, give the new one NEW_NETWORK_TEST_SECS (30 s) to
 join and pass the watchdog's connection check. If it fails it's
 tagged Failed (never deleted, and nothing else is touched), then the
 job retries the return point, then Known good networks by priority,
 FALLBACK_TEST_SECS (20 s) each, skipping networks a fresh scan doesn't
 see (hidden ones are always tried). If all fail the pause ends at once
 and the normal watchdog takes over. The result shows as a popup the
 next time the page reaches the node. One job or pending change at a
 time (shares Stage 2's lock).
 Tags are written to wifimon.conf only when they change. The watchdog
 also tags a wifimon.conf network Known good when it sees the node
 connected on it, and reloads the list when the dashboard changes it
 (v4.8 only loaded it at start). Its own reconnect order is now: the
 network just lost, then Known good, then untagged / Not verified, then
 Failed -- by priority within each group.
 Fixes carried from v4.8: wifimon.conf is now read and written with
 ConfigParser(interpolation=None) -- before, a '%' in a password made
 load_wifi_networks() fail and save_wifi_networks() raise. And because
 ConfigParser trims spaces around values, a password that starts or
 ends with a space is now stored as psk_b64 (base64) instead of psk.
 Fix to v5.1: change handlers now send their reply only after releasing
 the action lock, so a quick follow-up click can't be refused as "busy".
 These cards need NetworkManager (nmcli); they say so if it's missing.
 Verified off-hardware with the fake-nmcli harness through the live
 HTTPS server; not verified against a real NetworkManager, keyfile
 loading on Pi OS, or a WPA3 network.

v5.1 — Dashboard Stage 2 of 5. New "Radio & device" card: turn the
 WiFi radio on/off, disconnect a WiFi device, or switch which WiFi
 device is in use (the web version of wifi_menu.sh options 2-5; needs
 NetworkManager/nmcli, the card says so if it's missing).
 Auto-undo: turning the radio off, disconnecting, or switching devices
 becomes a "pending change". The page checks in automatically on its
 next successful poll at least 5 s after the change; if no check-in
 arrives within CHANGE_UNDO_SECS (60 s) -- e.g. the change cut off the
 browser's own WiFi path -- wifimon puts things back (radio on + the
 previous profile, reconnect the device, or switch back). An "Undo now"
 button is on the pending banner. One pending change at a time. The
 pending change is also written to /run/wifimon/pending_change.json
 (tmpfs, no SD wear) before the action runs, so if wifimon restarts
 mid-change it undoes it on the next start rather than leaving the
 node cut off.
 Timer pause: any change made from the card pauses the no-connection
 shutdown timer (and auto-reconnect, which would otherwise fight the
 change) for CHANGE_GRACE_SECS (180 s). While paused the timer is
 cleared, so if the node is still offline afterwards it starts again
 from the full NO_CONN_SHUTDOWN_SECS. The low-voltage timer is never
 paused.
 Switching devices moves the watchdog to the new device at run time
 (INTERFACE becomes a live setting) and saves the choice to
 /etc/wifimon/state.json (0600, compare-before-write, written only on a
 switch). On start, a saved device that still exists overrides INTERFACE
 from the CONFIG block.
 The page now knows which interface the browser reached it through; the
 confirm dialog warns when a change may cut the browser off.
 Also: the status collector can be asked for an early slow refresh, so
 the card updates right after a change instead of up to 30 s later.
 Verified off-hardware: a fake nmcli (state machine) driven through the
 live HTTPS server -- radio off/on, disconnect, switch, auto-keep,
 auto-undo on timeout, Undo now, one-at-a-time, restart recovery,
 timer pause in the watchdog loop -- plus the page in jsdom. Not
 verified on a real Pi with two WiFi adapters.

v5.0 — Dashboard Stage 1 of 5 (merging wifimon + wifi_menu.sh into one
 dashboard service). The watchdog loop that used to be run() now runs
 in its own thread (_watchdog_loop); its decisions are unchanged from
 v4.8 -- same timers, same thresholds, same reconnect order, same
 shutdown path and shutdown_state.json -- it only publishes its state
 (_wd) for the dashboard, and each pass is wrapped so one unexpected
 error is logged instead of silently ending the watchdog. If the web
 server can't start (port taken, TLS failure), the watchdog keeps
 running without it.
 New: a second thread (_collector_loop) gathers WiFi details for the
 page from cheap sources -- /sys, /proc/net/wireless, iw, nmcli, ip,
 vcgencmd -- on two speeds (fast every 5 s: signal, counters, voltage;
 slow every 30 s: IP, DNS, security, country, power save). The page
 only ever reads that cached snapshot, so polling the page never runs
 nmcli. Nothing is written to the SD card.
 New: HTTPS on port 8991 with a per-node self-signed certificate made
 by openssl on first start (/etc/wifimon/tls, key 0600, EC P-256,
 10 years). If openssl is missing it falls back to plain HTTP and says
 so loudly (log + red badge on the page).
 New: root-password login (PAM first, /etc/shadow + libcrypt fallback,
 same approach as the rest of the suite), independent of the other
 suite tools: own cookie (wifimon_session), own in-memory session store
 (12 h, sliding, refreshed Set-Cookie on every authenticated response),
 per-IP lockout with exponential backoff after 5 failed tries, CSRF
 check on every POST (X-Requested-With + JSON Content-Type + Origin
 must match Host), security headers (CSP, X-Frame-Options, nosniff,
 no-referrer), 16 KB body cap, 16-connection cap.
 New cards: Status (network name, signal meter, IP, internet check,
 plus a "More details" panel: Connection, Signal, Network, Pi health,
 Watchdog), Watchdog (live countdowns, thresholds, voltage/throttle
 flags), Service (version, uptime, encryption, restart, log out).
 Restart runs through a detached systemd-run unit (suite standard for
 anything that restarts its own process) and needs confirm:true.
 --install now also creates the certificate and prints the dashboard
 address, and warns if root has no password (login would fail).
 Verified off-hardware only: parsers against sample iw / nmcli /
 /proc / vcgencmd output, a live in-process HTTPS server (login,
 lockout, CSRF, headers, sessions, status JSON), and the page script
 in jsdom. Not verified on a real Pi: real iw/nmcli output on the
 Zero 2W, PAM login with the real root password, the self-restart.

v4.8 — Security audit fixes. (1) save_wifi_networks() and
 _ensure_config() now write wifimon.conf (plaintext WiFi PSKs) via a
 shared _write_config_atomic() helper: os.open(..., 0o600) + tmp-file
 + os.replace(), instead of plain open() followed by a separate
 os.chmod(). This closes two gaps: a brief window where the file
 existed with default-umask permissions before the chmod landed, and
 the lack of crash-safety (a mid-write interruption -- this daemon
 watchdog-reboots the node on its own -- could previously truncate
 the config and lose every saved network). Matches the pattern
 _write_shutdown_state() already used. (2) _connect_wpa_cli() now
 escapes embedded \" and \\ in SSID/PSK values via _wpa_cli_quote()
 before wrapping them in wpa_cli's quoted-string syntax -- a raw "
 in an SSID (broadcastable by anyone nearby) could previously break
 wpa_cli's own parsing of the set_network command. Still never
 touches a shell (subprocess is always called with an argv list), so
 this was never OS command injection, just unescaped input for
 wpa_cli's own quoting. (3) run() now logs a warning if not running
 as root, matching the check install_service()/uninstall_service()/
 run_wifi_setup() already had. Not fixed, documented as accepted
 risk: nmcli/wpa_cli both put the PSK on their own subprocess
 command line (visible via ps/proc to another *local* user for that
 call's duration) -- avoiding this needs NetworkManager D-Bus or the
 wpa_supplicant control socket instead of these CLIs, a materially
 bigger change than this fix warranted.

v4.7 — Before triggering a shutdown, wifimon now writes a small JSON
 state file to /run/wifimon/shutdown_state.json (active/reason/trigger/
 since). This is written first thing inside do_shutdown(), well before
 the actual poweroff, so asl_dvs_dashboard and sysmon — which already
 poll their own /api/status every few seconds — have time to pick it
 up and show a persistent "wifimon is shutting this node down" popup
 before the node goes dark. /run is tmpfs and is wiped on every real
 reboot, so the flag self-clears; run() also clears it defensively on
 startup in case wifimon was restarted without a full reboot (e.g.
 after a crash) so a stale flag can't get stuck showing forever.

v4.6 — Fixed the shebang: it was `# -*- coding: utf-8 -*-` on line 1
 and `#!/usr/bin/env python3` commented out on line 2, so running the
 file directly (./wifimon.py) couldn't find an interpreter — it only
 ever worked when invoked as `python3 wifimon.py`. The shebang is now
 the literal, uncommented first line; the coding declaration moved to
 line 2, which PEP 263 also allows. No other change.

v4.5 — Line-ending normalization only. No behavior change. Lines 252-412
 (the WiFi-setup-wizard block: _prompt_manual_networks through
 run_wifi_setup) had plain LF endings while the rest of the file used
 CRLF — evidently pasted in from a different editor/source at some
 point without normalizing. Whole file is now LF throughout, matching
 the rest of the ASL-DVS-M17 suite (asl_dvs_m17_44helper, instmon).
 Verified: every line's content is byte-identical to v4.4 once both
 are normalized for comparison — only line-ending bytes changed.

v4.3 — Added /etc/wifimon/wifimon.conf with a [network_N] section per
 known WiFi network (ssid/psk/priority). While the connection is down,
 wifimon now aggressively retries connecting — the network that was
 just lost first, then the configured networks in priority order —
 using nmcli if present, falling back to wpa_cli. This runs alongside
 the existing shutdown countdown, not instead of it: NO_CONN_SHUTDOWN_SECS
 still fires on schedule no matter how many reconnect attempts happened.
 If wifimon.conf has no networks configured, this is a no-op and
 behavior is unchanged from v4.2.

v4.4 — --install now prompts for WiFi setup on an interactive terminal
 if no networks are configured yet: enter one manually, or import
 networks already saved on the system (nmcli connection profiles or
 wpa_supplicant.conf). Skipped automatically for non-interactive
 installs, and never re-prompts if wifimon.conf already has networks
 in it. The same menu is also available standalone via --setup-wifi.

Usage:
 sudo python3 wifimon.py --install      Install as systemd service & start
 sudo python3 wifimon.py --uninstall    Stop & remove systemd service
 sudo python3 wifimon.py --setup-wifi   Add/import WiFi networks
 python3 wifimon.py                     Run watchdog + dashboard in foreground

Dashboard:  http://<node>.local:8991  (log in with the root password)
"""
```
