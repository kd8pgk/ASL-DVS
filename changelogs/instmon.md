# instmon changelog

Current file: `instmon_v2_134_3_20261230.py`.

## 2.134.3 (2026-12-30)

**Update keeps the versions that DMR_1701_Gateway can roll back to.** Update on a library card deletes the older copies. DMR_1701_Gateway 0.37.0 writes down which of its versions it needs for **Roll back**; those stay now. An older gateway writes no such list, and nothing changes for it or for any other tool.

- Tests: `ci/test_instmon_gateway.py`.

## 2.134.2 (2026-12-29)

**An install no longer starts services you turned off.** After an update of instmon, Asterisk, USRP2M17, SvxLink and the DM-1701 hotspot came on although they had not been running.

- **The cause:** an install pauses the other services and starts them again. When one of them could not be started, instmon kept the whole list, and the pause counted as still on. The next install, or a restart of instmon, then started everything on that old list again.
- **Only what really failed stays on the list.** **Restore** on the System tab tries those again. The next install begins with a new list, so it starts only what was running just before it.
- **A service that is not installed any more, or is masked, comes off the list.** It no longer counts as a failure and no longer asks for a reboot. This is what a Full Update before 2.134.1 left behind when it uninstalled DMR_1701_Gateway.
- When instmon restarts, a failed service that is turned off (disabled) is not started.
- A disk-image job that could not start a service again no longer blocks the next install.
- Tests: `ci/test_instmon_quiet.py`.
- Not yet tried on a real node.

## 2.134.1 (2026-12-29)

**Full Update no longer takes the hotspot away.** After a Full Update that had a newer DMR_1701_Gateway, its networks said "Not installed yet" and the hotspot had to be built again.

- **The cause:** Full Update runs a tool's own uninstall before it installs the new version. The gateway's uninstall also removes the hotspot programs it built, their services and its working folder.
- **DMR_1701_Gateway is now installed over the old version,** as its own Updates card does. The programs, their services, the user ID list and the service switches stay. The other tools are updated as before.
- A new version that fails is still put back, and a gateway you stopped is still left stopped.
- **Uninstall** on the gateway's own card still removes everything it built.
- An older Install Monitor still uninstalls the gateway in a Full Update, so update Install Monitor before the next gateway version.
- Tests: `ci/test_ci.py` (the steps Full Update runs) and new `ci/test_instmon_gateway.py` (a real install over an installed gateway keeps its programs, and an uninstall does not).
- Not yet tried on a real node.

## 2.134.0 (2026-12-29)

**Faster replies.** Every request the page makes on an open connection was answered about 44 ms late.

- **The cause:** a reply goes out in two pieces, the headers and then the content. The system held the second piece back until the browser had confirmed the first, which takes about 44 ms. The server now sends both at once (`disable_nagle_algorithm`), as Node Talker, Node Recorder and Node Monitor already do.
- Tests: `ci/test_servers.py` now fails for any tool whose replies all wait on an open connection.
- Not yet tried on a real node.

## 2.133.0 (2026-12-27)

DMR_1701_Gateway is one of the tools. This is a release: a new component.

- **DMR_1701_Gateway** (`dmrgate_v*.py`, port 8988, https) has its row, its library folder, GitHub updates, Full Update (only where it is installed), the home folder scan, the USB import and the suite log, like the other tools.
- On the **Available, not installed** card it has its own **Install** and says it needs a Baofeng DM-1701 with RadioFoundry firmware on USB. It has no tick box, so **Select all** and **Install selected** never put it on a node; the server refuses it there too.
- The suite log also reads the hotspot's two services, `mmdvmhost` and `dmrgateway`.

## 2.132.0 (2026-12-27)

A Reset for a failed install, and the first-run questions in a box on the page. This is a release: a new action and page logic.

- **Reset** on the **Available, not installed** card, next to Install. It shows when the last install of that tool failed, or when its service is left without its program. It asks first, then runs the tool's own uninstall from the library file. The tool's settings and the library copies are kept.
- It refuses when the tool is installed, running or being installed, and while Node Recorder is recording.
- A failed install is remembered until instmon restarts; after that only a service left without its program shows Reset.
- **First-run setup** (running an installer from the Scripts library) asks for the callsign and the node number together in one box. Cancel stops the run. It used the browser's own questions, which Node Controller Desktop does not have, so nothing ran there.
- A question opened right after another one closed could be answered "Cancel" by the one before it. Fixed.
- Tests: new `ci/test_text_boxes.py` and `ci/test_install_reset.py`.

## 2.131.0 (2026-12-26)

Node Talker Mobile: Check GitHub shows the download, and always finds the newest app. This is a release.

- **Check GitHub on the Node Talker Mobile card** looks for a newer app and, when there is one, downloads it to the library, as before. The card now says so: CHECKING GITHUB, then GETTING with the version, a progress bar, the amount, the speed and the time left. After 20 s without data it says the download may have stalled.
- **A popup at the end** says that the version is in the library, that it was already the newest, or why it was not downloaded.
- While a download runs, **Download APK** still gives the version already in the library.
- **It could miss a new app:** only GitHub's 15 newest releases were read, and all the apps share that list. It now goes on to older pages (150 releases at most) until it finds a Node Talker Mobile release.
- No Full Update is needed, and nothing on the node stops.
- Tests: 5 more in `ci/test_instmon_downloads.py`.

## 2.130.0 (2026-12-25)

Full quieting before every install, and Update checks GitHub first. This is a release: 44helper would not install on a Pi Zero 2 W that was short of memory.

- **Full quieting** runs before Install, Reinstall, Install selected (before each tool), Full Update (before each tool) and an `install_all` script run from the Scripts library. It stops every running service the node can do without: Asterisk, the bridges, Allmon3, the web tools, WifiMon, web servers, cron, printing and any other. It then clears the memory (instmon's own spare memory and the file cache) and logs the free memory before and after. Swap is never touched.
- **What stays up:** instmon, SSH, the network and DNS, VPNs and tunnels, the firewall and fail2ban, time sync, a hardware watchdog, fan and UPS services, disks, containers, a package manager at work, and the desktop or remote desktop you may be using.
- **The node is off the air until the install ends**, and links drop. The question before an install says so.
- **Everything that was running starts again by itself**, also when the install fails, the file does not pass its check, or instmon or the node restarts in the middle. What you had stopped stays stopped. The list is written to disk before the first service stops.
- **A large new tool is restarted once before the rest comes back.** 44helper holds about 100 MB right after its first start and about 35 MB when it starts from its compiled copy.
- The free memory with everything running again is logged, with a warning when less than 40 MB is left.
- The watch over a newly installed tool begins once everything is running again.
- A service that will not stop is logged and does not block the install.
- A **Quiet System** you started yourself stays on after the install. The button itself works as before (web tools only).
- **Install without quiet** is gone. Restore is refused while an install runs. Two installs take turns.
- **A download is checked later when memory is short:** the syntax check of a large tool needs more memory than a busy small node has, so it then runs at install time, after full quieting and before anything is changed. The download is still compared with GitHub's own checksum.
- **Update** in the Tools tab checks GitHub first when the last check is more than 10 minutes old, then goes on with the result. It waits for a check that is already running. If the check fails, nothing is updated and the message says why.
- Services get 90 seconds to start again (was 30) before they count as failed.

## 2.129.0 (2026-12-24)

Installs say when they stop moving. This is a release: new page logic.

- A tool card's progress bar shows the seconds since its download or install began.
- After 20 s with no new data or output it adds "No data for N s. It may have stalled." Nothing is stopped.
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 2.128.0 (2026-12-22)

Install asks for a quiet first. Large tools such as 44helper could fail or stall on a Pi Zero 2 W that was short of memory. This is a release.

- **Install, Reinstall and Install selected** ask: **Quiet, then install**, **Install without quiet** or **Cancel**. The quiet is the System tab's **Quiet**: the web tools pause and Asterisk, the radio, the bridges, SSH and WifiMon stay up.
- **The paused tools start again by themselves** when the install ends, also when it fails or the file does not pass its check. If the quiet itself fails, nothing is installed.
- **A quiet you started yourself stays on** until you press Restore, and the question is then only Install or Cancel.
- The 30-minute automatic restore waits while an install is running.
- **The check of a Python file runs in its own short process.** Checking 44helper used to take instmon from about 24 MB to 111 MB of memory, and the page stood still meanwhile; now instmon stays at 24 MB. If the node runs out of memory, the message says so and suggests a quiet.
- Popups stay inside the window and scroll when they are too tall.

## 2.127.0 (2026-12-16)

Last Heard is a managed tool. This is a release: new component.

- **Last Heard card:** Install, Uninstall, Start and Stop for `lastheard.service` (https, port 8992).
- **Library:** its own `lastheard` folder, upload and USB import entries (`.py`), home-folder scan for `lastheard*.py`.
- **Updates:** GitHub updates and a Full Update step (after Pi-Piper TTS, before Node Controller).
- **Logs and purge:** its unit in the suite log; its `lastheard_session` cookie in the Full Update purge.
- `DATE_STR` now matches the release date (it still said 2026-11-16).

## 2.126.0 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Logs:**
  - **Log dock:** **Download** saves the whole `instmon.service` journal (the in-memory lines when there is none); **Copy last 200** (was Copy Log).
  - **Service log pop-up:** **Download** saves that service's whole journal; **Copy last 200**; the pop-up now shows the last 200 lines (was 120).
  - **Disk-image cards:** **Download Log** saves the job's console and its unit's journal; **Copy last 200** (was Copy Log).
  - Every copy starts with a header line (tool, version, node, time). New route `GET /api/log/download[?service=…|?which=diskimg]` (login required). The Suite Log viewer is unchanged (it already has both).
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 2.125.0 (2026-12-11)

Safe saves. This is a release: one file is now saved the same way as the rest.

- **GitHub version cache saved safely.** The cache of versions read from GitHub (`_GH_VERSION_PATH`, under `/var/lib/asl_dvs/instmon`) is now written with the shared `atomic_write` instead of a fixed `.tmp` name, and its own folder is created if missing (it used to create the config folder). Still 0644; what it holds is unchanged.

## 2.124.0 (2026-12-11)

Files reorganized (phase 3). This is a release: where instmon keeps its preferences changed.

- **Preferences in one file.** The update channel, the Pi Zero 2 W build choice, Skip manuals, the daily GitHub check, the disk-image schedule and the library locks are now kept in `/etc/asl_dvs/instmon.conf` (`[instmon]`, 0644; plain values for the first three, JSON for the rest; shared `ini_update`). The old `instmon_channel.json`, `instmon_build.json`, `instmon_skip_manuals.json`, `instmon_autocheck.json`, `instmon_diskimg_schedule.json` and `instmon_locks.json` are still written beside it, so an older instmon (after a switch back to Stable) keeps the same choices; when one of them is newer than `instmon.conf` (an older version changed it), that one is read.
- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/instmon.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- Uses the ports registry (shared `tool_ports`): each tool's port on the status page, its Go button, the post-update health checks and Node Recorder's busy check follow the registry, with the fixed numbers when a tool has no entry.

## 2.123.0 (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Working data moved out of `/etc/asl_dvs/` to `/var/lib/asl_dvs/instmon/`:** the library (`instmon_library` is now `library/`: apps, manuals, snapshots), `instmon_partial/`, `instmon_versions.json`, `instmon_fetched.json`, `instmon_manuals_fetched` and `instmon_app_fetched`. Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. A file an older version writes again at the old path is moved back at the next start. Settings and choices stay in `/etc/asl_dvs/` (channel, build, locks, stopped services, deleted manuals, schedules), and so do the full-update and disk-image job files, which a running job from the version before may still write. `INSTMON_STATE_DIR` sets the new folder; with only `INSTMON_CONFIG_DIR` set (the tests), nothing moves.

## 2.122.0 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Manual and app bookkeeping is written atomically** with the shared `atomic_write`: `instmon_manuals_deleted.json`, `instmon_manuals_fetched` and `instmon_app_fetched`. The first used a fixed temporary name and no sync; the other two were written in place.

## 2.121.0 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. Same behaviour as before; it is now the shared copy.
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.
- Shared code: instmon now carries `atomic_write` from `shared/confio.py` (used by the launcher write).

## 2.120.0 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc` and `_pyc_for` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 2.119.0 (2026-11-23)

Faster page. This is a release: replies carry a new header and the page logic changed.

- **A busy node is not a slow network.** Every GET reply carries `X-Work-Ms`, the server's own time. The page adds up the server time of the calls a poll made and subtracts it before the slow-link logic judges the link.
- Shared code: `etag_of`, `etag_match` and `with_work_ms` are copied from `shared/confio.py`; the tags and the 304 answers are unchanged.
- Nothing else changes.

## 2.118.0 (2026-11-22)

The Go buttons on the Tools tab open each tool the way it is really served. This is a release: the status reply's `scheme` now comes from a check of the running port.

- **Probe.** For a tool that is running, instmon tries a TLS handshake on its port (127.0.0.1). A handshake that works means `https`; anything else means `http`. The answer is kept for 15 seconds.
- **Why.** The fixed table said `http` for the Dashboard, so its button opened plain http. The Pi Zero 2 W Dashboard serves TLS, the full build does not, and any tool can have HTTPS switched off in its own Setup. The button now follows what is true on this node.
- **Not running.** A tool that is stopped keeps the table value (the button is disabled anyway).
- Nothing else changes.

## 2.117.0 (2026-11-22)

The **Allmon3** quick link is replaced by **Node Mon**, and links to tools that serve TLS open **https**. This is a release: the address a link opens changed.

- **Quick Links:** the first button is **Node Mon** (`https://<host>:7777/`) in place of Allmon3. Cockpit opens `https://<host>:9090/`.
- **Tools tab:** the Go button for SysMon, Node Talker, Node Recorder and Node Monitor opens https. The Dashboard and the tools without TLS stay on http.
- Nothing else changes.

## 2.116.0 (2026-11-22)

Slow-link release (dialup and similar). This is a release: downloads resume after a drop or restart, version checks read less and keep their results, and manuals download while the components install.

- **Resume on disk.** A download in progress is written to a partial file in the config folder (`instmon_partial`). After a dropped connection, or after instmon restarts, it resumes where it stopped (a Range request, with If-Range so a changed file starts again). The partial is removed when the file is saved, and any left unused for 7 days are deleted.
- **One connection.** The updater keeps one HTTPS connection open and reuses it for the files that follow. Redirects are still followed.
- **Versions.** Each file's version is kept on disk by its content ID (`instmon_versions.json`), so an unchanged file costs nothing on the next check or after a restart. A file with no version line in its first 64 KB is reported as such; instmon no longer downloads the whole file to look for one.
- **Check time.** The check's total limit grows with the number of files (2 minutes each, up to 2 hours). Each chunk counts as progress, so a slow but moving download is not cut off.
- **Full Update.** Every component is still downloaded and checked before anything is installed. The manuals now download in the background while the components install, and Full Update waits for them before it finishes.
- **Bars.** Once the speed has been steady for a few seconds, a download bar shows the time left.
- **Retries.** Each try gets its own time budget, so a retry after a drop is not cut short by the time the first try used.
- Nothing else changes.

## 2.115.0 (2026-11-21)

Progress bars and a Skip manuals option. This is a release: the Tools tab shows each component's download and install, and Full Update can leave the manuals alone.

- **Download bar.** Under each component on the Tools tab, a bar fills while a library file for that component downloads from GitHub (Update, Check GitHub's missing-file downloads, and Full Update). It shows the size, the total when GitHub gives one, and the speed (the average of the last few seconds). When GitHub gives no size, the bar moves without a fill and shows the bytes received.
- **Install bar.** While a tool installs (Install, and Full Update's install step), the bar moves without a fill and reads "Installing:" with the latest line the install printed, cut to 120 characters and shown as plain text.
- **Failures.** A download or install that does not finish keeps its bar as "Not finished" with the reason for two minutes, then clears.
- **Skip manuals.** A checkbox under Check GitHub skips the manuals in Full Update, every time, until it is turned off. Check GitHub only lists the manuals and does not download them. The Manuals card's own Get from GitHub button still works, and the first-time manuals download still runs once on a new node.
- Nothing else changes.

## 2.114.0 (2026-11-21)

The Update button stays disabled while its download runs. This is a release: the card now renders its state from the server.

- **Downloading.** While a file for that card is downloading (or still being checked by the server), the button reads "Downloading…" and is disabled, so a second click cannot start another download. It comes back when the download ends, on the next refresh.
- **Why.** The button used to be enabled again as soon as the request returned, while the download was still running in the background.
- Nothing else changes.

## 2.113.0 (2026-11-21)

An Update button on each library card for the tools that come from GitHub. This is a release: the server has a new action (`gh_update_group`).

- **Where.** On the Tools tab, in each GitHub-backed component card (Dashboard, SysMon, wifimon, 44helper, Node Talker, Node Recorder, Pibrary, Terminal Monitor, Node Monitor, instmon, Config getter, Config putter, and Scripts, which also come from GitHub). The button sits on the right of the row that holds "Upload & stage". Configuration has no GitHub source and no button.
- **What it does.** It takes the newest file for that card on the channel the node is set to (Testing reads `main`, Stable reads the stable list), downloads it again even when the same version is already in the library, and saves it under its name. The old library copy of that file (the same tool and build) is deleted once the new copy is saved, so one copy remains. The same version with different content (for example a file a Full Update damaged) is replaced this way.
- **Safety.** The new file is checked before anything is replaced. A failed download leaves the library as it was. A locked copy is never deleted. The button is refused while a GitHub check is running, while a Full Update or a recording runs, or before the first check; it asks for confirmation first.
- **Refused on purpose.** When the library copy is newer than the file on the channel (for example a testing build on a node set to Stable), nothing is replaced. Use Get stable on the row to put an older stable file in the library.
- **Logs.** One line: which file was updated, and which old copy was deleted.

## 2.112.0 (2026-11-21)

Pi-Piper TTS is a managed tool.

- **Pi-Piper TTS card.** The Components list shows it with Install, Uninstall, Start and Stop like the other tools. It opens at `http://<node>:8765`.
- **Library and updates.** Its files (`piper_dashboard*.py`) have their own folder in the library, in the upload and import lists and in GitHub updates. A Full Update updates it after Node Monitor and before the Dashboard, SysMon and instmon.
- **Logs.** Its unit is part of the suite log.
- **Login cookie.** A Full Update also asks the browser to drop Pi-Piper's login cookie (`piper_session`), like the other tools'.
- Nothing else changes.

## 2.111.0 (2026-11-16)

Node Monitor (port 7777) is a managed tool.

- **Node Monitor card.** The Components list shows it with Install, Uninstall, Start and Stop like the other tools. It opens at `http://<node>:7777`.
- **Library and updates.** Its files (`nodemon*.py`) have their own folder in the library, in the upload and import lists and in GitHub updates. A Full Update updates it before the Dashboard, SysMon and instmon.
- **Logs.** Its unit is part of the suite log.
- **Login cookie.** A Full Update also asks the browser to drop Node Monitor's login cookie, like the other tools'.
- Nothing else changes.

## 2.110.0 (2026-11-13)

A Full Update now also asks each signed-in browser to drop the other tools' login cookies. This is a release: the server's replies changed.

- **What it does.** When a Full Update ends, instmon already signs everyone out. It now also remembers which browsers had a login at that moment. The first time one of those browsers is refused (its next status check), the reply carries instructions to delete the login cookies of Node Controller and SysMon (`asl_dvs_session`), 44helper, Pibrary, wifimon, Node Talker, Node Recorder, Node Talker for AMP and Terminal Monitor, so a cookie left over from a version that has just been replaced cannot get in the way of the next login. It happens once per browser, only after a Full Update (a login that simply ran out does not do it), and only for the next 6 hours.
- **Its limit.** A browser keeps cookies by host name, not by port, so instmon's reply reaches the other tools' cookies. But a page served over plain http cannot delete a cookie that was set as Secure or with the `__Host-` prefix (what Node Talker, Node Recorder, Terminal Monitor and wifimon use on https). Those stay until the tool's own page replaces them, or until instmon is served over https.
- **Nothing else changes.**

## 2.109.0 (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as the other tools will use). This is a release: the server's session rules changed.

- **Tier: strict.** A session ends after 2 hours without use and never lasts more than 12 hours in all. The cookie is renewed about once an hour while in use. A Full Update still holds every session until it ends (the idle time and the 12-hour cap stand still), and everyone is signed out when it finishes.
- **Any Log Out ends every session.** There is no separate "log out everywhere"; the one Log Out button signs out all browsers.
- **A root password change ends every session.** The page asks for the new password.
- **Safer cookie.** Only a hash of each session's key is kept in memory (at most 50 sessions); on an https page the cookie is unchanged in name (instmon is served over plain http).
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s; a login that works clears it. Many failures from the internet in 10 minutes also pause internet logins.
- **Nothing else changes.** Same password, same login request.

## 2.108.0 (2026-11-13)

The sign-in is held during a Full Update and ends when it finishes, and the login screen is the same as in the other tools with an eye button on the password field. This is a release: the server's session rules and the page script changed.

- **No sign-out while a Full Update runs.** A session that would have run out of time keeps working until the update is done, and a login during the update does not clear the others. Sessions that had already run out when the update started are dropped at that moment.
- **Everyone is signed out when it finishes.** The moment Full Update ends (finished, stopped or failed) every session is dropped, so the next page load asks for the password and then shows the result. The log notes it. Nothing else about the sign-in changes (12 hours, sliding).
- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line and the field label are gone, and the field says "Password". The style comes from one shared block of code; the ids the page script uses are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.

## 2.106.0 (2026-11-12)

The Slow link choice is shared with Node Controller. This is a release: the page script and the way the page is served changed.

- **The choice is kept in the cookie `asl_slow`** (`on` or `off`; no cookie means Auto), `Path=/`, `SameSite=Strict`, one year. Every tool on the node's address reads the same cookie, so setting Slow link in instmon sets it in Node Controller (pi02w, 9.3.113 and later) and the other way round. The page re-reads the cookie at each status poll, so a change made in another tab or tool takes effect without a reload.
- **The old setting moves once.** A browser that had `instmon_slowlink` in its local storage has it copied into the cookie, then removed. The `instmon_slow=1` cookie still is written (an older page reads it).
- **The light page** (no embedded fonts) is also sent when the cookie `asl_slow` is `on`, as before for `instmon_slow=1` and `Save-Data: on`.
- Tests: `ci/test_instmon_slowlink.py` (the shared cookie gives the light page, `off` and look-alike cookies do not, the page reads and writes the cookie).
- Works with any Node Controller: with an older one the cookie is simply not read.

## 2.105.0 (2026-11-12)

A GitHub link on the Home tab. This is a release: the page gained a link that was not there.

- **Quick Links has a second row with a GitHub button.** It opens the project's repository (`https://github.com/<owner>/<repo>`, taken from the same repo setting the GitHub check uses, so it follows a renamed repo) in a new tab, with `noopener noreferrer`. It looks like the other quick links. A repo setting that is not an `owner/repo` name falls back to `kd8pgk/ASL-DVS`.
- The first row is unchanged: Allmon3, DVSwitch, Cockpit, USRP2M17 and the Router button (still hidden until a gateway is found).
- A node with no internet still shows the button; the browser on the phone or PC opens the page, not the node.
- Tests: `ci/test_instmon_page.py` (two rows, the link and its attributes, the repo setting, odd values refused, same style as the other links).

## 2.104.0 (2026-11-12)

The Home tab has one components chart instead of two. This is a release: page JavaScript changed.

- **New Components card below GitHub Updates.** Every tool is one entry of two lines. Top line: the component name, the installed version, and the status on the right (CURRENT, UPDATE -> the newer version, SWITCH -> the other build's version, NOT INSTALLED, NOT ON GITHUB, ERROR, or NOT CHECKED before the first GitHub check). Second line: the file name on the left and whether it is running on the right. Hover the status for the plan's longer note.
- **The other two charts are gone.** The tools list in the Tools card and the Full Update plan table in the GitHub Updates card. The summary, updates and disk lines stay in the Tools card.
- New scripts and manuals in the plan are entries of the same chart (NEW or CHANGED, with the file name).
- A tool's entry still jumps to its card on the Tools tab; a tool that is not installed jumps to Available, not installed.
- The file name comes from the Full Update plan, so it is filled in after Check GitHub; before that it shows a dash.
- The Full Update button still reads the plan, not the chart. Nothing changed on the server.
- Tests: `ci/test_instmon_page.py` checks the one chart, its place and its two-line entries.

## 2.103.0 (2026-11-11)

Last of four steps that reorganize the page: a daily version check you can turn on, and two security and policy items. This is a release: Python and page behaviour changed.

- **Daily GitHub check (off unless you turn it on).** The GitHub card has a box: "Check GitHub once a day (versions only, nothing is downloaded)". When it is on, instmon checks GitHub once a day. Unlike Check GitHub, this check downloads nothing: no tools that are not installed and no manuals. It does not start while Full Update runs, and a check that could not start is tried again later. The setting is kept in `/etc/asl_dvs/instmon_autocheck.json`. New action: `gh_autocheck`.
- **Updates on Home.** After any check the Home tab says how many updates GitHub has ("3 update(s) on GitHub (checked ...)", marked) or that everything is up to date.
- **The login needs `X-Requested-With`.** A login request without the header is refused (403), like every other request that changes something. instmon's own page sends it; nothing else logs in to instmon. `ci/test_security.py` now holds instmon to the header (it was a known gap).
- **Error replies carry `message`.** Every error reply has a `message` key, as the repo's policy asks; the `error` key stays, so an older page still reads them. `ci/test_servers.py` now checks `message` for instmon.
- Tests: `ci/test_instmon_tools.py` adds the daily check (saved setting, once a day, only when on, not during Full Update, a refused start is tried again, nothing downloaded), the Home updates line, and the login and error replies over HTTP.

## 2.102.0 (2026-11-11)

Third of four steps that reorganize the page: four things you had to use SSH for. This is a release: Python and page behaviour changed.

- **Log on each tool's card.** An installed tool's card has a **Log** button. It opens the tool's last 120 journal lines in a window with Refresh, Copy and Close (Escape or a tap outside also closes it). New: `GET /api/journal?service=<tool>&lines=<10-200>`, only for the tools instmon manages.
- **Start at boot.** An installed tool's card has a **Start at boot** switch (`systemctl enable` / `disable`). It is not shown for instmon itself, or for a tool whose unit cannot be switched (for example a static one). If the change does not take, the switch goes back and the reason is shown. A tool that is stopped and not set to start at boot already counts as stopped by you, so Full Update leaves it stopped (2.99.0). New action: `set_boot`.
- **Free space on Home.** The Home tab shows the free space on the Pi's disk, and on the library's disk if that is a different one. It is marked as a warning under 10% or 500 MB.
- **Restore from backup.** The Backup card on the Files tab takes a ZIP made by Download Full Backup and puts library files back. It only adds the files this node is missing: a file already here is kept, even when the backup holds a different copy. Anything that is not a library file (a path outside a library folder, a folder inside one, a hidden file) is skipped, so a ZIP cannot write outside the library. Limits: the usual upload size (`INSTMON_MAX_UPLOAD_MB`), 2,000 files, and four times the upload size unpacked. Nothing is installed. New: `POST /api/backup/restore`.
- Tests: new `ci/test_instmon_tools.py` (boot state, enable and disable, a change that does not take, the journal limits, free space, restore with unsafe and existing files, a backup made here coming back, restore and journal over HTTP, the card controls).

## 2.101.0 (2026-11-11)

Second of four steps that reorganize the page: one rule for confirmations, and long help text behind a Help button. It is a release because the page script changed.

- **Uninstall asks first.** Pressing Uninstall on a tool's card asks "Uninstall <tool>?" and says the library copies are kept; Cancel sends nothing. Start and Stop still act at once, with no prompt. The banner above the Tools tab says so (it used to say Stop and Uninstall both act at once).
- **Help buttons.** The long explanations on Config putter, Import from USB Drive, Manuals and Quiet System are hidden until you press the card's Help button, as the Disk cards already did. Nothing in them changed.
- The About Full Update note no longer repeats the Quiet System text; it points to the System tab.
- The library's note points to the Tools tab for each tool's own versions.
- Nothing in the server changed.
- Tests: `ci/test_instmon_page.py` checks Uninstall asks, Start and Stop do not, and each long help text sits behind a Help button.

## 2.100.0 (2026-11-11)

First of four steps that reorganize the page. This one only moves things: every card does what it did. It is a release because the page script changed.

- **Five tabs instead of one long page.** The header has Home, Tools, Files, Disk and System. The page opens on the tab you used last.
  - **Home:** a line per tool (name, version, state) with a count of tools that are not running, Quick Links, and GitHub Updates (Check GitHub, Full Update, channel and build). Tapping a tool's line opens its card.
  - **Tools:** the component cards, the Available card and Node Talker Mobile.
  - **Files:** Config getter and Config putter together, Import from USB Drive, the Scripts and Configuration Library, Manuals and Backup & Export.
  - **Disk:** Disk Image & Clone with Full Format, Backup, Clone and Restore.
  - **System:** Quiet System and Restore (moved out of the GitHub card), System & Comms (restart, reboot, shutdown) and the Suite Log.
- **The log is docked at the bottom of every tab.** Closed, it is one line showing the newest entry; **Log** opens it over the lower part of the page and **Hide log** closes it. The page remembers which. Copy Log shows while it is open.
- Full Update's result banners stay above the tabs, so they show whichever tab is open.
- Lists on a hidden tab are not polled; they refresh when you open the tab.
- Nothing in the server's answers changed. An older page still works against this server and the other way round.
- Tests: new `ci/test_instmon_page.py` (each card is in its tab once, the log is docked outside the tabs, the status answer is unchanged).

## 2.99.0 (2026-11-10)

Third step of the "available but opt-in" plan: install several downloaded tools at once, and Full Update that leaves alone what you stopped. This is a release: Python and page behaviour changed.

- **Install selected.** The "Available, not installed" card has a tick box on every tool that is downloaded, and Select all, Clear and Install selected buttons. Install selected runs each ticked tool's own `--install`, one after another, in Full Update's order (the same code as the Install button, with the same checks: it must be in the library, support `--install`, pass a syntax check and be for this node's build). Everything is checked before the first install starts; one bad file refuses the request and nothing runs. A tool that turns out to be installed already is skipped. One failing install does not stop the rest, and the end says how many were installed. It stops if a recording starts, will not start while another Install selected or a disk-image job runs, and is blocked during a recording and during Full Update like the other install actions. Ticks survive the page's refresh.
- **Terminal Monitor is never part of "all".** It gives a root shell to anyone on the LAN who has the password. Select all leaves it unticked; you can tick it yourself. The page asks a second question for it, and the server refuses a request that names it unless that second confirmation (`root_shell_ok`) is sent.
- **Full Update leaves stopped what you stopped.** A tool counts as stopped by you when its service is not running and either you stopped it with Stop (the 2.93.0 marker) or it is disabled, unless Quiet System or a disk-image job paused it. Full Update still updates the file, but after installing it stops the service again (and disables it again if it was disabled) and does not start-check it. If the new file fails to install and the old one is put back, that one is stopped again too. A running tool is updated and checked as before. A service that merely crashed (enabled but not running) is treated as running and is started and checked. `--install` itself starts the service for a moment before it is stopped; the tools' own installers cannot be told not to.
- **Full Update refreshes the downloads of tools that are not installed.** After reading GitHub's list it downloads (never installs) the newest file for every tool that is not installed, with the same rules and limits as Check GitHub, then goes on. Its plan line for such a tool now says it is only downloaded. Full Update still never installs a tool that is not installed.
- The Available card has its own row layout (tick box, name, port, note, button) and the title line shows the release date.
- Compatible: a node on an older instmon is unaffected; the new server action is only used by this version's page.

Tests: stopped-by-you rules (running, marked, disabled, Quiet-held, crashed), Full Update on a running, marked, disabled, crashed and Quiet-held service, a failed update with rollback on a stopped service, a failed rollback still needing attention, the download step in Full Update and its failure, Install selected (confirmation, list checks, order, skipped installed tools, bad file refuses everything, other build, one failure, a crash, a recording stopping it, already running, disk-image job, locks), and the card (`ci/test_ci.py`). Checked in headless Chromium: Select all leaves Terminal Monitor unticked, ticks survive the refresh, the confirmation names the tools.

## 2.98.0 (2026-11-09)

The Manuals card downloads only manuals. This is a release: what is downloaded changed. It used to fetch every PDF in the `docs` folder (36 files, about 10 MB), including the code summaries, audits and review sheets. Now it fetches only the files named `ASL-DVS_*_Manual.pdf` or `ASL-DVS_*_Guide.pdf`: the User Manual, the 44helper Manual, the Node Talker Manual, the Full Build and Pi02w Install Manuals, and the Phone Dialplan Guide (6 files). `ASL-DVS_Idealized_Node_Configuration.pdf` and the `Node_Controller_*` summaries are no longer downloaded. A new manual that follows the same name pattern is picked up without a new instmon.

- PDFs already on a node stay in the Manuals card and can still be opened or deleted; nothing is removed. Uploading a PDF by hand is unchanged.
- Applies to the Manuals card, the first automatic download, Full Update and the installer's manuals step.
- Tests: `ci/test_instmon_downloads.py` is now 31 tests (the listing keeps the six manuals and drops the rest, checked against the real `docs` folder; local files still count).

## 2.97.0 (2026-11-09)

A slow, unsteady line no longer ends the GitHub check. This is a release: download behaviour changed. It follows a log from a real node where Check GitHub read 10 of 16 files in about 3 minutes (a file took anywhere from 1 s to over 60 s) and then failed with "GitHub did not answer within 15s".

- **Longer waits that grow.** The wait for GitHub to answer is 30 s on the first try, 60 s on the second and 90 s on the third (was 15 s each; `INSTMON_GITHUB_TIMEOUT_SEC` sets the first, up to 120 s).
- **One stuck file does not end the check.** A file that times out on every try is skipped ("left for the next check"), counted in the skipped total, and the check goes on. The versions already read are remembered, so pressing Check GitHub again only asks for what is missing. The check stops when 3 files in a row stall, at once when the node is offline ("cannot reach GitHub"), or when GitHub's hourly limit is hit.
- **The check's time limit follows progress.** It used to stop 4 minutes after it started whatever happened. Now it stops after 4 minutes with no file finished, and in any case after 1 hour (`INSTMON_GH_CHECK_MAX_SEC`).
- **Smaller version peek.** The version line is within the first 1 KB of every tool, so the peek asks for 4 KB (was 16 KB). If a file has no version in those 4 KB it asks for 64 KB, then the whole file, so an odd file is still read correctly.
- The title line date showed `2026-11-02`; it now shows the release date.
- Tests: `ci/test_instmon_downloads.py` is now 28 tests (timeouts grow, stalled files skipped, three in a row stop, success resets the count, offline stops at once, the time limit waits while files keep arriving, a version far down a file is found).

## 2.96.0 (2026-11-09)

Downloads from GitHub on dial-up speeds and worse. This is a release: download behaviour changed. Measured against GitHub: `instmon_v2_94_0_20261109.py` is 720,245 bytes; it now crosses the line as 192,962 bytes (73% less) and decodes to the same bytes (same git blob id). Reading a file's version used to download the whole file (up to 1.6 MB); it now reads the first 16 KB.

- **Downloads ask for gzip.** Every GitHub request sends `Accept-Encoding: gzip` and the reply is unpacked on the node. The tool scripts shrink to about a quarter on the wire. This is the "zip" saving without changing what is stored in the repo: GitHub does the packing. The checks are unchanged: the unpacked bytes must still match GitHub's git blob id (tools) or checksum (app), and the unpacked size is held to the same limit as before, so a small download that unpacks to something huge is refused.
- **Resume still works.** A dropped download continues from the byte it reached (the position is counted in the packed stream). If the server answers a resume in a different encoding, or the pieces do not join into a valid gzip stream, that one file starts over once instead of failing.
- **Checking for updates reads 16 KB per file, not the whole file.** The version line is at the top of every tool, so Check GitHub, the stable list and Full Update ask for the first 16 KB (`Range`) instead of the full file. If the first 16 KB cannot be read as text or a file is small enough to arrive whole, it is checked against GitHub's blob id as before. The full file is still downloaded, and checked, when it is installed or fetched.
- **No fixed 30-minute cap for a file that is moving.** The cap for one file now grows with its size (assuming at least 300 bytes a second), up to 4 hours (`INSTMON_GITHUB_MAX_DOWNLOAD_SLOW_SEC`). A download is abandoned when, after 2 minutes, it runs under 300 bytes a second (`INSTMON_GITHUB_MIN_BPS`), and the message says the connection is too slow.
- **instmon notices a slow line.** It keeps the speed of recent GitHub transfers. Under 30 KB/s (`INSTMON_GITHUB_SLOW_KBPS`) the link counts as slow; `INSTMON_SLOW_LINK=on` or `off` overrides it. On a slow link Check GitHub fetches at most 2 tools that are not installed (`INSTMON_SLOW_FETCH_MISSING_MAX`; was 8), the first automatic download of the manuals stops and leaves the rest for the Get from GitHub button, and the automatic first download of Node Talker Mobile waits for its Check button. Buttons you press still download everything.
- Tests: `ci/test_instmon_downloads.py` (21 tests: gzip decode, unknown encoding, size limit, damaged and truncated streams, resume, restart after a bad resume, header peek, every tool's version inside the first 16 KB, slow-line rules). `ci/test_ci.py` mock accepts the new `head` argument.
- Not changed: the page and its API (see 2.95.0). Manuals (PDF) and the app (APK) are already compressed; zipping them saves about 16% and nothing, so they are still downloaded as they are.

## 2.95.0 (2026-11-09)

Dial-up speeds and worse. This is a release: server and page behaviour changed. Measured on an empty node with Chromium throttled to a 56k modem (7,000 B/s down, 150 ms): the page loads in 11.6 s instead of 36 s, and an idle page uses about 430 B/s (6% of the link) instead of 4,360 B/s (62 to 87% of it). On a 9.6 kbps link with 400 ms latency it uses about 180 B/s.

- **Replies are compressed.** The page and every JSON reply of 600 bytes or more are sent gzip-compressed when the browser accepts it. The page goes from 250 KB to 80 KB; the status reply from 20 KB to 2.4 KB.
- **Unchanged replies cost almost nothing.** GET replies carry an ETag and the browser asks "has it changed?" (`If-None-Match`); if not, the server answers 304 with no body. `/api/status` is 20 KB every 5 seconds and rarely changes, so most polls now cost a few hundred bytes. GET replies without their own cache rule now say `Cache-Control: private, no-cache`; the ones that already said `no-store` are unchanged. A request without a login still gets 401, never 304.
- **One connection for many polls.** The server speaks HTTP/1.1 keep-alive for GET, so the poll timers no longer open a new connection every time (a round trip each on a slow line). Any reply to a POST, and any reply with no length, still closes the connection, so uploads, downloads and streams behave as before.
- **Polls never pile up.** Each poller skips its turn while its last request is still on the way, where before only the log poll did.
- **The page slows itself down on a slow line.** It times the status poll; when that takes longer than about 0.4 s it polls less often (up to 8 times slower; status every 40 s at the slowest), and it goes back to normal when the line recovers. A page nobody has touched for two minutes polls half as often again while the line is slow. New **Slow link** buttons next to the theme switch: **Auto** (the above), **On** (always slow, at least 6 times slower) and **Off** (always normal); the choice is kept in the browser.
- **Slow link: On also gives a lighter page.** It sets a cookie so the next page load leaves out the embedded fonts (55 KB instead of 80 KB compressed; text uses the system font). A browser that sends `Save-Data: on` gets the same light page.
- **Less asked for when nobody looks.** The drives, backups and Suite Log polls skip their turn while their card is closed or off the page (the first poll after loading still runs; a card shows fresh data within one poll of being opened). The disk image job poll runs every 8 s instead of 2 s while no job runs and its card is closed, and every 2 s as before when a job is running or the card is open. The log poll backs off to every 6 s after 12 s with no new lines and is back at 2 s at the first new line. The status poll skips redrawing the cards when the reply is unchanged. The four disk image command previews are no longer re-requested on every drives poll (75 requests in 90 s) but only when their form changes, or after a minute.
- **Suite Log viewer** (`/suitelog`): its 3-second refresh no longer starts a new request while the last one is still running.
- **Not changed here:** what instmon downloads from GitHub (manuals, apps, missing tools), which can still take a long time on a slow node connection; the 30-minute cap and 15-second idle timeout of those downloads are as before.

Tests: `ci/test_instmon_slowlink.py` (gzip with and without `Accept-Encoding`, `q=0` and small replies, ETag and 304 in every form including `*` and the weak or strong spelling, 401 never 304, `no-store` kept, keep-alive reused for GET and closed for POST and for a reply without a length, the light page and that it differs only by the fonts, and that every poller uses the shared helper).

## 2.94.0 (2026-11-09)

Second step of the "available but opt-in" plan. This is a release: Python and page behaviour changed.

- **Tools that are not installed are downloaded, not installed.** When a Check GitHub finishes, instmon downloads the newest file for every tool in the component list that is not installed on this node (Terminal Monitor, Node Talker, Node Recorder, Pibrary and so on), into that tool's library folder. It uses the same download as the per-file Update button: the file must match GitHub's list (blob), be text with the right `#!` line, have a version, support `--install` and pass a syntax check. Nothing is installed, enabled or started, and no service is touched.
- **By channel and build.** Stable fetches from the stable list; Testing from the chosen branch (`main` unless `INSTMON_GITHUB_BRANCH` is set). On a Pi Zero 2 W only the build you chose (full or fork) is fetched for SysMon and the Dashboard. Each fetched file is recorded in `/etc/asl_dvs/instmon_fetched.json` with its channel, branch, build and version.
- **Switching channel re-fetches.** Moving from Testing to Stable downloads the stable build even if it is older than the testing copy instmon fetched earlier, and the testing copy is removed.
- **What is cleaned up, and what never is.** A newer download removes only the older copies instmon itself fetched for the same tool and build. Files you uploaded or edited, locked files, and a copy identical to the installed file are never removed.
- **Limits.** At most 8 downloads per check (`INSTMON_FETCH_MISSING_MAX`, 0 turns it off), none while a recording runs, installed tools are left to the normal Update button, and instmon itself is not fetched this way. Scripts, configuration, Config getter and Config putter are not included.
- **New card: "Available, not installed".** It lists each tool that is not installed, with the version downloaded and an Install button (the existing Install, with its confirmation), or why there is nothing yet ("Press Check GitHub", "No stable build on GitHub yet"). It names the channel and build it fetched for.
- Compatible: an older instmon ignores the new record file, and a node that never presses Check GitHub behaves as before.

Tests: the download for a missing tool (and that nothing is run), installed tools skipped, other-build files skipped, the recording and cap limits, a refused download not stopping the next one, replacing only its own older copies, locked and installed-identical copies kept, the channel switch, your own newer file kept, damaged record file, the check calling the fetch and surviving a failure, and the card (`ci/test_ci.py`).

## 2.93.0 (2026-11-09)

First step of the "available but opt-in" plan (download-only for missing tools, an install-everything action and safer Full Updates follow in later releases). This is a release: Python and page JavaScript behaviour changed.

- **Terminal Monitor (termon) is a component.** It has a card (port 7878, HTTPS), a library group, an upload category, a place in Full Update (updated only when it is already installed, as for every tool) and a Suite Log unit entry (`termon`, `termon-helper`). It installs and uninstalls through its own `--install` and `--uninstall`, which instmon already detects. Go opens it over `https`; the Go button now takes the scheme from the card (`data-scheme`), and every other card stays on `http`.
- **Stopped by you is remembered.** Stop (and a stop that really took) writes the service to `/etc/asl_dvs/instmon_user_stopped.json`; Start, a finished install and a finished uninstall remove it. A card whose service is stopped and marked says "stopped by you". Quiet System stops are never marked: Quiet keeps its own record and restore. Nothing reads the marker yet; Full Update will in a later release.
- **Compatible with older tools and files.** The marker file is new and optional; an older instmon ignores it. A node without Terminal Monitor shows the new card as not installed.

Tests: the registry entry and its place in every table, file recognition by name and content, the marker file (damaged files read as empty), Start and Stop writing and clearing it, Quiet stops not marking, install and uninstall clearing it, the card text and the Go scheme (`ci/test_ci.py`).

## 2.92.0 (2026-11-08)

- **The suite log keeps its version.** The shared suite-log redactor (`suitelog_redact` in `shared/confio.py`) masked any value that looked like an IPv4 address. A four-part version such as `0.10.24.1` looks like one, so the `v` field of each row was written as `ip:xxxx`. The `v` value is now left alone; every other IP address is still masked. Same change as Node Talker 0.10.25.
- Only the shared suite-log copy changes; nothing else in instmon moves. This is a release, not a cosmetic build.

## 2.91.1 (2026-11-05)

- **A busy suite-log lock no longer holds a write up.** The shared `suitelog_append` waited on the suite-log file lock for as long as another process kept it. It now tries for up to half a second and, if the lock is still held, writes the row without it and skips rotating that time. No row is lost and nothing waits. Same change as Node Talker 0.10.17, which was held up by it.
- Only the shared suite-log copy changes; nothing else in instmon moves. This is a release, not a cosmetic build.

## 2.91.0 (2026-11-05)

- **Suite log holds its lock for the whole write.** The shared `suitelog_append` (in `shared/confio.py`) wrote a row without the lock and checked the segment size after, so concurrent writers could push a segment past its limit before it was rotated. The lock is now held across the write and the rotation. This fixes an intermittent failure of the suite-log test in `ci/test_ci.py`.
- Only the shared suite-log copy changes; nothing else in instmon moves. This is a release, not a cosmetic build.

Current file: `instmon_v2_110_0_20261113.py`. Newest entries first.

## 2.90.0 (2026-11-04)

**Testing only.** Fixes the page flickering between the login screen and the main page.

- **Fix: the page no longer flickers between login and the main page.** The Suite Log card asked for its status as soon as the page loaded, before anyone had logged in. instmon reloads the page whenever a request comes back "not logged in", so it reloaded, asked again, and looped. The card now starts asking only after the app has started (after login), like every other poll on the page. Versions 2.88.0 and 2.89.0 have this fault.
- This is a release, not a cosmetic build (page script logic).

## 2.89.0 (2026-11-04)

**Testing only.** Phase 2 of the suite log: a log viewer page and safeguards. Not meant for production copies.

- **Log viewer page** (`/suitelog`, opened from the Suite Log card, log in on the instmon page first). Filter by time (5 minutes, 15 minutes, an hour, 6 hours, everything), level, kind, source (chips with row and error counts) and text; order newest or oldest first; 300, 1000 or 5000 rows; a Live switch that refreshes every 3 s. A bar per minute shows rows, errors (red) and warnings (amber); click a bar or any time to see the 2 minutes either side from every source in one list, oldest first, or type a time in "Around a time". Text is shown as plain text, never as HTML.
- **Copy and download on that page.** Copy the view as text or as JSON lines; download the view as `.txt` or `.jsonl`; download everything (both segments) as `.jsonl`. Each says what it did, and copying falls back to an older method on pages served over plain HTTP.
- **Coverage panel** ("are we getting every log?"). Every expected source with its state: seen, waiting, silent (a running service or log file with no lines for 10 minutes), not running, not installed, not found, no permission, or quiet (kernel messages are filtered, so quiet is normal), with row counts, the last line and file sizes.
- **Guards.** Collection stops itself after 12 hours (set the hours next to Start; 0 means no limit; the deadline survives an instmon restart) and if free memory falls under 60 MB. The stop row and the status line say why.
- **Health snapshots** every 10 minutes (and at Start): load, memory, free space on `/run` and `/`, CPU temperature, the Raspberry Pi throttle flags (under-voltage, frequency cap, throttling, temperature limit, now and since boot) and which suite services are active.
- Searches read only what is already in the file, which is already redacted.
- This is a release, not a cosmetic build.

## 2.88.0 (2026-11-04)

**Testing only.** A Suite Log card, with Node Talker 0.10.11. Not meant for production copies; it does nothing until Start is pressed.

- **Suite Log (testing) card** with Start collecting, Stop, Download and Clear, and a status line (running or stopped, size out of the 20 MB cap, rows this run, lines dropped, the busiest sources). Collection state lives in RAM: the flag `/run/asl_dvs/suitelog.on` (which holds a random salt for the address tags) and the data in `/run/asl_dvs/suitelog.jsonl` plus one older segment, 10 MB each, so the total never goes over 20 MB and the oldest data goes first. Both are gone after a reboot, so download first. After an instmon restart, a collection that was running carries on with the same salt.
- **What is collected** while it is running: journald for the suite's units (a known list plus any unit file the suite wrote), kernel messages at warning level and above and any about Wi-Fi, SD card, USB, voltage, throttling, thermal or memory, the file logs (Asterisk `full` and `messages`, MMDVM, USRP, DVSwitch, ircDDBGateway, wifimon, svxlink, the Full Update job log, Pibrary's log on the USB library), a sample of the Wi-Fi link file every 10 s, and the rows Node Talker writes (receive health, listen events, Kerchunk bursts). Files are followed from their last 50 lines.
- **Volume control.** A line that repeats within 60 s becomes one row with a count. Each source is limited to about 96 KB a minute; warnings and errors are never dropped, and a `drop` row says how many lines were lost.
- **Privacy.** IP addresses, MAC addresses and network names become short tags (the same address gets the same tag during a run), and passwords, tokens, cookies and Authorization headers are hidden before anything is written.
- **Clear** removes the collected data and keeps the Kerchunk rows. **Download** sends both segments as one `suitelog-<time>.jsonl`.
- This is a release, not a cosmetic build.

## 2.87.0 (2026-11-02)

- **Nothing can be changed under a recording.** instmon asks Node Recorder (`http://127.0.0.1:8995/api/recorder/status`, answered only on this Pi) whether a recording is in progress, every time the page refreshes and before it acts. While one is, config saves, installs, updates, uninstalls, Start and Stop, Restart Comms, Quiet System and Restore, Reboot and Shutdown, Full Update, the config putter and getter runs, and the disk-image jobs (backup, clone, restore, format, mount, unmount, eject and their schedule) are refused with a message that names the recording and when it ends. There is no override.
- **The page shows it.** Those buttons turn grey with a tooltip. Pressing one shows a popup with the recording's name, how long it has run and when it ends, before any confirmation question. The popup shows on the first attempt, not when the page opens. Anything that only reads, checks or downloads stays open, as do Delete and the library lock.
- **A scheduled disk-image backup waits** while a recording runs and is tried again a minute later, so it cannot stop the recording's services.
- If Node Recorder is not installed or not answering, nothing is blocked and nothing changes.
- This is a release, not a cosmetic build.

## 2.86.0 (2026-11-02)

- **Node Recorder has a card** in the Components list, after Node Talker and its mobile app. It shows the service state, port 8995 and Start, Stop, Uninstall and Install like the other tools.
- **Node Recorder files can be uploaded and installed.** The library has a Node Recorder group (`noderecorder*.py`), the upload list offers Node Recorder (.py), and Full Update and GitHub updates cover it, in the order Node Talker, Node Recorder, Pibrary.
- **Quiet System pauses Node Recorder** with the other tools, and Restore starts it again. Its text now names Node Recorder.
- A node without Node Recorder shows the card as not installed and nothing else changes.
- This is a release, not a cosmetic build.

## 2.85.0 (2026-10-30)

- **Config putter is laid out like Config getter.** Its card shows the state badge and version, Uninstall, and a Snapshots list where each snapshot has a Preview button and each uploaded copy has Preview and Delete. The snapshot dropdown is gone. Upload corrected copy sits under the list, with the comment-lines tick box. The card is no longer part of the Components list, so a refresh does not wipe an open preview. Its title is still Config putter.
- **Node Talker Mobile sits under Node Talker** in the Components list, not at the end.
- **GitHub Updates card reorganised.** Quick Links are centred. The summary sits on its own line under the buttons. The channel and build choices come next, then the progress text, now larger. All explanatory text (Full Update and Quiet System) is in one field with a Show/Hide button. Quiet System and Restore are on the bottom row, under that field.

## 2.84.0 (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the page, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 2.83.0 (2026-10-28)

- **The built-in font loads.** The page's Content-Security-Policy now allows the font built into the page (`font-src 'self' data:`). Without it the browser blocked Readex Pro and showed the fallback font, so the Node Control look was not applied. Nothing else changes.

## 2.82.0 (2026-10-28)

- **Pibrary is a component.** Pibrary, the media library dashboard (port 9000, service `pibrary`), has a card like the other components and its own library group, so its `pibrary_v….py` file can be uploaded, found in the home folder or fetched from GitHub like the other tools. Full Update visits it before the Dashboard. Quiet System and the disk-image pause stop it with the other web tools and start it again afterwards.
- **The Watchdog component is removed.** There is no Watchdog card, library group, upload option or Full Update step. A Watchdog timer left on an older node is still stopped by Quiet System and the disk-image pause, so it cannot restart a service during a copy. Files already in the Watchdog library folder stay on disk but are no longer listed. instmon's own systemd watchdog is unchanged.

## 2.81.0 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that instmon's port (8990) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 2.80.0 (2026-10-27)

- **Config putter card, below Config getter.** Puts the files of a Config getter snapshot back on the node with `confputter.py`. Pick a snapshot (or an uploaded corrected copy), **Preview** (nothing is written; each file shows as new, changed, same or comments only, with a masked diff), tick files (firewall and WireGuard files are marked CAREFUL and start unticked), type any password the node does not have, and **Restore ticked files**. **Undo last restore** puts the replaced files back. A system the snapshot has but the node does not (folder missing) is skipped.
- **Upload corrected copy.** A snapshot edited elsewhere (for example by Claude, or with the comment lines stripped) can be uploaded as a `.md` file; it is checked for the snapshot heading and kept in `snapshots/edited/` (mode 0600), and can be deleted again.
- **Config putter library group** (Upload, Edit, Download, Delete, Lock, **Install**): Install checks the script (`#!` python line, VERSION, syntax) and copies it to `/usr/local/bin/confputter.py` (mode 0755). Check GitHub and USB import know the new group.
- **Typed secrets stay private:** they go to confputter in a mode 0600 temp file that is deleted right after, are never logged, and the card clears them after each restore.

## 2.79.1 (2026-10-27)

- **Config getter snapshots now show their buttons.** The snapshot list was
  inside a library group, so the page folded it shut on load and the
  Download and Delete buttons showed only for a moment. It is now a plain
  block that stays open.

## 2.79.0 (2026-10-27)

- **Config getter card.** A new card after Node Talker Mobile runs
  `confgetter.sh`, which copies the node's config into one Markdown file for
  Claude, with passwords, keys and tokens redacted on the node. **Run** takes
  a snapshot in the background (its output goes to the Execution Log),
  **Uninstall** removes `/usr/local/bin/confgetter.sh`. The card lists the
  snapshots with **Download** (to a phone or PC, behind the instmon login)
  and **Delete**; the newest 10 are kept.
- **Config getter library.** The card holds its own library group
  (`confgetter*.sh`) with Upload, Edit, Download, Delete, Lock and
  **Install**, which checks the script with `bash -n` and copies it to
  `/usr/local/bin/confgetter.sh` (mode 0755). Check GitHub and USB import
  know the new group.
- **Backup** leaves the snapshots out of the library zip.

## 2.78.3 (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK Install Monitor" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 2.78.2 (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK Install Monitor" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 2.78.1.2 (2026-10-27)

- **Header and page names.** The header, the login card and the page title read "Install Monitor". Cosmetic only; no change in behaviour.
- The sub-line drops "Node Control" and reads "Installer & Component Manager".

## 2.78.1.1 (2026-10-27)

- **The look of Node Control.** The text is set in Readex Pro (built into the page), with the same header as Node Control: the logo and sub-line match, and the sub-line now starts with "Node Control". Buttons and text use one size scale. The log box stays monospace. A stray line after the header rule, which browsers ignored, is removed. Cosmetic only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 2.78.1 (2026-10-26)

- **The upload line is at the top of each library card.** In every library
  card (Dashboard, SysMon, wifimon, 44helper, Node Talker, Watchdog, instmon,
  Scripts and Configuration), Choose File and Upload & stage now sit above the
  list of files instead of below it, with the dashed line under them. What
  upload does is unchanged. The Configuration card's "Copy the
  active config into the library" line stays at the bottom.

## 2.78.0 (2026-10-26)

- **The wifi menu is in the home folder of whoever logs in.** Full Update now
  puts `wifi_menu.sh` (always that name, with no version in it) in the home
  folder of every login account. A login account has a user ID of 1000 or more,
  a login shell and an existing home folder. That is normally the user made when
  the Pi was set up, whatever its name. Right after logging in, `ls` shows it and
  `sudo ./wifi_menu.sh` runs it. The copy is `0755` and owned by that user. The
  version is in the file's title line.
  - `/root` gets no copy. Root logins are off by default, and it is the folder
    instmon scans for new files.
  - `INSTMON_WIFI_MENU_HOME` still puts the copy in one folder of your choice
    instead.
  - A `wifi_menu.sh` that was changed by hand is left alone, and the log says so.
- **Old copies are removed.** Versioned copies (`wifi_menu_v…sh`) are removed
  from the login accounts' home folders, from `/root` and from `/home/pi`. Only
  copies that match a version in the library are removed, so a copy changed by
  hand stays. This covers the copies left by 2.75.0 to 2.77.0. A home folder
  where the new copy could not be written keeps its old copy.

## 2.77.0 (2026-10-26)

- **The wifi menu copy goes to `/home/pi`.** Full Update now writes its
  ready-to-run copy of `wifi_menu_vX_Y_YYYYMMDD.sh` to `/home/pi`, owned by the
  `pi` user, instead of instmon's own home folder (`/root` when it runs as
  root). Another folder can be set with `INSTMON_WIFI_MENU_HOME`. If the folder
  doesn't exist (no `pi` user on this node), no copy is made and the log says
  so. Nothing else about the copy changes.
- A copy left in `/root` by 2.75.0 or 2.76.0 is not removed.

## 2.76.0 (2026-10-26)

- **Downloads from GitHub work on slow WiFi.** Before, every download (tools,
  manuals, the Node Talker Mobile APK and GitHub's file lists) had to finish in
  60 seconds. Anything slower than about 25 KB/s for SysMon, or 45 KB/s for the
  user manual, failed with "took too long". Now a download fails only when
  nothing arrives for 15 seconds (`INSTMON_GITHUB_TIMEOUT_SEC`). A download
  that is still arriving can take up to 30 minutes
  (`INSTMON_GITHUB_MAX_DOWNLOAD_SEC`).
- **A dropped or stalled download is tried again.** It is retried twice
  (`INSTMON_GITHUB_RETRIES`), 2 and 4 seconds apart, and picks up where it left
  off. If GitHub won't resume it, it starts again from the beginning. A
  connection timeout or an HTTP 5xx error is retried the same way. A 404, the
  hourly limit and a certificate failure are not retried.
- **A bad connection is reported as one.** A download that stalls or keeps
  dropping after its retries now stops Check GitHub, the Full Update plan and
  the manuals with a connection message, the same as when GitHub can't be
  reached. Before, each file was skipped on its own, and the next file was then
  tried on the same bad connection.
- A connection timeout now says "GitHub did not answer within 15s" instead of
  "cannot reach GitHub -- is this node online?".

## 2.75.0 (2026-10-26)

- **Full Update keeps a ready-to-run copy of the wifi menu in the home folder.**
  `wifi_menu_vX_Y_YYYYMMDD.sh` is checked on every Full Update, whether or not
  anything else is out of date. Once the library copy matches the current file on
  GitHub, a copy with the same name is written to the home folder
  (`INSTMON_HOME_SCAN_DIR`, the same folder the home-folder scan reads), made
  executable (`0755`) and owned by that folder's owner. Nothing is printed on
  success.
  - An older stock copy of the wifi menu in the home folder is removed when the
    new one is written. A copy whose content was changed by hand is left alone,
    and the log says so.
  - The copy is written only when the library copy is current. Otherwise the
    home-folder scan at startup would move it into the library on every restart.
  - Problems are written to the log as warnings.

## 2.74.0 (2026-10-25)

- **Node Talker Mobile (the Android app) is a row in Components.** instmon
  downloads the newest `android-v…` release's APK from GitHub into the library
  (`/etc/asl_dvs/instmon_library/apps/`) and serves it to phones. Nothing is
  installed on the Pi, and the app is not part of Full Update or the stable and
  testing channels.
  - It is fetched once on its own a few minutes after instmon starts
    (pre-releases count, as every build is one today); after that, **Check
    GitHub** on the row looks for a newer one and downloads it. Only the newest
    APK is kept. **Delete** removes it, and it stays gone until you press Check.
  - Every download is checked before it is saved: GitHub's size and checksum,
    that it is a zip with a manifest and code, and that the manifest names
    Node Talker Mobile's package.
  - **Download APK** on the row sends the file as an Android package (behind the
    same login as the rest of the page). On the phone, open this page, log in,
    tap it, and Android installs it (the browser asks once to allow installs).
    Updates install over the old app.
  - The apps folder is left out of the full backup.
- instmon is a common tool: the same file serves the full and the Pi Zero 2 W
  builds.

## 2.73.0 (2026-10-21)

- **rpi-clone stops on a damaged destination.** When the filesystem on the
  destination card is damaged, rpi-clone used to print thousands of
  `Bad message (74)` (or `Input/output error`) lines and carry on. After
  20 such errors the clone is now stopped and marked failed, with what to
  do next: run it again with Force re-initialize, or Full Format the card
  first, and replace the card if it happens again on a fresh format. Only
  the first 10 error lines go to the console.

## 2.72.0 (2026-10-21)

- **rpi-clone: "Unable to locate boot device" fixed.** rpi-clone finds the
  boot device by looking for the boot partition mounted as vfat at
  `/boot/firmware` or `/boot`. Before starting (and before node services are
  paused), instmon now makes sure it is: it opens the folder, which mounts
  a boot partition set to mount on first use, or mounts it from
  `/etc/fstab`. If it still isn't there, the clone is refused with the
  reason, so the node is never taken off the air for nothing. The
  rpi-clone command also opens the folder again right before it runs.
- **Copy Log moved below the console**, away from Reset, and **Reset asks
  first** when the card has a result to clear.
- **No 401 flood.** Once the login is lost, the page stops sending requests
  while it reloads to the login screen, and the Execution Log records at
  most one "HTTP 401" line per browser per minute, with a count of the rest.

## 2.71.0 (2026-10-21)

Disk Image & Clone: a job that stops no longer disappears.

- **A restart during a job is reported.** Each Format, Backup, Clone and
  Restore is recorded in `/etc/asl_dvs/instmon_diskimg_lastjob.json`. If
  instmon restarts while one is running (an update, a crash, its
  watchdog), it stops the leftover copy and the card shows "instmon
  restarted while this clone was running ... the destination is
  incomplete", instead of a blank console. The same line goes to the
  Execution Log. It is reported once.
- **An internal error ends the job as failed**, with the error on the card
  and in the log, instead of leaving it stuck as running. Node services
  are still restored.
- **Freeze filesystem no longer hangs Clone or Restore.** The root
  filesystem is now thawed as soon as the copy itself finishes, before
  Expand and New disk IDs, which need to write to it. If it can't be
  thawed, those two steps are skipped and the result says so.
- A timeout or error inside Expand or New disk IDs is reported on the card
  and the job still finishes.

## 2.70.0 (2026-10-21)

Disk Image & Clone: copies, the node and the drives.

- **New disk IDs on Clone and Restore** (on by default). After a dd or
  ddrescue clone, or a restore, the copy gets its own disk ID (MBR) or
  GUIDs (GPT, needs `sgdisk`), and its `cmdline.txt` and `fstab` are
  updated to match. A copy left plugged in can no longer be booted by
  mistake. rpi-clone already did this itself and is unchanged. If it
  fails, the result says not to leave the copy plugged in at a reboot.
- **Only the partitions are copied.** On a normal Raspberry Pi OS card (MBR),
  Backup and Clone copy up to the end of the last partition instead of the
  whole disk. Backups are smaller and faster, and Clone works onto a
  destination that is a little smaller than the source, as long as the
  partitions fit. GPT disks are still copied whole. The preview and the
  start message show how much is copied.
- **Expand to fill drive on Clone** (on by default), as on Restore. It now
  runs before New disk IDs, so a shrunk backup's full root filesystem
  can still get its new `fstab`.
- **Low priority copies.** Every Format, Backup, Clone and Restore runs at
  low disk and CPU priority (`Nice=10`, best-effort I/O priority 7), so
  the node stays responsive during a long copy.
- **The schedule finds its drive by filesystem UUID**, not by `/dev/sdX`,
  so another drive that takes the same name is never written to. A
  schedule saved before 2.70.0 is matched by name once, then remembered
  by UUID. Saving a schedule for a drive with no filesystem is refused.
- **Eject** button on every attached drive: unmounts, flushes and powers
  the drive off so it is safe to unplug. Refused during a disk job.
- Partition table type, filesystem type and partition IDs are now read
  with `blkid -p` instead of the udev cache, which can lag right after a
  disk is written.

## 2.69.0 (2026-10-21)

Disk Image & Clone integrity.

- **Every backup saves a checksum.** A checksum is taken as the backup is
  copied, and saved next to it as `<backup>.json` with its size, source,
  host and date. If the backup was shrunk, or used the resilient (ddrescue)
  backend, the finished file is read back to take the checksum instead
  (shown as "Saving checksum"; Stop discards the backup). Existing Backups
  shows "checksum saved" or "no checksum". Delete and the schedule's
  clean-up remove the `.json` too.
- **Restore checks the backup.** A backup with a saved checksum is checked
  as it is read. If it doesn't match, the restore is marked failed and says
  not to use the drive. A backup whose size doesn't match its checksum file
  is refused before anything is written. Encrypted backups are checked too.
- **Verify after copy works on a running node.** It used to re-read the
  live boot disk after the copy, so anything written in the meantime gave a
  false mismatch, and the destination was often read back from memory
  instead of the drive. Now the checksum is taken during the copy and only
  the destination is read back, straight from the drive. The resilient
  (ddrescue) backend still compares both sides, and a mismatch there says
  it may be a false alarm unless the node was paused and frozen.
- **Expand to fill drive on Restore** (on by default). After the restore,
  the last partition and its ext2/3/4 filesystem are grown to use the whole
  drive, so a backup made with Shrink to fit doesn't leave the node with
  no free space. GPT drives need `sgdisk`. A logical or non-ext last
  partition is left as it is, and the result says why.
- Encrypted backups are now synced to disk like the others.
- The command preview shows the checksum step, and updates when Verify or
  its hash is changed.

## 2.68.0 (2026-10-21)

Disk Image & Clone safety fixes.

- **Scheduled backups only delete their own files.** Scheduled backups are
  now named `<host>_<date>_<label>.sched.img`, and "keep newest" deletes
  only those. Backups you made yourself are never deleted by the schedule.
  Scheduled backups made before 2.68.0 have no `.sched` mark, so they are
  no longer deleted automatically either; remove them by hand when done.
- **Unfinished backups no longer look finished.** A backup is written as
  `<name>.img.part` (or `.img.enc.part`) and renamed to its real name only
  after the copy, verify and shrink all succeed, with the file and folder
  synced to disk first. A failed or cancelled backup deletes its `.part`
  file. A `.part` left by a power loss or restart never appears under
  Existing Backups or Restore, and is deleted when the next backup to that
  drive starts.
- **No reboot, shutdown, install, uninstall or script during a disk job.**
  These are refused while a Format, Backup, Clone or Restore is running, or
  while node services are being restarted after one. Full Update already
  was. A scheduled backup now also waits while Full Update or an install
  is running.
- **Format refuses when the boot disk can't be identified**, as Backup,
  Clone and Restore already did.
- **FAT32 backup drives are refused up front** when the image is over
  4 GB, instead of failing at 4 GB into the copy. Scheduled backups skip
  with the same reason.

## 2.67.0 (2026-10-21)

- **Copy Log on each Disk Image & Clone card.** Full Format, Backup, Clone
  and Restore each have a **Copy Log** button above their console. It
  copies that card's console one line per entry, with the same
  check-the-clipboard step as the Execution Log's Copy Log. An empty
  console says there is nothing to copy.
- **Manuals card has Show/Hide.** It starts collapsed, like the Disk Image
  & Clone cards.

## 2.66.0 (2026-10-21)

- **Disk Image & Clone cards laid out as numbered steps.** Full Format,
  Backup, Clone and Restore each run top to bottom in the order the job is
  done, each step on its own rows:
  - Full Format: 1 Pick drive, 2 Options, 3 Check, 4 Run.
  - Backup: 1 Destination, 2 Options, 3 Safety and speed, 4 Check, 5 Run,
    then Existing Backups and Scheduled Backups (**Save Schedule** on its
    own row at the end).
  - Clone: 1 Destination, 2 Copy method (backend and rpi-clone), 3 Options,
    4 Check, 5 Run.
  - Restore: 1 Pick backup, 2 Destination, 3 Options, 4 Check, 5 Run.
  - The run, Stop and Reset buttons are always the last step, right above
    the card's progress and console.
- **Help button on each card.** The explanatory text (including the
  pause-services note and the intro on the drives card) is hidden until the
  card's **Help** is pressed; **Hide Help** puts it away. Help starts hidden
  on every page load. Drive lists, prerequisites, the command preview, the
  rpi-clone status, the schedule status, progress and the console stay
  visible. Checkbox tooltips are unchanged.
- Every control keeps its id and action; nothing about how jobs run changed.

## 2.65.0 (2026-10-21)

- **Components no longer shows a Watchdog card.** The watchdog is still
  tracked: Full Update, Quiet System, the disk-image pause and installs
  handle it as before.
- The **Watchdog** library group (its `.sh` files, Install, GitHub Updates,
  upload) moves from the old card to the Library section, above Scripts.

## 2.64.0 (2026-10-20)

- **Node Listen is now Node Talker.**
  - The component is shown as Node Talker. It is found by `nodetalker.service`
    or the older `nodelisten.service`, and by `/usr/local/bin/nodetalker.py`
    or `/usr/local/bin/nodelisten.py`, so a node still on Node Listen 0.5.0
    shows as installed and updates.
  - GitHub Updates and Full Update treat `nodelisten_v….py` and
    `nodetalker_v….py` as the same tool.
  - The internal library group keeps its key (`nodelisten`), as the Dashboard
    kept `dashboard` when it was renamed, so the library folder and its locks
    stay as they are.
- **Going back to Node Listen.** Installing a `nodelisten_v….py` (by hand,
  **Get stable**, or a rollback) retires `nodetalker.service` and its files
  first, so the two never run side by side on port 8993. Node Talker's own
  file names both services, so updating to Node Talker retires nothing; its
  install moves Node Listen over itself.
- **Config library:**
  - takes `nodetalker*.conf` as well as `nodelisten*.conf`;
  - installs a settings file as `nodetalker.conf` and a favorites file as
    `nodetalker_favorites.conf`, or as the `nodelisten…` file on a node that
    still runs Node Listen;
  - accepts a settings file with a `[nodetalker]` or a `[nodelisten]`
    section.
  - **Save** buttons list the Node Talker files, or the Node Listen files
    where those are the live ones.
- Texts say Node Talker: Quiet, the upload list and the config prompts.

## 2.63.0 (2026-10-20)

- **Node Listen config files in the Config library.**
  - `nodelisten*.conf` files can be uploaded, found by the home-folder scan
    and kept in the library.
  - **Install Config** puts each file under its own name:
    - `nodelisten_favorites*.conf` becomes
      `/etc/asl_dvs/nodelisten_favorites.conf`;
    - any other `nodelisten*.conf` becomes `/etc/asl_dvs/nodelisten.conf`
      (refused without a `[nodelisten]` section);
    - everything else is still installed as `asl_dvs.conf`.
  - Installing a Node Listen file restarts Node Listen, not the Dashboard,
    with the same check and rollback.
  - The "installed" mark compares each library file with the live file it
    would replace.
- **Save the active configs into the library.** The Config group gets a
  **Save <file>** button for each live config that exists (`asl_dvs.conf`,
  `nodelisten.conf`, `nodelisten_favorites.conf`). Each saves a dated copy
  (for example `nodelisten_favorites_20261020_101010.conf`), which installs
  back to the same file.

## 2.62.0 (2026-10-20)

- **File sync clone with rpi-clone.** The Clone card's method list gets a third
  choice, **File sync (rpi-clone)**, next to Standard (dd) and Resilient
  (ddrescue). It is greyed out until rpi-clone is installed.
  - It copies files, not every block, so the destination only needs room for
    the space actually used (it may be smaller than the boot disk), and cloning
    again onto the same card only copies what changed. rpi-clone checks the
    space itself.
  - **Force re-initialize** (`-f`) repartitions the card and copies everything.
    **Hostname for the clone** (`-s`) gives the copy its own name. It always
    runs unattended (`-U`).
  - Verify, Freeze, Continue past read errors, Direct I/O and the throttle are
    greyed out for it. Pause node services still works.
  - It runs in the same job runner as dd and shows its lines in the console. No
    percentage is shown. When rpi-clone prints "Aborting!" the job reads as
    failed, even though rpi-clone exits 0 then. After a failed or stopped
    clone, leftover mounts under `/mnt/clone` are unmounted.
- **Install rpi-clone** button on the Clone card (Reinstall once installed). It
  runs a headless install script, in the same style as 44helper's installs, through
  the same script runner as library scripts; output goes to the Execution Log. It
  installs any missing packages (rsync, parted, fdisk, util-linux,
  bsdextrautils, dosfstools) with apt, without prompts, then downloads
  `rpi-clone` 2.0.27 and `rpi-clone-setup` from a fixed commit of
  `geerlingguy/rpi-clone`, checks both against stored sha256 sums and installs
  them to `/usr/local/sbin`. A checksum mismatch stops it before anything is
  installed. Refused while a disk-image job is running. There is no uninstall,
  and `install_all` / `uninstall_all` are unchanged.

## 2.61.0 (2026-10-20)

- **Mount and Unmount on the Backup, Clone and Restore cards.** Each card now
  has a Drives list of the attached USB/SD drives (never the boot disk), with a
  **Mount** button on an unmounted drive and **Unmount** on a mounted one. The
  Full Format table gets the Mount button too.
  - **Mount** mounts every partition that has a filesystem (ext2/3/4, vfat,
    exFAT, NTFS) read-write at `/mnt/instmon-diskimg/<partition>`, so both the
    boot and root partitions of a cloned Pi card can be looked at. Partitions
    already mounted are left alone; others are listed as skipped.
  - **Unmount** now runs `sync` first, unmounts every partition and removes the
    empty instmon mount folders. When it says "safe to remove", the drive can
    be pulled.
  - Both refuse while a disk-image job is running, and the buttons are greyed
    out then.
- Clone and Restore destination lists show mounted drives greyed out as
  "mounted -- unmount first" instead of hiding them.

## 2.60.0 (2026-10-19)

- **Code cleanup, no change in behaviour.** Start and Stop on a component card
  share one handler, and so do Reboot and Shut down. Messages, log lines and
  the commands run are the same as before.

## 2.59.0 (2026-10-19)

- **Component cards show only the selected build.** The SysMon and Dashboard
  cards list library files and GitHub rows for the build this node uses, and hide
  the other build's files instead of tagging them "other build". On a Pi Zero 2 W
  that follows the "Pi Zero 2 W build" choice (Pi02w fork or Full build); on any
  other Pi it is the full build. The installed file always stays listed, even when
  it is the other build (Full Update switches it). The GitHub summary counts only
  the files shown. Hidden files stay in the library; nothing is deleted, and the
  other tools' cards are unchanged.

## 2.58.0 (2026-10-18)

- **Node Listen** (`nodelisten`, port 8993) joins the tools instmon manages:
  - a component card (status, port, install, start, stop, restart, uninstall), as for
    wifimon and 44helper;
  - a library group (`/etc/asl_dvs/instmon_library/nodelisten`) for `nodelisten*.py`,
    with uploads, the home-folder scan, USB import and GitHub Updates;
  - **Full Update** updates it after wifimon, and only where it is installed ("not
    installed -- left alone" otherwise), like every other tool;
  - **Quiet System** pauses it with SysMon, the Dashboard and 44helper (the button's
    text says so).

## 2.57.0 (2026-10-18)

- **Stop Full Update.** A Stop Full Update button shows on the GitHub Updates card while
  Full Update runs. It stops the install step that is running, puts the tool being
  updated back to the version it had (from its library copy, the same way a failed
  update is put back), skips the tools not reached yet and instmon, restarts the paused
  web tools, and the finished banner says "stopped by you". Putting the old version
  back is never stopped halfway. The button is hidden while instmon installs itself.
- **A tool's install survives an instmon restart.** Full Update now runs each tool's
  `--uninstall` / `--install` as its own systemd unit (`instmon-fu-job`, through
  `systemd-run --wait`, capped at the 10-minute script limit) and reads its output from
  a log file. Restarting instmon no longer kills the install halfway through and leaves
  the tool removed. Without `systemd-run` it runs the step directly, as before.
- **Recovery after a restart in the middle of an update.** Full Update records which
  tool it is on. If instmon restarts before that tool is done, on startup it waits for
  a still-running install step to finish, then checks the tool: if it is installed
  and answering it is kept (listed as updated when it is the new version), otherwise
  the version it had is put back from the library. Then the finished banner shows.

## 2.56.0 (2026-10-18)

- **Install and uninstall output shows up as it happens.** A tool's `--install` and
  `--uninstall` now run with `PYTHONUNBUFFERED=1`, so each line it prints reaches the
  log right away. Before, Python held its printed lines until the script finished,
  and only the lines from programs it ran (such as systemctl's "Created symlink")
  came through. So during a slow step (magicbox: 44helper's install waiting for its
  restart to finish) the log looked stuck. Applies to Full Update and to the
  Install / Uninstall buttons.

## 2.55.0 (2026-10-18)

- **Full Update counts down its waits.** While it waits for a tool it just installed
  (up to 60 s to start and answer, then 60 s to make sure it stays up), the progress
  line on the Full Update card now ends with "waiting for v… to start and answer: 42s
  left" or "waiting for v… to stay up: 17s left", counting down each second. The
  countdown ends as soon as the tool answers. The rollback wait has a countdown too,
  and now logs its own "waiting up to 60s" line.

## 2.54.0 (2026-10-18)

- **Full Update says what it is waiting for.** After installing each tool it waits up to
  60 s for it to start and answer, then watches it for 60 s to make sure it stays up,
  and the log was silent for those two minutes, so it looked frozen (magicbox: after
  SysMon's install, with the Pi Zero 2 W busy enough that `lsblk` timed out). It now
  logs "waiting up to 60s for v… to start and answer" and "v… is up; watching it for
  60s". Restarting instmon in that window stops the update; Quiet System is put back
  at start, and running Full Update again finishes it.
- **The page's own log lines use local time.** Lines the page adds itself (such as
  "Full Update started -- progress shows …") were stamped in UTC, so they sat hours
  away from the server's lines. They now use the browser's local time.

## 2.53.0 (2026-10-18)

- **Start-up recovery after a power loss no longer holds up instmon or reports false
  failures.** When a disk image or Quiet System was cut off by a power loss, instmon
  restarted each stopped service with a blocking `systemctl start` (up to 30 s each)
  before serving its page. Services held at boot behind `44helper-netready` timed out
  and were reported "did NOT come back … A reboot is recommended" while they were
  still starting. Now services that are already running, or already have a start job
  queued, are left alone; the rest are started without waiting (`systemctl start
  --no-block`), and a background check watches them for up to 5 minutes
  (`INSTMON_QUIESCE_RECOVER_WAIT_SEC`, default 300) before reporting only the ones
  that really didn't come back. A service systemd refuses to start (missing or masked
  unit) is still reported at once and kept in the quiesce state file.
- Tested (mocks): active and queued units skipped; no-block start; state cleared and
  "back on the air" logged when they come up; a unit still queued at 5 minutes is the
  only one reported; a refused start reported at once; no blocking start used.

## 2.52.0 (2026-10-18)

- **Scheduled backups wait 15 minutes after boot.** A scheduled disk-image backup
  that was overdue started about a minute after boot, stopping the radio services
  while the network, the tunnel and 44helper's boot order were still bringing them
  up. Now the scheduler holds it until the node has been up 15 minutes; the card
  shows "Scheduled backup not started: the node booted N min ago …" once, and the
  backup runs on the next check after that. Manual backups are not affected.
- Tested (mocks): held 2 minutes after boot with the reason saved and logged once;
  not held 33 minutes after boot.

## 2.51.0 (2026-10-14)

Fix: a GitHub check could hang, and switching the update channel during a
check showed the old channel's result. instmon serves both builds.

- **Time limit on Check GitHub.** A check that has not finished after 4 minutes
  (`INSTMON_GH_CHECK_LIMIT_SEC`, default 240) is marked failed ("GitHub did
  not finish answering ... check this node's internet connection"), and
  Check GitHub works again. Before, a check stuck on a slow or dead connection
  stayed "Checking..." until instmon was restarted.
- **Switching the channel stops a running check.** The log says "The running
  GitHub check was stopped -- the channel changed", and when the old check
  finishes later its result is dropped ("An earlier GitHub check finished late
  -- its result was not used"). Before, the old Stable result came in after the
  switch and was shown under the Testing label, so the switch looked like it
  had not happened.
- **Progress in the log** during a check: how many files the stable list (or
  main) has, and each file it has to download to read its version ("GitHub:
  reading <file> (2 of 3)"). The result line ends with how long the check took.
  The summary line says "progress is in the log below" while it runs.
- **No doubled log lines.** When the node answered slowly, two log polls could
  overlap and print the same line twice (for example "GitHub check started"
  twice). The page now runs one log poll at a time and skips lines it already
  has.

## 2.50.0 (2026-10-14)

Release channels, and a 60-second check after each update (reliability plan,
Stage 5). instmon serves both builds. This is the first instmon that reads
the stable channel, so it is also the oldest instmon the stable channel will
ever offer.

- **Update channel** on the GitHub Updates card:
  - **Stable (default)** reads `channels/stable.json` from the repo and
    downloads each file from the exact commit listed there. The git blob id
    is checked, as before.
  - **Testing (opt-in)** is what instmon did until now: the newest file on
    `main`. Switching to Testing asks first.
  - Switching clears the last check; press Check GitHub again.
  - Manuals still come from `main`.
- **No automatic downgrade:**
  - **Library newer than stable:** the row says **Ahead of stable**, with a
    **Get stable** button. Get stable asks first, then puts the older stable
    file in the library, checked. Nothing installs until you press Install
    on it.
  - **Installed version newer than stable:** Full Update leaves the tool as
    it is ("installed vX is ahead of stable vY -- left alone").
  - **A tool with no stable build yet** shows "no stable build of X yet".
  - If the repo has no stable list, the check says so and suggests Testing.
- **60-second watch after an update.** Before, Full Update accepted a tool
  once it was running and its port was open. A build that crashed 20 s
  later, or missed its systemd watchdog, was kept and restarted over and over.
  - Now Full Update watches each updated tool (except instmon itself) for 60
    seconds. Every 3 s it checks: the service is still active, its systemd
    restart count hasn't gone up, its port is open, and it answers HTTP
    (`/healthz`, or any reply, so older tools count too). One missed answer
    is tolerated; three in a row fail.
  - If the watch fails, the existing rollback puts the previous version back.
  - A manual **Install** gets the same 60-second watch, but only logs the
    result: you picked that version yourself.
  - `INSTMON_FU_STABLE_SEC` changes the 60 s (0 turns the watch off).
- Tested:
  - Unit tests with mocks (13):
    - the channel defaults to Stable; Testing needs confirmation
    - the stable list: bad entries skipped, download URL pinned to the commit
    - no stable list -> "switch to Testing"
    - Stable reads the list, never the GitHub file listing; Testing reads
      the listing
    - Get stable: refused without its flag, refused on Testing, works on
      Stable, and the row shows Ahead of stable with the button
    - Full Update plan: ahead of stable -> left alone; no stable build ->
      says so
    - the watch: steady passes; a restart, an inactive service, or 3 missed
      answers fail; one blip is tolerated
    - a real HTTP server: a 404 counts as alive, a closed port doesn't
    - Full Update: an unsteady new version is rolled back to the old file
  - The 2.49.0 lock tests (7) still pass.
  - The page in headless Chromium:
    - the channel choice starts on Stable
    - a cancelled switch stays on Stable; a confirmed one saves Testing to
      `instmon_channel.json`
    - the summary names the channel
    - the Get stable row
    - no horizontal scroll at 390 px, no script errors
  - `ci/check_repo.py`

## 2.49.0 (2026-10-14)

A lock on every library version, so a file you want to keep can't be deleted
or replaced by accident. instmon serves both builds.

- **Lock checkbox** on each version row of each component card and library
  group, next to Install, Edit, Download and Delete.
  - Checking it locks the file at once.
  - Unchecking asks first: "Unlock X? It can then be deleted or overwritten."
    Cancel keeps it locked.
  - Locks are kept in `/etc/asl_dvs/instmon_locks.json`, so they survive
    restarts and updates. New files start unlocked.
- **While a file is locked**, instmon refuses (on the page and on the server):
  - **Delete:** the button is greyed out, and the server answers 409 if asked
    anyway.
  - **Overwriting it with different content:** Upload & stage, USB import,
    GitHub download into the library, and Edit -> Save. Uploading the
    identical file is still fine.
  - Install, Download and Edit (to read) still work.
- instmon never deleted library files on its own. Each tool's own `--install`
  and `--uninstall` manage only that tool's installed copy under
  `/usr/local/lib/asl_dvs/`, not the library, so the lock doesn't affect
  them.
- Tested:
  - against a real instmon server (7 tests):
    - delete refused while locked
    - unlock refused without confirmation, then allowed with it
    - the lock is saved to disk
    - upload: a different file is refused, the identical file and a new name
      are accepted
    - Edit -> Save refused while locked and allowed after unlocking
    - GitHub download refused while locked
    - bad requests (unknown category, missing file, `../` paths, non-boolean)
    - the row renders the checkbox and greys out Delete
  - the page in headless Chromium: check -> locked and Delete greyed; unlock
    cancelled -> stays locked; unlock confirmed -> unlocked; no horizontal
    scroll at 390 px; no script errors
  - `ci/check_repo.py`

## 2.48.0 (2026-10-14)

Web requests can no longer hang a thread forever (reliability plan,
Stage 3a). instmon serves both builds.

- Every web connection now has a 60-second idle limit. Before, there was
  none. A phone that dropped off WiFi in the middle of a request, or any
  client that connected and sent nothing, held one of instmon's threads
  until instmon restarted. On a 512 MB Pi those added up.
- The limit counts silence, not total time. A slow upload or download that
  keeps moving still finishes. Installs, Full Update and disk-image jobs
  are not affected: they run in their own threads, not on the web
  connection.
- Tested:
  - with a real server on a free port: idle clients are dropped and their
    threads freed; a client that sends its request a few bytes at a time
    still gets its answer; normal requests still work; the handler's limit
    is 60 s
  - `ci/check_repo.py`

## 2.47.0 (2026-10-13)

Easier to read: the grey-blue text is white, as in 44helper, SysMon, the Dashboard
and wifimon. instmon serves both builds. Only text colours and the title change.

- **Grey-blue text is now plain white `#ffffff`:**
  - `--text` (was `#d0dff0`), the body text
  - the header sub-line, the header meta line and the column headers (was
    `#5a7898`)
  - the script editor text (was `#c8d8e8`)
- **Notes and placeholders are no longer dimmed.** The Disk image notes, the
  quiesce note and the "(no job running)" placeholders were white at 55–75 %
  opacity, which made them grey. They are now full white.
- **The disk-image off-air warning text** is bright red (was pale salmon).
- Log lines, pop-ups and the Full Update banner were already green for success
  and red for failure; they are unchanged. Warnings stay amber.
- **Title:** the page title and logo say "Install Monitor" (was "ASL-DVS Install
  Monitor"), per the naming rule.
- Tested:
  - The page in headless Chromium, before and after: body text
    `rgb(255,255,255)`, success lines `rgb(0,255,176)`, failure lines
    `rgb(255,61,90)`, placeholders and notes at full opacity, no script errors.
  - `node --check` on the page JavaScript.

## 2.46.0 (2026-10-12)

Full Update turns on when only the manuals have changed.

- **Check GitHub** also reads the `docs` folder (one more GitHub API call).
  Manuals that are new or changed there are listed in the Full Update plan as
  **Manual NEW** or **Manual CHANGED**, and count toward turning the Full Update
  button on, so a manuals-only change can be applied without any tool update.
  The confirm dialog lists them too. If the docs list can't be read, the check
  still finishes and the last list is kept.
- The plan refreshes after Get from GitHub, an upload or import to Manuals, a
  Delete, and a Full Update, so the button goes off once nothing is pending.
- A manual you delete is remembered in `/etc/asl_dvs/instmon_manuals_deleted.json`.
  It is not listed in the plan and Full Update no longer brings it back
  (2.45.0 did). **Get from GitHub** still restores it, and an upload or USB
  import with that name clears the mark.
- Tested with GitHub mocked: a check lists new manuals and turns the button on;
  after Get from GitHub nothing is pending; a manual changed on GitHub shows as
  CHANGED; Full Update fetches it and the button goes off; a deleted manual
  stays out of the plan and isn't restored by Full Update, even after GitHub
  changes it; Get from GitHub restores it; an upload clears the mark; a check
  survives an unreachable docs list. The 2.45.0 tests still pass. Page in
  headless Chromium: plan rows, button enabled, confirm text, no script errors.

## 2.45.0 (2026-10-12)

The manuals come with the install and stay current.

- `--install` downloads the manuals (PDF) from the repo's `docs` folder into the
  Manuals folder and prints each one. With no internet the install still
  finishes and says the manuals will follow.
- When instmon starts and has never downloaded the manuals, it tries in the
  background after 5 seconds, then 1, 2 and 5 minutes later. A file in
  `/etc/asl_dvs/instmon_manuals_fetched` records the first successful download,
  so a manual you delete doesn't come back every restart.
- Full Update has a Manuals step after the scripts and before instmon's own
  update. It downloads only the manuals that are new or changed on GitHub, runs
  even when every tool is current, and lists them under **Manuals** in the
  summary ("N manual(s) updated"). If it fails, it shows as a skipped row and
  the tools still update. A manual you deleted comes back on a Full Update, as it
  does on Get from GitHub.
- The **Get from GitHub** button, `--install`, the start-up download and Full
  Update all use the same fetch and the same checks: name, 64 MB limit, git blob
  id against GitHub's list, `%PDF-` header.
- There is no setting to turn this off.
- Manuals card text and the Full Update confirm dialog mention the manuals.
- Tested with GitHub mocked: `--install` online and offline, the start-up
  retry after a network error, no re-download of a deleted manual on restart,
  Full Update taking only new or changed manuals, still checking them when every
  tool is current, a failed manuals step shown as skipped, and a running Get from
  GitHub left alone. Page loaded in headless Chromium with no script errors and
  no sideways scrolling at 390 px.

## 2.44.0 (2026-10-12)

- Manuals card: **Upload PDF** adds any PDF from your computer to Manuals, where
  it can be opened in the browser's own PDF reader or downloaded like the
  manuals from GitHub. A `.pdf` chosen in any library group's **Upload & stage**
  goes to Manuals as well (no other library group takes PDFs). The rules are
  those of a USB import: odd characters in the name become `_`, the file must
  start with `%PDF-`, and the upload size limit applies (50 MB unless
  `INSTMON_MAX_UPLOAD_MB` says otherwise). A non-PDF chosen on the Manuals card
  is refused.
- Each manual has a **Delete** button (asks first). `POST /api/docs/delete`
  only removes a `.pdf` in the Manuals folder. A manual from GitHub that is
  deleted comes back on the next Get from GitHub.
- On a phone each manual's buttons go on a line under its name.
- Tested in headless Chromium against the real handlers: a PDF with spaces in
  its name uploaded on the Manuals card (saved with `_`), a PDF uploaded through
  the Scripts group's Upload & stage, a `.sh` and an HTML file named `.pdf`
  refused, Open serving `application/pdf` inline, Delete removing one, a `../`
  name refused with 404, no page errors, and no sideways scrolling at 390 px.

## 2.43.0 (2026-10-12)

Ready for the renamed tools: the Dashboard becomes `nodecontrol`
(`nodecontrol.service`, `/usr/local/bin/nodecontrol.py`), 44helper's file
becomes `44helper_v….py`, and the installer and uninstaller become
`install_all_v….sh` and `uninstall_all_v….sh`. Old and new names both work, so
this instmon goes on a node first.

- The Dashboard is found as `nodecontrol`, or as `asl_dvs_dashboard` on a node
  that hasn't switched yet. Status, Start, Stop, Restart, Quiet System, Full
  Update and the health checks all use whichever unit is installed. The program
  is looked up at `/usr/local/bin/nodecontrol.py`, then at the old path.
- Old and new file names count as the same tool. `asl_dvs_dashboard*.py` and
  `nodecontrol*.py` are both the Dashboard, `asl_dvs_m17_44helper*.py` and
  `44helper*.py` are both 44helper, and so on, so the library, Check GitHub and
  Full Update compare them as one. Full Update sees an installed
  `asl_dvs_dashboard_pi02w` as the same build as `nodecontrol_pi02w`.
- `install_all*.sh` and `uninstall_all*.sh` are run as the installer and
  uninstaller, the same as the old names.
- Installing an older Dashboard over `nodecontrol` (Install on an ALT file, or a
  Full Update rollback): `nodecontrol.service` is disabled and removed first,
  so two dashboards never fight over port 8989. A file that names both units
  (a renamed Dashboard, which moves itself) is left to do it.
- Launcher version 3 (the same text in every tool that writes it): a tool file
  whose name starts with a digit, like `44helper_v….py`, is loaded through
  `importlib`, so its compiled copy in `__pycache__` is used instead of being
  recompiled on every start.
- Retiring `nodecontrol.service` also removes `/usr/local/bin/nodecontrol.py`
  and `/usr/local/lib/asl_dvs/nodecontrol/`, so nothing stale is left for the
  old Dashboard's own uninstall to miss.
- Tested with mocks: which unit and path are picked on an old node, a renamed
  node and a node with both; when the other unit is retired and when it is
  not; the name aliases and Full Update stems for every renamed file; and
  installer and uninstaller detection under both names.

## 2.42.0 (2026-10-12)

- Import from USB Drive takes manuals too, for a node with no internet. `.pdf`
  files are listed with the others, and importing one puts it in Manuals
  (`/etc/asl_dvs/instmon_library/docs/`) whatever library group is picked. The
  name keeps letters, digits, `.`, `_` and `-`; anything else becomes `_`
  (`ASL-DVS User Manual (copy).pdf` is saved as `ASL-DVS_User_Manual_copy.pdf`).
  The file must start with `%PDF-`, and the limit is 64 MB, the same as Get from
  GitHub. Importing the same file again does nothing. The Manuals card updates at
  once.
- Tested in headless Chromium with a folder standing in for the stick: the PDF
  is listed (a `.txt` is not), imports with the Scripts group selected, shows in
  Manuals and opens as `application/pdf`; an HTML file named `.pdf` is refused;
  a second import says it is already there; no page errors.

## 2.41.0 (2026-10-12)

- **Manuals** card, below the library. **Get from GitHub** downloads the PDFs in
  the repo's `docs` folder into `/etc/asl_dvs/instmon_library/docs/`, only those
  that are new or changed (the git blob id of the copy on the node is compared
  with GitHub's list). A download is kept only if its blob id matches the list
  and it starts with `%PDF-`; 64 MB limit per file. Each manual has **Open**,
  which shows it in a new tab in the browser's own PDF reader, and **Download**,
  which saves it. Rows line up at any width.
- `/api/docs` (list and fetch state), `POST /api/docs/fetch`, and
  `/api/docs/file?name=...` (`&download=1` to save), all behind the login. The
  file route only serves names ending in `.pdf` from that folder. PDFs are sent
  without `X-Frame-Options` and the page's `Content-Security-Policy`: the
  browser's PDF reader doesn't need them and can refuse to show a PDF under them.
- Download Full Backup leaves the manuals out; they can be fetched again.
- Tested in headless Chromium against a stubbed GitHub serving this repo's
  `docs` folder: the card fills, a second fetch downloads nothing, Open sends
  `application/pdf` inline with no frame or CSP header, Download saves the file,
  a `../` name gets 404, no page errors, and no sideways scrolling at 390 px. The
  fetch was also run against a wrong blob id, a non-PDF, an oversize entry and
  an unreachable GitHub. The inline PDF viewer itself can't be shown headless.

## 2.40.0 (2026-10-12)

First step of the standard install layout: the program lives in
`/usr/local/lib/asl_dvs/<tool>/` under its own versioned name, and
`/usr/local/bin/<tool>.py` is a symlink to it.

- `--install` copies the file to `/usr/local/lib/asl_dvs/instmon/` and points
  `/usr/local/bin/instmon.py` at it. An old plain copy at that path is replaced
  (the link is swapped in with one rename, so the path is never missing), and
  any other version left in the lib folder is removed. Running `--install`
  through the link itself changes nothing.
- `--uninstall` removes the link, the lib file, and the lib folder (and
  `/usr/local/lib/asl_dvs/` if that is then empty).
- Unit: `Type=notify` with `NotifyAccess=main`; instmon reports ready once it is
  listening on 8990. `TimeoutStartSec=600` covers a start that first has to bring
  back services left stopped by a disk-image job.
- 44helper's path is now `/usr/local/bin/44helper.py`, with
  `/opt/44helper/asl_dvs_m17_44helper.py` as a fallback. instmon uses whichever
  path the 44helper unit runs, so a node on 44helper 0.0.179 or older still
  shows it as installed.
- Before any `--install` (Install, Full Update and its rollback, and instmon's
  own update guard), a symlink at the tool's path is replaced with a plain copy
  of the file it points to. Older tools copy themselves onto that path, and
  without this the copy would land inside the newer file in the lib folder.
- Tested with mocks against a temporary root: a fresh install, an install over
  an old plain copy, and an install over a newer layout; reinstall through the
  link; uninstall; the 44helper path choice; the de-link step and the guard's
  shell version of it; and `READY=1` from a real start.

## 2.39.1 (2026-10-11)

- USB import: ext3 and ext4 drives are now mounted with `noload` as well as
  `ro`. A read-only mount still replays the journal of a drive that was not
  unmounted cleanly, and that writes to the drive. With `noload` nothing is
  written, so the drive is left exactly as it was. (A drive pulled mid-write may
  show the files as they were before that write.) ext2, FAT, exFAT and NTFS have
  no journal to replay and are mounted as before.
- USB import: no polling of its own. The drive list now comes from the Disk
  Image card's drive check, which already ran every 5 seconds, so the page asks
  for the USB drive list once per 5 seconds instead of twice (one `lsblk` run
  fewer every 5 seconds on a Pi Zero). Refresh still re-reads the drives at once.
- Tested: the mount command for each filesystem with `mount` mocked, and the card
  in headless Chromium with the API mocked: the drive list fills from the Disk
  Image poll, a new drive shows up on the next poll, `/api/usbimport/drives` is
  only fetched when Refresh is pressed.

## 2.39.0 (2026-10-11)

- **Import from USB Drive** card, above the library. It lists attached USB
  drives (never the boot disk), lets you browse their folders, and copies `.py`,
  `.sh` and `.conf` files into the library category you pick. The extension,
  file-name and size rules are the same as a browser upload, and so is the
  "doesn't look like a ... file, import anyway?" prompt. Hidden entries, symlinks
  and `System Volume Information`, `lost+found` and `$RECYCLE.BIN` are left out,
  and a folder lists at most 500 entries.
  - A drive that is not mounted yet is mounted read-only (`ro,nosuid,nodev,noexec`)
    under `/mnt/instmon-usbimport/<drive>` for each request and unmounted after.
    A drive already mounted is used where it is. FAT, exFAT, ext2/3/4 and NTFS
    (with `ntfs3` or `ntfs-3g`) are supported.
  - Paths are resolved inside the drive only: `..`, NUL bytes and links that
    point off the drive are refused, and the file is opened with `O_NOFOLLOW`.
  - It waits while a disk-image job is running.
  - The drive list refreshes every 5 seconds while the page is visible.
  - New endpoints, behind the login (and the `X-Requested-With` check for the
    POST): `GET /api/usbimport/drives`, `GET /api/usbimport/browse`,
    `POST /api/usbimport/import`.
- Browser upload and USB import now share one validation and write path.
  Upload behaves as before.
- Removed an unused `base64` import.
- Tested: browse and import against a test folder (hidden entries, symlinked
  files and folders, `..`, NUL, a name mismatch with and without force, a folder,
  unchanged re-import), and the card in headless Chromium with the API mocked.

## 2.38.3 (2026-10-07)

- Page layout: the columns on the instmon page did not line up. Each row sized its
  own version, name and badge, so a long version such as `9.3.71.13-pi02w` pushed
  its file name and badge to a different place than a short one such as `9.3.73`.
  Seen on a Galaxy Tab S6 Lite.
  - **Components:** name, version, state and port now sit in fixed columns, with
    the service name on a second line, so every component card lines up.
  - **Library lists:** version, file name and INSTALLED/ALT badge sit in fixed
    columns in every library group.
  - **GitHub update rows:** the status tag, the GitHub version, the other-build
    tag and the Update button sit in fixed columns, with the file name on a
    second line. Empty cells are now emitted so a row without a tag or button
    keeps the others in place. Badges and tags keep their natural width.
  - On a phone the page was 31 px wider than the screen because long file names
    in the GitHub rows did not wrap; they now wrap, and the page fits. The phone
    layout is otherwise unchanged (columns apply from 561 px up).
- Measured in headless Chromium at 390, 600, 800, 980 and 1280 px with every
  component, library group and GitHub status filled in: the old build was off by
  up to 188 px (library) and 80 px (GitHub) from 600 px up, the new build is
  aligned at every width with no page overflow.

## 2.38.2 (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### instmon_v2_38_2_20261006.py (module docstring)

```text
instmon v2.38.2 (2026-10-06) - KD8PGK Web Installer & Component Manager
Build: common (all nodes, including Pi Zero 2 W)

Full version history: see CHANGELOG.md. This docstring intentionally
stays short now -- it used to carry the entire changelog inline (see
CHANGELOG.md's own note, and its v1.26.0 entry, for why that moved).
```

### instmon_v2_38_2_20261006.py (version history comment on DATE_STR)

#### v2.38.1

v2.38.1 --uninstall no longer stops part-way if a compiled copy or the launcher is already gone (removed by another uninstall at the same moment).

#### v2.38.0

v2.38.0 Pi Zero 2 W build choice: on a Pi Zero 2 W (device-tree model "Zero 2") the GitHub Updates card shows a "Pi Zero 2 W build" choice -- Pi02w fork (default) or Full build (override), saved in /etc/asl_dvs/instmon_build.json; Full Update now installs the chosen build of SysMon and the Dashboard, and switches an installed build that does not match (full -> fork or fork -> full, shown as SWITCH) the same way it updates -- library copy, --uninstall, the other build's --install, rollback on failure; tools with one common build are not affected; on other Pis nothing changes (each component keeps the build it has). Check GitHub marks the rows of the build this node does not use as "other build".

#### v2.37.1

v2.37.1 Launcher: instmon.service now starts /usr/local/bin/asl_dvs_launch.py /usr/local/bin/instmon.py -- the launcher imports instmon instead of running it, so Python keeps the compiled copy in /usr/local/bin/__pycache__ and reuses it on every later start (about 21 MB instead of 34 MB, twice as fast to start; recompiled by itself after an update); --install writes the launcher (same file the Pi02w sysmon/dashboard and installer v6.5 write), --uninstall removes instmon's compiled copy and the launcher once no unit uses it. Pi Zero 2 W sysmon build: Check GitHub keeps the full and the Pi02w sysmon builds apart -- both match sysmon*.py, so they were one kind and only one of them showed (or a false "same version, different file" conflict); the kind now also carries the VERSION suffix ("6.13.67-pi02w" -> pi02w), so each build gets its own row and is compared only with library copies of the same build.

#### v2.37.0

v2.37.0 Quiet System + Full Update: Quiet System / Restore (GitHub Updates card) pause SysMon, the Dashboard, 44helper and the watchdog timer(s) through the quiesce core with a new "quiet" scope -- never Asterisk, the bridges, Allmon3, wifimon or instmon -- share its state file (so a restart of instmon restores them, and a disk-image job and Quiet System can never overlap), auto-restore after 30 min (INSTMON_QUIET_AUTO_RESTORE_SEC), and drop a component that a later Install/Uninstall already restarted; Full Update (next to Check GitHub) reads the same GitHub listing, picks for every installed component the newest GitHub build of the same variant (file-name stem, or the VERSION suffix such as -pi02w), downloads and checks every file first with the GitHub Update checks, then pauses the web tools and, one component at a time (44helper, wifimon, Dashboard, SysMon, Watchdog), saves a library copy of the installed file, runs its --uninstall, runs the new file's --install and waits for the service and port; a failure puts the saved copy back and the component is skipped (or listed NEEDS ATTENTION if that fails too) and the run carries on; newer install scripts go to the Scripts library only, never run; Restore, then instmon last -- replaced in place by its own --install, with a transient instmon-update-guard timer that reinstalls the old copy if port 8990 is silent 90 s later; results are saved to instmon_full_update.json and the restarted instmon reports them; summary as a popup, in the log and as a banner until dismissed; while it runs every other action, upload, editor save and disk-image job answers 409. Check GitHub now also works out the Full Update list from the same listing (no extra GitHub request).

#### v2.36.1

v2.36.1 Login refresh: when a session expires or instmon is reinstalled/restarted, the page now reloads itself instead of popping the login box over the stale page (which mangled the text and, after login, restarted every poll timer a second time); the "Session expired" message is carried across the reload via sessionStorage and shown on the fresh login box; a once-only guard means a burst of 401s reloads once, and the boot-time login (fresh page, not logged in) never reloads, so no loop.

#### v2.36.0

v2.36.0 GitHub updates: Check GitHub reads the file list of kd8pgk/ASL-DVS (main) straight from GitHub -- no manifest or checksums to maintain -- shows the newest GitHub copy of each tool in its library group, Update downloads, checks (same file GitHub listed, version, shebang, syntax, --install support) and stages it in its own library folder; uninstall_asl_dvs*.sh added to Scripts with a double confirm.

#### Entry

wifimon card now points at the wifimon v5 web dashboard (port 8991, plain HTTP, Go button); M17 Dashboard and SVX Dashboard cards removed (component, library group + upload box, library folder, home-folder sweep pattern, and the M17 branch of config install).

#### v2.30.2

v2.30.2 Progress audit: reader uses read1() (was a blocking read(256) => 4 s+ batches, nothing for short jobs), throttled copies report via the read-side dd (pv prints nothing when stderr is a pipe), ddrescue status is captured (it writes to stdout, which was /dev/null) and its kB unit parsed, one-decimal %, bytes done/total, elapsed, windowed time-left, stall warning
