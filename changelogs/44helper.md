# 44helper changelog

Current file: `44helper_v0_1_120_20261227.py`. Newest entries first.

## 0.1.120 (2026-12-27)

A Reset on every install list, and text boxes on the page. This is a release: a new route and page logic.

- **Reset** at the top of the install steps on ASL3, DVSwitch, SVXLink, M17, Ampersand, Cloudflare, Zello, Remote Access and Claude Remote, for a failed or stopped install. It first lists what it would remove and asks.
- **It removes** packages of that tab that never finished installing, and what the install downloaded (temporary files, an unfinished source folder, an unfinished Node.js). Then every step is back to Not run.
- **It keeps** installed programs, your settings and other tabs' packages. A package that worked before and failed during an update is kept too; Step 2 on the Update tab finishes it.
- It refuses while a step of that tab is running, and stops if the packages cannot be removed.
- **Retake Restore point** asks for RETAKE in a box on the page, and a copy that the browser does not allow shows the text in a box to copy by hand. Both used the browser's own question, which Node Controller Desktop does not have, so nothing happened there.
- The question before Uninstall named the wrong program on two tabs: SVXLink said DVSwitch, and Claude Remote said Ampersand.
- New route `POST /api/steps/reset` (login and root required).
- Not yet tried on a real node.
- Tests: new `ci/test_text_boxes.py` and `ci/test_install_reset.py`.

## 0.1.119 (2026-12-25)

Bluetooth tab: a red **Reboot now** button in the steps when a reboot is due.

- It sits between **1. Install packages** and **2. Set up**, in place of the blue one above. It shows after Bluetooth is turned on or off in `config.txt`, after the firmware is installed, and when no adapter shows and nothing else explains it.
- After the firmware is installed, the card says to reboot to load it. Before that, the button no longer shows while there is firmware to install first.

## 0.1.118 (2026-12-25)

Tunnel setup refreshes the package lists before it installs. On a fresh image, which has no lists yet, steps 1 and 1a failed with "Unable to locate package".

- **Steps 1 and 1a** run `apt-get update` first. It is skipped when the packages are already installed, or when the lists were refreshed by one of these steps in the last hour.
- **If the refresh fails, the page says so.** The install is still tried with the lists already on the node, because one dead package source should not stop it. If that works, the page shows a warning; if not, it says what to check: internet, names, and the node's clock.

## 0.1.117 (2026-12-25)

Bluetooth tab: turn the board's own Bluetooth on from the page.

- **One cause at a time.** With `dtoverlay=disable-bt` in `config.txt` the chip is hidden, so the tab names only that line and no longer also asks for a driver and firmware. Lines in a section for another Pi model are ignored.
- **Turn Bluetooth on** comments the line out and keeps a copy of the file beside it (`config.txt.44helper-bt.bak`). If the chip's service (`hciuart`) was switched off, it is switched on.
- **Serial port check.** The line is often there for a radio, AMBE or GPS board on the GPIO pins. The tab names what uses that serial port and asks first.
- **Reboot now** warns that links drop, waits for the node and checks for the adapter again.
- **Install Bluetooth firmware** shows only when the adapter is still missing, or the kernel log says the chip has no firmware, and only for packages apt offers (`bluez-firmware`, `pi-bluetooth`; `armbian-firmware` on Armbian).
- **Turn Bluetooth off again** puts the line back.
- Not yet tried on a real Pi.

## 0.1.116 (2026-12-25)

The tunnel **Purge** can now put the node back as it was before the tunnel setup. Two new steps:

- **Step 6, Put the system back as it was before the setup:** removes the packages that 44helper itself installed in steps 1 and 1a (firewalld, wireguard-tools, systemd-resolved and what came with them), their settings, the DNS setting and the opened ports, and restores `/etc/resolv.conf`. firewalld or systemd-resolved that was already installed but off is turned off again.
  - A package that was already there, that was installed by hand later, or that other software needs now stays, and the output says why.
  - `/etc/resolv.conf` gets its old content back. If that no longer resolves names, it gets the DNS servers in use.
  - The system users that polkitd and systemd-resolved made stay, as Debian leaves them.
  - The setup now records what it installs (`tunnel_setup.json` in 44helper's state folder). For a tunnel set up with an older version, the step reads apt's history instead.
  - It refuses while the tunnel is up or `wg0.conf` exists, and fails if names stop resolving.
- **Step 7, Delete the saved copies of wg0.conf:** removes the copies in the instmon library, which hold the private key. Leave it out to be able to load the tunnel back.

Config tab, USRP pair check:

- **No false warning about node 1921.** The check said "no bridge listens on 34018 ... goes nowhere" for Node Talker's own transmit node. Node Talker (or Node Recorder, when Node Talker is not installed) listens there, so the node now counts as paired. If neither is installed, the warning says that instead.
- **Verify with SysMon** no longer reports a disagreement over Node Talker's or Zello's node, which SysMon does not read.

Log:

- **No traceback** when a caller hangs up before the reply is sent.

## 0.1.115 (2026-12-25)

**Purge** on the Full and Split Tunnel tabs now takes everything of the tunnel away.

- **Step 1** also takes down a `wg0` that was started by hand. It says "down" only when `wg0` is really gone; before, a tunnel without a handshake counted as down, and step 2 then refused.
- **Step 2** also removes `wg0.conf.pre-replace`, the config before the last replace, which holds a private key. It removes `44net-tunnel.service` when 44helper wrote it.
- **Step 5** also puts back the netcheck changes and turns the wait-online service off again if 44helper had turned it on. The text no longer says that the tunnel stays enabled at boot when it does not.
- Steps 2 and 5 warn when Asterisk's `iax.conf` binds IAX to the tunnel's address, which can keep IAX from starting without the tunnel. The file is not changed.
- Each purge card turns green or red when its step ends. Before, a failed step looked the same as a finished one.
- The page says what stays: the copies in the instmon library, firewalld, systemd-resolved, wireguard-tools, the DNS setting and the LAN ports.
- **Enable tunnel** no longer stops with an error when `netcheck.service` runs a program instead of a text script.

## 0.1.114 (2026-12-24)

New **Remote Access** tab: this node's XFCE desktop on an Android phone, with xrdp (RDP).

- **Preflight** checks the system, XFCE, the dependencies, a login user with a password, the LAN address, disk space, memory and port 3389. **Set up the dependencies** installs what is missing, a small XFCE included.
- **Install steps**, run like on the other tabs: dependencies, local network only, install, settings, start, turn off. **Uninstall** removes xrdp and 44helper's files; XFCE stays.
- **Local network only** comes before the install. systemd refuses every address that is not private, so a public 44Net address does not expose it. If the system cannot enforce that, the later steps do not run. An xrdp that was already running without the limit is stopped.
- Encrypted connections only, root refused, and a certificate made on the node. The phone gets its own desktop, also while the same user is logged in on the HDMI screen.
- **Test** card for after the install: services, a real encrypted connection, settings, login user, firewall, and that the local-only limit is in force.
- When the login screen shows, the cursor goes to the password box.
- 3389/tcp is known on the Ports tab as a LAN-only port.
- **Install uses less memory.** The installer gives back its memory before it starts the new service. Before, both were in memory at once, which could be too much for a 512 MB Pi.
- **Remote Access, step 2 and the Test card:** when systemd is too slow to answer, the check tries again (three times at most) and then says so. It never counts as proof that the limit works.

## 0.1.113 (2026-12-24)

**Undo** on the Health and fixes card. Every fix there can now be put back.

- It undoes the last change: **Set the boot order**, netcheck fixes, /32, keepalive, DNS Off, PreDown, the tunnel-server route, **Start them** (stops those services again) and any wg0.conf change made by **Restart tunnel**. Up to 10 changes are kept, newest first.
- It puts back the files as they were, disables at boot what the fix enabled, and does not restart the tunnel.
- A file changed again after the fix is left as it is, and the output says so.
- The record is in 44helper's state folder, readable by root only (it can hold a copy of wg0.conf), and is removed when wg0.conf is purged.
- Changes made before this version are not recorded. For those, **Remove** on the boot-order card still works.

## 0.1.112 (2026-12-24)

**Finish** card on the ASL3, DVSwitch, SVXLink and M17 tabs, for adding one system without the Travel Node or Magic Box tab.

- It runs four things in order: the wiring fixes 44helper can make by itself, the ports, a restart, and the final check of every tab. What it cannot fix is listed.
- The ports follow the tunnel the node has now, not the build form. As in the build's ports step, ports of systems that are not installed are closed.
- It restarts only ASL3 and that system. A service you turned off stays off.
- **Preview** shows the changes first. It needs the system to be installed, and does not start while another job runs.
- It does not set a node number, callsign or password.

## 0.1.111 (2026-12-24)

Three optional tick boxes in the Travel Node and Magic Box form, under **Extras**, all off by default. Each is done by a new step before **Restart the services**, also in **Run the rest**. A step whose box is not ticked shows done and changes nothing.

- **Write less to the SD card:** noatime on the root filesystem, and man-db.timer off.
- **Keep logs in memory only:** the journal in memory and rsyslog off. No log survives a reboot, crash or power loss.
- **Bluetooth audio:** the packages and the Bluetooth tab's Set up. Pairing stays on that tab. A node with no Bluetooth adapter gets a warning, and the later steps go on.

Clearing a tick later undoes nothing; Revert is on the System Optimization tab.

## 0.1.110 (2026-12-24)

Travel Node and Magic Box have two new steps, also part of **Run the rest**.

- **System packages**, right after the Preflight. It installs the required packages that are missing, before the tunnel and the systems need them. firewalld and systemd-resolved still come with the tunnel steps, and a network manager is never installed. The recommended and optional packages keep their button.
- **App Auth**, after ASL3 and the IAX port. It is done at once when extensions.conf already has the new web-app login, or has no `[allstar-public]` context. Otherwise Run updates the ASL3 packages, and replaces the context only if the packages did not. A copy of extensions.conf is kept, and Undo is on the App Auth card.

## 0.1.109 (2026-12-24)

Travel Node and Magic Box stop less often.

- **The node is made for you.** When rpt.conf has no public node, **Set the callsign, node number and IDs** makes it from the form, so `asl-menu` is no longer needed. ASL3's untouched sample node 1999 is renamed, as `asl-menu` does; if 1999 is in use, a new node is added. It writes rpt.conf, simpleusb.conf, the sample registration line, Allmon3 and, if needed, `chan_simpleusb` in modules.conf. The node is SimpleUSB with `duplex = 1` (simplex radio or hotspot). An automatic Config Save is made first, and Preview shows every change.
- **`NODE=` in extensions.conf** is set in the same step, only when the dialplan uses `${NODE}`.
- **Wiring checks** also show port clashes, gateway port pairs and the Analog_Bridge audio pair. These are warnings and do not hold back later steps.
- **New step: Final check**, before the Restore point. It lists every warning the other tabs show, also at the end of **Run the rest**.

## 0.1.108 (2026-12-24)

- **`NODE=` in extensions.conf is only warned about when the dialplan uses `${NODE}`** (included files count). Before, a stock file with no `NODE=` line showed a warning.
- **Nodes tab: a card to fix it.** When the dialplan uses `${NODE}` and the line is missing, or names a node this box does not have, type the node number (the local one is filled in) and save: the line goes under `[globals]`, a copy of the old file is kept, and the dialplan is reloaded.

## 0.1.107 (2026-12-23)

- **Red dot on tabs with warnings**, also on tabs you have not opened yet. The tab itself lists its warnings at the top (Overview and Boot already list theirs). Nothing pops up.
  - **Overview:** any warning of its self-check. **Ports:** a tool's port open in the 44Net zone. **Full / Split Tunnel:** tunnel health, boot order, wg0 in the allstarlink zone.
  - **Nodes:** its guardrail warnings. **Config:** port clashes and gateway or USRP pairs that do not match. **Boot:** its findings.
  - **Update:** a reboot that is due, the App Auth change still missing. **Bluetooth** (only once Set up has run): service blocked or stopped, no adapter.
  - **Services:** a service that stopped with an error. **ASL3, DVSwitch, SVXLink, M17, Ampersand, Cloudflare, Zello, Claude Remote:** a masked service, unless you chose to keep it masked.
- The node checks at most once a minute (the boot findings every 10 minutes), only while the page is on screen, and again a few seconds after you change something. New route `GET /api/tab_warnings` (login required).

## 0.1.106 (2026-12-22)

- **Copy output on every output box.** Each box that shows what a command printed has a **Copy output** button that copies just that text, all of it. It is greyed out until there is output. The terminal window has one too. **Copy** (command and output) and **Copy command** stay as they were.
- **Bluetooth, Set up:** when the node has no Bluetooth adapter, Set up says why and what to do (`dtoverlay=disable-bt` in config.txt, a reboot that is still due, or a USB adapter) instead of "No default controller available".

## 0.1.105 (2026-12-22)

- **Bluetooth, Set up:** when the Bluetooth service is masked (blocked from ever starting), Set up now lifts the block and starts it. Before, it failed with "Unit bluetooth.service is masked" and then waited 30 seconds for an adapter that could not answer. The card says so before you press Set up.
- If the service still does not start, powering on the adapter is skipped and the reason is shown.

## 0.1.104 (2026-12-22)

- **Update tab, Upgradable Packages:** the list is hidden at first. A **Show** / **Hide** button opens it, and the card always says how many packages can be upgraded. This is a release: a new button.

## 0.1.103 (2026-12-22)

Reliability fixes from an external audit. Each point was checked against the code first. This is a release.

- **An unexpected error in an action** now answers with a message on the page and a line in the Actions Log. Before, the connection just closed.
- **A damaged `44helper.conf`** is moved aside as `44helper.conf.damaged-<date>` and 44helper starts with the default settings. Before, the service could not start. A port that is not a valid number falls back to 9997.
- **Router port forward:** the rule is added, saved and loaded in one go. If it cannot be finished, the unfinished rule is removed from the router again. If only the reload failed, the page says the rule is saved, so it is not added twice.
- **After a fix**, a check that was already running can no longer put the old result back on the page.
- **wg0.conf:** `AllowedIPs = ::/0` on a line of its own is also removed when the tunnel has no IPv6 address (it stays when it is the only entry). Changing an address to /32 no longer matches part of a longer address.
- **Installing and removing:** `systemctl` calls have a time limit and a clear message. Installing says so when the firewall port is open now but was not saved for the next reboot.
- **Files** (sessions, firewall zones, backups, the service file) are written under a random temporary name, readable only by their owner until they are complete.
- **Port fields** in the install steps accept 1 to 65535 only.
- Unit states are matched by name when `systemctl` answers for fewer units than asked.

## 0.1.102 (2026-12-22)

Copy the command of any install and run it in a terminal instead. This is a release: new buttons and two fixes.

- **Copy command** on every install, purge and update step (ASL3, DVSwitch, SvxLink, M17, Ampersand, Cloudflare, Zello, Claude Remote, Update and the tunnel steps that are one command). It copies only the command, ready to paste into Terminal Monitor or an SSH session; the **Copy** button beside it still copies the title, command and output for a report. The command is wrapped in `sudo sh -c '...'` where needed, so it runs as 44helper runs it and cannot close your terminal. A step you do by hand is copied exactly as shown. Values you typed in the step's fields, passwords included, are in the copied text.
- **Bluetooth** has **Copy install command** before you start.
- **While a job runs and after it ends**, the Bluetooth, Travel Node, Magic Box, AppAuth, System Optimization and repair consoles show **Copy command** for the command that is running, also after 44helper restarts. It reminds you to let a running install end first, because two cannot run at once.
- Steps that 44helper does itself (writing a config file, for example) have no single command, so they have no such button.
- **Fixed: a step with a command of several lines** (ASL3 step 13, for example) was refused when you pressed Run, as if its command had been changed on the page.
- **Fixed: a field marked optional** can be left blank; it asked you to fill in all fields.

## 0.1.101 (2026-12-22)

Download progress on package installs, like a normal terminal. This is a release: new live status on the job consoles.

- **While packages download** the last line shows a bar, how much of the total has arrived, the speed, the time left and the files in progress. **While they install** it shows a bar and the step count.
- **A stuck download says so:** after 20 seconds with no new data it reads "No data for 25 s. The connection may have stopped." It only tells you; it does not stop the install.
- Every step that installs with `apt` as a background job has it, on every tab, including the Bluetooth card and the Build tab. Steps that download with `curl`, `git` or `pip` look as before.
- The console follows the newest line while the progress shows. Scroll up and it stays where you put it.
- The progress is worked out from `apt`'s own messages and the size of its download folder, so no install command changed.

## 0.1.100 (2026-12-22)

The Bluetooth pairing code moved into `shared/confio.py` so SysMon uses the same copy. This is a release: code layout changed; the tab works as before.

## 0.1.99 (2026-12-22)

Bluetooth tab. This is a release: a new tab and two new routes.

- **Detect:** the adapter, rfkill blocks, `dtoverlay=disable-bt` in `config.txt`, the packages, the BlueZ service and the audio services.
- **Install:** `bluez`, `pipewire`, `pipewire-pulse`, `wireplumber`, `libspa-0.2-bluetooth`, `pulseaudio-utils` and `rfkill`, as a background job with `--no-remove`.
- **Set up:** unblocks and starts Bluetooth, keeps a login user's audio services running without a login (linger), turns off WirePlumber's seat monitoring so headset audio works headless (0.4 and 0.5 settings; removed by the uninstaller), and powers on the adapter.
- **Devices:** scan, pair and connect, disconnect, forget, and switch between headset (mic and speaker) and music modes. A headset goes to headset mode after connecting.
- **Not included:** node audio is not routed to the headset, and its buttons do not key the transmitter.
- New routes `GET /api/bluetooth/status` and `POST /api/bluetooth/action` (login required; the actions need root).
- Not yet tried with a real adapter or headset.

## 0.1.98 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Logs:**
  - **Actions Log tab, Session log:** **Download log** saves the whole `44helper.service` journal (the in-memory lines when there is none); **Copy last 200** copies oldest first, under a header line.
  - **Troubleshooting: bridge startup (netcheck):** **Download netcheck log** saves the whole `netcheck.service` journal; **Copy last 200** copies the last 200 lines of this boot.
  - New route `GET /api/log/download[?which=netcheck]` (login required).
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.1.97 (2026-12-14)

chan_svx: a warning for AllStarLink before 3.3. This is a release: the ASL3 tab's chan_svx check and install steps print a new warning.

- **Older AllStarLink warned.** **chan_svx: check this node** and **chan_svx: install** read the installed `asl3-asterisk` version. On Asterisk 20 (AllStarLink 3.0 to 3.2) they warn that chan_svx 0.3.2 was released for AllStarLink 3.3 and later (Asterisk 22) and has not been tried there, and suggest updating ASL3 first or keeping the SvxLink USRP bridge. chan_svx's build options and the Asterisk functions it uses do match those releases (checked against the published packages), so the install step only warns and still installs.

## 0.1.96 (2026-12-14)

App Authentication card: gaps closed. This is a release: what the card shows and how its fixes work changed.

- **Not needed.** A node without ASL3 (`asl3-asterisk-config` not installed), or with no `[allstar-public]` context at all (it takes no web-app calls), now reads **Not needed**: the card says why, sits at the bottom of the tab and offers no fix. Before, it stayed red at the top.
- **Quiet mode for step A.** **A. Update ASL3 packages** has a **Run in quiet mode** box (ticked), like the tab's other package steps: node services are paused, the job runs at low priority and keeps going if 44helper restarts.
- **Server not reached.** When the file and dialplan are ready but api.allstarlink.org can't be reached, the header reads **Ready, server not reached** (amber) instead of a green Ready.
- **Files kept byte for byte.** The fix and Undo read and write extensions.conf without changing bytes that are not UTF-8, so the backup and the restored file are exact copies.
- **Undo warns about later changes.** If extensions.conf changed after the fix, the card says so and Undo asks with a warning that those changes are lost too.
- **Context in an included file.** When `[allstar-public]` is in a file extensions.conf includes, the ASL3 tool now keeps its own copy of that file (`.pre-appauth`), and the result says so; Undo puts back extensions.conf only.
- **Small screens.** The long AppAuth address and the check lines wrap instead of running off a narrow window.

## 0.1.95 (2026-12-14)

AllStarLink App Authentication. This is a release: a new card and two new routes on the Update tab.

- **App Authentication card (Update tab).** From 2026-12-05 the AllStarLink web and phone apps sign in to a node through AppAuth; old web-phone apps stop on 2027-06-03, and nodes without AppAuth stop accepting apps on 2027-12-06 (the card shows the days left). The card checks, reading only: that `[allstar-public]` in `/etc/asterisk/extensions.conf` (or a file it includes) asks `api.allstarlink.org/v1/appauth/validate`, ignoring comments; that the running dialplan has it too; that `func_curl` is loaded; that api.allstarlink.org answers on port 443 (name, connection and TLS, nothing sent); and the `asl3-asterisk-config` version (3.10.9 is the first with AppAuth). It sits at the top of the tab while the node is not ready and at the bottom once it is.
- **Fixes, each asked first.** **A. Update ASL3 packages** runs `apt-get update`, then upgrades only the installed `asl3*` packages, keeping changed config files (confdef/confold), as a package job with the usual package checks; the new `asl3-asterisk-config` rewrites the old `authwebphone.pl` lines itself, and the job reloads the dialplan. **B. Reload dialplan** when the file has AppAuth but Asterisk has not loaded it. **C. Fix [allstar-public]** is offered only after step A has run and AppAuth is still missing: it keeps a copy as `extensions.conf.44helper-bak`, runs the package's own `asl3-appauth-update` when it is there, and otherwise replaces only the `[allstar-public]` context with the package's new copy (`extensions.conf.dpkg-dist`) or the ASL3 3.10.9 one, then reloads the dialplan and checks again. **Preview the fix** shows the change and writes nothing; **Undo the fix** puts the copy back. It never adds a context that is not there, and never uses the HamVOIP-only hotfix script from the AllStarLink notice.
- **New routes.** `GET /api/appauth/status` and `POST /api/appauth/action` (login required; the actions need root).
- **Popups stay on screen.** The terminal box keeps at least 8 px from the window's edges at any size.
- **Pi Zero 2 W config bundle 1.1.0.** `configs/pi02w/` now carries the AppAuth `[allstar-public]` context, so a full config replacement no longer puts the old one back.

## 0.1.94 (2026-12-12)

SvxLink callsign suffix. This is a release: a new Build-form field and a change in how the callsign is set everywhere.

- **Magic Box: SvxLink callsign suffix.** A new optional field on the Magic Box form. Blank (the default) keeps the callsign alone; `M` makes step 8 set SvxLink's callsign to CALL-M, so the reflector sees a login of its own. 1 to 3 letters or digits, as step 8 accepts; a leading `-` is dropped. The reflector status check compares with the full callsign.
- **Set everywhere keeps the suffix.** SvxLink's SimplexLogic, RepeaterLogic, ReflectorLogic and UsrpLogic callsigns use the new shared `svx` form: setting the callsign everywhere to KD8ABC turns KD8PGK-M into KD8ABC-M and KD8PGK into KD8ABC. The EchoLink module keeps its own form.

## 0.1.93 (2026-12-11)

Safe saves. This is a release: two files are now saved the same way as the rest.

- **Build settings saved safely.** `/etc/44helper/build.json` (the Build form) and `build_marks.json` (the build marks) are now written with the shared `atomic_write` (a random temporary name opened without following links, the file and folder flushed to disk) instead of a fixed `.tmp` name. Both stay 0600; what they hold is unchanged.

## 0.1.92 (2026-12-11)

Old copies retired (phase 4). This is a release: files the tool used to keep for old versions are no longer written or read.

- **Node Listen file retired.** Changing the node number no longer looks for `/etc/asl_dvs/nodelisten.conf` (Node Talker 0.17.8 removes that old link).

## 0.1.91 (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/44helper.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.
- **Owned system files.** At start (as root) the tool lists the system drop-in files it may write, as patterns, in `/var/lib/asl_dvs/owned_files.json` with the files that exist now (shared `owned_record`). The uninstaller 1.12.0 removes what is left of them.

## 0.1.90 (2026-12-11)

Files reorganized (phase 2). This is a release: where the tool keeps its files changed.

- **Settings folder moved to `/etc/asl_dvs/44helper/`** (was `/etc/44helper/`, 0700) and **working data to `/var/lib/asl_dvs/44helper/`** (was `/var/lib/44helper/`: `boot.log`, `boots/`). Each old path is left as a link to the new place, so older versions, the other tools, the installer, bootstrap, confgetter and confputter keep finding everything. The move runs as root when the tool starts or installs (shared `move_dir` and `move_file`, `shared/confio.py`); it never moves over an existing folder, and if a rename is not possible the new path is made a link to the old folder instead. The scripts 44helper writes for SvxLink, the reflector and boot keep their old paths and work through the links.

## 0.1.89 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **A targeted edit to a config file is written atomically** with the shared `atomic_write` (`_apply_targeted_conf_edit`, the config editor's one-line change). The file was rewritten in place, so a power cut during the write could leave `rpt.conf` or another Asterisk file cut off. The file keeps its owner and mode, and the backup copy is still made first.

## 0.1.88 (2026-12-10)

The Config tab in a working order, and no work done twice between the install tabs and the Config tab. This is a release: steps now run the Config tab's code, a new route and a fix to the Travel Node build.

- **Config tab, in order and numbered:** 1 Restore point, 2 Create Config Save, 3 Identity, 4 Private nodes, 5 Digital-mode gateways, 6 Port check, 7 Restart services, 8 Restore, 9 Full config replacement, 10 Finish: reinstall the tools and reboot. The banner points at card 1.
- **Removed from the install tabs, because the Config tab does it:**
  - DVSwitch: **Set Callsign / DMR ID / BrandMeister password** (the Identity card sets the same values in the same files). The web-server clash steps are now 10 and 11 (Bookworm) and 12 and 13 (Trixie).
  - SvxLink (USRP build): **(Optional) Change the callsign**. Cockpit is now steps 12 and 13.
  - ASL3, DVSwitch and M17: **Save original configs as Restore point**. Each install list now ends with a **Next: save the Restore point** card with a button to the Config tab.
  - Kept: the package SvxLink **Set Callsign** step. The Identity card does not write `/etc/svxlink/svxlink.conf`, so that step is not a duplicate.
- **M17 step 5 uses the private-node code.** It adds node 1917 (or the number typed) as a private node with `USRP/127.0.0.1:LocalPort:DstPort` read from `USRP2M17.ini` (34008/32008 by default), the way the Config tab's Private nodes card does, instead of its own script. If USRP2M17 is already wired to a node, nothing changes. A node added by an earlier version (lines tagged `44helper M17`) is left as it is. **Purge step 1** removes the node either way: through the private-node code, or the old script for the old tags. Restart Asterisk (install step 6, purge step 2) uses the Config tab's restart. The separate save step is gone; sudoers is step 7 and Cockpit steps 8 and 9.
- **DVSwitch "Enable the digital-mode gateways at boot"** (Bookworm 6, Trixie 8) runs the Config tab's Digital-mode gateways code instead of a copy of it. The card's note says so.
- **SvxLink bridge node card moved to the SVXLink tab** (USRP build, after the steps), with Preview, Add, Restart and Remove and its state from the new `GET /api/svxlink/bridge`. Step 8 is now **Switch UsrpLogic on and set the callsign**: it no longer asks for ports (32000/34000, the mirror of node 1900) and points at the bridge card. The Config tab no longer has the card. The Magic Box points at the SVXLink tab for it.
- **"What is listening now" moved to the Ports tab.** The Config tab's Port check says so and has a button to the Ports tab.
- **Fix: the Travel Node / Magic Box build could not run a step that runs 44helper code.** Such a step had no command and failed with "No command text provided" (DVSwitch Bookworm step 7, *Start DVSwitch after the network is ready*, was one). The build now runs these steps in the program, with their fields.
- Tests: `ci/test_h44_identity.py` (`M17Node`, `StepActions`, `SvxBridgeState`), `ci/test_h44_install.py` (a 44helper-code step runs in the build), `ci/test_h44_values.py`, `ci/test_h44_svx_reflector.py`, and the step-card golden file.

## 0.1.87 (2026-12-10)

Zello on the Overview, in more detail. This is a release: the Overview reads the bridge's log and rpt.conf.

- **Overview, Installed software card:** the Zello bridge row now also shows the bridge source (upstream or the G4ZWH fork), the channel, the login state while the bridge runs (logged in and channel ready, waiting for the channel, not logged in, or the problem from the log such as not authorized or kicked), and the bridge node with its USRP ports, or that card 7 on the Zello tab still needs doing. Never the password. A failure to read them is a note on the row, not an error.
- Tests: `ci/test_h44_zello.py` (`OverviewNotes`) and a check in `ci/test_zello_live.py`.

## 0.1.86 (2026-12-10)

Zello stage 6 of 6: start, verify, the rest of the purge, and Zello on the Overview and Services tabs. This is a release: a new step, a new card and a new route.

- **Step 8, Start the bridge and wait for Zello:** enables the bridge at boot and restarts it (so it reads the saved settings), then waits up to about 25 seconds for `Logged in!` and `Channel is ready` in the log of this start, shows that log, and fails with a pointer to the Verify card when the login did not come up. It runs only once the bridge node (card 7) is wired.
- **Verify card (9), read-only:** service running; starts at boot; restarts after a crash (`RestartSec=2`, no start limit); the bridge node wired; **the running bridge received exactly the saved values** (its environment compared with the settings file key by key, names only, never values); logged in with the channel ready, from the log, with a plain answer and fix for not authorized, no answer, kicked (signed in elsewhere), woodpecker protection and channel not ready; with the G4ZWH fork, its status page on 127.0.0.1:8099.
- **Purge:** step 3 now says the bridge node stays in rpt.conf (remove it on card 7). New step 4, **Optional: delete the saved Zello account too**, is not run by the automatic purge and asks first; the default keeps the account so a reinstall needs no retyping.
- **Overview:** the Installed software card lists the Zello bridge (found by its program or service). **Services:** `asl-zello-bridge.service` in a Zello group.
- Route: `GET /api/zello/verify`. Tests in `ci/test_h44_zello.py`: log lines to plain answers, running values compared by name only (no value in the answer), start refused until the node is wired, the start command passes `bash -n`, the account purge step is never automatic; the step-card golden file updated for the Zello lists.

## 0.1.85 (2026-12-10)

Zello stage 5 of 6: the Zello bridge node. This is a release: a new card that changes rpt.conf, the bridge settings and the port scan.

- **Zello bridge node card (7).** **Add Zello bridge node** adds a private node with a USRP channel through the Config tab's own private-node code, like Add SvxLink bridge node: node 1918 and `USRP/127.0.0.1:34012:32012` by default, or the next free node number and port pair when those are taken (a typed number is used as given); the quiet bridge profile (no telemetry, no hang time, no courtesy tone); the template of the main node; the dialplan and `[nodes]` lines. The current files are saved first as an automatic copy. **Preview** shows the rpt.conf changes and writes nothing.
- **The bridge's ports follow the node.** After rpt.conf, `USRP_RXPORT` (the bridge listens) and `USRP_TXPORT` (the bridge sends to Asterisk) are set in the bridge's settings file and kept for the account card. That file is written on its own, never through the preview diff, so the password is never shown.
- **Already wired** is recognised (a node whose `rxchannel` matches the bridge's ports): the card shows **Wired: node N** and changes nothing; ports that do not match are shown as such. **Remove bridge node** takes out a node 44helper added. **Restart Asterisk** restarts the ASL3 services (after a question).
- **Zello in the USRP scan.** The Config tab's USRP pairing and port checks now read the bridge's settings (`USRP_RXPORT`/`USRP_TXPORT`), so its node shows as paired with Zello and its port counts as taken. The preflight shows a wired node as passed.
- Route: `POST /api/zello/node` (`bridge_preview`, `bridge`, `remove_preview`, `remove`, `restart`); `GET /api/zello/status` gains `wiring`. Tests in `ci/test_h44_zello.py` with a sample ASL3 rpt.conf: preview writes nothing and never shows the password, add wires the node and sets the ports (file stays 0600, password kept), a second add changes nothing, taken node and ports move to the next free pair, remove takes the node out.

## 0.1.84 (2026-12-10)

Zello stage 4 of 6: the install steps. This is a release: new steps that install packages and the bridge, and a new route.

- **Steps 3 to 6**, each with its command shown, Copy, and live output like the other install tabs: **Install the packages** (the Opus, Ogg, FLAC and Vorbis libraries PyOgg loads, git, python3-venv, python3-pip, openssl); **Download the bridge** (clones the chosen source into `/opt/asl-zello-bridge` and checks out its pinned commit; a folder there that is not a git download is moved aside, never deleted; running it again moves to the pinned commit); **Python setup, PyOgg and the bridge** (the bridge's own venv and pip; PyOgg from its source because the PyPI package is a pre-release pip will not pick; the bridge reinstalled each time so a new commit is used; ends by loading PyOgg, PyJWT, aiohttp and cryptography); **Install the service** (the bridge's own unit with Windows line endings removed, plus `10-restart.conf`: `RestartSec=2` and `StartLimitIntervalSec=0`, because upstream's unit restarts with no delay and systemd gives up after a few quick crashes). The service is not started yet.
- **The install steps run only when the preflight passes and the account card is complete**, checked on the node, not only on the page: a refused step says which preflight check failed or what the account still lacks.
- **Remove the Zello bridge** (runs the purge steps in order, after two questions): stop and disable the service, remove the unit and the restart settings (the saved account and key are kept, so a reinstall needs no retyping), remove `/opt/asl-zello-bridge`. The shared libraries are left.
- The masked-service guard covers `asl-zello-bridge.service` on this tab (`zl`), and a failed step offers the usual repair help.
- Routes: `GET /api/zello/script`, `POST /api/zello/action`. Tests: the gate in `ci/test_h44_zello.py` (refused until the preflight passes, refused until the account is complete, a purge always goes through, steps pinned and on one line); the Zello lists in `ci/test_h44_stepcards.py` and its golden file; `_ZL_SCRIPTS` in `ci/test_ci.py`. The download and service commands were also run against temporary paths and a local git repository.

## 0.1.83 (2026-12-10)

Zello stage 3 of 6: **Test account** logs in to Zello once with the saved account, before anything is installed. This is a release: a new action that connects to Zello.

- **Test account** (on the account card once something is saved, after a question) makes the same login the bridge makes and disconnects: for Friends & Family a token signed with the saved key (RS256, `iss` and a 5-minute `exp`, signed with `openssl dgst -sha256 -sign`), then `logon` with the username, password and channel over `wss://zello.io/ws` (Work: the saved Work address, no token). Nothing is installed and nothing extra is needed: openssl and Python's own `ssl` and `socket`.
- **Zello's own answer**, explained: logged in and the channel online (with the users online); logged in but the channel not online (join it in the app, check the spelling); **not authorized** (check the username and password, that the Issuer and Private Key came from the same Add Key, and the clock; Work: the network name); no answer in time; a failed secure connection (check the clock).
- The password, key and token are never shown or logged; the Actions Log gets one line (who, which server, logged in or failed). The last result and its time are shown on the card (`[zello] tested` in `44helper.conf`).
- Testing signs that account out of anywhere else it is signed in (the phone app, or a running bridge); the question says so.
- Tests in `ci/test_h44_zello.py`: the token verifies against the key's public half with openssl; a fake Zello server on a socket pair checks the handshake, masked frames, ping and pong, the logon payload and the channel status; not authorized and no answer are explained; a wrong handshake answer is refused. Found and fixed while testing: the handshake no longer throws away a frame the server sends right after it.

## 0.1.82 (2026-12-10)

Zello stage 2 of 6: the account card collects everything Zello needs before anything is installed. This is a release: a new card, a new route and new files written.

- **Zello account card** with a **Friends & Family (free)** / **Zello Work** choice and a checklist to tick first. Free: a dedicated account made in the phone app, email verified if the channel needs it, the channel joined and a test talk heard, signed out of the app, the developer profile submitted, and the Issuer and Private Key copied (the Sample Development Token is not used: the bridge makes its own tokens). Work: a network user allowed to talk, the channel name copied exactly, signed out of the app.
- **Fields:** username, password, channel; Free adds issuer and private key, Work adds the network name (which gives `https://<name>.zellowork.com` and `wss://zellowork.io/ws/<name>`). Optional: RX/TX gain, log level, and with the G4ZWH fork its time-outs and key-up lead-in (its status page is turned on at 127.0.0.1:8099).
- **Saved in one place each.** Account values and the password go straight into the bridge's own settings file, `/etc/systemd/system/asl-zello-bridge.service.d/override.conf` (0600), the file SysMon's Zello tab already reads and edits; lines that are not 44helper's are kept. The key goes to `/etc/asl-zello-bridge/zello.key` (0600, folder 0700), outside `/opt/asl-zello-bridge` so the install's download can run and the key survives a purge. `44helper.conf` keeps only the mode, the Work network name and the ticked items. The password and key are never sent back to the page ("Saved ✓", leave empty to keep).
- **Checks on Save:** every required field; the key is cleaned (Windows line endings, stray spaces) and refused if it is the sample token, has its lines joined, lacks its BEGIN/END lines or is passphrase-protected, then tested with `openssl pkey` before it replaces the saved one; an issuer that is a token is refused. A refused save writes nothing.
- **Escaping for systemd.** Values are written as `Environment=KEY="value"` with `%` doubled and quote marks and backslashes escaped, so a password with those characters reaches the bridge unchanged.
- **Forget saved account** removes the settings file and the key after a question.
- The card shows **Complete** or what is still missing (fields and unticked items). Stage 4's install steps need it complete.
- Route: `POST /api/zello/account` (`save`, `ticks`, `mode`, `forget`); `GET /api/zello/status` gains `account`. Tests: `ci/test_h44_zello.py` (escaping round trips, keeping other lines, key checks, file modes, blank fields keeping saved values, Work mode, the checklist, fork settings, forget).

## 0.1.81 (2026-12-10)

Zello stage 1 of 6: a new **Zello** tab with a node preflight. This is a release: a new tab, two new routes and new checks.

- **New Zello tab** (after Cloudflare) for the Zello bridge, asl-zello-bridge by G4IYT, on a private USRP node (1918, ports 34012/32012). Later stages add the account card, the install steps, the bridge node, start and verify, and the purge.
- **Bridge source** picker: **Upstream (mattmelling, default)**, pinned to commit `6d808ec` (2026-09-29, the tail-end cut-off fix), or the **G4ZWH fork** (extra reliability settings), pinned to `72b6df1` (2026-11-25). Saved in `[zello] source` in `44helper.conf`.
- **Preflight (read-only)**, re-checked with **Re-check**: ASL3 installed and Asterisk running; Debian Bookworm or Trixie; Python venv available; clock synced (Zello refuses a login token made with the wrong time); `zello.io` (or `zellowork.io` for Zello Work) reachable on port 443; free disk space; node 1918 and ports 34012/32012 free (otherwise the bridge node step will pick the next free ones); asl-zello-bridge not masked. A check marked **Fix first** blocks the install steps (stage 4). The result is kept for 30 seconds unless Re-check is pressed.
- Routes: `GET /api/zello/status`, `POST /api/zello/settings`. Tests: the Zello tab in `ci/test_h44_tabs.py`, the new POST route in `ci/test_h44_post.py`.

## 0.1.80 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the `/etc/shadow` check is tried, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).
- **Launcher** writes go through the shared `launcher_write`, an atomic write with a random temporary name, instead of a fixed `asl_dvs_launch.py.tmp` that two installs at once could both use; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.1.79 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.
- Shared code: `_glob_pyc`, `_prune_pyc`, `_pyc_for`, `_ws_frame` and `_WSProtocolError` are now copied from `shared/confio.py` (they import what they use themselves; same behaviour).

## 0.1.78 (2026-12-01)

chan_svx stage 3 of 3: the ASL3 tab can point a node at the reflector connection, restart Asterisk and check that it connected. This is a release: new steps that change `rpt.conf` and restart Asterisk.

- **chan_svx: point a node at the connection (rpt.conf).** Takes a node number. In that node's own stanza it comments out the current `rxchannel` (marked, so it can be put back) and adds `rxchannel = SVX/<node>`. It stops with nothing changed unless `svx.conf` already has a section with that number, `modules.conf` already loads `chan_svx` and `rpt.conf` has a stanza for the node. A node that used a radio interface (SimpleUSB, usbradio and so on) or the USRP bridge stops using it once Asterisk restarts; the step says which device it was. It asks first, and it does not restart Asterisk.
- **chan_svx: restart Asterisk.** Asks first, because every node on the machine drops its calls and links for a few seconds. Uses `astres.sh` when it exists, else `systemctl restart asterisk`, then reports whether Asterisk came back.
- **chan_svx: check the connection.** Read only. Shows the Asterisk version, whether the module is loaded (and, when it is not, the `chan_svx` and compile-time lines from the Asterisk log, which is how a build made for another Asterisk shows), and `svx show`, then counts the connections that say `CONNECTED`. It ends in error when the module is not loaded, no node uses it or none is connected yet; right after a restart, wait about 10 seconds and run it again.
- **chan_svx: switch a node back (rpt.conf).** Puts the commented old `rxchannel` back and removes the `SVX/` line, for one node. Stops with nothing changed when no saved line is found.
- **Uninstall switches nodes back first.** A new first step in the uninstall list does the same for every node the rpt.conf step changed, so removing the package never leaves a node pointing at a module that is gone. It changes nothing when there is nothing to switch back.
- **A warning when the USRP bridge is replaced.** If the node's old `rxchannel` was the USRP bridge and `svxlink-usrp` is running, the rpt.conf step says so and gives the command to stop it (`sudo systemctl disable --now svxlink-usrp`); it stays running but no longer serves that node. It also warns when `svxlink-usrp` logs in to its reflector with the same login the new connection uses, because a reflector drops one of two clients with the same login. Warnings only: the change is still made.
- **Every chan_svx step is marked "Optional, experimental".** The titles of the chan_svx steps (check, install, write svx.conf, turn on the module, point a node, restart, check the connection, switch back) and of the optional `svx.conf` removal say so, their notes begin with "Experimental: ... has not yet run on a real node ... Try it on a spare node first", and the install and rpt.conf confirmations say Experimental. The automatic switch-back at the start of the uninstall list is not marked: it is not optional.
- **Backups are never overwritten.** The `.44h-<date>` copies of `svx.conf`, `modules.conf` and `rpt.conf` (stages 2 and 3) get a number added when two changes happen in the same second.
- The later install steps move up by four (Appliance 18, Allmon3 steps 19 to 22, asl-menu 23, Restore point 24).
- Tests: `ci/test_h44_chan_svx.py` also checks the warnings (a stubbed `systemctl` and `svxlink.conf`) and the labels, and runs both rpt.conf scripts against temporary files (replace, node without a stanza line, radio node, repeat, refusals, round trip back to the original text) and the check command against a stubbed `asterisk`.

## 0.1.77 (2026-11-30)

chan_svx stage 2 of 3: the ASL3 tab can now write the reflector connection and turn the module on. This is a release: two new steps that change the node's config files.

- **chan_svx: write the reflector connection (svx.conf).** A form for the node number (the section name, as in `rxchannel = SVX/1999`), reflector host and port, the node's own login, its password, callsign, talkgroup and optional extra talkgroups to listen to. It writes `/etc/asterisk/svx.conf` (mode 640, owner asterisk), making the file when there is none. If the section exists only the keys on the form change, so tuning keys such as `rx_gain` and `tx_hold` and every other section stay; a changed file is first kept as `svx.conf.44h-<date>`. Login and callsign are made upper case, because the reflector is case sensitive. A login already used by another section is refused, since the reflector drops one of two clients with the same login. The password is not shown in the output and is not filled in from the SvxLink step (a node needs a login of its own). It does appear in the step's command while it runs, as with the other password steps.
- **chan_svx: turn on the module (modules.conf).** Turns on the commented `load = chan_svx.so` line the package leaves, or adds it inside `[modules]`, and comments out a `noload` line for it. The old file is kept as `modules.conf.44h-<date>`. Running it again changes nothing.
- **Nothing is restarted or connected yet.** `rpt.conf` is not changed and Asterisk is not restarted, so the module loads at its next restart and no node uses the connection until its `rxchannel` is `SVX/<section>`. Stage 3 adds that, the restart and a check with `svx show`.
- **Uninstall:** a new optional step, *Remove the chan_svx connection file (svx.conf)*, is not run automatically. `apt purge asl3-chan-svx` keeps `svx.conf` (the package does not own it), and it holds the reflector password. The step deletes it and the saved copies.
- Three new field rules for the form: `svx_host` (one host name, no port), `svx_login` and `svx_monitor`.
- The later install steps move up by two (Appliance 14, Allmon3 steps 15 to 18, asl-menu 19, Restore point 20). The asl-menu note in the uninstall list now names the step instead of its number.
- Tests: `ci/test_h44_chan_svx.py` now runs both scripts against temporary files (new file, existing section, extra sections, duplicate login, blank monitor, noload, repeat runs), and runs the whole form step through its own command.

## 0.1.76 (2026-11-30)

The ASL3 tab can install `chan_svx`, a channel driver that connects a node straight to an SVXReflector. This is stage 1 of 3: the module is installed, not yet set up or loaded. It is a release: new steps that change the node.

- **Two optional steps after "Install node database / TTS utilities":** *chan_svx: check this node* (read only: Debian release, processor type, `asl3-asterisk` and `asl3-chan-svx` versions, module file, `modules.conf` and `svx.conf` state, and whether a package exists for the node) and *chan_svx: install the SVXReflector channel driver*.
- **Source and pinning.** The package is `asl3-chan-svx` 0.3.2 by SA7AUX (GPL-2), from [f5vmr/asl-chan-svx](https://github.com/f5vmr/asl-chan-svx). It is a third-party package, not part of AllStarLink, so the step asks first. The download is fixed to one commit of that repository, and each of the four builds (Debian 12 or 13, arm64 or amd64) has its SHA-256 pinned in 44helper; a file that differs is not installed. A newer package needs a new 44helper release.
- **What it will and will not do.** It needs `asl3-asterisk` installed and 64-bit Debian 12 or 13. On 32-bit (armhf) it stops and says a 64-bit OS is needed; there is no 32-bit build. It installs `chan_svx.so`, `/usr/bin/svxmixer` and `/etc/asterisk/svx.conf.sample`; the package adds only a commented `load` line to `modules.conf`. Nothing is loaded, no reflector is contacted, `rpt.conf` and `svx.conf` are not touched. The module was built for `asl3-asterisk` 22.9.0; on another Asterisk it refuses to load when enabled later.
- **Uninstall** also purges `asl3-chan-svx`.
- The later install steps move up by two (Appliance 12, Allmon3 steps 13 to 16, asl-menu 17, Restore point 18). The Magic Box bundle plan is unchanged: it does not run these steps.
- Stages 2 and 3 (write `svx.conf`, enable the module and set `rxchannel`, verify with `svx show`) come in following releases.
- Tests: `ci/test_h44_chan_svx.py` (new), and the recorded ASL3 step lists in `ci/golden/h44_stepcards.json`.

## 0.1.75.1 (2026-11-23)

The Cloudflare tab names Node Talker. This is a cosmetic build: text only, so the file name stays and it does not go to stable on its own.

- **Public Hostname step and quick tunnel:** the examples list port 8993 for Node Talker beside the dashboard, SysMon and instmon, and the quick-tunnel prompt names it.
- **Node Talker has its own internet switch** (Node Talker 0.13.0): the step says to tick Allow logins from the internet in its Setup tab, where it shows the tunnel and its address.
- Nothing else changes.

## 0.1.75 (2026-11-22)

The Overview tab loads faster and asks the node for less. This is a release: how the status is gathered changed.

- **Checks run side by side.** The WireGuard, firewall, installed-products, Asterisk registration, endpoint and health checks used to run one after another, each starting its own program. They now run together, so the first load takes about as long as the slowest one.
- **Asterisk registrations are kept for 15 seconds.** `asterisk -rx "rpt show registrations"` was the slowest call and ran on every refresh. Re-check still asks again at once.
- **One answer for every asker.** The page's refresh and the live-update watcher shared nothing and each built the status. They now share one result that is at most 4 seconds old, and requests that arrive together wait for it instead of repeating the work. Any change you make (a button that posts) clears it, so the next refresh is fresh.
- **Warm start.** The first status is built when 44helper starts, so the first page after a login or a restart does not wait for every check to run cold.
- Nothing on the page itself changes.

## 0.1.74 (2026-11-18)

Two fixes found by an audit of the Magic Box tab.

- **Saving one Build tab no longer clears the other's fields.** Both Build tabs share one saved Preflight, and a save rebuilt it from the defaults, so saving the Travel Node form wiped every field only the Magic Box has: SvxLink use, reflector host, port, talkgroup, monitored talkgroups and the reflector password. A save now keeps the fields the tab did not send, and still changes or clears the ones it did. Nothing else about saving changes: Clear the form still goes back to the defaults, and loading a Build Save still fills the form from the file alone.
- **The build report said "reflector answers: None"** when the reflector had not been probed. It now says "not checked", as the SvxLink card on the page already did.

## 0.1.73 (2026-11-18)

Run the rest writes into the step cards. This is a release: the page's JavaScript and one result message change. It is stage 5, the last, of putting the whole build on one tab.

- **Run the rest across the cards.** While it runs, each step's part of the output ("== Step name ==" and its lines) is written into that step's own card, and kept there like any step's output. A step's own sub-headings (an install's "== ASL3 step 1: ... ==", the tunnel steps, the wiring parts) stay in that step's card with the rest of its output. The top console keeps only the summary line (which step it stopped at, or "Every step is done").
- **The stop message.** "Stopped at X: do it on its own tab" now reads "do it in its card or on its own tab", because the install and tunnel steps can be done in their cards.
- **Mode switching.** Changing the tunnel mode and saving the form reorders the cards; open step sections stay open and every list goes back to its tab before the cards are redrawn. A headless check across all four modes on both tabs found no duplicate ids and no script errors.
- **Tests.** `ci/test_h44_cards.py` now checks the card order and the sections for every mode on both tabs, the splitting of the output, and the poll that fills the cards.

## 0.1.72 (2026-11-18)

The tunnel inside the build cards. This is a release: the page's JavaScript changes. It is stage 4 of putting the whole build on one tab.

- **Tunnel cards.** The Tunnel card has a collapsed "Show the steps" section with the tunnel tab's own step list (the tunnel steps and the cards under them); the Full tunnel exceptions card and the Half tunnel card have "Show the card". A full-tunnel build takes the Full Tunnel tab's list, any other mode the Split Tunnel tab's.
- **Same as the tab.** The lists and cards are the tunnel tabs' own, moved into the build card while the Build tab is open and moved back when you leave, so their state and running jobs are shared. The Half tunnel card refreshes when it is moved in.
- **Click order.** Opening a tunnel tab now puts the lists back before the tunnel tab takes its cards, so the half-tunnel card is not left in the build card.
- **SvxLink.** The Magic Box wiring step keeps its Run button and the Reflector and checks steps are part of the SvxLink step list added in 0.1.71, so they need nothing more.
- **Tests.** `ci/test_h44_dock.py` covers the tunnel, half and exceptions docks, the mode choice and the click order.

## 0.1.71 (2026-11-18)

The install steps inside the build cards. This is a release: the page's JavaScript changes. It is stage 3 of putting the whole build on one tab.

- **Steps in the card.** The ASL3, DVSwitch and M17 cards (and SvxLink on the Magic Box) have a collapsed "Show the steps" section. Open it and the tab's own step list appears in the card, with the same Run, Copy and output on every step, so the build never leaves the tab.
- **Same steps, not a second copy.** The list is the install tab's own list, moved into the card while the Build tab is open and moved back when you leave. Its state, running jobs and output are the same in both places, and the distro is the one chosen on the install tab.
- **On demand.** Nothing loads until a section is opened; opening one loads only that tab's data. A mode change hands the lists back before the cards are redrawn and keeps open sections open.
- **Tests.** `ci/test_h44_dock.py` runs the real dock code on a small DOM stub; `ci/test_h44_cards.py` checks the sections.

## 0.1.70 (2026-11-18)

One step-card renderer for the install tabs. This is a release: the page's JavaScript changes. It is stage 2 of putting the whole build on one tab. What the tabs show does not change.

- **Shared renderer.** `stepCardsHtml` draws the step cards for ASL3, DVSwitch, SvxLink, M17, AllStar/Node Talker (amp), Config Recovery and Config Saves. Each tab's `*RenderStepList` is now a short wrapper that passes its ids, its handlers and which kinds of step it has (by-hand block, restore point, Pi action, show-if fields).
- **Tests.** `ci/test_h44_stepcards.py` compares every step list, in every mode and distro, byte for byte with what the 0.1.69 code drew, plus synthetic steps for the kinds the real lists do not use.

## 0.1.69 (2026-11-18)

Every build step is its own card on the Travel Node and Magic Box tabs. This is a release: the page's layout and logic change. It is stage 1 of putting the whole build on one tab.

- **Order.** The Preflight is step 1, then one card per step in the order to do them, then the Build Save and Build Snapshot card. A Travel Node in half-tunnel mode has 23 steps; a Magic Box in the same mode has 27. The order changes with the tunnel mode as before.
- **The cards.** Each card has the step number, its title, a status pill (done, to do, waits, check or by hand), the detail line, Preview and Run where the step has them, and its own result console. The first open step is marked "Next". A card's result stays when the page refreshes, and a refresh only redraws a card whose text changed.
- **Progress.** The top card shows "n of 23 steps done. Next: ..." with Run the rest and Build report.
- **The old checklist.** It stays as a collapsed "Progress strip: every step in one list" at the bottom.
- **Radio and SvxLink details.** The Radio and Node Talker card and the SvxLink card are gone as separate cards; their tables are now inside the Radio step's card and the first SvxLink step's card.
- **Output.** A running install or tunnel job writes its live output into its own step's card. Run the rest, the Preflight installs and the report keep using the top console.
- **Words.** The page says "card" where it said "row", and the Preflight note now says that passwords you enter are kept until the reboot test is done (it still said none were kept).
- **Not yet.** The install and tunnel steps show their status and Run button; their own step lists (the 16 ASL3 steps and so on) are still on their tabs. They come in the next stages.
- **Tests.** `ci/test_h44_cards.py` runs the card code in node: one card per step in order for every mode on both tabs, numbering, pills and buttons, the Next marker, the radio and SvxLink slots, no redraw of an unchanged card, output surviving a refresh and a mode change, and the strip. I also checked the page in headless Chromium on a test node: 20 cards on the Travel Node tab, 24 on Magic Box, no script errors.

## 0.1.68 (2026-11-17)

Each tab loads its data when it is first opened, not all at once when the page opens. This is a release: page JavaScript logic changes. It is stage 6 of a tidy of the file, and the one that takes load off the node.

- **Why.** Opening the dashboard used to start 23 status loads at once, one for every tab, and each one runs commands on the node (firewall-cmd, wg, systemctl, asterisk, dpkg and more). In a headless browser against a test node that was 203 requests in the first 4 seconds, 173 of them job-status checks. On a Pi Zero 2 W that burst is the heaviest moment of using the page.
- **Now.** The page opens with the Overview, the live updates and the quiet-mode status: 3 requests. Every other tab loads its data once, the first time you open it, and the tabs that already refreshed on every open (Travel Node, Magic Box, Boot and the firewall cards on the two tunnel tabs) still do. Opening a tab again does not reload it; its buttons and the live updates keep it current as before.
- **Not changed.** What each tab shows and does, the Overview refresh every 5 seconds, the live updates, and the polling of running jobs.
- **Tests.** `ci/test_h44_tabs.py` runs the tab code in node and checks that each tab loads its own data once on first open and nothing else, and that the startup loads only the first tab. I also ran the page in headless Chromium against a test node before and after: 203 requests at load before, 3 after, the same single console error before and after (the 401 of the login probe), and every tab opened without a script error.

## 0.1.67 (2026-11-17)

The half-tunnel and full-tunnel check lists are split into one function per check. This is a release: the structure of two functions changes, with no change in any check. It is stage 3 of a tidy of the file.

- **Before the change, tests.** `ci/test_h44_checklists.py` records what both lists give for 104 scenarios (every check passing, each check failing in each way, the wait-versus-fail time limits on both sides of the boundary, the half and full variants, testing and permanent mode) in `ci/golden/h44_checklists.json`, taken from the old code. The recorded answers have to match exactly.
- **The change.** `_half_check_list` (200 lines) and `_fx_check_list` (158 lines) are now short loops over `_HALF_CHECKS` (14 functions) and `_FX_CHECKS` (12 functions), one function per numbered check, with the shared parts (the result shape, the wait-or-fail rule, the "was already failing" note and the handshake check) written once. Each check keeps its number, group, title, text and hint, and the commands are run in the same order.
- **Not changed.** What each check looks at, its pass, fail, wait or skip answer, its text and hints, and the order of the results.
- **Page tidy.** `window._ndData` on the Nodes tab was stored on every refresh and never read anywhere; the line is removed. The new `ci/test_h44_page.py` found it: it renders the page and checks that every element the script looks up by name exists, that every function the buttons and fields call is defined, that every tab button has a panel, that no page function is defined and never used, and that every script block parses.
- **Tests.** The recorded-answers test passes unchanged against the old and the new code, and three deliberate edits to the old code (a time limit, a title and a pass test) each made it fail.

## 0.1.66 (2026-11-17)

The POST handler is a table. This is a release: the request handler's structure changes, with no change in what any route does. It is stage 2 of a tidy of the file.

- **One table for the JSON routes.** The 24 POST routes that read a JSON body and answer JSON (router config, the Pi and router install actions, firewall, build, config, system options, the node peer routes, the ASL3, DVSwitch, SvxLink, M17, Ampersand, Cloudflare, update, repair, guard and quiet actions and the two update lookups) are now entries in `_POST_JSON`, the way the GET side already is. They replaced a 250-line chain of `if path ==` blocks that each read the body, handled its error and sent the answer. The login, logout and terminal routes stay in `do_POST`, because they use the handler's own methods.
- **Unchanged.** The login and cross-site header checks still run before every route except login, a body error is still a 400, an unknown path is still a 404, firewall and build still receive the client address, repair and guard still accept only a dictionary, and the update lookup that takes no body still does not read one.
- **Tests.** `ci/test_h44_post.py` pins the route list so none can be dropped by accident, and checks each of the behaviours above.

## 0.1.65 (2026-11-17)

The page is compressed and can be answered with 304. This is a release: the page's response headers and body encoding change. It is stage 1 of a tidy of the file; nothing else changes.

- **Gzip.** The page (about 608 KB of HTML, script and styles) is sent gzipped to browsers that accept it, about 137 KB. The compressed copy is built once per page and kept. A browser that does not send `Accept-Encoding: gzip` (or sends `gzip;q=0`) still gets the plain page.
- **Reload without a download.** The page carries an `ETag` and `Cache-Control: no-cache`, so a reload with an unchanged page is a 304 with no body. The ETag changes whenever the page does, for example when the callsign or node changes.
- **Not changed.** The page content, the login, every other route, and the security headers (frame, content type, referrer, CSP) are as before. Other routes are not compressed.
- **Tests.** `ci/test_h44_pagegz.py`.

## 0.1.64 (2026-11-17)

Build Save and Build Snapshot replace the whole-file save of 0.1.63. This is a release: new files, new actions and one new route, with the 0.1.63 card removed.

- **Two small JSON files, not copies of config files.** A Build Save holds everything entered in the Preflight, passwords included. A Build Snapshot holds the same without the passwords. The Allmon3 admin password (set once, then forgotten) and the USB card pick are in neither. They are written to `/etc/44helper/saves/` (folder root-only, files mode 0600), the newest 5 of each kept.
- **When they are written.** At the end of the build: when the Reboot test shows done, both files are written once, and before the saved passwords are wiped from the Preflight, so the passwords are never lost. "Save now" on the new "Build Save and Build Snapshot" card writes them any time. If the values have not changed since the newest file, nothing new is written.
- **Loading.** The card lists the files on the node (Load, Download), and a button loads a JSON file from your computer. Loading fills in the Preflight fields, whole, for either file, so you can change anything; nothing changes on the node until you Save the form and run the steps. A Build Snapshot leaves the password fields as they are. Fields the tab does not have (a Magic Box file on the Travel Node tab) are left out with a note, keys this version does not know are ignored with a note, and a wrong file, an over-size file or an invalid value is refused with the names of the fields.
- **Download.** `GET /api/build/save?name=` serves only files in that folder whose names match the fixed pattern, and never a symbolic link. Downloading a Build Save asks you to confirm that it holds passwords in plain text.
- **Config tab names.** The whole-file copies are now called Config Saves (menu "Config Saves", "Create Config Save", "automatic Config Save") so they are not confused with the Build files. They work as before, as do the Restore point and automatic copies. The "Save the full config" card, the confgetter call and the whole-file save at the end of the build from 0.1.63 are gone; `confgetter` and `confputter` stay as diagnostic tools.
- **Tests.** `ci/test_h44_buildsave.py`; the identity test follows the new Config Save wording.

## 0.1.63 (2026-11-17)

A full config save at the end of the build, and the Config tab stops saving presets. This is a release: new actions and a changed Config tab.

- **Build finished card.** When the Reboot test shows done, both Build tabs show "Build finished: save the full config". "Save the full config" makes a save point named "Finished <callsign> <date>" (once; pressing again keeps the existing one) and then asks whether to also copy the configs for another node.
- **Two different things.** The card says it plainly: a save point is a full copy of this node's config files, passwords included, kept on this node, and Restore puts it back here. A snapshot is the same files as one text file with the passwords left out, made by `confgetter` into the instmon snapshots folder, for building another node with `confputter` or for reading. If `confgetter` is not installed the card says so and still makes the save point.
- **Config tab.** The Travel Node and Magic Box preset cards (Preview, Save, "Use the built-in default") are replaced by one "Save the full config" card with the same two buttons and the same note, available any time. The built-in default presets still feed the Build tabs' wiring step. A preset saved earlier is still read and can be applied from the Restore list; the save and reset actions stay for older callers. The unused preset page functions are removed.
- **Passwords.** The card text and the logs never show a password. The Preflight password wipe at done does not affect the save point, which is taken from the files.
- **Tests.** `ci/test_h44_fullsave.py`; the preset tests follow the Config tab change.

## 0.1.62 (2026-11-17)

STFU and EchoLink on both Build tabs. This is a release: new Preflight fields, one new action, three new steps and a changed ports rule.

- **STFU (optional).** A Preflight group with the master server (a dropdown with "Other" and a text box; it starts on "not set"), the master port, the start talkgroup and the log level, plus an "Install STFU (apt)" button. The button needs the DVSwitch step done first, runs the same background apt job and package-health gate as the other installs, and is never required. STFU is a digital mode that Node Controller starts and stops, so the build neither enables the service nor stops MMDVM_Bridge.
- **New steps "STFU (optional)" and "Set up STFU".** The first shows installed or not. The second writes BMAddress, BMPort, StartTG and LogLevel into `DVSwitch.ini` [STFU] (Preview and Run, automatic copy first, every other key left as it is); the ID, password and talker alias come from the existing steps. Both only warn, never block.
- **EchoLink (optional).** A Preflight group: Use EchoLink (off by default), Runs in (automatic, ASL3 or SvxLink), the EchoLink callsign (with -L or -R), name, QTH and e-mail, and a fold for power, height, gain, direction, frequency and tone. The node number, password, latitude and longitude, sysop and location come from the fields already there.
- **One owner.** EchoLink runs in the one service that has the radio. Automatic means ASL3. SvxLink owns it only when you pick it, on Magic Box with SvxLink using its own radio. The other service is switched off: ASL3 owning it loads `chan_echolink` and removes `ModuleEchoLink` from SvxLink's MODULES; SvxLink owning it writes `ModuleEchoLink.conf`, adds `ModuleEchoLink` to MODULES and sets `chan_echolink` to noload. The two are never on together.
- **New step "Set up EchoLink"** after "Set up STFU". It writes `echolink.conf` ([el0]) or `ModuleEchoLink.conf` and the module switches. Preview and Run, automatic copy first, other keys left as they are. It shows a warning when EchoLink is on but the callsign, node number or password is still blank.
- **Ports.** The Open the ports step opens the EchoLink ports (5198-5199/udp, 5200/tcp) only when EchoLink is on in the Preflight or already loaded, and lists them as ports to close otherwise.
- **Tests.** `ci/test_h44_stfu_el.py`; the build, preset and ports tests follow the new order and rule.

## 0.1.61 (2026-11-17)

Every per-node value is entered once, in the Preflight, and filled in for you. This is a release: new form fields, two new steps, a changed step, new actions and a wipe.

- **Preflight groups.** Besides the callsign, node number, DMR ID and NXDN ID, the form on both Build tabs now has a Location group (sysop name, location, QTH name, latitude and longitude; the locator is worked out from the coordinates) and a Passwords group: ASL node password, BrandMeister password, AMI secret, Allmon3 admin password, EchoLink node number and password, TGIF password, and on Magic Box the SvxLink reflector password. A "More" fold holds the ircDDB passwords, the IAX client secret and the DMR talker alias. Only the callsign, node number and DMR ID are required.
- **Shown in the clear.** The passwords are plain text in the form, like the Identity card. The form file `/etc/44helper/build.json` stays root-only (0600).
- **New step "Set the location"** after "Set the callsign, node number and IDs". It writes the SvxLink node info (location, QTH, latitude, longitude, locator, sysop) and the EchoLink sysop and location. Preview and Run.
- **"Passwords to enter" becomes "Set the passwords"** and moves up, right after the location step, so registration finds the password in place. It writes the ASL node, BrandMeister (also the DMR network password) and AMI passwords with the Identity setters, and the EchoLink, TGIF, ircDDB, IAX, talker alias and reflector values row by row. Preview and Run. Values are hidden in the output. Blank fields change nothing, and a section the node does not have yet is named and skipped.
- **AMI secret.** If the AMI secret is blank and the node has none, a strong one is generated and kept in the form.
- **Allmon3 admin password.** Set once with `allmon3-passwd` (no shell, user `admin`), then removed from the form. The Preflight never shows it again.
- **Removed when the build is done.** When the Reboot test shows done, every saved password is wiped from `build.json`; the callsign, node number, IDs and location stay. A "Remove the saved passwords" button does it earlier (`clear_saved`).
- **Other tabs fill themselves in.** The ASL3, DVSwitch, SVXLink and M17 tabs fill their empty step inputs from the Preflight: the callsign, DMR ID, BrandMeister password, reflector host, port, talkgroups and password, the Allmon3 admin password and the M17 node number. The test reflector's password is not filled with the real one.
- **Reports and logs.** The build report names no password; step output shows `<hidden>` in place of a value.
- **Tests.** `ci/test_h44_values.py`; the build, finish and preset tests follow the new order.

## 0.1.60 (2026-11-17)

The Build tabs stop using the standard config bundle and gain the steps the review found missing. This is a release: steps removed, steps added, a new order.

- **No bundle in the Build tabs.** "Apply the ASL3 config", "Apply the DVSwitch config" and "Apply the M17 config" are gone, along with the bundle fetch they ran. The Config tab's Full config replacement card is unchanged.
- **Set the callsign, node number and IDs.** New step after the installs. It uses the same setters as the Config tab's Identity card: the callsign everywhere, the node number (renames the one public node in `rpt.conf`), the DMR ID and the optional NXDN ID. Preview and Run; Run saves an automatic copy first. It changes identity values only, never whole files, and shows done when the files match the form.
- **Order.** Set the IAX port now follows ASL3 directly. The identity step and then the preset come right after the installs (after the SvxLink steps on Magic Box), before Half tunnel, Ports, Boot order and the checks, so the checks see the final files.
- **Restart the services.** New step after Radio and Node Talker. It restarts the services of every installed system (Asterisk, DVSwitch, SvxLink) and records the time. It is open until a restart newer than the last config change.
- **AllStarLink registration.** New check: done when the node is registered with AllStarLink, a warning (never blocking) with what to do when it is not. A node that stays private needs none.
- **Passwords to enter.** New check that lists which passwords are still empty (ASL node password, BrandMeister password, and on Magic Box the SvxLink reflector password). It shows names only, never values.
- **Ready to reboot.** New gate before Restore point: no restart pending, IAX answers on its port (the IAX POKE test), and, with a tunnel, a fresh handshake.
- **IAX port on a fresh node.** Before `iax.conf` exists, the port from the Preflight form is used wherever 44helper asks for the IAX port, so the tunnel's firewall step and the Ports step open the right port from the start.
- **Tests.** `ci/test_h44_finish.py`; the build, run, magic, preset and IAX tests follow the new order.

## 0.1.59 (2026-11-17)

Built-in default presets, and the preset step moves to the end of the build. This is a release: new data, a new action and a new step order.

- **Default presets.** Travel Node and Magic Box each come with a built-in default, so a new node has a preset without capturing one first. Travel Node: private nodes 1999 (DVSwitch bridge) and 1917 (M17), the `chan_usrp` module and IAX port 4574. Magic Box: the same plus private node 1900 with its extension and the SvxLink bridge wiring (UsrpLogic 34000/32000, the reflector link and control logic). They carry no callsign, ID or password, and not Node Talker's own node 1921.
- **Your own presets.** "Save as Travel Node" and "Save as Magic Box" on the Config tab still save this node's wiring, and a saved preset is used instead of the default. A new "Use the built-in default" button on each card deletes your saved preset (`POST` action `preset_reset`); it changes no files on the node. The cards say which one is in use.
- **Where it applies.** Preview and Apply on the Config tab and the Build tabs use the saved preset when there is one, else the default. The Build step names which one it checked.
- **Step order.** On both Build tabs "Apply the Travel Node preset" and "Apply the Magic Box preset" now come after "Radio and Node Talker" and before "Restore point" and "Reboot test", so the restore point holds the preset.
- **Tests.** `ci/test_h44_default_presets.py`; `ci/test_h44_build.py` and `ci/test_h44_presets.py` have the new order.

## 0.1.58 (2026-11-17)

The IAX port is set in the Preflight and carried by the presets, on both Build tabs. This is a release: a new form field, a new build step and a new preset key.

- **Preflight field.** "IAX port (optional)" on the Travel Node and Magic Box tabs, saved with the form in `/etc/44helper/build.json`. A port from 1024 to 65535 (ASL3 suggests 4560 to 4580). Blank leaves `iax.conf` as it is.
- **New step "Set the IAX port"** after "Apply the ASL3 config". It has Preview and Run (Run saves an automatic copy first). It sets `bindport` in `iax.conf` and the port on this node's local lines in the `[nodes]` list of `rpt.conf` (lines for nodes on other servers are not touched). The step shows done when the form is blank or the files already match. Restart Asterisk afterwards; the Open the ports step then opens the new port.
- **Presets carry the port.** Saving a Travel Node or Magic Box preset records the node's `bindport`; applying it sets `bindport` and the local `[nodes]` ports, and the preview says to restart Asterisk. Older presets without a port leave `iax.conf` alone.
- **The form wins.** On a Build tab, the port in the Preflight form overrides the one in the preset when the preset step runs, so the node ends on the port you typed.
- **Tests.** `ci/test_h44_iaxport.py`; `ci/test_h44_build.py` has the new step order.

## 0.1.57 (2026-11-17)

Fixes a broken page in 0.1.56. This is a release: page JavaScript changes.

- **Fixed.** In 0.1.56 the IAX check button's code carried a line break inside a JavaScript string, so the whole page script failed to load. Every tab stayed on "Checking..." and the Overview check never finished. The string is now written correctly.
- **Test.** `ci/test_h44_iax.py` now runs `node --check` over all of the page's JavaScript, so a script error fails CI.

## 0.1.56 (2026-11-17)

A Magic Box preset, a preset step on both Build tabs and an IAX check on the Ports tab. This is a release: new routes, new actions and a new build step.

- **Magic Box preset.** The Config tab has a second preset card. It saves what the Travel Node preset saves plus the SvxLink wiring from `svxlink.conf` and `svxlink.d/UsrpLogic.conf`: the LOGICS and LINKS lists, the USRP host and ports, the reflector host, port and talk groups, the link's CONNECT_LOGICS and the control logic's PTY and ident intervals. Callsigns, `CALL`, `AUTH_KEY` (the reflector password) and any radio section are never saved. A node whose SvxLink has its own radio (SimplexLogic and the like) is refused, because the preset is for a bridge.
- **Apply.** Only sections the node already has are changed, key by key; missing sections are named and skipped, and LOGICS and LINKS are set only when every section they name exists. The preview lists the SvxLink files with the rest.
- **Preset step on both Build tabs.** After the systems (after the reflector step on Magic Box): "Apply the Travel Node preset" and "Apply the Magic Box preset". Preview shows the changes; Run asks first. It never blocks later steps or Run the rest: no saved preset, or files that would change, show as a warning.
- **IAX check (Ports tab).** The IAX row follows the `bindport` in `iax.conf` instead of a fixed 4569. A new "Run IAX check" button (`GET /api/ports/iax`) reads bindport and bindaddr, confirms the UDP port is bound, sends an IAX POKE and waits for the PONG, checks the firewalld zone, and shows `iax2 show settings`, `peers`, `registry`, `channels` and `netstats`.
- **Tests.** `ci/test_h44_presets.py` and `ci/test_h44_iax.py`; `ci/test_h44_build.py` has the new stage order.

## 0.1.55 (2026-11-17)

The Config tab's Identity card shows every value in the clear, and Reveal and Hide are gone. This is a release: the card, one route's answer and two routes change.

- **No masking.** The card lists callsigns, IDs and passwords as they are in the config files, including passwords. It used to show bullets until you pressed Reveal and typed the root password. The page still needs the root login to open at all; `GET /api/config/identity` answers only to a logged-in session and is not cached. Anyone who can see the screen can now read the passwords, so keep the page off shared screens.
- **Removed.** The Reveal and Hide buttons, the root-password box, `POST /api/config/identity_reveal`, `POST /api/config/identity_hide` and the per-session record of who had revealed. The wrong-password lockout that Reveal used is no longer involved here.
- **Not changed.** The Set buttons on the card (callsign everywhere, DMR ID, node, passwords) work as before. Their previews still show a password they are about to write as bullets; the Travel Node preset still never carries any of these values.
- **Tests.** `ci/test_h44_identity.py` replaces "masked until revealed" with three tests: every value (a password included) is in the clear and no bullets appear, the reveal code and its page parts are gone, and the identity route answers with the real values. The login rules for the route are covered by the existing server tests.

## 0.1.54 (2026-11-17)

The boot order now lasts: a DVSwitch service installed after it was set (for example `stfu`) gets the same ordering without pressing the button again. This is a release: the boot order writes two more files and its unit gains a line.

- **The problem.** "Set the boot order" gave each DVSwitch service that was loaded at that moment a drop-in (`44helper-boot.conf`: start after the network, tunnel and DNS are ready, and restart after a failure). A service that appeared later, such as `stfu` (installed from the SysMon STFU tab, the DVSwitch repository or a gateway step), had none, so the Overview kept saying "missing: DVSwitch ordering (stfu)" and the service could still start before the network.
- **The fix.** A small script, `/usr/local/sbin/44helper-bootheal`, puts the drop-in on every DVSwitch and ASL3 update service that is loaded and does not have the exact text, and reloads systemd only when it changed something. It runs after every apt or dpkg run (`/etc/apt/apt.conf.d/99-44helper-bootheal`, a `DPkg::Post-Invoke` that never fails apt) and at the start of every boot (an `ExecStartPre=-` line in `44helper-netready.service`; a failure of the script never holds up the boot).
- **Status and undo.** The boot-order check also needs the script and the apt hook, and says "the lasting fix" when they are missing, so a node that already had the boot order set shows it as missing once and one press of Set the boot order adds it. Remove (and the DVSwitch purge's undo) delete both files; without that the hook would put the ordering back after an undo.
- **systemd-timesyncd is on the preflight's apt list.** A Pi has no battery clock, and the Clock check fails until a time service has synced (the tunnel handshake and HTTPS need the right time). The package is a required, automatic row in every tunnel mode. A row counts as installed when chrony, ntp, ntpsec or openntpd is there instead, and the button never installs it over one of them (the packages conflict).
- **Safe to repeat.** The script only writes a drop-in whose content differs, always exits 0, and uses the same text the Set button writes, so the Python check and the script never disagree.
- **Tests.** `ci/test_h44_bootheal.py` (20 tests) and four more in `ci/test_h44_apt.py` for the time service: the script is valid bash and holds the exact text for every DVSwitch and ASL3 unit, a first run writes exact files and reloads once, a second run changes nothing, a service installed later gets its drop-in, unloaded units are left alone, a stale drop-in is replaced, the apt hook and boot unit lines, the status (missing without both files, done with them, not asked for with no DVSwitch or ASL3), what Set writes and its modes, and that revert and undo remove both files.

## 0.1.53 (2026-11-17)

The preflight lists the system packages the tools need, with an optional apt install. This is a release: the tabs can now run apt.

- **A System package table in the Preflight card.** It comes from what SysMon, wifimon, 44helper and the suite installer call: wifimon's own install list (iproute2, iputils-ping, iw, NetworkManager, wpa_supplicant, rfkill, wireless-tools, libraspberrypi-bin, dnsmasq-base, wireguard-tools, openssl, raspi-config), what SysMon runs (lsusb, aplay and arecord, fuser, mtr, avahi, fail2ban's recommendation), what 44helper runs (wg and wg-quick, resolvectl, traceroute, ssh) and what bootstrap.sh needs (curl or wget, certificates), plus openssh-server for the ssh port the ports step opens. Each row shows the group (required, recommended, optional, or manager), which tools need it, what for, and whether dpkg has it installed. Raspberry Pi packages show only on a Pi, and the tunnel packages only when a tunnel mode is chosen.
- **Optional, with its own button.** A scope menu (required, required and recommended, or everything on the list) and "Install the missing packages (apt)". It runs `apt-get update` and `apt-get install` for the missing packages as root in a transient systemd unit, behind the same package-health gate as the install tabs (it stops and points to the Update tab's Package recovery if dpkg has unfinished installs), and keeps going if the page is closed. Nothing runs until the button is pressed and the build does not wait for it.
- **What it will not install.** The firewall (firewalld), systemd-resolved and the network manager (NetworkManager or wpa_supplicant). A new firewall can block this page, resolved changes how names are looked up, and swapping the network manager can cut the node off. The firewall and resolved are installed by tunnel steps 1 and 1a, which keep the open ports and hand resolved the DNS servers; the network manager is left to you. The rows say so.
- **The suite install is optional in the same way.** Both installs have their own Run button in the Preflight card and neither is a step of the checklist or of Run the rest.
- **One build job at a time.** The apt job counts as the build job, so it cannot overlap the suite install, an install step or the tunnel steps.
- **Tests.** `ci/test_h44_apt.py` (23 tests): every row well formed, the risky packages never automatic, every wifimon package present in the list, the dpkg state (a removed or half-installed package counts as missing), Pi and tunnel filtering, the scopes, the command (valid shell, counted as apt), the action (the missing ones only, nothing to do, refused while another job runs, the dpkg gate, no tunnel leaves wireguard out, the job key per tab) and the page.

## 0.1.52 (2026-11-17)

The preflight installs the Node Controller suite in the background. This is a release: the tabs can now run the installer.

- **A Node Controller suite table in the Preflight card, with an "Install the missing suite tools" button.** It lists instmon, the Dashboard, SysMon, wifimon, Node Talker, Node Recorder, Pibrary, Node Monitor and the manuals as installed or not (a tool counts as installed when its systemd unit exists; the manuals when the instmon library's docs folder has files). The button runs the repository's `bootstrap.sh` (which finds, checks and runs the stable or newest installer, as in the README's one-line install) as root under `bash -c` (the unit job runs plain `sh`, which has no `pipefail`, so a failed download fails the job) in a transient systemd unit, so it keeps going if the page is closed or 44helper restarts. It works while you fill in the rest of the form, and the page follows its output. 44helper itself and Terminal Monitor are never part of it.
- **Only what is missing.** It runs `--non-interactive --action=components --tools=<the missing ones> --build=<pi02w or full>`, so tools that are installed are not reinstalled or restarted, and 44helper (the running service) is left alone. With nothing missing it says so and starts nothing.
- **Two new form fields, on both tabs.** Suite build (automatic by the board, Pi Zero 2 W or full) and Suite channel (stable, or testing which is `main`). The installer gets the saved callsign and node number for a node that has no `asl_dvs.conf` yet; on such a node, without a valid callsign and node, the button asks you to fill them in first. Only values that match the form's patterns reach the shell command.
- **One build job at a time.** The suite job counts as the build job, so it cannot overlap an install, the tunnel steps or Run the rest (the installer and those steps use apt).
- **Tests.** `ci/test_h44_suite.py` (21 tests): which tools count as installed, the build and channel choices, the command (shape, only valid values in it, valid shell), the action (only the missing tools, nothing to do, refused while another job runs, the identity rule, the job key per tab) and the page script.

## 0.1.51 (2026-11-17)

An "Open the ports" step on the Travel Node and Magic Box tabs. This is a release: the tabs can now change the firewall.

- **Where it sits.** After the tunnel steps: after the half tunnel, after the full-tunnel exceptions, or (split) after the systems. It has a Preview, and "Run the rest" runs it in order.
- **LAN side (the default firewalld zone).** ssh (22/tcp), Cockpit (9090/tcp) when it is installed, 44helper (9997/tcp) and the web port of each Node Controller tool that is installed: the Dashboard 8989, SysMon 9999, instmon 8990, wifimon 8991, Node Talker 8993, Node Recorder 8995, Pibrary 9000, Terminal Monitor 7878 and Node Monitor 7777. These are never opened in the tunnel's 44NetConnect zone, which would expose them to every peer on 44Net.
- **Tunnel side (the 44NetConnect zone).** Only the inbound ports peers need: AllStarLink IAX2 (4569/udp) when ASL3 is installed, and EchoLink (5198-5199/udp and 5200/tcp) in the half and full modes when ASL3 or SvxLink is installed (not in split mode, where only 44Net hosts reach the node).
- **DVSwitch, USRP2M17 and SvxLink need nothing inbound.** Their ports are loopback only (31100, 31103, 6073 to 6075, 34008, 32008, and SvxLink's 34000 and 32000) or outbound (the reflector connection), so the step opens none of them and says so in its note.
- **A component that is not installed has its ports closed.** If ASL3, DVSwitch, USRP2M17 or SvxLink is not installed (skipped, broken or absent), the step closes that component's ports wherever they are open, in the LAN zone and the 44NetConnect zone, now and permanently: ASL3 4569/udp; DVSwitch 31100, 31103, 6073 to 6075 and 54321/udp; USRP2M17 34008 and 32008/udp; SvxLink 34000, 32000/udp and 5300 tcp and udp; EchoLink 5198-5199/udp and 5200/tcp only when neither ASL3 nor SvxLink is installed. A port opened as a firewalld service (IAX2) is closed as that service. A port that sits inside a wider range is not touched; the row names it. Zones whose target is ACCEPT, ssh, Cockpit and the Node Controller tools' ports are never closed by this. Open ports of components that are installed are still only warned about. The preview lists what would close, and a row with ports to close is "to do" until they are closed.
- **How.** Each missing port is added now and permanently with firewall-cmd, in the zone above, the same way the tools open their own ports when they install. The step is done when every planned port is open. Before the 44NetConnect zone exists (the tunnel steps create it) the tunnel-side ports show "run the tunnel steps first" and are skipped, not failed against a missing zone. With firewalld not running it shows a warning ("no port is blocked") and runs as a no-op; a warning never holds up the steps after it.
- **The tunnel is optional on both tabs.** A fourth tunnel mode, "No tunnel", leaves out the tunnel steps, the half tunnel and the full-tunnel exceptions (and the WireGuard config check, which says so). The checklist is the preflight, the systems, the ports, and the rest. With no tunnel, peers reach the node through the router's port forwards, so AllStarLink (4569/udp) and EchoLink (5198-5199/udp, 5200/tcp) are opened in the LAN zone instead of the 44NetConnect zone, and nothing waits for that zone. The mode is chosen in the form on either tab and can be changed later.
- **Tests.** `ci/test_h44_ports_step.py` (44 tests): the plan per mode and per installed system (no loopback or management-only port is ever planned for the tunnel), port, range, service and accept matching, the states, the exposure warnings, and the run (preview changes nothing, each port opened now and permanently in the right zone only, a failure reported), which ports belong to a skipped component, finding them in both zones, closing them as a port or a service, ranges and ACCEPT zones left alone, and the close run.

## 0.1.50 (2026-11-17)

Run the rest, the build report and the reboot test on the Travel Node and Magic Box tabs. This is a release: one button now runs many steps in a row, and a new route and settings file are added.

- **Run the rest.** One button runs the open steps in order, in the background, until every step is done. It stops at the first step that fails, at one that makes no progress, at one that waits on a step that is not done, and at one that has to be done on its own tab (the half tunnel, the full-tunnel exceptions, the reflector connection); it says which. It needs the preflight done and no other build job running, runs the long steps in the same job (no nested jobs), takes at most 40 steps in a run, and keeps going when the page is closed. The WireGuard config in the box under the form is used for the tunnel step if one is reached; it is not saved.
- **A warning no longer holds up the steps after it.** A step in the "check" state (for example the radio step with no USB card, or a Magic Box with no reflector) used to keep every later step waiting. Now only an open ("to do") step does.
- **Reflector is optional.** With no reflector set and none in the form, the Magic Box step shows a warning, not "to do".
- **Reboot test.** When every other step is done its Run button writes a marker (`/etc/44helper/build_marks.json`, mode 600) and says to reboot. After the reboot the step turns done when this boot's line in the boot log says ready and, if there is a tunnel, it has a fresh handshake; a reboot that is not ready, or has no handshake yet, shows a warning. It never reboots the node.
- **Build report.** A button shows the report in a box and copies it: the steps and their states, what is still open, the form (it holds no secrets), the radio and USB cards, the USRP pairs, the SvxLink block on Magic Box (only whether a password is set), the tool versions and this boot's lines. `GET /api/build/report?profile=travel|magic` serves the same text.
- **Tests.** `ci/test_h44_rest.py` (23 tests): the reboot states and the marker file, reading the boot log's ready line, the run-the-rest worker (order, each stop, the limit, a failure, no progress), starting it, long steps run inline, the lock rule for warnings, the report and its route, and the page script.

## 0.1.49 (2026-11-17)

The installs and the tunnel steps run from the Travel Node and Magic Box tabs, and the NXDN ID is optional. This is a release: the two tabs can now install software and start the tunnel.

- **NXDN ID is optional.** A blank NXDN ID no longer stops the build: the form accepts it, and the Pi Zero 2 W bundle fills its NXDN token with nothing (`Id=` stays empty, NXDN stays off). A value that is given must still be 1 to 5 digits. The same applies to the Config tab's Full config replacement, where the field is labelled "(optional)". No other bundle field is optional.
- **Installs.** ASL3, DVSwitch, USRP2M17 and (Magic Box) SvxLink each get a Run button that starts their install steps in the background, one after another, through the same step runner, gates and jobs as the ASL3, DVSwitch, M17 and SVXLink tabs. It stops at the first failing step; the steps are safe to repeat. It keeps running if the page is closed, and the page picks the job up again when it is reopened. Only one build job runs at a time.
  - ASL3: prerequisites, the repository, `asl3`, Allmon3, the node database utilities, removal of Allmon3's default account (this one may fail without stopping the run, for example when it is already gone) and the node database timer. Left out: Allmon3's admin password and service (Node Monitor replaces Allmon3), Cockpit, the appliance package, asl-menu (the bundle writes the node settings) and the Restore point (its own step).
  - DVSwitch: the repository, the server, the services and gateways at boot, and starting after the network is ready. Bookworm only; on anything else nothing is started. Left out: the callsign step (the bundle writes it), Cockpit and the web-server clash steps.
  - USRP2M17: git and the build tools, PHP, the clone, the installer with the form's callsign, adding the M17 node (skipped when `rpt.conf` already has it, as it does after the bundle), restarting Asterisk and the sudoers rule.
  - SvxLink (USRP fork): the conflict check, dependencies, clone, user, build, the built-check, the locate step, UsrpLogic with ports 34000 and 32000 and the form's bridge or radio answer, and the service. The reflector steps stay on the SVXLink tab.
  - Every command is built and checked before anything starts (a bad field stops the plan with nothing run). No planned step takes a password.
- **Tunnel steps 1 to 6.** One Run button: the firewall and resolved prerequisites, the 44NetConnect zone, the inbound services (AllStarLink for split and half; AllStarLink and EchoLink for full), writing `wg0.conf`, attaching wg0 and starting the tunnel. It uses the WireGuard config pasted under the form, once; the config is not saved or logged, and the box is cleared when the job starts. It is written in the chosen mode's shape (AllowedIPs rewritten when it differs, as the tunnel tabs offer). It refuses to start from a non-LAN address (the tunnel address, a public address) or without a valid config. The half tunnel, the full-tunnel exceptions (the two steps that can cut a node off) and the reboot test stay on their own cards, which have the auto-undo timers.
- **Progress.** The output follows under the checklist (the last 60 lines, polled every 2.5 s) and the status carries the latest build job, so a reload resumes the display.
- **Tests.** `ci/test_h44_install.py` (33 tests): every planned step against the real step tables (it exists, is not manual, validates, takes no password), what each plan leaves out, the Bookworm rule, the M17 node skip, the worker (order, stop at the first failure, a step that will not start, the soft step, the wait timeout), the tunnel plan per mode, the LAN rule, one job at a time, the config never in a reply or an exception, the job info, the NXDN rule and the page script. The worker also ran two real steps through the real job system on Debian.

## 0.1.48 (2026-11-17)

Run buttons on the Travel Node and Magic Box tabs for the quick steps. This is a release: the two tabs now change the node, where 0.1.46 and 0.1.47 only read it.

- **Which rows run.** Apply the ASL3, DVSwitch and M17 config, Boot order, Wiring checks, SvxLink bridge wiring (Magic Box), the radio's `devstr`, and the Restore point. A row shows its Run button only while it is open (to do or a warning) and not waiting for the step before it; the server checks that again and refuses a step that is locked or already done. The installs, the tunnel steps, the half tunnel, the full-tunnel exceptions, the reflector connection (it needs the password) and the reboot test stay on their own tabs.
- **Preview, then Run.** Apply, Wiring checks, SvxLink bridge wiring and the radio step have a Preview that writes nothing. Every Run asks first. A page with unsaved form changes refuses to run: the step uses the saved form.
- **Apply uses one group.** The bundle apply writes only the group of its own row (`asl3`, `dvs` or `m17`), so applying DVSwitch's config never rewrites `rpt.conf` again, and a later change to `rpt.conf` (the bridge node, Node Talker's node 1921) is not undone. The Config tab's own Full config replacement still writes every installed group; the optional `groups` list is only sent by this tab. The bundle is fetched from GitHub only when none is saved, and a failed fetch writes nothing. The form's callsign, node, DMR ID and NXDN ID fill the bundle's fields.
- **Same actions as the Config tab.** Each step calls the existing action (bundle apply, the exten, `[nodes]` and section-name fixes, Add SvxLink bridge node, Save Restore point, Set the boot order), through the same lock and the same automatic copy, and marks a reinstall as pending as before. Nothing restarts; the output points to Restart services on the Config tab.
- **Radio.** With a USB card picked in the form, the step writes `devstr = <that card>` in the node's `simpleusb.conf` stanza (an automatic copy first, the other stanzas untouched). With no card or one card, `devstr` stays empty, as before.
- **Output.** The result and its lines (cut at 120) show under the checklist. Errors answer with a `message`; an unexpected exception is logged and the page gets only its type.
- **Tests.** `ci/test_h44_run.py` (29 tests): the edit of `devstr`, the group filter and its errors, every refusal, each step's calls and payloads (the fetch only when needed, the confirm only on Run, only the fixers that apply), the output cut, exceptions not leaking, the Run info on the status, and the page script. Also run for real on Debian against the bundle: the preview, the apply (only the ASL3 files written), then the row turning done and refusing a second run.

## 0.1.47 (2026-11-17)

A Magic Box tab: the Travel Node tab plus the SvxLink install, wiring and checks. This is a release: a new tab, and the Travel Node code now serves two tabs. Like the Travel Node tab it only reads and checks.

- **Same page, more rows.** The tab is the Travel Node tab (preflight form, machine checks, WireGuard config check, the checklist, the radio check) with these steps added after USRP2M17: **SvxLink** (installed, service running), **SvxLink bridge wiring**, **Reflector**, and **SvxLink checks** after the wiring checks. It says on the page that Magic Box is made for the full build and builds the same way on the Pi Zero 2 W build with fewer functions, and that the choice of build is the user's: SysMon's SVX tab (the same SvxLink checks, and the `svxlink.conf` editor) is in the full build only, and a Pi Zero 2 W has about 415 MB usable, so Quiet System helps during the SvxLink install. On a Pi Zero 2 W (read from `/proc/device-tree/model`) the tab shows an information line to that effect. Nothing is blocked on either build.
- **Form.** Five more fields, saved with the others in `/etc/44helper/build.json`: how SvxLink is used (bridge under ASL3, or with its own radio), the reflector host and port, the default talkgroup and the monitored talkgroups. The reflector password is never asked for or kept here: it is entered on the SVXLink tab, step 11. The Travel Node tab ignores these fields.
- **Bridge wiring.** Done when step 8 was run for the answer in the form (the saved `[svxlink] use=` agrees), a bridge has no radio logic left in `LOGICS` (a Simplex or Repeater logic whose receiver is not a Dummy one), SvxLink's USRP ports pair with the node in `rpt.conf` (1900 by convention), `extensions.conf` has `exten => 1900,1,Rpt(1900)` and `[nodes]` has a line for 1900. A radio answer is flagged if Asterisk's SimpleUSB also uses a sound card.
- **Reflector.** Done when `svxlink.conf` names a reflector, matches the form's host and port when they are filled in, and has a password set (only whether one is set is read). A callsign that differs from the form's is a warning.
- **SvxLink checks.** The service is running; `svxlink.conf` has no comment after a value and a section for every name in `LOGICS` and `LINKS`; UDP 34000 is not open in the 44Net firewall zone; SvxLink's log says `Authentication OK`; and the reflector's port answers (a 3 second TCP connection, the only check that opens one).
- **Routes.** `GET /api/build/status?profile=magic`; the form action takes `profile`. Unknown profiles fall back to Travel Node.
- **Tests.** `ci/test_h44_magic.py` (36 tests): stage order for each tunnel mode, the form rules, parsing and the radio-logic test, each stage's states, that neither the status nor the form carries the reflector key, panel ids that do not collide, every id the page script uses, and the profile on the routes.
- **Not in this release.** Run buttons, as for Travel Node.

## 0.1.46 (2026-11-17)

A Travel Node tab (route and file names say `build`): the order of work for a travel node, with each step's state read from the node. It says on the page that a travel node runs on the Pi Zero 2 W build or the full build, and that the standard config bundle is for the Pi Zero 2 W only. This is a release: a new tab, two new routes and a new settings file. It only reads and checks; nothing it does installs or changes the node's configuration.

- **The checklist.** One row per step, in the order that suits the tunnel mode chosen: Preflight, the tunnel steps 1 to 6, ASL3, DVSwitch, USRP2M17 (each followed by applying its part of the Pi Zero 2 W bundle), the half tunnel (half mode) or the full-tunnel exceptions (full mode), the boot order, the wiring checks, the radio check, the Restore point and the reboot test. A half or split build sets the tunnel up first; a full build puts it after the systems, because a full tunnel takes the Pi's own internet through the tunnel. A row waits ("waits") until the one before it is done. Each state comes from the node's own files, units and handshake, so the page resumes after a reload or a reboot. Each row names the tab that does the step.
- **Preflight form.** Tunnel mode, callsign, ASL node, DMR ID, NXDN ID, M17 node number, the USB sound card and, for the full tunnel, a bypass list. It is saved in `/etc/44helper/build.json` (root only, mode 600) and holds no passwords or keys. Fields are checked with the same patterns as the Pi Zero 2 W bundle. The M17 node number may not be 1999, 1921 or the main node.
- **Machine checks.** Operating system (Bookworm, or Trixie with a note that DVSwitch has Bookworm packages only), swap, memory, free disk, root password set, ufw not active, clock synchronised, names resolve. A failing check keeps Preflight open. The page warns when it was opened at the tunnel address.
- **WireGuard config check.** Paste the node's config to see what the tunnel step would change in it. It runs the same check as the tunnel tab, answers with notes only, and neither saves nor logs the config or its key.
- **Radio and Node Talker.** The USB sound cards are detected from `/proc/asound` and matched to their `/sys/bus/usb` names. With no card, `devstr` stays empty and the row shows a warning, not a failure. With one card `devstr` stays empty (SimpleUSB takes the first card). With more than one, the card to use must be picked in the form. The row also compares the main node's `rxchannel` in `rpt.conf` with SimpleUSB and lists Node Talker, node 1921 and the phone nodes 1001 and 1002. The phone nodes are only mentioned: Node Controller adds them when the Phone tab is turned on, and this tab never creates or removes them.
- **Routes.** `GET /api/build/status` and `POST /api/build/action` (`form_save`, `form_reset`, `wg_check`; root only; errors carry a `message`).
- **Tests.** `ci/test_h44_build.py` (48 tests): form rules, USB detection against a fake `/proc` and `/sys`, the radio states, stage order for each mode, the apply checks, the locking, the routes and the root check.
- **Not in this release.** The run buttons for the installs, the bundle applies and the tunnel steps; they come in later releases of this tab.

## 0.1.45 (2026-11-17)

Ports tab: the SvxLink ports. This is a release: the Ports and Services tabs list more.

- **USRP link to ASL3.** UDP 34000 (SvxLink listens) and UDP 32000 (the ASL3 bridge node listens) are listed as loopback-only. SvxLink listens on every interface, not only 127.0.0.1, so opening 34000 in the firewall shows as over-exposed.
- **Reflector.** A row pair (TCP and UDP) for each reflector your `svxlink.conf` names (`HOSTS` and `HOST_PORT`; a host can carry its own `:port`), for example `north.america.svxlink.net` on 35300. They are outbound-only: SvxLink connects out, so an inbound opening shows as over-exposed. A reflector on this node (127.0.0.1 or localhost) is not listed as outbound.
- **Test reflector.** TCP and UDP 5300 are listed as loopback-only, the port the test reflector of step 10 listens on. Keep them closed in the firewall.
- **EchoLink.** TCP 5200 is added beside 5198-5199/udp. EchoLink needs both, and SvxLink's EchoLink module and Asterisk's use the same ports.
- **Services tab.** `svxlink-usrp` and `svxreflector` are listed under SVXLink with the ports above, so the Ports tab can tell whether SvxLink is running.
- A reference row's verdict is as for the other ports: loopback-only and outbound-only ports are never meant to be open; the EchoLink ports show "needed but not open" when something listens and the firewall zone does not open them.
- 44helper is a common tool; this affects both builds.

## 0.1.44 (2026-11-16)

SvxLink install: a question, "How will SvxLink be used here?", on step 8 of the SvxLink USRP install. Step 8 applies the answer: a bridge under ASL3 has no radio, and a radio install gets its radio.

- **Bridge under ASL3 (no radio)**, the default and what 0.1.43 did: any radio logic and the links that joined it come out of `LOGICS` and `LINKS`.
- **With its own radio:** step 8 keeps the radio logic (SimplexLogic as installed), joins it to UsrpLogic in `[LinkToUsrp]`, and writes the radio settings into its receiver and transmitter sections. Three interfaces: a USB sound card with CM108 HID pins (`/dev/hidraw`), serial port pins, or Raspberry Pi GPIO. Leave the fields at **auto** to use the first USB sound card and the usual device and pins (VOL_DN and GPIO3 for CM108, CTS and DTRRTS for serial, lines 22 and 17 for GPIO).
- **The radio fields appear only for the radio answer.** The step cards get drop-down lists (select fields) for this.
- **Radio also joins the reflector** (off by default): adds the radio to the reflector link, so you can pick a talkgroup from the radio. The reflector step (step 11) reads the answer, so the radio is in the link whichever step runs first.
- **It never takes a radio from Asterisk.** The step stops, changing nothing, when Asterisk's SimpleUSB or USBRadio node uses the same USB device (its `devstr` matches), or has an empty `devstr` while the node has only one USB sound card. With two cards and an empty `devstr` it warns instead.
- **Switching later:** run step 8 again with the other answer. The radio sections are never deleted, only listed or unlisted in `LOGICS`, so going back to radio restores the earlier radio settings. The version before each change is kept as `svxlink.conf.44helper-prev`, next to the first-version `svxlink.conf.44helper-bak`.
- **The answer is saved** in `/etc/44helper/44helper.conf` under `[svxlink]` (`use=` and `radio_reflector=`). A node with no saved answer is treated as a bridge.
- The apt installs (bookworm, trixie) are plain SvxLink with its own radio and are not asked.
- 44helper is a common tool; this affects both builds.
- This is a release: step 8 writes more, the reflector step reads a new setting, and the step cards have a new kind of field.

## 0.1.43 (2026-11-16)

Two fixes found on a Node Talker node: a misnamed section in rpt.conf, and SvxLink set up with a radio of its own.

- **Misnamed sections in rpt.conf.** The Add private node card now also checks that every `events`, `functions`, `link_functions`, `phone_functions`, `morse`, `telemetry`, `controlstates`, `scheduler`, `wait_times` and `macro` line names a section that exists. The node that gave it away had `events = events-652705` while the section was `[events-652706]`, so the node ran without its events section. When exactly one unused section has the same name apart from up to two characters, **Preview fix** and **Fix section names** rename that section (the part after `]`, such as `(events-main,events-hotspotradio-usb)`, is kept). Otherwise the line is named for fixing by hand and nothing is changed. The usual preview, automatic save point and "Asterisk is not restarted" apply. Lines inside blocks that Node Talker or another tool manages are left alone.
- **SvxLink with ASL3 has no radio.** Step 8 (Switch UsrpLogic on and set its ports) used to join the first radio logic in `LOGICS` (SimplexLogic as installed) to UsrpLogic, so `svxlink-usrp` opened a sound card, a HID device and a serial port that ASL3's SimpleUSB already uses. Step 8 now takes any radio logic out of `LOGICS` (a Simplex or Repeater logic whose receiver is not a Dummy one), takes out the links that joined it (`LinkToUsrp`), makes sure UsrpLogic is listed, and sets the callsign, host, ports and `DV_USER_INFOFILE` as before. The control logic and the reflector link that step 11 adds are kept. A copy of the first version is kept as `svxlink.conf.44helper-bak`. Run step 8 again on a node set up earlier, then restart `svxlink-usrp`. The guide text for the manual steps says the same.
- 44helper is a common tool; this affects both builds.
- This is a release: the Config tab and step 8 change what they write.

## 0.1.42 (2026-11-16)

Checks and tidies the `[nodes]` lines in rpt.conf. Found on a node where links to private nodes failed. Three of its local node lines had no host and the old port (`652705 = :4569/652705,NONE` while iax.conf had `bindport = 4574`), and node 1921 had a second, broken line.

- **The Add private node card warns** about any of these in `[nodes]`:
  - a line with no host;
  - a line that ends in another node number;
  - a node on this server whose port differs from the iax.conf `bindport`;
  - two lines for the same node;
  - a node stanza with no `[nodes]` line.
- **Fix [nodes] lines** (with Preview fix) rewrites this server's node lines as `N = radio@127.0.0.1[:bindport]/N,NONE`. It keeps the line that works when a node has two, and adds a missing line. Trailing comments are kept, so the M17 tag still works. An automatic copy is saved first, and Asterisk is not restarted.
- **Lines for nodes on other servers** are never rewritten, since their address is not known here. A problem with one is named so it can be fixed by hand.
- **Tidying on write:** every write to rpt.conf from the Config tab also tidies `[nodes]`. That covers Add private node, Add SvxLink bridge node, Remove and the ASL3 preset apply. This server's node lines are put together in one block where the public node's line was: the public node first, then the private nodes in order. Repeated blank lines inside `[nodes]` are dropped. Comments, sample lines and the dashboard's managed Phone block stay where they are.
- Node Talker's 1921 line is written in the same form Node Talker writes and checks, so Node Talker still finds it.
- 44helper is a common tool; this affects both builds.

## 0.1.41 (2026-11-16)

Fix: the `exten` line for private nodes. **Add private node** (with "Add the exten line" ticked, the default), **Add SvxLink bridge node** and the M17 tab's config step wrote `exten => NODE,1,rpt,NODE`. ASL3's Asterisk rejects that form ("No application 'rpt,NODE'"), and because the line overrides ASL3's own `_XXXX!` pattern in `[radio-secure]`, the main node could not link to the node at all. Found while testing the SVX bridge on a real ASL3.

- New lines are written as `exten => NODE,1,Rpt(NODE)`.
- **Fix exten lines:** when `[radio-secure]` holds a line in the old form, the Add private node card says so and offers Preview fix and Fix exten lines. Only lines in the exact old form (`exten => N,1,rpt,N`) in `[radio-secure]` are changed; comments are kept; an automatic copy is saved first. Asterisk reads the file again when restarted.
- Add private node changes the node's own old line instead of leaving it; Remove takes away either form. The M17 step changes an old line it finds (Purge puts the old one back).
- 44helper is a common tool; this affects both builds.
- This is a release: what the tab writes changed.

## 0.1.40 (2026-11-16)

Identity card: SvxLink **Node Info** rows under Stands alone, each with its own Set button. Node Info is what SvxLink sends to the reflector for its dashboard and map, from `/usr/local/etc/svxlink/node_info.json`.

- **Rows:** Location, Node type (repeater, simplex, hotspot or bridge), Sysop, Hidden from the map (yes or no), QTH name, Latitude, Longitude and QTH locator (Maidenhead, written as EN81xm). Each is checked before it is written, and numbers and yes/no are stored as JSON numbers and true/false.
- **The sample is replaced:** the file SvxLink installs describes a made-up repeater (sample receivers, transmitters and a tone list). The first Set replaces it with a plain bridge-node entry holding only the values set here, and the preview says so. A file you have already filled in keeps its other fields.
- **Switched on when ready:** `NODE_INFO_FILE` is commented out in `[ReflectorLogic]` as installed, so SvxLink sends nothing. It is switched on when Location, Latitude and Longitude are all set, never before, so the map never shows the node at 0.
- The usual preview, automatic save point and restart list (`svxlink-usrp`). A file that is not valid JSON is left alone.
- Tested on the real build: the rows read the installed file, five Sets replaced the sample and switched `NODE_INFO_FILE` on with the last one, and the test reflector's status page showed the node's location, type, sysop, position and monitored talkgroups.
- This is a release: the card reads and writes another file.

## 0.1.39 (2026-11-16)

SvxLink tab, USRP build: two new steps join the node to an SvxReflector, the server SvxLink nodes share talkgroups on. With them the main node reaches the reflector's talkgroups through the bridge node, and Node Controller's SVX tab (full build, coming) can pick talkgroups.

- **Step 10, (Optional) Run a test SvxReflector on this node:** a private reflector for testing before you have a password for a public network. It uses the `svxreflector` program step 5 already built, sets up `/usr/local/etc/svxlink/svxreflector.conf` with one user (your callsign) and the password you enter, a server certificate name of `localhost` and its own certificate folder (`/var/lib/svxreflector/pki`), and starts `svxreflector.service`. Safe to run again: the user is replaced, not added twice. Keep TCP and UDP 5300 closed in the firewall.
- **Step 11, Connect to an SvxReflector** (host, port, password, default talkgroup, monitored talkgroups): sets `[ReflectorLogic]` (with a one-hour talkgroup timeout so a picked talkgroup is not dropped after 30 seconds), adds `[SvxCtrlLogic]`, a control logic with no radio (Dummy receiver and transmitter) whose control device `/var/lib/svxlink/dtmf_ctrl` is how a talkgroup is picked (`91<TG>#` selects one, `910#` clears it, `9#` turns the link off), and adds `[ReflectorLink]` joining the control logic, `UsrpLogic` and `ReflectorLogic`. It restarts `svxlink-usrp` and shows SvxLink's reflector lines, ending with whether it logged in. The callsign comes from `svxlink.conf`; the step stops if it is still `MYCALL` or `N0CALL`. Safe to run again.
- The old step 10 (Set Callsign) and the Cockpit steps move to 12 to 14. Step 2 also installs `python3-yaml`, which the reflector's certificate hook needs.
- The Config tab's SvxLink USRP system also saves `svxreflector.conf` and its unit, and its Restart button restarts `svxreflector`.
- Tested on a real build (ASL3, the USRP fork and node 1900 in a Debian 12 container): both steps run from the page's API, SvxLink logged in to the test reflector, `91240#` selected talkgroup 240 on both ends, voice from the ASL3 side reached the reflector, and a second run of each step left both files unchanged.
- This is a release: the tab gained steps.

## 0.1.38 (2026-11-15)

SvxLink tab, stage 6 of SvxLink USRP: step 8 of the USRP build ("Switch UsrpLogic on and set its ports") now matches the bridge through ASL3's private node 1900.

- **Default ports** are 32000 (the port the ASL3 node listens on, SvxLink sends to it) and 34000 (the port the ASL3 node sends to, SvxLink listens on it), the mirror image of `rxchannel = USRP/127.0.0.1:34000:32000`. Before, the defaults were the fork's own 41234 and 41233.
- **Labels and notes** say "the ASL3 node" where they said "Analog_Bridge", and point to the Config tab's Add SvxLink bridge node button, which adds the node and sets the same two ports. Other ports can still be typed in to bridge to another program.
- A node already wired with other ports is not changed by this release; the step only uses the new defaults when it is run.
- This is a release: the step's default command changed.

## 0.1.37 (2026-11-15)

Config tab, stage 5 of SvxLink USRP: an **Add SvxLink bridge node** button on the Add private node card, shown when the SvxLink USRP build and ASL3 are both installed. One step wires SvxLink to ASL3 through a private node.

- **What it does:** adds the private USRP node (stanza, `[nodes]` line, exten line, `chan_usrp` set to load, Allmon3 entry, the same as Add node) and sets `USRP_HOST`, `USRP_RX_PORT` and `USRP_TX_PORT` in SvxLink's `[UsrpLogic]`, in both `svxlink.d/UsrpLogic.conf` and `svxlink.conf`, to the mirror-image ports. Preview shows every change as a diff and writes nothing; adding saves an automatic copy first. Nothing is restarted; the result names Asterisk and `svxlink-usrp`.
- **Numbers:** node 1900 with `rxchannel = USRP/127.0.0.1:34000:32000`, so SvxLink listens on 34000 and sends to 32000. If 1900 is taken the next free private number is used; if either port is used by another USRP node or bridge, the next free pair (34001/32001 and up). A number typed in the Node number box is used instead of 1900.
- **Safe to press again:** when SvxLink is already wired to a node it says so and changes nothing.
- A port line missing from `[UsrpLogic]` is added under its header; other sections are not touched. The result reminds that SvxLink listens on every interface, so its port must stay closed in the firewall.
- This is a release: the page and the server gained an action.

## 0.1.36 (2026-11-15)

Config tab, stage 4 of SvxLink USRP: the USRP pair check now reads SvxLink's `[UsrpLogic]` ports and matches them, mirror-image, against the private node's `rxchannel` in `rpt.conf`, the way it already does for Analog_Bridge and USRP2M17.

- **Paired:** `rxchannel = USRP/127.0.0.1:A:B` with `USRP_RX_PORT=A` and `USRP_TX_PORT=B` shows as "SvxLink ↔ node N (A/B)". With node 1900 that is `34000:32000`, `USRP_RX_PORT=34000`, `USRP_TX_PORT=32000`.
- **Warned:** SvxLink sending to a port other than the one Asterisk listens on; no bridge listening on the node's port (swapped ports show up this way); SvxLink ports with no `rpt.conf` node; `USRP_HOST` other than `127.0.0.1`; and the two `[UsrpLogic]` copies (`svxlink.conf` and `svxlink.d/UsrpLogic.conf`) holding different ports. With two copies the check uses `svxlink.d/UsrpLogic.conf`.
- **Port clash check:** SvxLink's listen port is included.
- **Verify with SysMon:** SysMon does not read SvxLink, so a SvxLink pair is checked by 44helper only and no longer counts as a disagreement; the result says so.
- This is a release: the check reads more files.

## 0.1.35 (2026-11-15)

Config tab, stage 3 of SvxLink USRP: the SvxLink rows under **Stands alone** on the Identity card each get a field and a Set button, like the other rows there. A row changes its own line only, with the preview, automatic save point and restart list (`svxlink-usrp`); secret rows use a password input and are masked.

- **SvxLink EchoLink password** (1 to 64 characters, no spaces, `#` or quotes), **sysop name** (1 to 40 characters) and **location** (1 to 27 characters, EchoLink's limit): `svxlink.d/ModuleEchoLink.conf`.
- **SvxLink reflector key** (1 to 64 characters, no spaces, `#` or quotes): `[ReflectorLogic]` `AUTH_KEY` in `svxlink.conf`, keeping its quotes. The `AUTH_KEY` lines of other sections are not touched. A commented-out key has no row and is not written.
- This is a release: the server writes more lines.

## 0.1.34 (2026-11-15)

Config tab, stage 2 of SvxLink USRP: the Identity card reads the source-built SvxLink's files (`/usr/local/etc/svxlink`). A node without SvxLink shows no new rows.

- **Callsign:** `CALLSIGN` in `[SimplexLogic]`, `[RepeaterLogic]` and `[ReflectorLogic]`, `CALL` in `[UsrpLogic]` in both `svxlink.conf` and `svxlink.d/UsrpLogic.conf` (the build installs both, so the card flags them when they differ), and the EchoLink module's `CALLSIGN` (compared without its `-L` or `-R`).
- **DMR ID:** `[UsrpLogic]` `DMRID`, in both files, when the line is active. The stock line is commented out and gives no row.
- **Stands alone:** the EchoLink module's `PASSWORD`, `SYSOPNAME` and `LOCATION`, and `[ReflectorLogic]` `AUTH_KEY` when active. These rows are read-only in this release.
- **Not read:** `[LocationInfo]` `CALLSIGN` (APRS) and the `AUTH_KEY` lines of other sections.
- **The Callsign and DMR ID fields write the new rows too**, because each section writes every row it shows: Set everywhere now also sets the SvxLink callsigns (quotes and `-L` kept) and an active `DMRID`, and the restart list names `svxlink-usrp`.
- A value in double quotes (`CALLSIGN="AA1AA"`) is now compared without the quotes, in every `.ini` the card reads.
- This is a release: the card reads and writes more files.

## 0.1.33 (2026-11-15)

Config tab, stage 1 of SvxLink USRP: the source-built SvxLink (the SvxLink tab's USRP variant, under `/usr/local/etc/svxlink`) is now a system the Config tab knows, next to ASL3, DVSwitch, USRP2M17 and Phone.

- **Save Restore point, Create point, Restore, Diff and the automatic save points** cover `svxlink.conf`, `svxlink.d/UsrpLogic.conf`, `svxlink.d/ModuleEchoLink.conf`, every other `.conf` in `svxlink.d`, `dv_users.json`, `node_info.json`, `gpio.conf` and the `svxlink-usrp.service` unit. `svxlink.conf` and `UsrpLogic.conf` are the two files it expects; a missing one is listed.
- It counts as installed when `/usr/local/etc/svxlink/svxlink.conf` is there. The apt package's `/etc/svxlink` is not covered.
- **Restart** for this system restarts `svxlink-usrp`, and skips it when the unit is not on the node.
- The Identity card does not read SvxLink yet; that comes in the next release.
- This is a release: the server saves and restores more files.

## 0.1.32 (2026-11-15)

Identity card, stage 6 of the write fields: the **ASL node number** section gets a **Rename** button, with a box for the old node when several public nodes are on the node. It renames one public node, with the same preview, automatic save point and restart list as the other sections, and puts every file back if one write fails. This release is held in `channels/overrides.json` until it has been tried on a Pi Zero 2 W.

- **Changed:** the `[OLD]` stanza header in `rpt.conf` (the template suffix is kept) and the node's line in `[nodes]`; the node part of the `register =>` line in `rpt_http_registrations.conf` (the password is kept); `NODE` in `savenode.conf`; the `[OLD]` header in `allmon3.ini`; `astnode` in `echolink.conf`; `NODE` and `exten =>` lines for the node in `extensions.conf`; `asl_node` in `asl_dvs.conf`; `node =` in `nodetalker.conf`, `nodelisten.conf` and `sysmon.conf`; and 44helper's own `[identity] node`.
- **Listed in the preview, not changed:** every other line that still names the old number, including `rxchannel = SimpleUSB/OLD` and its stanza in `simpleusb.conf`, the SysMon label, the Allmon3 page title, the hostname and `/etc/hosts`. A line that may hold a secret is shown as hidden.
- **Refused:** a new number that is not 4 to 7 digits, is in the private range 1000 to 1999, equals the old one, or is already used in `rpt.conf`, `allmon3.ini`, the registrations or `savenode.conf`; an old node that is not a public node in `rpt.conf`.
- The restart list names `asterisk`, `allmon3`, `nodecontrol`, `nodetalker`, `nodelisten` and `sysmon`. The registration for the new number must already exist on allstarlink.org with the same password.
- This is a release: the page script and the server gained behaviour.

## 0.1.31 (2026-11-15)

Identity card fix, found by running the write fields against a real ASL3 and DVSwitch install: `Analog_Bridge.ini` and `DVSwitch.ini` put a comment after the value on the same line (`gatewayDmrId = 1234567    ; ID to use ...`), and the card took the comment as part of the value.

- **Reading:** the card now shows the value without the trailing `; comment`. Before, Analog_Bridge `gatewayDmrId` and `repeaterID` and the STFU `UserID`, `BMPassword` and `TalkerAlias` rows held the comment too, so the DMR ID and BrandMeister password sections showed "differs" on a stock install when the values matched.
- **Writing:** the DMR ID and DMR ID + suffix fields now change those lines (0.1.27 skipped them as "not a DMR ID"), and every set field keeps the comment and its spacing (0.1.28 and 0.1.30 wrote over the comment on `BMPassword` and `TalkerAlias`). The BrandMeister preview's note about the DMR network password now sees the old value.
- This is a release: what the card reads and writes changed.

## 0.1.30 (2026-11-15)

Identity card, stage 5 of the write fields: each row under **Stands alone** gets a field and a Set button in its last cell. A row changes its own line only, with the same preview, save point and restart list as the sections; secret rows use a password input and are masked in the preview and the log.

- **EchoLink node number** (1 to 7 digits) and **EchoLink password**: `echolink.conf`. Restart list: `asterisk`.
- **IAX client secret**, one button per row: the one `secret` line of that row's file and section, so the two `[iaxrpt]` secrets (in `iax.conf` and `iaxrpt-users.conf`) change separately. Restart list: `asterisk`. The client that logs in with it must be given the new secret.
- **DMR network password**: MMDVM_Bridge `[DMR Network] Password`. Restart list: `mmdvm_bridge`.
- **NXDN Id** (1 to 5 digits): MMDVM_Bridge `[NXDN] Id` and `var.txt` `nxdn_id` together. The card now also shows `var.txt` `nxdn_id` as its own row, which can be set alone.
- **STFU TalkerAlias** (1 to 30 characters): `DVSwitch.ini`. Restart list: `stfu`.
- **dvs tgif_password**: `var.txt`. No service to restart.
- **ircddbPassword** and **remotePassword**: `/etc/ircddbgateway`. Restart list: `ircddbgatewayd`.
- A row that is no longer there (the files changed since the card loaded) is refused with a note to reload the card.
- This is a release: the page script and the server gained behaviour.

## 0.1.29 (2026-11-15)

Identity card, stage 4 of the write fields: the **ASL node password** section gets a password input, a Node box and a Set button, with the same preview, save point and restart list (`asterisk`) as the other sections. Old and new values are masked.

- The password (1 to 64 characters, no spaces, quotes, `: @ ; $`, backtick or backslash) is written to the password part of the `register => NODE:password@host` line in `rpt_http_registrations.conf`, keeping the node, host and any trailing comment, and to `PASSWORD` in `savenode.conf` when its `NODE` is the chosen node. A commented-out `register` line is left alone.
- With one registered node it is used automatically. With several, the preview names them and asks for the node number in the Node box; only that node's line changes. A node that is not registered here is refused.
- The preview says that the password on allstarlink.org is not changed: the two must match, or the node stops registering.
- This is a release: the page script and the server gained behaviour.

## 0.1.28 (2026-11-15)

Identity card, stage 3 of the write fields: the **BrandMeister password** and **AMI secret** sections each get a password input and a Set button, with the same preview, save point and restart list as the other sections. Old and new values are masked in the preview and the log.

- **BrandMeister password** (1 to 64 characters, no spaces, quotes, `$`, backtick or backslash) is written to STFU `BMPassword` in `DVSwitch.ini` and to `var.txt` `bm_password`. If MMDVM_Bridge's `[DMR Network] Password` holds the old BrandMeister password, the preview says so; that line is not changed here. BrandMeister SelfCare is not changed either.
- **AMI secret** (1 to 64 characters, no spaces, quotes, `; # % = $`, backtick or backslash) is written to `pass` in every numbered Allmon3 node section and to `secret` for the `manager.conf` users Allmon3 logs in as (all users when Allmon3 names none). Other `manager.conf` users are left alone. The two are written together, because they must match.
- **A failed write now puts the files already written back** for every set action, Callsign and the DMR sections included, and says so. Before, the files written before the failure stayed changed.
- This is a release: the page script and the server gained behaviour.

## 0.1.27 (2026-11-15)

Identity card, stage 2 of the write fields: the **DMR ID (7 digits)** and **DMR ID + suffix** sections each get an input and a Set button, like Callsign. Preview first, then an automatic save point, then the write; no service is restarted, and the restart list names `mmdvm_bridge`, `analog_bridge`, `stfu` and `ysfgateway`.

- **DMR ID** (exactly 7 digits) replaces the first 7 digits and keeps any suffix after them, in MMDVM_Bridge `Id`, Analog_Bridge `gatewayDmrId` and `repeaterID`, STFU `UserID`, YSFGateway `Id`, and `var.txt` `dmr_id`, `rpt_id`, `rpt_id_2` and `rpt_id_3`. A value that is not a number of 7 or more digits is left alone and named.
- **DMR ID + suffix** (2 digits; the No suffix button removes it) changes only what follows the first 7 digits, in MMDVM_Bridge `Id`, Analog_Bridge `repeaterID` and the `var.txt` `rpt_id*` line that matches the node's own MMDVM_Bridge `Id`.
- The card now also reads `var.txt` `rpt_id`, `rpt_id_2` and `rpt_id_3`.
- This is a release: the page script and the server gained behaviour.

## 0.1.26 (2026-11-15)

Identity card, stage 1 of the write fields: the set action behind the Callsign field is now one generic action (`id_set_preview` and `id_set`, with a `group`), so the other sections can use it in the next releases. Nothing changes on the page yet, and the Callsign field works exactly as before; the old `id_set_callsign` actions still answer. Secret values are masked in previews and the log. A write can now be limited to one exact line (file, section, key). This is a release: the server gained actions.

## 0.1.25 (2026-11-15)

Error replies (status 400 and up) now carry a `message` key, the same text as `output` (or `error`), like the other tools. `output` stays, so a page or tool from an older version keeps working. This is a release: what the server sends changed.

## 0.1.24 (2026-11-13)

Login sessions and lockout follow the common model (`shared/confio.py`, the same code as Node Talker, Node Recorder and instmon). This is a release: the server's session rules changed.

- **Tier: strict.** A session ends after 2 hours without use and never lasts more than 12 hours in all. The cookie is renewed about once an hour while in use (it used to be written for a year). Sessions still survive a restart of the helper on the same boot (the file in `/run/44helper` now holds hashes with the boot id and is ignored after a reboot).
- **One Log Out.** The "Log out all devices" link and its route are gone; Log Out ends every login on every browser and device.
- **A password change ends every session.** When the root password changes, every login stops working and the page asks again.
- **Safer cookie.** Only a hash of each session's key is kept (at most 50 sessions); on an https page the cookie name starts with `__Host-` and is Secure.
- **Failed logins wait longer each time.** After 5 mistakes from one address the wait is 5 s, doubling to 300 s; a login that works clears it. (Before, 44helper locked an address for a flat 15 minutes after 5 mistakes in 5 minutes.)
- **Nothing else changes.** Same password, same login request.

## 0.1.23 (2026-11-13)

The login screen has an eye button in the password field and now looks the same in every tool. This is a release: the page script changed.

- **One login screen everywhere.** A dark card with the tool's name, one password field, a Log in button and a line for errors, and the licence line at the foot of the page. The "Welcome to the KD8PGK ..." line, the sub-title and the field label are gone, and the field says "Password". Colours, sizes and fonts are the same in every tool (the style comes from one shared block of code); the ids the page scripts use are unchanged.
- **Eye button on the password field.** Press it to see the password in the clear and press it again to hide it. It hides the password again when the form is sent, when the page is hidden or left, and it keeps the cursor in the field. It is drawn with the page's own colours and is a real button with a label ("Show password" / "Hide password") for keyboards and screen readers.
- **Nothing else changes.** The login request, the cookie and the lockout are as before; the password is typed into the same field and is never stored by the page.


## 0.1.22 (2026-11-12)

Third of three tunnel releases: purge, the fallback unit, the page.

- **Purge has two more steps.** "Remove the outbound reflector rules" and "Remove the boot order" (which also turns `net.ipv4.ip_nonlocal_bind` back off if 44helper set it). Before, these stayed behind after a purge.
- **The fallback unit is handled in more places.** Restart tunnel and the split routing action use whichever unit is running (`wg-quick@wg0` or `44net-tunnel.service`). On a node with only the fallback unit, the boot order enables that unit, gives it the retry drop-in and makes the wait-for-network script look at it. Nodes on `wg-quick@wg0` get the same boot files as before, so their boot order stays "Set". The half tunnel and full tunnel with exceptions still need `wg-quick@wg0`.
- **Convert can use the current config.** Step 1 has a "Use the current config" box: only the AllowedIPs line changes, the key and tunnel server stay, and the old file is saved as wg0.conf.pre-replace. It is refused for a config with more than one peer or its own Table or FwMark line.
- **Convert keeps the pasted config.** The text box was emptied when a later step redrew the list, so step 3 asked for the paste again.
- **DNS the tunnel can't reach is switched off on a write.** When a write leaves the DNS servers outside AllowedIPs (for example full to split with public DNS servers set), the DNS setting is removed and the result says so. Before, lookups would have gone into wg0 and been dropped.
- **The outbound reflector ports card moved.** It is now a collapsed troubleshooting block after the netcheck one on the Full Tunnel tab, without the step number 4b, and says it only matters when the Pi filters outbound traffic. Split Tunnel step 4b is unchanged.
- **Tested here:** 6 new unit tests in `ci/test_ci.py`, and the new page functions run in Node against a stub page (Convert box, the moved card, the five purge steps). **Not yet tested on a node:** boot order on a node that uses the fallback unit, and the page in a browser.
- This is a release, not a cosmetic build.

## 0.1.21 (2026-11-11)

Second of three tunnel releases: the Verify button and the Health card.

- **Verify knows the tunnel type.** It reads the type from wg0.conf (full, split or half), not from the tab. On a full tunnel the internet (1.1.1.1) must go through wg0 and the public address must be a 44Net address; on a split or half tunnel the internet must keep the normal route, and a home address is reported as expected. Every line now starts with ok, FAIL or note, the public-address line included.
- **New MTU check in Verify.** It pings the tunnel server on the normal route (using the tunnel's own packet mark) with a full-size, don't-fragment packet. If that doesn't fit, it tries smaller sizes and names the MTU to set on the DNS & MTU card. This catches "ping works, downloads stall". If the server doesn't answer ping, the line says the MTU was not tested.
- **The public-address test uses the real 44Net ranges** (`44.0.0.0/9`, `44.128.0.0/10`). Before, anything starting with `44.` passed, which includes the part of 44/8 that is no longer 44Net.
- **"No handshake" names the likely cause.** In order: no Endpoint line; the Endpoint name doesn't resolve; the tunnel server routes back into wg0; the clock isn't synchronised; packets sent but nothing received (tunnel not approved, wrong key, or outgoing UDP blocked, with the port); nothing sent yet.
- **Status is quicker when DNS is down.** The tunnel server's name is only looked up when the answer matters (not on a full tunnel or with the split routing block), and the result is kept for 30 s. Re-check and every Health fix clear it. An old tunnel-server route line is still removed from a config that no longer needs it.
- **Wording.** The netcheck card and scan say what really happens on a full tunnel: an internet probe fails until the tunnel has a handshake, while the LAN and the router stay reachable. "Fix the tunnel-server route" says what it writes (the split routing lines, or the route lines when the config has its own Table or FwMark).
- **Tested here:** 8 new unit tests in `ci/test_ci.py` (Verify by tunnel type, the MTU steps, the ping mark, each handshake cause, the lookup cache, the public-address ranges) with the system calls mocked. **Not yet tested on a node:** the MTU ping against a real tunnel server, and `ping -m` on the node's ping.
- This is a release, not a cosmetic build.

## 0.1.20 (2026-11-11)

First of three tunnel releases: the check a WireGuard config gets before it is written, and the write itself.

- **`::/0` is removed from AllowedIPs when the tunnel has no IPv6 address.** The portal's config carries `0.0.0.0/0, ::/0`. With no IPv6 address on wg0, wg-quick still routes all IPv6 into the tunnel, where it is dropped, so hosts with IPv6 addresses hang on a network that has IPv6. The paste check now lists the removal before writing, and any later 44helper write of wg0.conf does the same. A config with an IPv6 address under `Address` is left alone.
- **The Full Tunnel tab checks AllowedIPs properly.** Any range without `0.0.0.0/0` (for example `44.0.0.0/8`) is now stopped with the same rewrite-or-stop choice the Split tab has. Before, only the exact split set was noticed, so such a config was written with split routing and recorded as a full tunnel.
- **A lower-case `allowedips` key no longer skips the tab check.**
- **A section header with a comment (`[Interface] # text`) is read as a header.** Before, such a config was refused with a message about the private key, and the line editors (AllowedIPs, keepalive, Address) did not find its sections.
- **A write that changes the tunnel's routing stops the tunnel first.** When wg0 is up and the new file switches between full-tunnel and split-tunnel routing (the 4b AllowedIPs repair, or Replace the config with the other shape), the tunnel is stopped with the old file, the file is written, and the tunnel is started again. Before, the restart took the tunnel down with the new file, which left wg-quick's table 51820 rules (or the split rule for table 4445) loaded until a reboot; half-tunnel step 2 then failed with "came up as a full tunnel". If the tunnel will not stop, nothing is written. If the write fails, the tunnel is started again with the old file. Works with `wg-quick@wg0` and with the `44net-tunnel.service` fallback unit.
- **Leftover routing rules are cleared.** Before a tunnel start (step 6, the stop-write-start above, half-tunnel step 2), rules pointing at table 51820 or 4445 and wg-quick's `suppress_prefixlength 0` rule are removed, but only while no WireGuard interface exists at all, so another tunnel's rules are never touched.
- **Page text.** The 4b repair card and its confirm box say that a running tunnel is stopped and started, and to do it from the LAN.
- **Tested here:** 14 new unit tests in `ci/test_ci.py` (sample configs through the paste check; the stop-write-start order, its failure paths and the rule clean-up with the system calls mocked). **Not yet tested on a node:** the stop-write-start and the rule clean-up against a real wg-quick; run the 4b repair on a full tunnel and check `ip rule` afterwards.
- This is a release, not a cosmetic build.

## 0.1.19 (2026-11-08)

- **Private nodes on the Config tab use the shared rpt.conf number search.** Which numbers are taken, and which is the next free one from 1000, now come from `rpt_scan` and `rpt_next_free` in `shared/confio.py`, the same code Node Recorder and Node Controller use, so the three tools agree on what is in use. Nothing about how a node is written, previewed or removed changes, and the managed bundle blocks are still left alone.
- **One stricter check.** A number whose only trace in rpt.conf is a `[functionsN]` section is now counted as taken, so a new private node can no longer be added on top of an old function list. Numbers still skipped as before: the main node's, 1921, 1917 and 1999.
- **Two unused page functions removed.** `_ovLevelLabel` (Overview tab) and `qmEsc` (Update tab) were never called and are gone, as the repo's unused-code rule asks. No page behaviour changes.
- This is a release, not a cosmetic build.

## 0.1.18 (2026-11-07)

- **Package jobs stop after 60 minutes.** Every apt job the helper runs as a system unit (Update tab apt update and upgrade, the install tabs, the package repair, quiet-mode package jobs) now gets a 60-minute runtime cap (`RuntimeMaxSec=3600`). Before, these jobs had no limit, so a stalled download could run forever with no message.
- **A stopped package job says so.** When the cap is reached, systemd stops the job and the log ends with the same safety message used for stopped apt steps: wait for apt, run the reconfigure step, re-run the stopped step, and reboot only after that. The job is reported as failed.
- **Tested here:** the unit start arguments include the cap; a timeout result is reported as a failure with the safety message; a normal finish is unchanged. **Not yet tested on a node:** a real apt upgrade on a slow link that reaches 60 minutes.

## 0.1.17 (2026-11-03)

- **M17 steps 5-7 are one automatic step.** "Add the M17 node to rpt.conf, modules.conf and extensions.conf" replaces the three by-hand steps, with one node-number field (default 1917). It adds the node stanza and its `[nodes]` line (rpt.conf), changes `noload` to `load` for chan_usrp (modules.conf, either `=` or `=>` spelling) and adds the extension to `[radio-secure]` (extensions.conf). The later steps move up by two (Restart Asterisk is now step 6).
- **Safe by design.** It reads all three files and plans every edit before writing anything, and stops without changes if the node number is already used, a stanza is missing, or a file has Windows line endings. The first change to a file keeps `<file>.44helper-bak`. After writing it reads each file back, and puts the originals back if anything does not match. Running it again leaves what is there alone. Every added line is tagged `44helper M17`.
- **Purge undoes the edits.** New purge steps "Undo the Asterisk config edits" and "Restart Asterisk" remove only the tagged lines and put the original `noload` line back. Edits made by hand are left alone. The old note saying purge never reverts these files is updated.
- **Not added:** the optional `NODE1 = ...` line in rpt.conf `[globals]` (the upstream README reports it without confirming it is needed). Add it by hand if your config uses NODE/NODE1 globals.
- **Tested here:** the shipped command under `sh` and `bash` on sample ASL3-style files: fresh apply, a second apply, undo (all three files identical to the originals), another node number, a modules.conf with no `noload` line, a node number already in use, a missing `[radio-secure]` stanza, a bad node number, and a forced write failure (originals restored). **Not yet tested on a node:** a real ASL3 install, and Asterisk loading chan_usrp after the restart.

## 0.1.16 (2026-11-03)

- **Open in terminal on three more steps.** Cloudflare "Install the connector service" asks for just the tunnel token (hidden, checked for stray characters) and runs `cloudflared service install` itself, so the token stays out of the Actions Log. Cloudflare "Run a quick test tunnel" asks for the local port (default 8989) and runs the tunnel in the terminal. Ampersand hub "Other settings" opens `/usr/etc/amp-hub.env` in nano. The notes on those cards mention the button.
- **Tested here:** the three commands against stub `cloudflared`/`sudo` (good token, bad token, empty, default and custom port, a non-number port, missing env file) and that they appear in the terminal's allow-list. **Not yet tested on a node:** the buttons in the page.

## 0.1.15 (2026-11-03)

- **Claude Code sign-in opens in the Remote Control folder.** The sign-in step now starts Claude as the login user inside the Remote Control folder, so the folder can be trusted there. The note says to answer Yes to trust the folder (the service refuses to start until it is trusted) and to exit with /exit or Ctrl+C twice.
- **New Root shell in the terminal.** A **Terminal** link in the page header opens a root shell on the node. It needs the root password, works on the local network only, and asks to switch the terminal on first when it is off. The sign-in step also appears in the terminal's command list.
- **Folder and service steps keep the 0.1.14 fix** (`${d#??}`, works under `/bin/sh`).
- **Tested on a node:** the sign-in step and the terminal, from the node's own build of this file. **Not retested here:** the page in a browser.

## 0.1.14 (2026-11-03)

- **Claude Remote folder and service steps work under `/bin/sh`.** Both commands used `${d:2}`, which only bash understands. The node runs them with `/bin/sh` (dash on Debian), so they stopped with "Bad substitution". They now use the POSIX form `${d#??}`, which gives the same result in both shells.
- **Tested here:** both commands' path logic under dash and bash (`~/claude-remote`, `~`, an absolute path). **Not yet tested on a node:** the two steps run from the page.

## 0.1.13 (2026-11-03)

- **M17 purge removes the real unit file.** The "Remove the systemd unit" step deleted only `/etc/systemd/system/usrp2m17.service`, but the USRP2M17-Selector installer writes the unit to `/usr/lib/systemd/system/usrp2m17.service`, so the file stayed behind after a purge. The step now removes both paths, then reloads systemd. Its note says so.
- **Tested here:** the step's command against a scratch copy of both paths (both files removed, no error when one is missing). **Not yet tested on a node:** a full M17 install followed by a purge.

## 0.1.12 (2026-11-03)

- **New Claude Remote tab.** Installs Node.js 22 and Claude Code on the node, signs in, and runs `claude remote-control` as a systemd service in a folder you choose. Works on Debian 12 (Bookworm) and 13 (Trixie), on Debian or Armbian, on x86-64 and arm64. Eight steps: check, Node.js, Claude Code, sign-in (manual, in a terminal), folder, service, status, stop. Purge removes the service, Claude Code and Node.js 22.
- **Node.js comes from nodejs.org, pinned.** Claude Code needs Node 22 or newer, and the Bookworm and Trixie packages are older. The tab downloads node-v22.23.4 for the node's processor and checks its SHA256 against the value pinned in 44helper, then installs it under /opt. Nothing comes from a third-party apt source.
- **Claude Code is pinned** to @anthropic-ai/claude-code 2.1.317. The service runs as the login user (the one that signed in), not root, and its folder must be inside that user's home, not hidden.
- **Tested here:** the Node 22 x64 download and checksum; the arm64 checksum (download only); Claude Code 2.1.317 installed with that Node and run (`claude --version`); the folder rules (accepted and refused cases); the unit file the service step writes. **Not yet tested on hardware:** the service under systemd on the Orange Pi (arm64), and whether `claude remote-control` runs without a terminal under systemd.

## 0.1.11 (2026-11-02)

- **Ampersand is Trixie (Debian 13) only.** The Ampersand download step, which both the radio-node (amp-server) and hub (amp-hub) installs run first, now stops on any other release with a message naming the release it found. Nothing is downloaded or changed. The tab's warning says so too. The hub build 20260225 needs GLIBC 2.38, which Debian 12 (Bookworm) does not have, so it failed to start on a Bookworm node after its settings file loaded.

## 0.1.10 (2026-11-02)

- **DVSwitch installs the digital-mode gateways.** The DVSwitch install step (Bookworm step 4, Trixie step 6) now also installs `ircddbgateway`, `ysfgateway`, `p25gateway` and `nxdngateway`. Before, only the bundle, the bridges and md380-emu were installed, so the gateway step ("Enable the digital-mode gateways at boot") failed with none of the four installed. On node yoganode the four packages exist in the DVSwitch repo, and the bundle does not bring them. The Trixie dry-run step checks them too.
- The gateway units' names after install are not yet confirmed on a node: the enable step expects `ircddbgatewayd`, `ysfgateway`, `p25gateway` and `nxdngateway`.

## 0.1.9 (2026-11-02)

- **Ampersand hub settings are fields, not hand edits.** Step 4 (Set the hub's node, password, port and access) now has fields for the node number, node password (blank for a private node), IAX port, auth mode (OPEN by default) and allowed node numbers (comma-separated; blank leaves the line commented out, so any node can connect). Each is checked before it is written, and the step writes them into `/usr/etc/amp-hub.env` with the greeting. Step 5 is still the manual block for other settings.
- The node password field has its own rule, so a blank password (a private node) is accepted. The shared password rule is unchanged.
- The `AMP_IAX_PROTO` line from the earlier manual text is not in the repo's env template, so it is not a field. It needs checking against the Ampersand package before it is added.
- Includes the 0.1.8.1 text changes (step 10 note and M17 installer note).

## 0.1.8.1 (2026-11-02)

- **M17 installer card is shorter.** The note for the M17 tab's "Run the installer" step is now three sentences: type the callsign and press Run, what the installer does, and that Open in terminal is the backup if Run fails. The callsign field, Run button and terminal row are unchanged.
- **Step 10 note matches the package list.** The note for ASL3 step 10 (Appliance) said `asl3-appliance-pi` installs on Bookworm, which 0.1.7 showed is wrong. It now says Bookworm publishes only `asl3-pi-appliance` (Raspberry Pi only; a PC gets a skip message), and Trixie installs `asl3-appliance` with the Pi or PC companion. The package list is unchanged.

## 0.1.8 (2026-11-01)

- **The WiFi adapter that is up is found first.** The shared `system_profile` (kept identical in 44helper and wifimon, and checked by the repo check) picks the first WiFi adapter that is up, then `wlan0`, then the first WiFi device. A USB adapter with another name, such as `wlx…`, is found when it is connected. Nothing else changes.

## 0.1.7 (2026-10-30)

SvxLink tab (package and USRP fork) fixed, and every install tab test-installed, then purged, in Debian 12 and 13 containers (x86-64, with systemd) through 44helper's own step engine. What a container cannot test: a sound card (SvxLink then stops, as it should), WireGuard in the kernel (the tunnel start), aarch64 packages, and asl-menu and the other by-hand steps.

- **USRP build never ran.** Step 4 (now 5) looked for the text `WITH_CONTRIB_USRP_LOGIC` in the fork's build files to make sure the USRP part exists. The fork makes that switch from a macro (`add_contrib(USRP_LOGIC …)` → `WITH_CONTRIB_${name}`), so the text appears nowhere and the step always stopped with "this copy of the fork has no WITH_CONTRIB_USRP_LOGIC build switch". It now also accepts `add_contrib(USRP_LOGIC`.
- **USRP install failed at the end of the build.** SvxLink's `make install` gives its spool folder to the `svxlink` user, which was only created two steps later, so it stopped with "invalid user: svxlink:svxlink". Creating the user is now step 4, before the build (step 5).
- **USRP audio never reached the other side.** The by-hand step 8 added a `[LinkToUsrp]` section but not `LINKS=LinkToUsrp` in `[GLOBAL]`, and SvxLink only uses links listed there. Step 8 now runs from the page:
  - It asks for the callsign and the two ports.
  - It adds UsrpLogic to `LOGICS`, `LinkToUsrp` to `LINKS` and the `[LinkToUsrp]` section joining your radio logic (the first in `LOGICS`).
  - It sets the callsign, `USRP_HOST=127.0.0.1`, the ports and `DV_USER_INFOFILE` in both `[UsrpLogic]` copies.
  - It keeps a backup of the first version.
- **USRP service from the page.** Step 9 writes `/etc/systemd/system/svxlink-usrp.service`, started the way the Debian package starts SvxLink (as root, dropping to `svxlink`). It refuses while the apt svxlink service runs, starts the service and shows SvxLink's own log if it stops.
- **Package Enable & start** shows SvxLink's own log when it stops, with the usual cause (the sound card in `[Rx1]`/`[Tx1] AUDIO_DEV`).
- **ASL3 Appliance step:** the package names differ by release.
  - Debian 12 publishes only `asl3-pi-appliance` (Raspberry Pi).
  - Debian 13 publishes `asl3-appliance` plus `asl3-appliance-pi` or `asl3-appliance-pc`.
  - The step now installs the right ones. On a Debian 12 PC it says there is none, instead of failing with "Unable to locate package asl3-appliance".
- **Ampersand:**
  - The real-time priority line (`chrt`) of the amp-server unit and the amp-hub unit is now optional (`ExecStartPost=-+…`). Where the kernel refuses real-time scheduling ("chrt: failed to set pid's policy: Operation not permitted"), the service starts without it instead of failing. For the hub this is in 44helper's drop-in.
  - The udev step creates `/etc/udev/rules.d` if needed and skips the reload when udev isn't installed.
- **Split and Full Tunnel step 1a** installs `wireguard-tools` without its recommended packages (the module is in every current kernel). `wireguard` and `wireguard-tools` recommend `wireguard-modules`, and on a machine whose kernel package doesn't provide it, apt installed a whole new kernel to satisfy that.
- **Package steps kept their `${…}` shell variables.** Steps that install or remove packages run as their own systemd job (`systemd-run`), and systemd replaces `${NAME}` in the command with its own (empty) environment value before the shell sees it. Every `${…}` in those steps came out empty. Among others:
  - the purge package lists (`${Package}`) purged nothing;
  - DVSwitch's "re-install a part whose `/opt` folder is empty" loop (`${pair%%:*}`) never repaired anything.

  44helper now passes the command with `$` written as `$$`, which systemd turns back into `$`.
- **DVSwitch repair checks its result.** When a re-installed part's `/opt` folder is still empty (apt only warns "cannot be downloaded" when the DVSwitch source is missing), the step stops and says so instead of reporting OK.
- **ASL3 purge can run twice.** Removing the ASL3 repo package now skips it when it is already gone, instead of failing with "Unable to locate package asl-apt-repos".
- **ASL3 and DVSwitch purges** purge only the packages the node has. apt refused the whole command when one name was unknown to its repositories (on Debian 12: `asl3-appliance`, `asl3-appliance-pi`), so nothing was purged.

## 0.1.6 (2026-10-29)

Ampersand tab: the standard install (amp-server) and the hub install (amp-hub) run from the page, end to end. Checked against the Ampersand guides and the published packages.

- **Downloads check the package first.** The download step has a Version box (the release date). Before downloading, it checks that the processor is aarch64 or x86_64 (no package exists for a 32-bit OS) and that Ampersand publishes that version for it. If either fails, it stops with a message instead of a failed download. On 2026-10-29 amp-server 20260610 existed for aarch64 only: the x86_64 file is gone from Ampersand's server. Download output is shortened (`wget -nv`).
- **Standard install (amp-server):**
  - Step 2 also installs `libasound2` and `libusb-1.0-0`. The binary needs them, and the guide's package list leaves them out.
  - Step 3 writes the upstream udev rule (`/etc/udev/rules.d/99-ampersand.rules`) and reloads udev.
  - Step 6 **Install & start the service** (Run as user, Web UI port):
    - stops a running amp-server (an upgrade), copies the binary to `/usr/bin`, and adds the user to `audio`, `dialout` and `plugdev`;
    - writes the unit from the current guide (10 s start delay, real-time priority) and starts it, then shows the log if it fails.
  - New optional step 7 sets a web UI password in a root-only drop-in.
  - The first run is now optional, with a note that it saves settings for root, not for the service's user.
- **Hub install (amp-hub):**
  - Step 2 installs the guide's packages (`net-tools wget libcurl4-gnutls-dev`). Before, only wget was installed, and the binary needs libcurl.
  - Step 3 fixes two faults in the 20260225 package:
    - its unit reads `/etc/amp-hub.env`, but install.sh puts the file in `/usr/etc`, so the service could not start. A drop-in now points it at `/usr/etc/amp-hub.env`.
    - `AMP_PIPER_DIR=/etc` does not match where the voice is installed, which crashes the hub at start. It is set to `/usr/etc`.
  - Running step 3 again upgrades the hub and keeps your settings.
  - New step 4 sets the node number, password, greeting and IAX port.
  - The reference block for the other settings drops the `export` prefixes (the service reads the file directly) and the wrong default port.
  - Step 6 starts the hub and shows the log.
- **Purges:** the server purge also removes the password drop-in. The hub purge removes the drop-in and the program files install.sh copied (binary, libraries, voice).

## 0.1.5 (2026-10-29)

- **Add private node updates Allmon3.** Adding a node also adds it to `/etc/allmon3/allmon3.ini`, and Remove takes it out, in the same preview and automatic copy. The ASL3 Restart button restarts Allmon3 with Asterisk. The Travel Node preset uses the same code as before, now shared. The Allmon3 update is the shared `allmon3_sync` in `shared/confio.py`, kept identical in 44helper, both Dashboard builds and Node Talker and checked by the repo check. It only adds a section that is missing, copying `host`, `port`, `user` and `pass` from this node's public node section, and only removes the section of a node this tool removed. The public node's section is never changed. With no allmon3.ini, or no public node section to copy from, Allmon3 is left alone and the result says so.

## 0.1.4 (2026-10-29)

- **Add private node (Config tab, under Travel Node preset).** A new card adds a private node (1000-1999) to rpt.conf the same way the Dashboard's Phone tab and Node Talker do: a stanza with the main node's template, a `[nodes]` line on this node's IAX port (`radio@127.0.0.1[:port]/N,NONE`) and, if ticked, `exten => N,1,rpt,N` in extensions.conf `[radio-secure]`.
  - **Number:** blank picks the next free one, skipping every number already in rpt.conf and the usual ones (1921 Node Talker, 1999 DVSwitch, 1917 M17). 1921 is refused: Node Talker adds it.
  - **Type:** Plain (`rxchannel = Local/pseudo`) or USRP bridge (`USRP/127.0.0.1:<other program's port>:<Asterisk's port>`) with the upstream USRP2M17 values. A USRP node refuses ports another USRP node already uses, warns on other port clashes and sets chan_usrp to load.
  - **Preview** shows every change and writes nothing. **Add node** saves an automatic copy first. Asterisk is not restarted.
  - A node added here carries the line `; 44helper: private node added on the Config tab (remove it there)` and is listed on the card with **Preview remove** and **Remove** (stanza, `[nodes]` line, exten line). Nodes the card did not add, the Dashboard's Phone nodes and Node Talker's node are never touched.
- **The Travel Node preset leaves Node Talker's node alone.** Node Talker's transmit node (1921, marked by its own comment line) was saved into the preset without that line, and applying a preset without it removed it. Saving now leaves it out. Applying never removes or rewrites it, keeps its comment line and `[nodes]` line, and skips a 1921 carried by an older preset. Add it on each node from Node Talker's TX card.

## 0.1.3 (2026-10-29)

Cloudflare tab fixes.

- **The pre-flight checks the Cloudflare apt source and key.** Cloudflare changed its package signing key on 30 Oct 2025 and the old key stopped working on 30 Apr 2026. A node that installed cloudflared before then still has the old key, so `apt update` fails, and with it every install step on the other tabs that starts with `apt update`. Step 1 now shows the Cloudflare apt source and warns when the key is missing or older than the change. Running step 2 again replaces the key.
- **Install stops on a second Cloudflare source.** When another apt source file (for example a `cloudflared.sources`) already names Cloudflare's repo, step 2 stops and names the file before it writes anything. Two sources with different keys make every `apt update` fail with "Conflicting values set for option Signed-By".
- **Purge removes the apt source and key.** Both purges (token and quick) now remove `/etc/apt/sources.list.d/cloudflared.list` and the signing key after the package. Before, apt kept checking Cloudflare's repo after cloudflared was gone, and failed once the key was out of date.

## 0.1.2 (2026-10-29)

Split Tunnel and Full Tunnel fixes (both tabs share these steps).

- **No second firewall.** Step 1 (firewalld) stops with a message when ufw is the active firewall, instead of installing firewalld next to it. The tunnel steps use firewalld zones, and two firewalls fight over the rules. Switch ufw off first, then run the step again.
- **DNS keeps working after step 1a on Debian.** Installing systemd-resolved turns `/etc/resolv.conf` into a link to resolved. On a machine without NetworkManager, nothing hands resolved the DNS servers, so names stopped resolving. The step now notes the servers the machine used before. When resolved has none afterwards, it sets them in `/etc/systemd/resolved.conf.d/44helper-dns.conf` and restarts resolved. It then tries a real lookup and warns when names still don't resolve. With NetworkManager (Raspberry Pi OS) nothing changes.
- **Full tunnel start checks its routing tools.** wg-quick needs `nft` or `iptables-restore` for a 0.0.0.0/0 tunnel. When neither is installed, Start stops with a message to install nftables, instead of wg-quick failing and taking the tunnel down.

## 0.1.1 (2026-10-29)

Install-tab fixes for Raspberry Pi and Debian.

- **USRP2M17 installs from the page.** M17 step 4 has a Callsign box. Run answers install.sh's only question (the callsign, put in capitals) and runs it with `DEBIAN_FRONTEND=noninteractive`, so no terminal is needed. The terminal and Copy still run it by hand, where it asks for the callsign itself.
- **M17 step 4 downloads MMDVM_CM first.** It is fetched into root's `~/git` the same way as step 3 (HTTP/1.1, shallow), so install.sh only updates it. A flaky connection is less likely to break the build part-way.
- **M17 step 1 installs the build tools.** git, sudo, build-essential, jq, python3, python3-pip and python3-requests are installed the same safe way as every other step, so install.sh's own package install has nothing to ask.
- **M17 Restart Asterisk** uses `astres.sh` when the node has it and `systemctl restart asterisk` when it does not.
- **M17 sudoers rule** also names `/usr/bin/systemctl`.
- **Steps work without sudo.** A Debian machine set up with a root password has no `sudo`, so every step failed with "sudo: command not found". When 44helper runs as root and sudo is missing, it puts a small stand-in at the end of PATH (`/run/44helper-bin/sudo`) that runs the command as root. Package jobs, other steps and the terminal all use it. Once sudo is installed, the real one is used.
- **ASL3 prerequisites keep the page reachable.** firewalld is left out when ufw is the active firewall. When firewalld is new, the ports that already answer are kept open in its default zone, the same as on the Split Tunnel tab: this page, the Dashboard (8989), instmon (8990), wifimon (8991), Cockpit (9090), SysMon (9999), IAX (4569/udp) and EchoLink (5198-5199/udp). Before, the new firewall blocked them.
- **Cockpit's NetworkManager plugin only where NetworkManager runs.** `cockpit-networkmanager` pulls in NetworkManager, which would compete with ifupdown or systemd-networkd on a Debian machine.
- **Downloads.** The ASL3 repo package is saved with `wget -O`, so a re-run replaces a broken copy instead of saving `.deb.1`. The DVSwitch repo script installs wget first when it is missing. The Cloudflare step installs curl when it is missing, and saves the signing key to a file before installing it, so a failed download stops the step instead of leaving an empty key.

## 0.1.0 (2026-10-29)

- **Detects the system it runs on.** A shared `system_profile` in `shared/confio.py` (kept identical in 44helper and wifimon and checked by the repo check) reads the board (Raspberry Pi or not), the OS and Debian release from `/etc/os-release`, the processor type and the WiFi manager. The Overview tab shows it under the Re-check button, for example "Debian GNU/Linux 13 (trixie) · amd64 · not a Raspberry Pi".
- **Install scripts follow the Debian release.** The ASL3 Script dropdown starts on the release the node runs (Bookworm or Trixie); any other or unknown release keeps the old default, Trixie. You can still pick the other one.
- **The Pi-only package is Pi-only.** ASL3 step 10 (Appliance) installs `asl3-appliance-pi` only on a Raspberry Pi; on any other machine it installs `asl3-appliance` alone. The purge steps are unchanged.
- **DVSwitch starts on Bookworm.** DVSwitch has packages for Bookworm only, so its Script dropdown always starts on Bookworm, whatever release the node runs. Trixie stays in the list and keeps using the Bookworm repository, as before.

## 0.0.224 (2026-10-28)

- **Dark and light mode.** A Dark / Light switch at the bottom of the Config tab, at the right. Light mode turns the page light with dark text and darker accent colours (red, green, amber, teal and the rest) so they stay readable; pictures, video, drawn graphs (such as a spectrum) and checkboxes keep their own colours. The choice is kept in this browser for this tool (each tool has its own), and dark stays the default. The login screen follows the choice too.

## 0.0.223 (2026-10-28)

- **The built-in font loads.** The page's Content-Security-Policy now allows the font built into the page (`font-src 'self' data:`). Without it the browser blocked Readex Pro and showed the fallback font, so the Node Control look was not applied. Nothing else changes.

## 0.0.222 (2026-10-27)

- **The port opens on install and closes on uninstall.** Install checks that 44helper's port (9997, or the port in its config) is open in the firewall (ufw or firewalld) and opens it if it is not. With no active firewall nothing changes. Uninstall removes the service first and closes the port last. The check is shared through `firewall_backend`, `open_firewall_port` and `close_firewall_port` in `shared/confio.py`, kept identical in each tool and checked by the repo check.

## 0.0.221 (2026-10-27)

- **Full config replacement card note.** It now says to paste this node's own WireGuard config (from 44Net Connect) on the Split Tunnel tab and run its steps for the split tunnel; each node needs its own config, and this card does not touch the firewall or WireGuard.
- **Shared secret resolver.** The card keeps the node's passwords with `fill_secrets` from `shared/confio.py`, the same function confputter uses (kept identical in both and checked by the repo check). JSON files and typed values are supported there; behaviour for the bundle is unchanged.

## 0.0.220 (2026-10-27)

- **Full config replacement card (Config tab).** For a Pi Zero 2 W: **Get bundle from GitHub** downloads the standard config from `configs/pi02w/` in the repo (every file is checked against the list's sha256 and size before anything is saved; one bad file saves nothing). You fill in the callsign, ASL node number, DMR ID and NXDN ID; **Preview** shows which files would change and writes nothing; **Replace config** saves an automatic restore point of the current files, then writes the bundle's files with the same safe write the restore uses, and offers the Restart buttons. Config only: install ASL3, DVSwitch and USRP2M17 from their tabs and the split tunnel from the Split Tunnel tab first.
- **Systems that are not installed are skipped.** The card asks the same detection the Overview tab uses (ASL3, DVSwitch, USRP2M17) and leaves a system alone when it is not installed.
- **Passwords and keys are not in the bundle.** Each one keeps the value the node has now (matched by section and line); a value the node does not have yet is written empty and listed so you can set it by hand. The Phone tab's blocks in rpt.conf are kept as they are.
- **Version name is checked.** The branch or tag to fetch may only be letters, digits, `.`, `_`, `-` and `/`, never `..`.
- **Download helper in the shared file.** `http_get` (https only, size limit, timeout) lives in `shared/confio.py` and is checked for 44helper like `atomic_write`.

## 0.0.219 (2026-10-27)

- **Install and update steps run only their own command.** The server builds each step's command from its own step table and refuses one that was changed on the page; run a changed command from the Custom box. Typed values (callsign, DMR ID, password, user name, port, branch) are checked before they go into a command, so a quote or a ; can no longer change it. The step command boxes are read-only.
- **44 Helper's own config is written atomically,** instead of being rewritten in place.
- **Config files are written the same safe way in every tool.** Every write goes through one shared function (`atomic_write`, kept identical in each tool and checked by the repo check): a private temp file with a random name in the same folder, fsync, then a rename. An edited file keeps its owner and mode. A symlink at the path is replaced, not followed.

## 0.0.218 (2026-10-27)

- **KD8PGK on every splash.** The login screen reads "Welcome to the KD8PGK 44 Helper" on every node. The callsign is no longer read from the node's config. Cosmetic in effect; the release is for the change in code.

## 0.0.217 (2026-10-27)

- **Login splash.** The login screen opens with "Welcome to the KD8PGK 44 Helper" above the login card, and the CC BY-NC 4.0 license at the bottom. The callsign comes from `/etc/asl_dvs/asl_dvs.conf` when the page is served, so the page reads it on every load.

## 0.0.216.2 (2026-10-27)

- **Header and page names.** The header, the login card and the page title read "44 Helper". Cosmetic only; no change in behaviour.
- The header's Log out button reads "Log Out". The sub-line drops "Node Control".

## 0.0.216.1 (2026-10-27)

- **Readex Pro and the Node Control look.** The text is set in Readex Pro (built into the page). The header sub-line starts with "Node Control". Text boxes and labels use the same font; the command line, config and log boxes stay monospace. Buttons and text use one size scale. Cosmetic only; no change in behaviour. Readex Pro is Copyright 2019 The Readex Pro Project Authors, under the SIL Open Font License 1.1.

## 0.0.216 (2026-10-19)

- **Code cleanup, no change in behaviour.** System Optimization's revert and
  reinstall buttons (rsyslog, swap, man-db) share two handlers instead of five
  copies of the same code. The "is this service running" check and the
  half-tunnel / exceptions step check each have one copy instead of two.
  Unused leftovers (old install-step lists, a Model B port list, two Config
  helpers and a quiet apt worker that nothing called) are removed.

## 0.0.215 (2026-10-18) — testing

- **firewall-cmd gets 60 s to answer.** On a busy Pi Zero 2 W each `firewall-cmd` call
  can take 18-21 s (magicbox). 44helper gave it 5-8 s, so it read a running firewalld as
  "isn't running" and the tunnel's zone as "(none)", and the half tunnel's Check first
  stopped on both. Every firewall-cmd call now waits up to 60 s. When firewalld still
  doesn't answer, Check first says so ("didn't answer within 60 s") instead of
  "isn't running".
- **The Overview no longer piles up firewall-cmd runs.** It refreshes every 5 s and
  started a new firewall-cmd each time, killed after 5 s on a slow Pi. It now reads the
  tunnel zone from a cache kept for 30 s and refreshed in the background, one run at a
  time; a firewall reload clears it.

## 0.0.214 (2026-10-18) — testing

- **AllStar on your 44 address from the Split Tunnel tab.** The Half tunnel card
  (ASL + EchoLink only) now shows on the Split Tunnel tab as well as the Full Tunnel
  tab. It sends Asterisk's traffic (the asterisk user, anything from your 44 address,
  IAX 4569 and EchoLink) through the tunnel, so AllStar registers and links with your
  44 address and other nodes reach you there without a router port forward. DVSwitch,
  usrp2m17, DNS and everything else stay on the normal route. Same steps as before:
  Check first, the test with auto-undo, Make permanent, remove script.
- **The half tunnel works with the split-tunnel routing.** Check first stopped with
  "wg0.conf already has its own 'Table =' line" on a split tunnel that had 0.0.212's
  routing lines (Table 4445). It now tells 44helper's own lines apart from yours. The
  test copy and the permanent config leave out the split-tunnel routing lines and the
  older tunnel-server route line, and Remove permanent puts the split-tunnel routing
  back.
- **Half tunnel without the tunnel-server route line.** WireGuard now marks its own
  packets (FwMark 0x4444) in half mode, and a rule at priority 1099 sends marked
  packets to the normal route. The 44Net ranges go into the tunnel by rule (priorities
  1107 and 1108) and no longer sit in the main table. A tunnel server on a 44Net address
  (such as 44.27.225.1) is then always reached on whichever adapter is up, so a WiFi
  change no longer loops the tunnel. Check 7 now tests 44Net through wg0 and the marked
  packets on the normal route. A half tunnel made permanent by an earlier version keeps
  its own lines until it is removed and made again.
- **Overview: AllStar registration.** With the half tunnel on, the card warns when
  AllStar still registers from an address outside the tunnel. With it off, it points to
  the Half tunnel card.

## 0.0.213 (2026-10-18) — testing

- **Split tunnel routing gets its own table.** 0.0.212 put the split tunnel's 44Net
  routes in table 4444 with mark 0x4444 and rule priority 10044, but table 4444 is the
  half tunnel's table, and the half tunnel's undo flushes it and its checks expect it
  empty. The split tunnel now uses table 4445, mark 0x4445 and priority 10045. A
  wg0.conf written by 0.0.212 counts as the older form (card 4b, Set the boot order and
  every write rewrite it), and the new PostUp line removes the 0.0.212 rule
  (priority 10044) if it is still loaded.
- Tested: the 0.0.212 suites with the new numbers, and a 0.0.212 block rewritten to
  4445 with the old rule removed.

## 0.0.212 (2026-10-18) — testing

Phase 2 of the boot audit (the split tunnel rebuilt on policy routing) and part of
phase 3, plus the AllStar registration address.

- **Split tunnel on policy routing.** A split tunnel (every AllowedIPs inside 44/8,
  IPv4 only, no Table/FwMark of its own) now gets a routing block in wg0.conf:
  `Table = 4444`, `FwMark = 0x4444`, `PostUp` rule `not fwmark 0x4444 table 4444
  priority 10044` (removed in `PostDown`, `|| true`). The 44Net routes live in table
  4444; WireGuard's own packets carry the mark, skip that table and use the normal
  route, on whichever adapter is up, so the tunnel server can't loop back into wg0
  when WiFi changes adapter. The tunnel-server route line (endpoint pin) is then
  removed, and the NetworkManager hook is only needed while a pin is left. A full
  tunnel is unchanged. Every write of wg0.conf applies it; the paste check shows it.
- **Card 4b is now "Split tunnel routing"**: Set (policy routing in place), "Restart
  needed" (in the file but not running yet, with a restart button), or "Older
  routing" with **Switch to policy routing**, which writes the file, restarts the
  tunnel (a LAN session stays up), waits for a handshake and checks the rule. Set the
  boot order also converts it ("split tunnel routing (older form)" in what is
  missing) and says to restart the tunnel. The Boot tab's Tunnel line says "policy
  routing (table 4444)" and warns while the older form is in use.
- **Clock wait only for a full tunnel.** `44helper-timewait` exits at once unless
  wg0.conf routes everything (`0.0.0.0/0`): on a split tunnel NTP goes over the LAN
  and WireGuard handshakes as soon as the clock is right (magicbox: 17 s saved).
- **Split AllowedIPs must be exactly 44.0.0.0/9, 44.128.0.0/10.** The paste check
  flagged only `0.0.0.0/0`; `::/0`, `0.0.0.0/1` pairs and `44.0.0.0/8` (which takes in
  non-amateur addresses) now get the same rewrite offer.
- **Replace the config.** Step 4 shows **Replace the config** once wg0.conf exists
  (new key or tunnel server): the same check before writing, the DNS and MTU
  settings carried over, the old file saved as `wg0.conf.pre-replace`.
- **DNS and MTU cards own their settings.** Setting DNS removes raw `DNS =` lines and
  setting MTU removes raw `MTU =` lines, so the card's value is the one in force. A
  pasted `DNS =` server outside AllowedIPs is dropped with a note (lookups over wg0
  to it would be dropped).
- **Firewall:** if firewalld has no `iax2` (or `echolink`) service, the step opens the
  ports instead (the IAX port from iax.conf `bindport`, default 4569/udp), and step 3
  counts as done only when IAX is open. EchoLink isn't offered on the split tab: only
  44Net hosts can reach a split tunnel.
- **Verify** on the tunnel tabs checks the tunnel itself: handshake age, wg0's
  address, 44Net routed through wg0, the tunnel server not looping, names resolving,
  and each AllStar registration with the address it is registered as, plus the
  public address.
- **Step 6 restarts** a tunnel that is already running, so a changed wg0.conf is
  used.
- **AllStar registration on the Overview.** A new card shows each node from
  `rpt show registrations` with its state and the address and port the AllStarLink
  server sees it at (the Perceived column), and whether that is through the 44Net
  tunnel, your public address or a private one.
- **Quiet mode:** the state records the boot id; quiet mode left on before a reboot is
  cleared at start (the reboot already started everything) instead of restarting
  services that are still waiting for the network.
- **Boot tab:** finding for an "ordering cycle" logged at this boot.
- Tested: the routing block on magicbox's conf (added, pin removed, DNS line fixed,
  idempotent, not for full tunnels, own Table, IPv6, or no longer split), the hook
  lines under `set -e` with a failing `ip rule del`, the strict split shapes, the
  clock wait exiting on a split tunnel, DNS outside the tunnel dropped and a 44 DNS
  kept, the firewalld fallback to ports, replace keeping DNS/MTU, quiet state from an
  earlier boot, the 0.0.211 suites, and the page in headless Chromium (card 4b in its
  three states, the switch button, the Overview registration card, Verify, Replace).

## 0.0.211 (2026-10-18) — testing

Phase 1 of the boot audit (magicbox's boot reports plus a code audit of the boot order,
the split card and the other tools).

- **"netcheck still required by …" now clears.** The status checked all 13 DVSwitch
  units, but the fix only knew the three bridges, and stfu's unit file is in
  `/etc/systemd/system` from DVSwitch, so 44helper refused to copy over it. The packaged
  gateways (ysfgateway and the others) require netcheck in their own unit files. Instead of
  copying unit files, Set the boot order (and Apply netcheck fixes) now writes one drop-in
  on netcheck itself, `netcheck.service.d/44helper-nonfatal.conf`, which repeats
  netcheck's ExecStart with a `-` prefix: netcheck still runs its check, but a failed
  check no longer fails the unit, so nothing that requires it is stopped. Checked with
  `systemctl show -p ExecStart` (ignore_errors=yes). netready does the waiting. Revert
  (6b Remove or the netcheck card) removes it.
- **DNS undo line can't block the tunnel's stop.** `PreDown = resolvectl revert %i` had
  no `|| true`; when systemd-resolved didn't answer, wg-quick stopped there and left wg0
  up, so every later start failed. New lines carry `|| true`, and existing files are
  fixed on the next write, by the Health card's fix, Restart tunnel or Set the boot order.
- **netready keeps real time.** Its timer counted sleeps, not seconds; with DNS down each
  pass took about 13 s, so systemd killed it at 210 s, no boot-log line was written and
  the late follow-up never started. It now uses a deadline and `timeout 3` lookups, waits
  for a handshake only when wg0.conf has an `Endpoint`, and ignores a default route
  through wg.
- **Late follow-up:** restarts netcheck (which restarts what requires it) and then only
  the enabled services that are not running, with `reset-failed` first so a start limit
  doesn't block it; Asterisk is in the list; started with `--collect` and not twice.
- **Asterisk bound to the tunnel address.** If `bindaddr` in `/etc/asterisk/iax.conf`
  [general] (following `#include`/`#tryinclude`, `ip` or `ip:port`) is wg0's address or
  any 44 address, the Health card warns: on a split tunnel use `bindaddr=0.0.0.0` (IAX to
  nodes outside 44Net would leave through the router with a 44 source address). Set the
  boot order then adds `/etc/sysctl.d/90-44helper-nonlocal-bind.conf`
  (`net.ipv4.ip_nonlocal_bind = 1`) so the bind works at boot before wg0 has the address.
  Remove takes it out again.
- **ASL3 updates wait for the network.** `asl3-update-astdb` and `asl3-update-nodelist`
  get the netready ordering drop-in; on magicbox astdb had retried for 15 minutes and held
  the boot open.
- **Hostname endpoints:** a write while DNS is down no longer removes the tunnel-server
  route block (it couldn't resolve the name, so it thought the block wasn't needed).
- NetworkManager hook sets its own PATH.
- **Boot tab:** time-wait-sync, the ASL3 update units and multi-user.target in the
  timeline; "Last started" column; findings for enabled services that never started
  (a required unit failed), systemd-time-wait-sync holding the clock target, ASL3
  updates that took minutes, and Asterisk bound to the tunnel address (and up before the
  tunnel).
- Tested: netready with stub commands (ready, deadline and late start with `--collect`,
  late already running, late restarts only what is stopped, no Endpoint), the netcheck
  drop-in text (continuation lines, prefixes), bindaddr parsing (include, ip:port,
  comments, other sections), the DNS line fixes, set/status/remove with mocks (13
  checks) and the Boot tab back end (55 checks).

## 0.0.210 (2026-10-18) — testing

From magicbox's first boot report: at boot NetworkManager brought up wlan0, the tunnel
pinned its server's route through wlan0, then wifimon (wlan0 set to Keep off)
disconnected wlan0 13 s later. The kernel dropped every route through wlan0, the pin
with it, so the tunnel server was routed into wg0 (a routing loop) and the tunnel
never got another handshake. wlan1 connected at 73 s, but nothing put the route back.

- **The tunnel server's route follows the network.** The boot order now installs a
  NetworkManager hook, `/etc/NetworkManager/dispatcher.d/90-44helper-endpoint`. When
  an interface comes up, goes down, renews DHCP or connectivity changes, and wg0 is up
  with an endpoint pin in wg0.conf, it moves the tunnel server's /32 route to the
  current default route (skipping wg interfaces) and logs it
  (`journalctl -t 44helper-endpoint`). It covers WiFi moving between adapters, roaming
  and Ethernet coming and going. Only with NetworkManager; otherwise not required.
- **Set the boot order** writes the hook, fixes a routing loop that is there right
  now (puts the route back on the normal link), and lists "follow network changes"
  and an older tunnel-server route line among what is missing, so the Health card and
  the 6b card offer it. **Remove** deletes the hook.
- **Boot tab:** a "Tunnel" line (server on the normal route, or routed into wg0) and
  findings for a routing loop and for the older route line; repeated kernel lines are
  shown once with a count (seven identical "Modules linked in" lines had filled the
  section); the kernel filter also shows USB WiFi drivers (mt76, rtl8, rtw); a wifimon
  report counts as this boot's when this boot's wifimon log names it (file times are
  wrong when the clock starts behind); no doubled `$` header lines.
- Tested: the hook with stub commands (pin moved after an adapter change, left alone
  when right, wg0 down, wrong action, only a wg default, no pin), set/status/remove
  with mocks, the Boot tab back end (51 checks).

## 0.0.209 (2026-10-18) — testing

A **Boot** tab, next to Services: what happened when the node last started, in one
place, for reading, copying and agents. 44helper serves both builds, so the tab is on
the full build too. Read-only, except "Save a copy now".

- **This boot**: boot time and uptime, this boot's line from
  `/var/lib/44helper/boot.log`, where the journal is kept (disk or memory only) and
  how many boots it holds, the clock (NTP, synchronised), the Pi's power and
  temperature limits (`vcgencmd get_throttled`), the boot order, wifimon's newest
  shutdown report and tunnel watchdog state, and every tool's version. A findings
  list below it names what went wrong: netready not ready in time, failed units,
  units systemd restarted, the clock not synchronised, under-voltage, an unclean
  stop before this boot, the tunnel watchdog acting or giving up, the boot order
  incomplete, and the Health card's warnings.
- **Timeline**: from `systemctl show` (so it works with an in-memory journal), the
  seconds after boot that time sync, wait-online, the tunnel, netready and its late
  follow-up, netcheck, the DVSwitch services, Asterisk and the Node Controller tools
  started and became active, with result, restarts and enabled state.
- **Logs**, each read when you press View or Copy: the boot log; this boot's journal
  for the tunnel, netready, netcheck and DVSwitch (`-o short-monotonic`); the previous
  boot's (when the journal keeps it); `systemd-analyze` (time, critical chain of the
  tunnel and netready, blame); the clock; kernel lines for WiFi, link, power and
  storage; power limits; the tunnel now (`wg show`, rules, routes, the route to the
  endpoint with WireGuard's fwmark); wifimon (watchdog status, lost-network reboots,
  its tunnel and shutdown lines, newest shutdown report); the Dashboard's boot tune
  and disconnect lines; instmon's held backups.
- **Saved copies**: the journal is often kept in memory only (System Optimization),
  so the previous boot was gone after a reboot. 44helper now saves the boot report
  to `/var/lib/44helper/boots/` 6 minutes after each boot and updates it at 25
  minutes (after the late follow-up), one file per boot, the newest 5 kept, at most
  64 KB each, mode 0600. View, Copy or Download each; **Save a copy now** updates
  this boot's.
- **Copy boot report** and **Download .txt**: one plain-text report (header with the
  host, boot and versions, findings, timeline, every log), times in seconds after
  boot, at most 60 KB. Secrets are removed: PrivateKey and PresharedKey lines,
  `password=`/`token:`-style values, `--token` arguments and long token strings.
- **For agents and scripts**: `GET /api/boot/report?format=json` (logged in) returns
  the same data with fixed keys (`summary`, `findings`, `timeline`, `sections`,
  `snapshots`); `?format=text` the text report. Over SSH:
  `sudo python3 /usr/local/bin/44helper.py --boot-report [--json]`. Also
  `/api/boot/status`, `/api/boot/section?id=…` and `/api/boot/snapshot?name=…`.
- Works without the other tools' newer versions: a missing boot log, tunnel watchdog
  status, Dashboard or instmon shows "not there" instead of failing.
- The console banner and install messages say "44 Helper".
- Tested: the back end with stub commands (status, findings, timeline levels,
  redaction, size caps, sections, routes, saving, one file per boot, keeping 5, name
  checks, the save schedule at boot and after a restart), the CLI in a container
  without systemd, and the tab in headless Chromium (render, View, Copy, Download,
  Save, phone width). Not yet run on a Pi.

## 0.0.208 (2026-10-18) — testing

Boot order fixes from an audit of what happens at boot across the suite.

- **Wait for the clock before the tunnel starts.** The Pi has no real-time clock;
  after an unclean power-off its clock can start up to about an hour behind, and a
  WireGuard server drops handshakes whose timestamp isn't newer than the last one
  it saw. On a full tunnel the time sync itself went into the dead tunnel. The
  tunnel drop-in now runs `/usr/local/sbin/44helper-timewait` first
  (`ExecStartPre`): in the first 10 minutes after boot, when NTP is on, it waits up
  to 90 s for `NTPSynchronized=yes`, then starts the tunnel either way. Before wg0
  is up, time sync goes over the LAN, so a full tunnel can't deadlock.
  `TimeoutStartSec=210` on the tunnel.
- **Capitalised unit names.** The boot order (and the Overview and Health checks)
  now include `Analog_Bridge`, `MMDVM_Bridge` and `STFU`, so nodes with those names
  get the ordering and restarts.
- **netcheck in the boot order.** **Set the boot order** now applies the netcheck
  fixes too (step 6 and the DVSwitch step use it), and "Set" only shows when no
  bridge still requires netcheck (a failed dependency isn't covered by
  `Restart=`). netcheck itself is retried 30 s after a failure, up to 10 times in
  15 minutes.
- **Late network.** When netready gives up after 180 s it still lets the services
  start, and now also starts `44helper-netready-late`, which watches up to 20 more
  minutes and, once the network, the tunnel and DNS are ready, restarts the enabled
  DVSwitch services once (gateways that started without a network otherwise stay
  disconnected).
- **Boot log.** netready writes one line per boot (and the late follow-up's
  result) to `/var/lib/44helper/boot.log`, keeping 20 lines, so the result survives
  a volatile journal. The 6b card shows this boot's line; the Health card warns when
  this boot wasn't ready in time.
- **Step 6 loop check** uses WireGuard's fwmark (`ip route get … mark`), so a
  healthy full tunnel isn't seen as a routing loop.
- **Quiet mode left on across a reboot** is restored in the background, so
  44helper's startup no longer waits for the DVSwitch units (which wait for netready)
  and can't overrun its start limit.
- Tested: both scripts with stub commands (ready, timeout with the late follow-up,
  late ready restarting the enabled units in order, late still not ready, the
  20-line log; the clock wait synced, never synced, skipped after 10 minutes and
  with NTP off); `systemd-analyze verify` on the new drop-ins; apply, status,
  Remove, the Health finding, the fwmark lookup and the background quiet restore
  with mocks; the 6b card in headless Chromium; the 0.0.201, 0.0.202 and 0.0.206
  suites.

## 0.0.207 (2026-10-18) — testing

**Step 4b wording for an older endpoint pin.** After 0.0.206 an existing wg0.conf with
the old tunnel-server route line showed step 4b's red banner, "The next tunnel start
will route it back into wg0", which isn't what's going on: the tunnel works, and the
old line only fails at boot.

- New status field `endpoint_pin_outdated` (the pin is there but in the old form).
- In that case step 4b shows an amber banner instead: wg0.conf has an older
  tunnel-server route line; the tunnel works now, but the line gives up if the tunnel
  starts before the normal route exists (which can happen at boot), and the tunnel
  then comes up in a routing loop. Underneath, it explains what the new line does,
  with an **Update the tunnel-server route** button (the same repair as before:
  only those two lines change, nothing restarts).
- A live loop and a missing pin keep the red banner and **Fix the tunnel-server
  route**.

Tested: the status field for an old, missing and current pin; step 4b in headless
Chromium for each case (banner, colour, button, and the repair posted); the 0.0.206
pin tests.

## 0.0.206 (2026-10-18) — testing

**Routing loop after a reboot.** Reported: after a reboot the Overview showed a
routing loop, then no handshake, and the DVSwitch bridges weren't running.

- **Cause:** the endpoint pin's PreUp line copies the Pi's normal default route
  (`ip -4 route show table main default`) to keep the tunnel server off wg0. At boot
  wg-quick can start before that route exists. The line then had nothing to copy, its
  `|| true` hid the failure, and the tunnel came up with its server routed into wg0:
  a loop, no handshake, so netcheck and the bridges failed too. 0.0.205's retry didn't
  help, because the start counted as a success.
- **Fix:** PreUp now waits up to 30 s for the default route before pinning. If there's
  still none (or a host-name Endpoint doesn't resolve), it fails, so wg-quick's start
  fails and 0.0.205's `Restart=on-failure` tries again 20 s later instead of leaving
  a looping tunnel up.
- **Older pins are updated:** an existing wg0.conf with the old pin lines is flagged
  on the Health card and step 4b (**Fix the tunnel-server route** rewrites them).
  They're also updated by **Set the boot order**, step 6, Restart tunnel and any
  other 44helper write of wg0.conf.

Tested: both pin forms run the way wg-quick runs them (`set -e -o pipefail`, then
`(eval ...)`) with stub commands: the route appearing after a few seconds pins it; no
route after 30 s fails the start; the host-name form records the address. Also:
outdated-pin detection, the 4b repair and Set the boot order rewriting it, the
half-tunnel remove script with the new pin, and the earlier suites.

## 0.0.205 (2026-10-18) — testing

Built on 0.0.204.

**Boot order.** Reported: after a reboot the WireGuard tunnel didn't come back, and the
DVSwitch services couldn't reach the internet and didn't start, until the
troubleshooting steps were run by hand. Nothing ordered the DVSwitch services after the
tunnel, a failed tunnel start at boot was never retried, and since 0.0.201 the bridges
no longer wait for netcheck at all, so they could start before there was a network.

New **6b. Boot order** card under step 6 (both tunnel tabs). Step 6 sets it
automatically, and the Health card offers **Set the boot order** when it's missing.
- `44helper-netready.service` (oneshot) runs `/usr/local/sbin/44helper-netready` after
  `network-online.target` and `wg-quick@wg0`. It waits up to 180 s until there's a
  default route, the tunnel has a handshake (only when wg-quick@wg0 is enabled), and
  names resolve, then exits 0 either way and logs which one was missing.
- Drop-ins `44helper-boot.conf` for netcheck and each loaded DVSwitch service
  (bridges, md380-emu, STFU, the gateways, ircDDBGateway, webproxy):
  `After=`/`Wants=44helper-netready.service`. All but netcheck also get
  `Restart=on-failure`, `RestartSec=15`.
- Drop-in for `wg-quick@wg0`: `Restart=on-failure`, `RestartSec=20`,
  `StartLimitIntervalSec=0`, so a start that fails at boot (DNS or resolved not
  ready yet) is retried instead of leaving the tunnel down.
- Enables `wg-quick@wg0` at boot, and the network's wait-online unit, if they aren't.
- Takes effect at the next boot; nothing running is restarted. **Remove** deletes the
  unit, the script and the drop-ins; the tunnel stays enabled at boot.
- Health card: red when wg0.conf exists but the tunnel isn't enabled at boot, amber
  when any other boot-order piece is missing.

DVSwitch installer: the install step is now **Start DVSwitch after the network is
ready** (netcheck fixes plus the DVSwitch boot order), and purge step 1 removes both.

Tested: the wait script run with stub commands (ready after the handshake; gives up
after the limit and exits 0); `systemd-analyze verify` on the new unit and on a oneshot
unit with the retry settings; apply, status, the Health finding and Remove with mocks;
the card in headless Chromium; the 0.0.201 and 0.0.202 suites.

## 0.0.204 (2026-10-14) — testing

Fix: "Reconfigure half-installed packages" (and the other `dpkg --configure`
steps) failed whenever a package update had a config file you changed.

- **The fault:** a node reported this from Update -> Step 2 alternative
  "Reconfigure half-installed packages":
  - `dpkg --configure -a` stopped at "Configuration file
    '/etc/asterisk/rpt.conf' ... Modified ... What would you like to do?"
    (and the same for `/etc/firewalld/zones/allstarlink.xml`);
  - it then failed with "end of file on stdin at conffile prompt";
  - `asl3-appliance`, `asl3-asterisk-config`, `asl3-asterisk` and
    `asl3-appliance-pi` were left half-configured.

  The job runs with no keyboard, so dpkg's question could never be answered.
  The `apt` steps already passed `--force-confdef --force-confold`. The raw
  `dpkg --configure` commands did not, and `DEBIAN_FRONTEND=noninteractive`
  does not stop dpkg's config-file questions.
- **The fix:** every `dpkg --configure` that 44helper runs now passes
  `--force-confdef --force-confold`:
  - Step 2 "Fix missing/broken packages";
  - its alternative "Reconfigure half-installed packages";
  - the repair sequence: steps 1/4 and 4/4, the ordinary-package,
    kernel/firmware and `--pending` passes.
  - dpkg then gives the default answer: **your config file is kept**, and the
    package's new version is saved next to it as `<file>.dpkg-dist` so you can
    compare. Nothing else about the steps changes.
- **The help text** after a stopped package job now shows the same safe
  command.
- **On a node that already hit this:** run the step again, or by hand:
  `sudo dpkg --force-confdef --force-confold --configure -a`.
- **Install and command time limits are unchanged.**
- Tested:
  - The real failure reproduced with dpkg in a test container: a package with
    an edited config file, upgraded with no keyboard.
    - The old command fails exactly as reported ("end of file on stdin at
      conffile prompt", package left unpacked).
    - The new command finishes it (installed, v2), keeps the edited file and
      writes `rpt.conf.dpkg-dist`.
  - The step commands as loaded from the module: both Step 2 commands and
    the repair sequence carry the options.
  - `ci/check_repo.py`

## 0.0.203 (2026-10-14) — testing

Web connections get an idle limit, and 44helper gets a systemd watchdog
(reliability plan, Stage 3b). 44helper serves both builds.

- **Install and command time limits are not changed.** The per-step limits
  (`_effective_timeout`, the 900 s and longer step limits, and steps with no
  limit) are exactly as before. Installs keep running as their own systemd
  units, so they never depend on a web connection or on 44helper staying up.
- **Web connections:** a 30-second idle limit per connection. Before, there
  was none, so a client that connected and went silent held a thread until
  44helper restarted. The limit counts silence, not total time.
  - The browser terminal is exempt: the limit is lifted as soon as the
    terminal connection opens, so an idle terminal stays open (its own idle
    rule still applies).
  - The live event stream keeps the limit only for writes, so a browser that
    vanished frees its stream slot.
- **Watchdog:** the unit is now `Type=notify` with `WatchdogSec=60`.
  - A `health-probe` thread asks 44helper's own new `/healthz` (no login, same
    reply as `/api/ping`) every 15 s.
  - A `sd-heartbeat` thread tells systemd "alive" while that answered in the
    last 45 s.
  - **It also says "alive" whenever anything is running:** a job, or any
    child process (an install step, a command, a terminal, a journal
    follower). So a long install never gets 44helper restarted, however long
    it takes. Only an idle 44helper whose web server stops answering is
    restarted.
- Code tidy: three strings marked `f"..."` with nothing to fill in are now
  plain strings (same text). pyflakes is clean again, so the `checks` workflow
  passes on 44helper files.
- Tested (7):
  - the unit lines
  - the handler limit, and that it is lifted after the terminal's 101 reply
  - a child process counts as running, and a zombie doesn't
  - a running job counts
  - against a real notify socket: "alive" while healthy; none when stale and
    idle; "alive" again while a job runs although stale; none after the job
    ends; "alive" again once healthy
  - against a real server: `/healthz` answers without login, and the probe
    records it
  - idle clients are dropped and their threads freed
  - `ci/check_repo.py`

## 0.0.202 (2026-10-14) — testing

Fixes from two outside audits of the tunnel tabs, written against 0.0.200. Each claim
was checked against the current code first.

**Fixed**
- **wg0.conf is written atomically.** Paste and every other write go to a temporary
  file created with mode 600, flushed and synced, then renamed over wg0.conf. A power
  cut mid-write can no longer leave a cut-off file with the private key.
- **`PersistentKeepalive = Off` (any case)** counts as no keepalive. Adding one now
  replaces the existing line in the first `[Peer]` instead of adding a second line.
- **Half tunnel keeps IPv6 entries.** Moving AllowedIPs to 0.0.0.0/0 used to drop
  `::/0` and any other IPv6 entry. They're kept (with `Table = off` they add no
  routes), and a `0.0.0.0/0, ::/0` config isn't changed at all. The remove script
  recognises the line with or without them.
- **Endpoint pin with a host-name Endpoint.** PreUp looked the name up and so did
  PostDown, so a changed address left the old route behind. PreUp now records the
  address in `/run/44helper-endpoint-<iface>` and PostDown deletes that route and the
  file; the lookup has a 5 s limit. Existing pin lines are updated on the next write.
- **Exceptions Check first** accepts `Table = auto` (wg-quick's default); only other
  `Table =` values block it.
- **Half Check first** tells "firewalld isn't installed" apart from "installed but
  not running".

**Text**
- Check first on both cards: "Changes nothing on the tunnel or firewall … saves a
  backup of wg0.conf" (it said "Read-only").
- Half check 10: "Ports open in the tunnel's zone, return-path check loose".
- Cloudflare: a tunnel "needs no inbound port" rather than "bypasses the firewall"
  (cloudflared still needs its outbound connection, port 7844). Same fix in the user
  and 44helper manuals.

**Checked and not changed**
- *Endpoint pin not saved at tunnel start and Restart tunnel:* not a bug.
  `_wg_write_conf` applies the pin itself, so writing the current text saves it with
  the pin (tested in 0.0.197).
- *Test undo doesn't reload firewalld:* a runtime-only port removal applies at once;
  a reload would only re-read the permanent config.
- *Exceptions checks only match rule text:* the 12 checks also cover the handshake,
  `ip route get` and the address the internet sees.
- *"Every check must be green or grey":* right as written; a waiting check is amber.
- Only the first `[Peer]` is checked for keepalive: 44Net Connect configs have one peer.
- The ordering of Make permanent's port writes, and the requests for code comments,
  are left as they are; the scripts are kept free of comments.

## 0.0.201 (2026-10-14) — testing

Fixes from an audit of the Full and Split Tunnel tabs. The serious ones were checked
against systemd's man page, wg-quick's source and the live myip reply.

**Broken before, fixed now**
- **netcheck "Loosen bridge" didn't work.** Its drop-in had an empty `Requires=`, but
  systemd can't clear a dependency from a drop-in (systemd.unit(5): "dependencies can
  only be added in drop-ins"). The bridge still went down with netcheck, while the
  Health card, step 6 and the DVSwitch install step printed `ok`. Now 44helper writes a
  copy of the bridge's unit to `/etc/systemd/system/<unit>` (first line
  `# 44helper netcheck override`) with netcheck moved from `Requires=` to `Wants=`
  (ordering kept), and removes the old drop-in. A unit already overridden in `/etc` by
  something else is refused. A fix counts as done only when the live `Requires=` no
  longer has netcheck; the Health card and step 6 print FAIL with the reason otherwise.
  Revert deletes the copies.
- **Verify always failed.** `connect.44net.cloud/myip` answers JSON (`{"ip": …}`);
  44helper read the whole reply as the address. This also broke check 4 of the
  exceptions card and the router Model B verify.
- **Stopping the tunnel failed with 44helper's DNS on.** The DNS block used
  `PostDown = resolvectl revert %i`, which wg-quick runs after deleting wg0, so it fails,
  and wg-quick (`set -e`) stops there: the unit ends failed and later PostDown lines
  (the tunnel-server route, half/exceptions cleanup) don't run. Now `PreDown`. Old
  files are changed on the next 44helper write, step 6 or Restart tunnel, and the
  Health card has a new finding with **Move to PreDown**.
- **The Split tab offered DNS that breaks every lookup.** "resolvectl — full" or a
  `DNS =` line with 1.1.1.1 sends lookups into wg0, where a split tunnel has no route
  for them. A DNS server outside the config's AllowedIPs is now refused; the card says
  what to use instead.
- **Removing a permanent half tunnel lost the endpoint pin** when it had started from a
  split config, so the restored split tunnel looped. The pin is saved at Make
  permanent and the remove script puts it back; 44helper also re-checks after the script.
- **wg0.conf could lose its private key.** A begin marker without its end marker made
  the block removal delete the rest of the file, and the library backup was then
  overwritten too. Now the text is left alone, and wg0.conf is never written (or backed
  up) unless the result still has the key, both sections and an Endpoint.
- **Purge step 2 could delete wg0.conf with the tunnel up,** after which wg-quick
  couldn't stop it. Refused until step 1 has stopped it.
- **Pasting, or Purge removing, wg0.conf while the half tunnel or exceptions was
  permanent** orphaned its rules and files. Refused; use Remove permanent first.

**Smaller fixes**
- Health card: **Apply netcheck fixes** comes before **Start them** (a service that
  requires a failed netcheck won't start).
- Quick port control: port ranges are accepted (the EchoLink 5198-5199/udp preset was
  always rejected), and the DVSwitch Mobile preset works (its port was missing from the
  firewall status).
- netcheck card: Repoint target reads the box on the tab you're on (it read the hidden
  Full tab's box). A second repoint no longer overwrites the backup of the original
  script; Revert restores it and removes the backup. Revert also disables the
  wait-online unit when 44helper was the one that enabled it.
- Tab lock: the DNS & MTU, Repair AllowedIPs and reflector cards are locked with the
  steps. Repair records the tunnel as split, and Purge clears the stored kind, so the
  other tab unlocks.
- Paste, DNS, MTU, step 6 and Purge step 1 are refused during a half-tunnel or
  exceptions test (the test's rollback would undo them). The half tunnel and the
  exceptions can't be armed at the same time.
- Make permanent (both cards) enables `wg-quick@wg0` at boot if it wasn't, and only
  says "survives a reboot" when it is.
- Exceptions: each host on the bypass list is looked up at tunnel start with a 5 s limit,
  falling back to the addresses found when you tested it.
- Step 1: when firewalld is new on the Pi, the ports of this page, the Dashboard,
  instmon, wifimon, Cockpit, SysMon, IAX and EchoLink that are answering are kept open
  in the default zone (which otherwise allows only SSH). The card warns before.
- Verify shows `rpt: ok` only when Asterisk answered.
- ARDC fallback unit: `After=` and `Wants=network-online.target`.
- Set DNS to Off also removes a user's own `resolvectl` PreUp/PostUp lines.
- Errors in tunnel and firewall actions come back as a message instead of leaving the
  console on "Working…".
- Overview: the tunnel-server check is cached with the other tunnel checks (it ran a
  DNS lookup every 5 s); the self-check sees a firewalld `cockpit` service and port
  ranges.
- The Health card refreshes after netcheck actions, and the zone card after Quick port
  changes.

**Text**
- Split netcheck intro: a split tunnel uses plain routes, not fwmark rules.
- Split step 3, the repair card and its confirms, Purge, the "private key never sent
  back" lines, "re-run this step", "Pi Install" leftovers, the exceptions check 4 hint
  (checks 1 and 3) and its `ip` feature check (now tests ipproto and dport).
- Verify on the Split tab explains that myip shows the home address there.

## 0.0.200 (2026-10-14) — testing

The install now prevents the problems the Health and fixes card repairs, so a new
tunnel doesn't need fixing afterwards. The card stays as a safety net for later changes.

**Step 1a (systemd-resolved)** is green only when resolved is running **and** answers
(`resolvectl status` within 5 s, cached 20 s). Running the step installs and enables it
as before, then restarts resolved once if it isn't answering and checks again. If it
still doesn't answer, the step stays red and says to reboot, or to set DNS to Off at
4a. The card shows "Running" and "Answers" separately.

**Step 4 (paste config)** checks the config before writing it. The button is now
**Check and write wg0.conf**; a panel lists what will change, and nothing is written
until you press **Write wg0.conf**.

| In the pasted config | What happens |
|---|---|
| `SaveConfig = true` | Removed, always. wg-quick would rewrite the file and drop 44helper's markers. |
| `DNS =` line while resolved isn't answering (or there's no resolvconf) | Removed, so DNS is Off. Set it on the DNS card once step 1a is green. Kept when resolved answers. |
| One 44Net address wider than /32 | **Change to /32**, ticked by default. Untick it if ARDC gave you a subnet. |
| No `PersistentKeepalive` | **Add PersistentKeepalive = 25**, ticked by default. |
| AllowedIPs doesn't fit the tab | Two choices: **Rewrite it** to this tab's shape (selected), or **Stop** and paste it on the other tab. Without a choice the write is refused. This replaces the note shown after writing. |
| Tunnel server inside AllowedIPs | Endpoint pin added (as since 0.0.197). |

- The same check runs on Convert's write step, and on a config loaded from the
  library (it fills the paste box).
- Every wg0.conf write (DNS/MTU card, Repair, the Health fixes, the half tunnel and
  the exceptions) also removes `SaveConfig = true`.
- New action `paste_preview`. It returns only the notes and choices; the config and
  its key are never sent back.

**Step 6 (enable the tunnel)**, after a successful start:
1. Waits up to 15 s for a handshake. If there isn't one, it warns (check the Endpoint
   and the portal) and leaves the tunnel up.
2. If the tunnel server is routed into wg0, it adds the live /32 pin.
3. If `netcheck.service` exists, it applies the netcheck fixes (the Health card's
   action).
4. It starts any enabled DVSwitch services that are stopped.

Each result is listed in the step's output. Convert's enable step does the same.

**DVSwitch installer**
- Install, Bookworm and Trixie: new step **Stop netcheck from blocking boot**, after
  the gateways are enabled (step 7 on Bookworm, 9 on Trixie; the steps after it move
  down one). It runs the netcheck fixes and is safe to run again.
- Purge: new step 1, **Remove 44helper's netcheck fixes** (the netcheck Revert), so
  no drop-ins are left once the packages are gone. Run-all purge includes it.
- These steps call 44helper's own actions, not a shell command; Copy gives the step
  name and its output.

The Health card's Change to /32, Add keepalive and Set DNS to Off now use the same
code as the paste check.

## 0.0.199 (2026-10-14) — testing

**Health and fixes** card at the top of the Full Tunnel and Split Tunnel tabs: the
Overview's checks, each with a fix button. Like the firewall section, it exists once
and moves to whichever tunnel tab you open.

| Finding | Fix |
|---|---|
| Enabled DVSwitch services not running, or netcheck failed | **Start them**: starts each one, reports each result, shows the last log lines for any that fail. **Apply netcheck fixes**: runs the netcheck card's own fixes that are applicable and not yet applied (netcheck's unit, each bridge's dependency, the wait-online unit). The probe target needs your input, so it stays on the netcheck card; Revert is there too. |
| Address wider than /32 | **Change to /32**: only when wg0.conf has exactly one 44Net address. Rewrites that address and nothing else (line endings kept). Doesn't restart the tunnel. The confirm says to check the portal first. |
| Old handshake, no keepalive | **Add keepalive (25 s)**: adds `PersistentKeepalive = 25` to the first `[Peer]`, and applies it to the running tunnel with `wg set`, so no restart is needed. |
| Tunnel server routes into wg0 | **Fix the tunnel-server route**: the 0.0.197 fix (step 4b's repair). |
| DNS setting with systemd-resolved silent | **Restart systemd-resolved**, then checks it answers. **Set DNS to Off**: removes 44helper's DNS lines and any `DNS =` line in `[Interface]` (comments kept). |

- **Restart tunnel** is a separate button: `systemctl restart` after the DNS check
  and the endpoint pin, a 90 s limit, and the unit's log on failure. It says that a
  remote SSH or Cockpit session may drop. Refused during a half-tunnel test.
- Every fix asks first and says what it changes. The server works out the targets
  itself (for example, which services to start); the page can't name a service or a
  file. Fixes that write wg0.conf are refused during a half-tunnel or exceptions
  test, and go through the normal write path (endpoint pin, library backup). After a
  fix the checks run again.
- **Overview:** each finding that has a fix gets **Fix on the tunnel tab →**. It opens
  the Full or Split tab (whichever tunnel is installed) and highlights that row.
- Findings now carry an id and their fixes. New read-only route
  `/api/tunnel/health`; the fixes post to `/api/pi_install/action`.
- Tested:
  - Mocked unit tests for every fix:
    - the /32 rewrite changing one address only, with CRLF;
    - keepalive on the first peer of two, with the live `wg set`;
    - DNS Off keeping comments;
    - Start them using only the server's own list (names sent from the page are
      ignored), with log lines for a service that fails;
    - netcheck fixes running only what is applicable and not yet applied;
    - Restart tunnel, the refusals during tests, and the DNS check stopping it;
    - the health route.
  - The card in headless Chromium: on Split above the steps, moving to Full, every
    button posting its action, the confirms, escaping, the Overview links opening
    the tab and highlighting the row, and the test-running notice.
  - The 0.0.196–0.0.198 tests re-run on this version. `node --check` caught a
    quoting bug in the Overview link before release.

## 0.0.198 (2026-10-14) — testing

Overview: four new self-check findings, each from something magicbox ran into.

1. **Tunnel handshake.** When wg0 is up:
   - green when the last handshake is under 3 minutes old;
   - red when it's older and a `PersistentKeepalive` is set, or there has never
     been one (the 44Net Connect dashboard's "idle");
   - amber when it's older with no keepalive, since a quiet tunnel may just be idle.
     The finding suggests `PersistentKeepalive = 25`.

   There is no amber at 2 minutes: with a keepalive, WireGuard re-handshakes about
   every 2 minutes, so a healthy tunnel sits just past that.
2. **Services that didn't start.**
   - Red when netcheck failed: lists the DVSwitch services that are enabled but
     never started (Analog_Bridge, MMDVM_Bridge, STFU, the gateways,
     ircDDBGateway, …), with the start command and a pointer to the netcheck card.
   - Red for any other failed service.
   - Amber for an enabled DVSwitch service that isn't running.
3. **DNS line that can't work.** Red when wg0.conf's DNS setting goes through
   systemd-resolved and resolved doesn't answer within 5 s, or there's no
   `resolvconf`: the next tunnel start would fail.
4. **Address not a /32.** Amber when wg0.conf's `Address` has a wider prefix, naming
   the network it routes into wg0 (for example `44.27.130.0/24`).

- The four checks run at most every 30 s (the Overview rebuilds every 5 s);
  **Re-check** runs them at once. The green handshake line has fixed text, so it
  doesn't trigger a page update every 5 s. A check that errors is logged and
  skipped; the others still run.
- The findings' text is now escaped on the page, so `<endpoint>` shows as written.
  The red banner says "Self-check found a problem that needs fixing" instead of
  "possible public exposure", which no longer fits every red finding.
- Tested:
  - Mocked unit tests for every outcome of each check, including magicbox's case:
    a 7 h old handshake with a keepalive, a `DNS =` line with resolved silent, a
    `/24` address, and netcheck failed with four DVSwitch services down.
  - The cache, Re-check, and one check crashing.
  - The Overview in headless Chromium: escaping, banner text and colour.
  - The 0.0.196 and 0.0.197 tests re-run on this version, and `node --check`.

## 0.0.197 (2026-10-14) — testing

Fix: a split tunnel whose tunnel server is itself a 44Net address looped. Found on
magicbox: the endpoint `44.27.225.1` sits inside `44.0.0.0/9`, so wg-quick's split
routes sent the tunnel's own packets back into wg0. There was no handshake for
hours (92 B received, 780 MiB sent), and the 44Net Connect dashboard showed
**idle**. wg-quick only avoids this for a full tunnel (fwmark); 44helper's split
setup did nothing about it.

- **Endpoint pin.** When the tunnel server falls inside a non-full AllowedIPs, wg0.conf
  gets two lines between `# 44helper-endpoint-pin-begin` / `-end`:
  - `PreUp = ip -4 route replace <server>/32 <normal default route> || true`
  - `PostDown = ip -4 route del <server>/32 || true`

  A host-name endpoint is looked up when the tunnel starts. The pin is added, kept
  or removed every time 44helper writes wg0.conf: the paste step, Repair
  AllowedIPs, DNS, MTU, and the half and exceptions saves. It is left out for a full
  tunnel and for `Table = off`. A file that needs no change is not rewritten.
- **Step 6** adds the pin before starting the tunnel, if it is missing.
- **Split tab, step 4b**: a red banner when the server routes into wg0 now, or will at
  the next start, with **Fix the tunnel-server route**. That writes the pin and adds
  the route straight away, so the handshake comes back without a restart.
- **Overview self-check**: red when the server routes into wg0 now, amber when the
  pin is missing.
- Tested:
  - Mocked unit tests:
    - which configs need the pin: magicbox's exact config, full, an endpoint
      outside 44Net, `Table = off`, a host name;
    - add, idempotent, removed when no longer needed, an unrelated CRLF file
      untouched;
    - `bash -n` and no `#` on the hook lines, and the lines run against stub `ip`
      and `getent`;
    - the write path, the repair on a live loop (pin written, route added, then
      "nothing to do"), step 6, and both Overview findings.
  - The 4b card in headless Chromium.
  - The 0.0.192, 0.0.193 and 0.0.196 tests re-run on this version.
  - `node --check` on the page JavaScript. It caught a quoting bug in the new
    button before release.

## 0.0.196 (2026-10-14) — testing

The Firewall tab is gone. Its cards moved to the tabs they belong with; nothing was
removed, and every button posts to the same place as before.

- **Full Tunnel and Split Tunnel tabs**, at the end under the Purge buttons, in a
  new **Firewall and port control** section:
  - the guardrail (wg0 in the ASL3 `allstarlink` zone);
  - **Pi: 44NetConnect zone** (add or remove a service or port);
  - **Quick port control (any zone)**, with its presets, runtime test, Make
    permanent, Remove, Commit all, Reload, panic off and the advanced tools;
  - **Re-check** and the "Last checked" time.

  The section exists once and follows you to whichever tunnel tab you open, so a
  typed port or a picked zone stays as it was. Opening either tab reads the
  firewall again. It sits outside the tab's step list, so the lock that holds the
  Split steps while a Full tunnel is installed doesn't catch it.
- **Half tunnel card** is on the **Full Tunnel** tab, above Full tunnel with
  exceptions. It needs `AllowedIPs = 0.0.0.0/0`, so it belongs with the full
  tunnel. Opening the Full tab refreshes it.
- **Router: live port-forward table** is on the **Router Install** tab, under the
  steps.
- Text that pointed at the Firewall tab now names the Full Tunnel tab: the Split
  tab's AllowedIPs repair refusal and notice, and the half tunnel's Check first
  blocker on the exceptions card. The comment the half tunnel's Make permanent
  writes into wg0.conf changes too; nodes already made permanent keep the old line.
- The server routes (`/api/firewall/status`, `/api/firewall/action`,
  `/api/firewall/half_status`) are unchanged.
- Tested in headless Chromium with mocked routes:
  - No Firewall tab or panel, and one copy of every element.
  - The section starts on Split, moves to Full and back with what you typed, and
    fills in on both.
  - Runtime add, Add service and the router Remove post the same requests as
    before, from their new tabs.
  - The half card renders on Full above the exceptions card, and the router
    table fills on Router Install.
  - No script errors from these cards. `node --check` on the page JavaScript.

## 0.0.195 (2026-10-13) — testing

System Optimization tab: the two swap cards are removed. Turning swap off, or
removing dphys-swapfile, made low-RAM nodes run out of memory.

- Gone: **dphys-swapfile -- Disable** and **dphys-swapfile -- Uninstall package**,
  and their actions (`dphys_swap_disable`, `dphys_swap_uninstall`). The server now
  refuses them as unknown actions.
- New **Swap -- restore** card. It only shows on a node where this tab turned swap
  off or removed the package before:
  - **Revert** turns dphys-swapfile back on the way it was.
  - **Reinstall** puts the package back with apt (needs internet).
  - The pill reads green when swap is on.
- The tab's intro and its line in the tab list no longer mention swap.
- Tested:
  - The tab in headless Chromium in three states: never touched (no swap card),
    disabled by the tab (Revert on, with its command preview), removed by the
    tab (Reinstall on). No script errors from the tab.
  - The removed actions refused by the server.
  - `node --check` on the page JavaScript.

## 0.0.194 (2026-10-13) — testing

New card on the Full Tunnel tab, under the steps: **Full tunnel with exceptions**.
Everything goes through the 44Net tunnel, as with a plain full tunnel, with two
exceptions. It works the same way as the half tunnel (Firewall tab): test with
temporary rules, run the checks, then make it permanent. Only one of the two can be
in use.

- **0. Check first** (read-only). It blocks on:
  - no wg0.conf, or an AllowedIPs that isn't 0.0.0.0/0
  - a `Table =` line or `SaveConfig = true`
  - the tunnel not running from wg-quick@wg0, or wg-quick's full-tunnel rules
    (table 51820) not loaded
  - no normal default route or LAN address
  - the half tunnel being tested or permanent

  It notes:
  - Everything open in wg0's firewall zone is reachable from the whole internet;
    the zone's open services and ports are listed.
  - Router port forwards for TCP keep working. UDP ones, such as IAX to the home
    address, can't be kept.
  - The Pi's other traffic goes through ARDC (their acceptable use policy).

  It also backs up wg0.conf to the instmon library as `wg0.conf.pre-fullx`.
- **Test buttons.** Routing rules on top of the running tunnel only: no tunnel
  restart, nothing written to disk except under `/run`.
  - **1. Arm auto-undo:** the same 15-minute systemd timer as the half tunnel.
  - **2. Keep replies from the LAN address on the LAN link:** `from <LAN IP>
    lookup main`, priority 1150. Connections that came in on the normal link
    (dashboard or SSH through the router) answer the same way. Without it, the
    replies go into the tunnel and the connection hangs.
  - **3. Send the bypass list around the tunnel:** host names, IPv4 addresses or
    UDP ports. Hosts are looked up and each address gets `to <ip> lookup main`
    (1160); ports get `ipproto udp dport <p> lookup main` (1161). The list can be
    empty. The page suggests the DMR master from MMDVM_Bridge.ini, but by default
    DV traffic goes through the tunnel from the 44 address. Pressing 3 again
    changes the list.
  - **8. Undo now** and **9. Keep for now**.
- **7. Run checks**, 12 in four groups:
  - Tunnel: up, full-tunnel rules loaded, the internet goes into wg0, and
    connect.44net.cloud/myip sees the 44 address.
  - Exceptions: replies from the LAN address leave by the LAN link, and the
    bypass list uses the normal link.
  - Normal use: DNS, and the LAN tools (and your browser) still answer.
  - Services: DVSwitch, usrp2m17, ASL registration showing the 44 address,
    EchoLink. A red line on 5, 7 or 8 shows a banner recommending Undo now.
- **10. Make permanent:**
  - Unlocks after steps 2 and 3 and green or grey checks under 15 minutes old.
  - Saves the rules as PostUp/PostDown lines between `# 44helper-fullx-begin` /
    `-end` in wg0.conf. The lines find the LAN address and look up the bypass
    hosts each time the tunnel starts. AllowedIPs isn't touched.
  - Writes `remove_full_exceptions.sh` and a 0600 copy of wg0.conf to the chosen
    user's home and `/root`, plus a login reminder.
  - Restarts the tunnel (after the 0.0.193 DNS check) and re-runs the checks. If
    one fails, it takes everything out and restarts the test.
- **11. Remove permanent** (double confirm) runs the same steps as the script. The
  script needs no 44helper, asks for sudo by itself and doesn't restart the tunnel.
- **Guards:**
  - The half tunnel's Check first blocks while this is in use, and the other way
    round.
  - The Split tab's AllowedIPs repair is off while this is being tested or is
    permanent.
- Dropped from the plan, after checking:
  - Connmark for UDP replies: Asterisk picks its reply address from the route,
    so the reply doesn't match the original connection and connmark never
    applies.
  - An MSS clamp: the Pi already sets MSS for its own connections from wg0's MTU.
- Tested:
  - A mocked end-to-end run: Check first, arm, both steps, a bad list refused,
    checks, the Make permanent gate, Make permanent, Remove permanent, the
    rollback after a failed check (back to test, timer re-armed, rules
    re-applied) and Undo now.
  - The PostUp/PostDown lines run against stub `ip` and `getent`: the LAN address
    comes out of `ip -o addr`, there is one rule per looked-up address and per
    port, and PostDown clears them. `bash -n` on every line, and no `#` in any
    of them.
  - The removal script against a real file: wg0.conf comes back without the
    block, other edits are kept, and the copies are removed.
  - The card in headless Chromium in each state (off, testing, permanent):
    buttons enabled and disabled, countdown, the red banner, the list and user
    posted, the double confirm, and no script errors from the card.
  - The 0.0.192 and 0.0.193 tests re-run on this version. `node --check` on the
    page JavaScript.

## 0.0.193 (2026-10-13) — testing

Tunnel start: no more bare "command timed out", and a stuck systemd-resolved is
caught before it fails the start. Found on magicbox: a `DNS =` line in wg0.conf
makes wg-quick call `resolvconf`, which on these Pis goes to systemd-resolved.
resolved was running but not answering on D-Bus, so wg-quick waited 25 s, failed
and took wg0 down. Step 6 had stopped waiting at 20 s.

- **Step 6, Enable + start the tunnel** (Full and Split tabs):
  - Waits up to 90 s for the start (was 20 s). It already runs as a background job.
  - If the start fails or is still running, it shows the unit's state and the last
    15 lines of its log since the button was pressed, instead of "command timed
    out".
- **DNS check before starting** (step 6, and half-tunnel step 2):
  - It applies when wg0.conf has a `DNS =` line and `resolvconf` is
    systemd-resolved's, or when a PostUp line uses `resolvectl`.
  - It asks resolved for its status, with a 5 s limit. If there's no answer, it
    restarts systemd-resolved once and asks again.
  - If resolved still doesn't answer, the tunnel is not started. The message says
    to reboot or take the DNS setting out of wg0.conf.
  - A `DNS =` line with no `resolvconf` command at all is refused the same way.
- **DNS card (4a):** the `DNS =` and resolvectl options are refused while
  systemd-resolved isn't answering, with the restart command. Off is always
  allowed.
- Tested:
  - Mocked unit tests: when the check applies (DNS line, comment, PostUp,
    openresolv, no resolvconf), the restart path, a refused start that runs
    nothing, the 90 s wait, and the report.
  - The report run with magicbox's real log lines.
  - The DNS card refusals, and half-tunnel step 2 stopping before it changes
    anything.

## 0.0.192 (2026-10-13) — testing

Audit of the half-tunnel card (0.0.188x–0.0.191x), with fixes. The version drops
the `x`.

- **Check first:**
  - Now blocks on `SaveConfig = true` in wg0.conf. wg-quick rewrites the file
    when the tunnel stops, which would drop the half-tunnel markers and leave
    Remove permanent with nothing to find.
  - New note: once on, other nodes and EchoLink reach you at the 44 address
    only. A router port forward to the IAX or EchoLink ports stops working,
    because the replies go out the tunnel.
- **Tunnel server inside 44Net:** the pin to the normal route now also works
  when the default route has no gateway (for example `default dev ppp0`), in
  step 3 and in the saved PostUp line. Before, no pin was added, so the tunnel's
  own packets went into the tunnel.
- **Check 6 (LAN tools):** it used to connect to the Pi's own LAN address, which
  always goes over loopback, so it could not fail on a routing problem. It now
  also checks that each tool's replies to the LAN gateway leave by the LAN link.
- **Check 10:** the hint for closed ports said to re-run button 5, which is
  locked once step 5 is done. It now says Undo now, then run the steps again.
- **Registration probe:** "Unregistered" no longer counts as registered.
- **Make permanent:**
  - The home-folder user must be root or a login user (UID 1000 or above).
    Before, a system user such as `www-data` was accepted, which put the wg0.conf
    copy (with its private key) in that user's home.
  - The script and backup are written without following a symlink left in the
    user's home folder.
  - If clearing the test setup fails, it says so before the checks run.
- **Removal script:** if the marked lines can't be taken out, the fallback
  restores from the root-owned copies first (`/root`, then the instmon library),
  and the copy in the user's home last.
- Checked against the code and found correct: the 44Net ranges (44.0.0.0/9 and
  44.128.0.0/10), the rule order and `suppress_prefixlength 0`, the rp_filter
  rule (the higher of `all` and `wg0` wins, so 2 on wg0 is enough), the IAX
  `sport` and EchoLink 5198-5199/udp + 5200/tcp rules, and the PostUp lines
  (no `#`, which wg-quick would cut off).
- Tested:
  - Mocked unit tests for each fix, including a symlink planted in place of the
    temporary file.
  - The gateway lookup in the PostUp line, run on sample `ip route` output with
    and without `via`.
  - `bash -n` on every PostUp/PostDown line and on the removal script.
  - `node --check` on the page JavaScript.

## 0.0.191x (2026-10-13) — testing

Half tunnel, stage 4 of 4: **Make permanent** and **Remove permanent**.

- **Make permanent** (button 10) only unlocks when steps 2–6 are done and the
  last checks, run after them and under 15 minutes old, are all green or grey.
  It saves each piece in its normal home:
  - wg0.conf: `Table = off`, AllowedIPs `0.0.0.0/0`, and the routes and rules as
    PostUp/PostDown lines between `# 44helper-half-begin` / `-end` markers. The
    lines work out the gateway at start-up, so a travel node on another network
    still works.
  - firewalld: the ports the test opened, saved in wg0's zone.
  - `/etc/sysctl.d/90-44helper-halftunnel.conf`: loose return-path check on wg0.
- It also writes `remove_half_tunnel.sh` into the chosen user's home folder
  (default: the UID 1000 user) and `/root`, a 0600 copy of the original wg0.conf
  next to each, and a login reminder in `/etc/profile.d/`.
- Then it switches over: clears the test setup, starts the tunnel from the saved
  wg0.conf, reloads the firewall and re-runs the checks. If a check fails, it
  takes everything back out and restarts the test with a fresh 15-minute timer.
  If a check is only waiting (registration), it stays saved.
- **Remove permanent** (button 11, double confirm) runs the same steps as
  `remove_half_tunnel.sh`. The script is plain bash, needs no 44helper, and asks
  for sudo by itself. It removes the marked lines and puts AllowedIPs back, so
  any other edits to wg0.conf are kept; the backup copy is the fallback.
- Guard: the Split tab's AllowedIPs repair is switched off while the half tunnel
  is being tested or is permanent.
- Tested:
  - Mocked end-to-end run: Make permanent, the rollback after a failed check
    (back to test, timer re-armed, steps re-applied), Remove permanent.
  - The removal script against stub commands: wg0.conf came back byte-identical.
  - `bash -n` on every PostUp/PostDown line, as wg-quick reads them.
  - jsdom card render in each state; `node --check` on the page JavaScript.

## 0.0.190x (2026-10-13) — testing

Half tunnel, stage 3 of 4: **Run checks** (button 7), 14 checks in four groups.

- **Tunnel:** up and talking to the 44Net server, running in half mode, no
  conflicting outbound block rules.
- **Normal route:** internet still uses the normal link, DNS works, and the LAN
  tools (dashboard, sysmon, instmon, 44helper) still answer. Replies to your
  browser must not go out wg0.
- **Half-tunnel pieces:** the route table, all routing rules, ASL traffic really
  going into the tunnel from the 44 address, ports open on wg0's zone and the
  return-path check loose.
- **Services:** DVSwitch (reads the DMR login lines in its log), usrp2m17, ASL
  registration showing the 44 address, EchoLink directory loaded.
- Results are green, red, grey (not installed, skipped) or amber (waiting).
  Registration and EchoLink go amber for up to 6 minutes while they update.
- Check first records how services 11–14 looked before the test, so a failure
  that was already there is labelled that way.
- A red line on checks 4, 5 or 6 shows a banner recommending Undo now.

## 0.0.189x (2026-10-13) — testing

Half tunnel, stage 2 of 4: the temporary test buttons. Nothing is written to
disk except under `/run`, so a reboot clears it.

- **1. Arm auto-undo:** a 15-minute systemd timer that runs
  `/run/44helper-half/undo.sh`, even if the page or SSH drops. Steps stay greyed
  out until it's armed, and each step needs the one before it.
- **2. Restart tunnel in half mode:** stops `wg-quick@wg0` and brings wg0 up from
  a temporary copy in `/run` with `Table = off` and AllowedIPs `0.0.0.0/0`.
- **3. Add tunnel route table:** table 4444 with a default route via wg0, plus
  the 44Net routes. A tunnel server inside 44Net is pinned to the normal route.
- **4. Send ASL and EchoLink into the tunnel:** routing rules at priority
  1100–1105: Asterisk's user, the IAX port, EchoLink 5198-5199 and 5200, and the
  44 address. LAN, 44Net and the tunnel server keep their normal routes.
  - These replace the planned firewall marking + 44-address rule. That would
    have made ASL answer incoming calls from a different port.
- **5. Open tunnel ports:** the IAX port and EchoLink, runtime only, on wg0's
  zone. Ports that were already open are left alone.
- **6. Loosen the return-path check on wg0:** rp_filter 2.
- **Run 2–6 in order** stops at the first failure and puts everything back. A
  failed step puts back its own part first.
- **8. Undo now** and **9. Keep for now** (cancels the timer).
- `undo.sh` is rewritten after every step. It keeps going past a stuck piece,
  logs to `/run/44helper-half/undo.log` (shown on the card) and flags problems.
- Guard: Commit all runtime changes is refused during a test, and Reload
  firewalld warns that it closed the test ports.

## 0.0.188x (2026-10-13) — testing

Half tunnel, stage 1 of 4: a new **Half tunnel (ASL + EchoLink only)** card at
the top of the Firewall tab, with **0. Check first** (read-only).

- It finds the 44 address, the tunnel server, the IAX port (from iax.conf), the
  EchoLink state, the normal route, the LAN, wg0's firewall zone and Asterisk's
  user.
- It blocks on: no wg0.conf, an existing `Table =` line, an odd AllowedIPs, the
  ARDC fallback unit, firewalld not running, an `ip` command too old, the normal
  route pointing into the tunnel, wg0 not in a zone, or Full Tunnel outbound
  block rules.
- It notes: a split wg0.conf (the test uses a copy), Asterisk running as root,
  and other programs running as the asterisk user.
- It backs up wg0.conf to the instmon library as `wg0.conf.pre-halftunnel`.
- New route `GET /api/firewall/half_status`.

## 0.0.187x (2026-10-13) — testing

Easier to read: the grey-blue text is white, successes are green and failures are
red. 44helper serves both builds. Only text colours change.

- The grey-blue colours are now plain white `#ffffff`:
  - `--muted` (was `#4a6080`) and `--text` (was `#d0dff0`)
  - the typed-in `#5a7898`, `#7fa8d8` and `#5a6478`

  This covers hints, labels, table headers, info banners and verdicts, plain log
  lines, the login page and the output-box placeholders.
- Output boxes:
  - Neutral text (Working…, Running…, placeholders) is white; it was pale
    green-grey.
  - A reported success is bright green (`--green`, new `ok` style).
  - A failure is bright red (`--red`); it was pale pink.
  - The SvxLink/M17/Ampersand/Cloudflare manual-command boxes are white too.
- Every place that already knew a result sets the colour: Config tab results,
  install steps on every tab, the Pi install steps, DNS, AllowedIPs and reflector
  repairs, and the reinstall log (green when the node rebooted, red when it
  finished without a reboot).
- Warnings stay amber. The coloured banners, pills and verdicts are unchanged.
- Tested:
  - The Config tab in headless Chromium, before and after: a success shows green
    `rgb(0,255,176)`, a failure red `rgb(255,61,90)`, a placeholder white.
  - No old colour codes left.
  - `node --check` on the page JavaScript.

## 0.0.186x (2026-10-13) — testing

- Verify with SysMon: when SysMon cannot run the check, the message now names the
  first versions that have it: 6.13.67.16-pi02w and, new, 6.13.82 on the full
  build. Before, it said the full build had no such check. Nothing else changes.

## 0.0.185x (2026-10-13) — testing

The Config tab's **Port check** now checks the USRP pairs. 44helper serves both
builds.

- **The rule:** for every `rxchannel = USRP/127.0.0.1:A:B` in rpt.conf, a bridge
  must listen on A and send to B. The bridges are:
  - Analog_Bridge `[USRP]` rxPort/txPort
  - USRP2M17 `[USRP Network]` LocalPort/DstPort

  It uses whatever node numbers rpt.conf has.
- **Warnings:**
  - a bridge that sends to the wrong port;
  - an rxchannel that no bridge listens on;
  - a bridge with no rpt.conf node.

  Good pairs are listed under the clash line.
- The Travel Node preset preview warns when applying it would break a USRP pair
  that works now.
- **Verify with SysMon** (new button): runs `sysmon.py --usrp-pairs`, SysMon's own
  check with its own file readers, and compares the result with 44helper's.
  - It says "SysMon agrees", or lists what differs.
  - If SysMon is not installed, it says so.
  - If SysMon is older than 6.13.67.16-pi02w or is the full build, it says the
    check is not there.
- New action: `usrp_verify` (root only, under the Config lock).
- Tested:
  - Mock files covering a good pair, a wrong txPort, a missing M17 node, an
    rxchannel to nowhere and no USRP2M17.ini. 44helper and SysMon gave the same
    result in every case.
  - The verify action when SysMon agrees, disagrees, is too old and is not
    installed.
  - The Port check in headless Chromium.
  - `node --check` on the page JavaScript.

## 0.0.184x (2026-10-13) — testing

The Travel Node preset now lists the bridge-node values it writes, before you apply
it. 44helper serves both builds.

- The preset still gives each bridge node (a private node with a USRP channel) the
  upstream USRP2M17 values, as before: duplex, hangtime, althangtime, holdofftelem,
  telemdefault, telemdynamic, linktolink, nounkeyct and tx_timeout.
- Preview opens with a **BRIDGE NODE VALUES** block. It lists, per bridge node,
  each value that changes, saved value -> value written. "(not set here)" means the
  stanza had no line of its own. A node that already has the values says so.
- The confirm box before Apply shows the same list. The apply report shows it too.
- The Config tab's preset text says Preview lists each value it changes.
- Manuals are not updated.
- Tested:
  - Preset rpt.conf build with mock nodes: a bridge node with its own values, one
    already matching, and a non-USRP node left alone.
  - Preview output.
  - The confirm box in headless Chromium; Cancel sends no apply.
  - `node --check` on the page JavaScript.

## 0.0.183x (2026-10-13) — testing

The Config tab's **Identity** card can now set the callsign. 44helper serves both
builds. The "x" marks a testing build.

- The 44helper callsign and 44helper node rows are gone from the card.
  `44helper.conf` itself is unchanged.
- The Callsign line has a text box and a **Set everywhere** button.
  - The box shows capitals and accepts 3 to 7 letters and digits, with at least
    one digit. The server checks the same rule and upper-cases.
  - Set everywhere previews every line it will change (old and new), asks to
    confirm, takes an automatic save point, then writes.
  - Each line keeps its format:
    - rpt.conf idrecording and idtalkover keep `|i` and any `/R`; a sound file
      is left alone.
    - EchoLink keeps `-L`/`-R`.
    - USRP2M17 keeps the text after the callsign.
    - Quotes in `var.txt` stay.
  - Files written: every callsign field the card lists, plus the Dashboard's
    `/etc/asl_dvs/asl_dvs.conf` (`callsign=`) and 44helper's own
    `[identity] callsign`. The fields are rpt.conf, echolink.conf (and the custom
    copy), MMDVM_Bridge.ini, var.txt, /etc/ircddbgateway (gatewayCallsign,
    repeaterCall1, ircddbUsername, dplusLogin), the YSF, P25 and NXDN gateways and
    USRP2M17.ini. Files that are not on the node are listed as skipped.
  - The report warns that the ircDDB and DPlus logins need the new callsign
    registered.
  - Nothing is restarted. The report lists the services to restart, and says to
    restart the Dashboard (`nodecontrol`) first: until then its next Save or M17
    connect puts the old callsign back.
  - New actions: `id_set_callsign_preview` and `id_set_callsign`. Both are root
    only and run under the Config lock. The apply is logged and offers
    Finish: reinstall and reboot.
- Tested:
  - Sandbox with sample files: every format written, a CRLF file kept as CRLF, a
    managed block and a sound-file ID left alone, missing files skipped, bad
    input refused, the save point taken, and a second run reported nothing to
    change.
  - The card in headless Chromium: the box upper-cases, then preview, confirm and
    apply, with no script errors from the card.
  - `node --check` on the page JavaScript.

## 0.0.182 (2026-10-13)

The Config tab's **Standard configuration** card is removed: its settings were
breaking nodes. 44helper serves both builds.

- Gone: the card (the list of settings that differ from stock ASL3 and DVSwitch,
  with Apply and Undo), its `std_preview`, `std_apply` and `std_revert` actions
  (now refused as unknown), the `standard` part of the Config tab's status, and the
  helpers only it used. The other Config tab cards are unchanged.
- Nothing is changed on the node. Settings the card applied before stay as they
  are. Each Apply took an automatic copy first ("standard ..."), so Config, Restore
  can put the files back from that copy. `standard_applied.json` is left in the
  library folder and no longer read.
- The Travel Node preset still gives bridge nodes (USRP channels) the upstream
  USRP2M17 values, as before.
- Naming: the page title, login heading and logo say "44 Helper" (no
  "ASL-DVS-M17"). The service description, install messages, reports and the API's
  `app` name are unchanged.
- Tested: page JavaScript (`node --check`); the Config tab rendered in headless
  Chromium with real status data (every other card present, no script errors);
  `std_*` actions refused; status builds without the `standard` key.

## 0.0.181 (2026-10-12)

- File renamed `44helper_v….py` (was `asl_dvs_m17_44helper_v….py`); this log is
  now `44helper.md`. The program path, `/usr/local/bin/44helper.py`, and the
  `/opt` compatibility link are unchanged. Needs instmon 2.43.0 to be offered
  as the next 44helper by Check GitHub and Full Update.
- Knows the Dashboard as `nodecontrol`:
  - Services tab: a `nodecontrol.service` row, plus the old
    `asl_dvs_dashboard.service` row for a node that hasn't switched.
  - Labels on the Ports tab, the Port check and the 44Net firewall service
    read "Dashboard (nodecontrol)". The firewall service keeps its id
    `asl_dvs_dashboard`, so existing firewall rules still match.
  - Quiet System pauses `nodecontrol.service` with the other web tools.
  - The manager.conf restore hint says `systemctl restart nodecontrol`.
- Config-restore reinstall job:
  - finds the Dashboard under whichever unit and path are installed, and checks
    its health under the unit installed after the reinstall (it changes name
    when an old Dashboard is replaced);
  - treats `asl_dvs_dashboard` / `nodecontrol` and `asl_dvs_m17_44helper` /
    `44helper` files as the same tool when picking the newest copy;
  - before an older Dashboard is put back over `nodecontrol`, retires
    `nodecontrol.service`, so two dashboards never share port 8989.
- Launcher version 3 (`/usr/local/bin/asl_dvs_launch.py`, the same text in every
  tool that writes it): a file whose name starts with a digit, like
  `44helper_v….py`, is loaded through `importlib` so its compiled copy in
  `__pycache__` is used. Launcher 2 ran such a file with `runpy.run_path`, which
  compiles it again on every start.
- Retiring `nodecontrol.service` also removes `/usr/local/bin/nodecontrol.py`
  and `/usr/local/lib/asl_dvs/nodecontrol/`, so nothing stale is left for the
  old Dashboard's own uninstall to miss.
- Tested: install and uninstall with mocks from a fresh node, an old `/opt` copy
  and the new layout; the reinstall job's unit choice, retire step and stems;
  the launcher running a digit-led file (it runs as `__main__`, gets its
  arguments, and writes `__pycache__/….opt-2.pyc`; launcher 2 wrote none).

## 0.0.180 (2026-10-12)

Standard install layout (same as instmon 2.40.0 and wifimon 5.29). The program
moves out of `/opt`.

- `--install` copies the file to `/usr/local/lib/asl_dvs/44helper/` under its
  own versioned name. `/usr/local/bin/44helper.py` is the new program path, and
  the unit runs it. `/opt/44helper/asl_dvs_m17_44helper.py` becomes a second
  link to the same file, so instmon 2.39.1 and older, the installer and the
  uninstaller still find 44helper there. An old plain copy at either path is
  replaced in one rename, and any other version left in the lib folder is
  removed.
- `--uninstall` removes both links, the lib file, the lib folder (and
  `/usr/local/lib/asl_dvs/` if that is then empty) and `/opt/44helper/` if it is
  empty. `/etc/44helper/` is left as before.
- Unit: `Restart=always` (was `on-failure`), `RestartSec=3s`, the same as the
  other tools.
- Config-restore reinstall job: 44helper is looked up at the path its unit
  runs (new path, then `/opt`). Before each `--install`, including a rollback
  and instmon's rollback timer, a symlink at the tool's path is turned into a
  plain copy, so an older tool copying itself onto that path cannot write into
  the newer file in the lib folder.
- Tested with mocks against a temporary root: a fresh install, an install over
  an old `/opt` plain copy and over a newer layout, installing through either
  link, uninstall, and the reinstall job's path choice, symlink step and
  rollback-timer command.

## 0.0.179 (2026-10-11)

- Ports tab, **Running** column: most rows always said not running. It matched
  each row's label against the Services tab's labels, and 14 of the 20 rows
  (IAX2, EchoLink, VOTER, AMI, the Zello and DVSwitch bridge ports, sysmon,
  Cockpit, Ampersand, Cloudflare and 44helper itself) have no Services row with
  that name. So IAX2 showed "not listening" while Asterisk was up, and the
  "needed but not open" warning for a running service with no opening could
  never appear.
  - A row now counts as running when its port is listening on this Pi (IPv4 or
    IPv6, any port of a range such as 5198-5199), or its Services row is up. The
    Cloudflare edge row (outbound only, nothing listens) follows
    `cloudflared.service`, and the 44helper row is always running.
  - With no tunnel set up yet, a running peer port reads OK, not "needed but not
    open", since there is nothing to open it on.
- Tested: the Ports rows with listening sockets and services mocked, in each
  tunnel mode (none, Pi firewalld zone, router forwards).

## 0.0.178 (2026-10-11)

- Ports tab: the Zello bridge's USRP ports (34012 and 32012) were grouped under
  **DVSwitch**. They belong to the Zello bridge (for example asl-zello-bridge)
  and now have their own **Zello** group, between M17 and DVSwitch. The role
  (loopback-only) and the verdicts are unchanged.

## 0.0.177 (2026-10-11)

- Removed the built-in `[ui] enabled_tabs` default. Nothing read it, and its list
  named only 10 of the tabs, so it suggested a way to hide tabs that never
  worked. Every tab shows, as before. An `enabled_tabs` line already in
  `/etc/44helper/44helper.conf` is left alone and still ignored.

## 0.0.176 (2026-10-11)

- Cloudflare step 3 note and the Pi install "asl_dvs_dashboard" port warning
  said the Dashboard (8989) has no login. It does: the Dashboard and SysMon ask
  for the root password and share one login. Both notes now say so, and still
  say to put a Cloudflare Access policy in front, since a password alone is thin
  cover on the open internet.

## 0.0.175 (2026-10-08)

Config tab fixes from an audit of the whole tab.

- **Identity card: EchoLink `astnode`** may be any node in rpt.conf, public or
  private. A private astnode is a real setup (the preset already warns before
  removing one), but it made the ASL node number group show "differs".
- **Identity card: `;` in ini values.** MMDVM_Bridge, DVSwitch.ini, the gateway
  ini files, var.txt and 44helper.conf are now read without cutting a value at
  `;`, so a BrandMeister password like `ab;cd` reads whole and no longer shows a
  false "differs". Asterisk files still treat `;` as a comment.
- **Identity card: a malformed `phone.json`** (`networks` not a list) is skipped
  instead of breaking the card; any other scan error now shows a message on the
  card and goes to the log instead of failing the request.
- **Identity card: masking** only covers node numbers of 4 digits or more, so a
  short number in 44helper.conf no longer masks parts of labels such as
  `repeaterCall1`.
- **Identity card: Hide** could be undone by a Re-check reply that arrived after
  it, showing the values again. A reply that arrives after Hide is now dropped.
- **Restore writes:** the temp file is created 0600 from the start (it was briefly
  0644, so restoring `phone.json` left a readable copy for a moment), a stale temp
  file is replaced, and the temp file is removed if a write fails.
- **Retake Restore point** says so when keeping the old Restore point as a save
  point takes you over the 10 save point limit.
- **View diff** passes the file name through data attributes, so a file name
  with a quote no longer breaks the button.
- Wording: the Restart card says "Config files changed" (it also follows a preset
  or Standard configuration change, not only a restore); the "nothing installed"
  message and the Save/Retake confirmations mention Phone.
- Tested: a test for each fix (EchoLink on a private node and on an unknown
  node, `;` in an ini and in an Asterisk file, bad `phone.json`, a scan error,
  short-number masking, temp file mode, stale and failed temp files, Retake over
  the limit). Headless Chromium: the Hide race and the quoted file name both fail
  on 0.0.174 and pass on 0.0.175. The 0.0.174 suites pass again: restore points
  with Phone, the identity scan, the card at 390 and 1280 px, Reveal and Hide, and
  the lockout. No value in the log.

## 0.0.174 (2026-10-08)

Config tab: an **Identity** card, and the Phone tab's accounts in restore points.

- **Phone in restore points.** Phone is a system of its own in restore points and
  save points: `/etc/asl_dvs/phone.json` and, when they exist,
  `dvs_phone_extensions.conf`, `dvs_phone_pjsip.conf`, `dvs_phone_iax.conf`,
  `dvs_phone_iax_reg.conf` and `pjsip.conf` in `/etc/asterisk`. It counts as
  installed once `phone.json` exists, so a phone set up later is added by the
  next Save Restore point without changing what is already saved. Restoring
  Phone writes the accounts back; the phone nodes in `rpt.conf` and
  `extensions.conf` stay as they are now (restores always keep the Phone tab's
  blocks), and the output says to press Apply on the dashboard's Phone tab to
  rebuild them. The dashboard reads `phone.json` fresh, so it needs no restart.
- **Banner** when a system is installed but not in the Restore point, for
  example "Phone was set up after the Restore point. Press Save Restore point to
  add it". Covers DVSwitch and USRP2M17 added later too.
- **Identity card**, after Travel Node preset. It lists every callsign, ID and
  password in the config files, grouped by which copies must hold the same
  value, masked as `••••••`:
  - **Same everywhere:** callsign (44helper.conf, rpt.conf ID recordings,
    MMDVM_Bridge, var.txt, ircddbgateway, YSF, P25, NXDN and M17 gateways,
    EchoLink); ASL node number (every reference must be one of rpt.conf's public
    nodes, else "not a public node"); DMR ID (first 7 digits).
  - **Must match:** DMR ID + suffix (MMDVM_Bridge Id and Analog_Bridge
    repeaterID); the AMI secret (manager.conf user and the allmon3.ini `pass`
    that logs in as that user); the ASL node password (savenode.conf and the
    `register =>` line for the same node); the BrandMeister password
    (DVSwitch.ini STFU and var.txt).
  - **Stands alone:** EchoLink password and node number, IAX client secrets
    (`allstar-public` skipped), DMR network password, TGIF password, ircDDB and
    remote-control passwords, APRS passwords, NXDN Id, STFU talker alias.
  - **Phone accounts:** each phone.json account, with its copies in
    `dvs_phone_pjsip.conf` / `dvs_phone_iax.conf` under it. A mismatch means a
    generated file was edited by hand; the next Phone-tab Apply overwrites it.
  Each group has one chip (matches, differs, some copies empty, not set). When a
  group differs, letters A, B beside the values show which copies agree, so the
  odd one out is plain without revealing anything. Phone nodes are never checked
  for an ID; an ID recording that is a sound file is listed, not compared.
- **Reveal** asks for the root password (same check and lockout as the terminal)
  and then shows every value as written in its file, passwords included, until
  Hide or a page reload. Re-check keeps them shown. Hide ends the grant on the
  server; log out ends it too. The log records only "identity values revealed
  to <address>" or a wrong password, never a value.
- New `GET /api/config/identity` (always masked, public node numbers too),
  `POST /api/config/identity_reveal` and `POST /api/config/identity_hide`.
  Reveal replies are sent with `Cache-Control: no-store`.
- Read only for now, built for editing later: one field table
  (`_CFGR_ID_FIELDS`) with a row per file, section and key, so a password is
  known by where it is, not by its key name; each field has a `parse` and a
  `render` for how its file writes the value (`CALL D` for M17, `CALL-L` for
  EchoLink, `|iCALL/R` for ID recordings); each card row carries `data-fid` and
  an empty action cell for an Edit button.
- `_CFGR_IDENTITY_KEYS` (what the Travel Node preset leaves out) is unchanged.
- Key names come from the files SysMon and the dashboards already read. Keys
  only some installs have (ircddbUsername, dplusLogin, ircddbPassword, APRS
  passwords, NXDN Id, YSF Id) are listed only when present.
- Tested in a scratch container with the config files at their real paths:
  - Phone: save before and after setup, Phone-only restore (rpt.conf untouched),
    ASL3 restore (live phone block kept), save points and automatic copies
    include Phone.
  - Scan: every form reads and writes back unchanged; a node where every group
    matches and one where seven groups differ on purpose; nothing in the masked
    response.
  - Headless Chromium at 390 and 1280 px: banner, card, no page errors, no
    sideways scroll, no test value in the masked card; Reveal with a wrong and
    the right password, Enter, Re-check, Hide, reload.
  - HTTP: five wrong passwords then 429; nothing revealed after log out; no
    value in the log.

## 0.0.170 (2026-10-07)

- Services tab: the rows did not line up. Each row ran the label, the "(source)"
  text and the flags together on one line, so "(systemd)" started wherever the
  label ended (87 to 167 px in the test data on a tablet). Each row is now four
  columns, the dot, the label, the source and the flags (MASKED, "[should stay
  private]"), the same on every row. On a phone the flags drop under the label.
- Ports tab, phone width: the table was wider than its card (555 px in a 358 px
  card) and spilled out. It now scrolls sideways inside the card, as the Config
  tab's tables do since 0.0.169.
- Checked in headless Chromium at 390, 800 and 1280 px with live-looking data on
  Overview, Services and Ports. The Overview "Installed software" rows and cards
  were already aligned.

## 0.0.169 (2026-10-07)

- Config tab, phone width: the Standard configuration and Digital-mode gateways
  tables were wider than their cards (390 and 428 px in a 318 px card at 390 px
  wide) and spilled out. Tables now scroll sideways inside their card. Tablet and
  desktop widths were already fine; checked at 390, 800, 980 and 1280 px with
  live-looking data.

## 0.0.168 (2026-10-07)

- Reinstall tools and reboot: fixes found by reading every tool's own `--install`
  and `--uninstall` and testing the job against fake tools that copy and link
  themselves the way the real ones do.
  - **No more `--uninstall`.** Each tool is now installed over the top. SysMon's
    `--uninstall` puts the HDMI/video driver and GPU memory options in
    `config.txt` back (the reboot would have applied that), and wifimon's removes
    its WiFi power-save and roaming files. Installing over keeps all of that.
    After a good install, the old versioned file the Dashboard and SysMon leave
    in their install folder is removed so old versions do not pile up.
  - **Reinstalling the installed copy** (when the installed file is the newest on
    the node) now installs from the saved copy. The Dashboard and SysMon installs
    copy themselves into place, so installing from the installed file itself
    failed with a same-file error and rolled back.
  - **instmon:** its `--install` restarts it two seconds later, so the health
    check waits six seconds first and cannot pass against the old instmon.
- Tested: 12 end-to-end checks with real file operations (install order, no
  uninstall, newest versions, old versioned files removed, installed-copy
  source, failed install rolled back with the link pointing at a working file),
  plus the earlier suites and the browser test.

## 0.0.167 (2026-10-07)

- Config tab: new last card **Finish: reinstall the tools and reboot**. After any
  Config change that worked (Restore, preset apply, Standard configuration
  Apply or Undo, Gateways Enable or Undo) the card appears and stays, even after
  a page reload, until the reboot or a Dismiss. One button, **Reinstall tools and
  reboot**, first shows what it will do and asks to confirm.
- What the button does, as one detached system job (`asl-dvs-reinstall`, run with
  `systemd-run`, so it keeps going when 44helper itself is reinstalled):
  1. Picks the newest copy of each installed tool already on the node: the
     highest version among the library file and the installed file, same build
     (Pi02w or full) as what is installed. Nothing is downloaded.
  2. **instmon first**, then Dashboard, SysMon and wifimon, and 44helper last.
     The Watchdog is never touched. Tools that are not installed are left alone.
  3. Each tool: its installed file is saved first, the tool is uninstalled and the
     new copy installed with its own `--install` (instmon is installed over itself,
     with a 90-second rollback timer). If the new copy does not start, the saved
     copy is put back.
  4. Waits for the services to settle (at least 20 seconds, up to 3 minutes).
  5. Reboots by itself only if instmon, the Dashboard and Asterisk are healthy.
     Otherwise it does not reboot, says which one is not healthy, and keeps the
     card so you can read the log.
- The card shows each step's result and the log tail, and keeps polling through
  the helper restart and the reboot. After the node is back it says Done.
- Identity is untouched: each tool's own `--install` keeps `/etc/asl_dvs/asl_dvs.conf`
  and nothing identity-related is passed or logged. Files in
  `/etc/asl_dvs/instmon_library/config_restore/` stay root-only.
- New actions `reinstall_preview`, `reinstall_start`, `reinstall_dismiss` and a
  status route `/api/config/reinstall`.

## 0.0.166 (2026-10-07)

Stage 4 of the standard-configuration work: how a node differs from stock, and the standard values.

- **Standard configuration card** on the Config tab. It lists only what differs from the stock ASL3 and DVSwitch files, with the stock value beside it and an **Apply** and **Undo** per setting. Nothing changes by itself.
  - **Apply** shows the change first (a diff), saves the current files as an automatic copy, then writes only that value, keeping the line's spacing and trailing comment. Services are not restarted until you press Restart.
  - **Undo** puts back the exact original line (or removes a line that Apply added) and gives back the identical file. A value you changed since is left alone and reported.
  - The dashboard's Phone-tab blocks are never touched. Identity (callsigns, IDs, passwords) and the node's radio tuning are never listed.
- **Bridge nodes.** Each private node with a USRP channel (the DVSwitch and M17 bridges) gets a "standard USRP values" setting: the upstream USRP2M17 values `duplex 0`, `hangtime 0`, `althangtime 0`, `holdofftelem 1`, `telemdefault 0`, `telemdynamic 0`, `linktolink no`, `nounkeyct 1`, `tx_timeout 170000`. A bridge node should not inherit a radio's hang time, telemetry or courtesy tones. The values go into the node's own stanza, not the template, so they work on a fresh node whose template is still stock.
- **Presets** now give the bridge nodes they apply the same standard values (the preview says which nodes got them). Private nodes that are not USRP channels are left as they are.
- **Template items (stock for a new build; your own value is fine):** `[node-main]` `duplex` 2, `hangtime` 2000, `althangtime` 4000, `telemdefault` 2, and the `713` / `714` status commands in `[functions-main]`.
- **Optional efficiency:**
  - **Debug logging off:** `Debug=0` in the five MMDVM_Bridge networks and `logLevel = 2` in Analog_Bridge. A new build keeps debug on; turn it off when the node is stable to save SD-card writes. (`[Log] DisplayLevel` is already 1 in stock, so it is not touched.)
  - **Unload chan_usbradio:** refused when any node uses the USB Radio channel, when `chan_simpleusb` is not loaded, and left alone when it is a `require` line.
- **Shown only, never applied:** the IAX port (`bindport`), `chan_usrp` (wiring), `savenode` `ENABLE` and the YSF inactivity timeout (your choices).
- **Fix:** setting a key that had an empty value (`linktolink =`) no longer produces `linktolink =no`.

## 0.0.165 (2026-10-07)

Stage 3 of the standard-configuration work: what is actually reachable.

- **Config tab, Port check: "Check what is listening now".** Reads the live listening ports (`ss`) and the firewalld zones on demand, so the tab does not run them on every refresh. It shows:
  - Which listeners are reachable from the network: the port, the process, whether it listens on every interface or one address, and whether the firewall lets it in and through which rule (an exact port, a service, or a range). Ports that listen on this node only (127.0.0.1) and ports the firewall blocks are only counted.
  - **Command ports** (UDP 6073 YSFGateway, 6074 P25Gateway, 6075 NXDNGateway, 54321 ircDDBGateway): a red finding when one is bound to every interface and the firewall allows it, or there is no firewall data. They are only used from the node itself. A blocked one is shown with a note.
  - **Broad firewall ranges:** an amber finding for a port that is reachable only because the firewall opens a range of 100 or more ports (for example `10000-20000/udp` reaching USRP2M17 on 17010 and MMDVM_Bridge on 14021). Asterisk's own ports in the range are expected and not flagged.
  - **Configured but not listening:** a program whose config file names a UDP port that nothing listens on (for example P25Gateway when `p25gateway` is not running).
  - It says so plainly when firewalld is not running (no verdicts) or `ss` is missing.
- **Ports tab and Services tab:** the four gateway command ports are now known entries, flagged "risky if public" and "never needs forwarding", so the Ports tab can mark one over-exposed when the tunnel zone opens it. They are listed on the Services tab with the same names so the Ports tab can see they are running.

## 0.0.164 (2026-10-07)

Stage 2 of the standard-configuration work: the digital-mode gateways.

- **Gateways at boot.** On node 652702 `p25gateway` and `nxdngateway` were installed but disabled (their unit preset says enabled), so P25 and NXDN only ran after their dashboard page had been opened. `ircddbgatewayd`, `ysfgateway` and `stfu` were already enabled.
  - New DVSwitch tab install step "Enable the digital-mode gateways at boot" (step 6 on Bookworm, step 8 on Trixie): enables and starts `ircddbgatewayd`, `ysfgateway`, `p25gateway`, `nxdngateway` and `stfu` when it exists. It fails naming any of the four that are not installed as services. Later steps move down one (the save step is now 12 on Bookworm and 14 on Trixie).
  - New **Digital-mode gateways** card on the Config tab for nodes that are already installed: a table of each service (installed, starts at boot, running) with "Enable and start at boot" and "Undo". Undo disables only the gateways this card enabled. No config file is changed.
  - The dashboard still starts a gateway when its page is opened and restarts it when you leave.
- **Gateway files in the saved set** (DVSwitch group, whole files kept only on the node, never in presets, and not reported as missing when absent): `/opt/YSFGateway/YSFGateway.ini`, `/opt/P25Gateway/P25Gateway.ini`, `/opt/NXDNGateway/NXDNGateway.ini`.
- **Gateway pairing checks** in the Port check card (warn only; nothing is changed):
  - Each gateway's ports must mirror MMDVM_Bridge's: System Fusion (YSFGateway), P25 (P25Gateway), NXDN (NXDNGateway) and D-Star (ircDDBGateway). A network that is disabled in `MMDVM_Bridge.ini`, or a file that is missing, is skipped.
  - `DVSwitch.ini` `RemotePort` must match each gateway's command port (P25, NXDN, YSF when it has a `[Remote Commands]` section, and D-Star).
  - The P25, NXDN and YSF gateways' listening ports join the port-clash check.

## 0.0.163 (2026-10-07)

Stage 1 of the standard-configuration work: fixes a flaw in 0.0.162 found on node 652702, where Analog_Bridge was listening on the STFU ports (36100) and not the DMR ones (31100).

- **The digital-mode ports are not wiring.** The dashboard switches modes with `dvswitch.sh mode <MODE>`, which rewrites `ambeMode` and the `[AMBE_AUDIO]` ports in `Analog_Bridge.ini`. In 0.0.162 a preset saved and applied those ports, so applying one forced the saved mode's ports onto a node in another mode and broke its audio path until the next mode switch.
  - Presets now carry only the Analog_Bridge `[USRP]` ports (the link to Asterisk). `[AMBE_AUDIO]` and the `DVSwitch.ini` `[DMR]` ports (a stock value) are no longer in presets.
  - A preset saved by 0.0.162 still loads: the mode ports and anything not on the wiring list are ignored, and the apply preview says what was left out.
- **Pairing check is mode-aware.** It compared Analog_Bridge `[AMBE_AUDIO]` with `DVSwitch.ini` `[DMR]` only, so on a node in any other mode the Config tab showed a false "not mirrored" warning. It now passes when `[AMBE_AUDIO]` mirrors **any** mode section in `DVSwitch.ini` and shows which one ("paired on the STFU mode"). It warns only when it mirrors none.
- **Restoring `Analog_Bridge.ini` switches the mode.** The confirm box says so when DVSwitch is ticked, and the result names the saved mode and ports and reminds you to restart DVSwitch.

## 0.0.162 (2026-10-07)

From the audit of the presets against the real ASL3, DVSwitch and M17 configs of node 652702.

- **Fixes (presets):**
  - `#tryinclude` / `#include` lines after a private stanza were captured into the preset and deleted from the node it was applied to. Lines starting with `#` are now never captured and never removed.
  - `.ini` ports: applying a preset rewrote each port line even when the value was right, losing spacing and the comment after it. Now only the number changes, and only when it differs.
  - `require = chan_usrp.so` was not recognised, so a second `load`/`noload` line was added. `require` (and `preload`) now count as loaded and are never changed; when a preset wants `noload` the preview warns instead.
- **Presets carry DVSwitch ports:** Analog_Bridge.ini `[USRP]` and `[AMBE_AUDIO]` `txPort`/`rxPort`, and DVSwitch.ini `[DMR]` `txPort`/`rxPort`. `MMDVM_Bridge.ini` stays out (its ports pair with gateway configs). More identity keys are blocked: `bmpassword`, `userid`, `talkeralias`, `fallbackid`, `nxdnfallbackid`.
- **Allmon3 follows a preset:** sections for new private nodes are added to `allmon3.ini` with `host`/`user`/`pass` copied from the node's own public section; sections for removed private nodes are removed.
- **Preview warnings** (shown first, and again in the confirm box):
  - EchoLink: a preset that removes the private node in `echolink.conf` `astnode` while `chan_echolink` is loaded.
  - AMBE pairing: Analog_Bridge `[AMBE_AUDIO]` and DVSwitch.ini `[DMR]` no longer mirrored.
  - Port clashes the change would cause.
- **Port check card** on the Config tab: UDP ports that more than one program listens on, across `rpt.conf` USRP channels, Analog_Bridge.ini, DVSwitch.ini, MMDVM_Bridge.ini (enabled networks), USRP2M17.ini and ircddbgateway. A sender pointing at a listener is a pair, not a clash. It finds the 32010 clash between MMDVM_Bridge `[P25 Network]` and USRP2M17 (fixed in Dashboard Pi02w 9.3.71.11). It also shows when the DMR link between Analog_Bridge and MMDVM_Bridge is not paired.
- **Restores keep the Phone tab's blocks:** the dashboard's marked Phone-tab blocks in a restored file are replaced by the ones on the node now, so phone networks set up since are not undone. The `dvs_phone_*.conf` files and `phone.json` are never saved or restored.
- **More files saved** (whole files, kept only on the node, never in presets; not listed as missing when absent):
  - ASL3: `echolink.conf`, `rpt_http_registrations.conf`, `savenode.conf`, `simpleusb.conf`, `custom/extensions.conf`, `custom/echolink.conf`, `custom/iax.conf`, `custom/iax/iaxrpt-users.conf`, `custom/iax/iaxclient-users.conf`, `custom/simpleusb.conf`, `custom/simpleusb/*.conf`.
  - DVSwitch: `/opt/Analog_Bridge/dvsm.macro`, `/var/lib/dvswitch/dvs/var.txt`, `/etc/ircddbgateway`.
- **Restore reminders:** restart the dashboard if it shows Asterisk unreachable after `manager.conf` is restored; press Restart ASL3 after `simpleusb.conf` is restored.
- **Install tabs:** "Save original configs as Restore point" is now also step 16 on the ASL3 tab and the last step on the DVSwitch tab (11 Bookworm, 13 Trixie).

## 0.0.161 (2026-10-07)

- Config tab, applying a preset: each node keeps its own ID. Before, a private node stanza from the preset replaced the node's own, so its `idrecording` was lost and the `[node-main]` template's ID (stock ASL3: someone else's callsign) went on the air.
  - A private node that is already on the node keeps that node's own identity lines (`idrecording` and the other blocked keys).
  - A private node that is new on the node gets the `idrecording` of the node's own public stanza.
  - The preview and the result list which ID lines were kept or copied.
- Config tab, applying a preset: the `[nodes]` lines now use this node's IAX port (`bindport` in `[general]` of `iax.conf`, 4569 when not set). Before, the port of the node the preset was saved on (for example `:4579`) was carried over and the private nodes could not link.

## 0.0.160 (2026-10-07)

- New **Config** tab (after System Optimization). Everything is kept in `/etc/asl_dvs/instmon_library/config_restore/` (folders 0700, files 0600).
  - **Restore point:** the original config files of every installed system: ASL3 (`rpt.conf`, `iax.conf`, `extensions.conf`, `modules.conf`, `manager.conf`, `allmon3.ini`), DVSwitch (`MMDVM_Bridge.ini`, `DVSwitch.ini`, `Analog_Bridge.ini`) and USRP2M17 (`USRP2M17.ini`, `/etc/sudoers.d/usrp2m17`, plus the three Asterisk files it edits). Each system is kept apart. Saving again only adds systems installed since; saved files are never overwritten. Nothing is saved automatically; a banner shows until a Restore point exists.
  - **Before saving:** the save asks whether more of ASL3 / DVSwitch / USRP2M17 will be installed, and to wait until after the last install. Not all three are needed.
  - **Retake Restore point:** type `RETAKE` to confirm. The old Restore point is kept as the save point `restore_replaced_<date>`.
  - **Status:** for each system, whether it is installed, when it was saved, and which files have changed since, with a View diff for each.
  - **Save points:** a name and a button save the current files of every installed system. At most 10; the oldest automatic copies are dropped first.
  - **Restore:** pick Restore, a preset, a save point or an automatic copy, tick the systems, and restore. The current files are saved first as an automatic copy, so every restore can be undone. Files go back with their owner and mode; the sudoers file is checked with `visudo -c` first. Only paths on the fixed file list are ever written.
  - **Restart services:** after a restore or preset, a button per system restarts its services (asterisk, allmon3 / mmdvm_bridge, analog_bridge, md380-emu / usrp2m17, asterisk). Nothing restarts on its own.
  - **Travel Node preset:** wiring only, never callsigns, IDs or passwords. Save it on the travel node (Preview shows exactly what goes in). It holds the private nodes (1000-1999) in `rpt.conf` with their function stanzas and `[nodes]` lines, their `exten =>` lines, `chan_usrp.so` load/noload, and the `USRP2M17.ini` ports. Lines with identity keys or the public node number are left out, and so are comments.
  - **Applying a preset:** a preview of every changed line first; private nodes not in the preset are removed. The node's own public stanza and everything else in the files stay. The Phone-tab nodes the dashboard manages (its marked block in `rpt.conf`) are never captured or touched.
- M17 tab: new step 9 "Save original configs as Restore point" (the same save as on the Config tab). Sudoers and the Cockpit steps move to 10-12. ASL3 and DVSwitch get the same step in a later version.

## 0.0.159 (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- `APP_STAGE` (shown in the install message, the startup log, the API and the page footer) now holds only the current version's one-line summary; the history it carried moved here.

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog.


## Earlier history

Carried over unchanged from the comments of the files below.

### asl_dvs_m17_44helper_v0_0_159_20261006.py (header comments)

```text
ASL-DVS-M17 44 Helper  —  asl_dvs_m17_44helper_v0.0.159.py
Build: common (all nodes, including Pi Zero 2 W)

STAGE:      Response to an external audit (not one of the original 8
            stages, and not a self-initiated fact-check pass like the
            v0.0.9 one — this is a response to a third-party review
            of the tunnel-setup logic).
STATUS:     Clean delivery copy — comments stripped (see the reference
            copy for full annotations and the changelog). Still
            pre-release.
```

### asl_dvs_m17_44helper_v0_0_159_20261006.py (version history from APP_STAGE)

#### v0.0.158

v0.0.158: --uninstall no longer stops part-way if a compiled copy or the launcher is already gone (removed by another uninstall at the same moment).

#### v0.0.157

v0.0.157: Starts through the shared launcher. 44helper.service now runs /usr/bin/python3 /usr/local/bin/asl_dvs_launch.py /opt/44helper/asl_dvs_m17_44helper.py. Run directly, Python compiles this 1.1 MB file on every start and keeps that memory (about 48 MB); the launcher imports it instead, so Python saves the compiled copy in /opt/44helper/__pycache__ and reuses it on later starts (about 26 MB, twice as fast to start) and recompiles by itself after an update. --install writes the launcher (same file the Pi Zero 2 W sysmon/dashboard, instmon, wifimon and install_asl_dvs v6.5 write); --uninstall removes 44helper's compiled copy and the launcher once no unit uses it. --install now restarts 44helper.service instead of 'enable --now', which did nothing to an already-running 44helper, so a re-install over a running copy kept the old version going until the next restart.

#### v0.0.156

v0.0.156: Quiet mode also pauses the post-boot service check from asl_dvs_watchdog v2.7+ (asl_dvs_bootcheck.timer while it is waiting, asl_dvs_bootcheck.service while it runs), so a package job started in the first minutes after boot can't have Asterisk or the bridges restarted under it. The check is restarted afterwards without waiting for it to finish.

#### v0.0.155

v0.0.155: SVXLink USRP fork audit. USRP fork is now the default Script option on the SVXLink tab. Fixed: every USRP step was refused as 'Unknown distro: usrp'; the build put the config in /usr/local/etc/svxlink/svxlink (SYSCONF_INSTALL_DIR is now /usr/local/etc -- the build adds /svxlink); new manual card switches UsrpLogic on (LOGICS + [LinkToUsrp]) and points DV_USER_INFOFILE at the /usr/local copy; make -j limited by free memory (Pi Zero 2W); clone --depth 1; preflight reports a missing package correctly; svxlink user gets /var/lib/svxlink; optional purge removes everything in the build's install_manifest.txt. Multi-line manual cards on this tab are now editable text boxes.

#### v0.0.154

v0.0.154: Package installs no longer cut off by time limits. Pi Install's firewalld and WireGuard/systemd-resolved prerequisites (was a 300 s cap) and System Optimization's dphys-swapfile / man-db remove + reinstall (was 120 s, inside the web request) now run apt as their own systemd unit with no time limit, noninteractive with confold, behind the package-health gate; the System Optimization ones are background jobs the page polls. Update tab package changes without Quiet mode now also run as their own unit, so a 44helper restart no longer stops them. Install scripts (`| bash`, install*.sh, `bash ./script`) are never cut off, since they can run apt inside. Router LuCI install: 15 min instead of 90 s, SSH keepalives, and opkg ignores a dropped session.

#### v0.0.153

v0.0.153: Terminal on/off from the page, Stage 3 of 3 -- verification + changelog for v0.0.151-152, no code changes. py_compile; node --check on the ASSEMBLED _JS global. Live server: Enable refused without login (401), without the CSRF header (403), through Cloudflare (403) and with a wrong password; 5 wrong passwords lock it (429); a good one writes the file owned by root at 0644 with who/where/when; 44helper not running as root -> plain refusal. Disable works with no password and even through a tunnel, is harmless when already off, and an open terminal gets 'switched_off' and leaves no process behind. jsdom page + strict `ws` client against the live server: off -> Enable on all three terminal cards and nothing on other cards; wrong password shown; after Enable all three flip to Open + Disable at once; a terminal opened and then Disable pressed -> the confirm mentions the open terminal, the window says 'closed because the terminal was switched off', all cards flip back to Enable. Earlier terminal and WebSocket checks (v0.0.150) re-run clean.

#### v0.0.152

v0.0.152: Terminal on/off from the page, Stage 2 of 3 -- the buttons, on every terminal card (asl-menu, M17 installer, amp-server first run). Off: 'Terminal: off' plus an Enable terminal button, which opens the same root-password box the terminal uses; on success every terminal card updates at once. On: Open in terminal plus Disable terminal side by side; Disable asks 'Are you sure?' (and says an open terminal will be stopped) but no password. Not on the LAN, or 44helper not running as root: the grey line with the reason only, no Enable button. An open terminal that gets switched off shows 'closed because the terminal was switched off'.

#### v0.0.151

v0.0.151: Terminal on/off from the page, Stage 1 of 3 -- node side. Replaces v0.0.147's 'switched on only from a shell on the node' rule (decided with the user: opening a terminal already asks for the root password every time, and anyone on the LAN with that password could SSH in anyway); the shell method (sudo touch / sudo rm /etc/44helper/terminal.enable) still works. New POST /api/term/enable: login + CSRF header like every POST, LAN only (same refusal of Cloudflare/proxy headers and non-local addresses as the terminal itself), root password with the shared 5-try lockout; writes the enable file atomically, owned by root, mode 0644, containing who switched it on, from where and when. Refused with a plain message if 44helper is not running as root. New POST /api/term/disable: login + CSRF, no password, works from any address (it only removes access); deletes the file. An open terminal now checks the switch every second and ends at once (command stopped, 'switched off' shown) when it goes off. Both actions go to the Actions Log with the address. /api/term/status adds can_enable.

#### v0.0.150

v0.0.150: In-browser terminal (Part 2), Stage 4 of 4 -- verification + changelog for v0.0.147-149, no code changes. py_compile; node --check on the ASSEMBLED _JS global. WebSocket: RFC 6455 example accept key; reader tested fed 7 bytes at a time (text, 25 KB binary, ping, fragmented message) and refusing unmasked (1002), stray continuation (1002), over 64 KB (1009) and oversized ping (1002). Gate: off by default with the switch-on hint; world-writable enable file refused; Cloudflare header, 44Net and public addresses refused, LAN / loopback / IPv4-mapped LAN allowed; tickets single-use, login-bound and expiring; /api/term/open refuses no-CSRF, off-list ids, wrong password, tunnel traffic, and locks out after 5 bad passwords. Live server, raw socket: wrong Origin 403; real upgrade 'HTTP/1.1 101' with the correct accept key; an interactive prompt answered through a real pty, resize seen by `stty size`, `tty` = /dev/pts, exit code returned; reused ticket 403; a second terminal 409; closing from the page, 10-idle-minutes (shortened for the test) and logout each end the session AND leave no process behind; Actions Log shows opened/closed with reason and never keystrokes. jsdom page + the strict `ws` client library against the live server: the button appears only on the allow-listed card, once; wrong password message; typed input reaches the command and output comes back; resize applied; 'finished (exit code 7)' shown; switched off -> grey hint instead of a button. /static assets: 401 without login, 200 with the checksum matching, unknown names 404. CSP carries connect-src for this host and drops it for a malformed Host. BENCH-ONLY: real xterm.js drawing in a phone/desktop browser (jsdom has no canvas), asl-menu / the M17 installer / amp-server in the terminal on 652702/652703, and that Cloudflare really adds Cf-Connecting-IP on this node's tunnel. Switch on with: sudo touch /etc/44helper/terminal.enable (switch off: sudo rm it).

#### v0.0.149

v0.0.149: In-browser terminal (Part 2), Stage 3 of 4 -- the page. Each allow-listed by-hand step card (ASL3 asl-menu, M17 installer, Ampersand amp-server first run) gets an OPTIONAL 'Open in terminal' button next to its Copy button; the card and its copy/SSH instructions are unchanged, so the step still works by hand. When the terminal is switched off or the page is not on the LAN, the card shows one small grey line saying why (and the command to switch it on) instead of a button. Buttons are added by one shared watcher on the page (no changes to the six tabs' cloned card renderers). Clicking asks for the root password, then opens a full-screen terminal window (xterm.js 6.0.0 + addon-fit 0.11.0, MIT licence, embedded gzip+base64 -- about 165 KB of this file -- and served only after login from /static/*, loaded the first time a terminal opens, so normal page loads are not slowed). The window shows the command, fits itself to the screen (and tells the node the new size), and says why it ended (finished + exit code, 10 idle minutes, logged out, closed). Close button ends the command on the node.

#### v0.0.148

v0.0.148: In-browser terminal (Part 2), Stage 2 of 4 -- the terminal session on the node. New WebSocket route /api/term/ws?ticket=... (session cookie required like every GET; the gate from v0.0.147 is checked AGAIN here, plus the page's Origin must match its Host -- the WebSocket stand-in for the CSRF header a browser cannot send). The single-use ticket picks the allow-listed command; the command runs in a real terminal (os.openpty + setsid -c, so full-screen menus like asl-menu work and Ctrl-C reaches them) via bash -c with the card's exact text. One session at a time (claimed atomically; a second gets 'already open'). Closes and kills the whole process group (SIGHUP, then SIGKILL after 3 s) on: the command ending (exit code shown), 10 idle minutes with no keystrokes, the login ending (Logout / Log out all devices), the page closing it, or the connection dropping. Window-size messages resize the terminal. Actions Log gets 'terminal opened' / 'terminal closed' with command, address, duration and reason -- never what was typed. CSP now names this page's own ws:// and wss:// address in connect-src (older Safari does not count WebSocket as 'self').

#### v0.0.147

v0.0.147: In-browser terminal (Part 2), Stage 1 of 4 -- WebSocket basics and the safety gate, no terminal yet. Stdlib-only WebSocket (RFC 6455) pieces: handshake accept-key, frame builder, and an incremental reader that insists on masked client frames, handles fragmented messages and ping/pong/close, and refuses anything over 64 KB (close 1009) or malformed (close 1002). Safety gate, all server-side: (1) OFF unless the file /etc/44helper/terminal.enable exists, owned by root and not writable by others -- created with a shell command on the node; nothing on the web page can create it; (2) LAN only -- refused for any request carrying proxy/tunnel headers (Cloudflare's Cf-Connecting-IP / Cf-Ray, X-Forwarded-For, Forwarded, X-Real-IP, Via; tunnel traffic otherwise looks like it comes from the Pi itself) and for any address that is not loopback, private or link-local (44Net is public, so a tunnel peer is refused); (3) allow-list only -- three commands, each taken from its own step card so the button runs exactly what the card shows: asl-menu (ASL3), the USRP2M17 installer (M17), amp-server first run (Ampersand); (4) root password re-entered to open, using the login lockout counter; success gives a single-use ticket valid 60 s and tied to this login. New routes: GET /api/term/status, POST /api/term/open (session + CSRF gated like every POST).

#### v0.0.146

v0.0.146: Live updates (SSE), Stage 4 of 4 -- verification + changelog for v0.0.143-145, no code changes. py_compile; node --check on the ASSEMBLED _JS global. Against a REAL in-process server: no login -> 401; with login -> 200 text/event-stream carrying the usual security headers; a real shell job's output arrives line by line (~0.15 s after each echo), the finished job is resent in full, and the output rebuilt from the events matches the server byte for byte; 4 streams accepted, the 5th gets 503; revoking the login sends 'bye' and closes it; Overview/quiet pushed once on connect, NOT re-sent while unchanged, pushed again after a change, and the watcher stops when the last stream closes. Output past the 64 KB cap (300 random-length appends) rebuilds identically on the page side. Node run of the page code against the live server (real stream, no mocks on the server): pollers served from the copy with zero requests, a finished job read from the node after a POST, unknown jobs read from the node, logout -> stream closed and polling back at 500 ms. jsdom: the real Repair-then-purge poller shows the running badge (elapsed from the server clock) and resolves on the pushed result with no network calls; pushed Overview renders at once; after a POST the node is asked and its answer kept. BENCH-ONLY: the stream through the Cloudflare tunnel (proxies can hold streamed data back), and several browsers on a Pi Zero 2W.

#### v0.0.145

v0.0.145: Live updates (SSE), Stage 3 of 4 -- Overview and quiet mode. A watcher thread runs ONLY while at least one live stream is open: it re-checks Overview every 5 s and quiet mode every 10 s (the same rates the page used to ask at) and pushes 'overview' / 'quiet' events only when something actually changed (Overview's checked_at time is left out of the comparison). The page renders a push straight away and answers its own 5 s / 10 s timers from the last push with no request; the Re-check button (?force=1) and anything right after one of the page's own POSTs still go to the node (that answer then becomes the page's new copy). Watcher stops itself when the last stream closes (start/stop decided under one lock, so a stream opening as the last one closes can't be left without it). The still-running badge already ticks from stream data since v0.0.144 (pollers read elapsed time from the live copy every 200 ms). Deliberately NOT moved to the stream: the masked-service check -- it is a POST that clears masks (an action), so it stays tied to an open tab on its 60 s timer rather than running in the background.

#### v0.0.144

v0.0.144: Live updates (SSE), Stage 2 of 4 -- step output uses the stream. New _JS_EVENTS (loaded right after _JS_AUTH): one EventSource per page on /api/events, started from _startApp; keeps a per-job copy (reset / append, trimmed with the same 64 KB rule and marker as the server) plus the server-clock offset for elapsed time. Routed, not rewritten: the 11 existing step pollers (Full/Split Tunnel, Router Install, ASL3, DVSwitch, SVXLink, M17, Ampersand, Cloudflare, Update, Repair-then-purge) keep their code; a fetch layer answers GET /api/action_status from the live copy with no network request, and jobPollMs() makes them tick every 200 ms while the stream is live (500/1000 ms as before when it is not) -- same result, lower risk than replacing 11 cloned loops. Safety rules: a job the stream hasn't sent, or a FINISHED job whose last update arrived before the page's most recent POST (so a re-run can never be read as the previous run's result), goes to the network exactly as before. Fallback: 401/503/'bye' close the stream and the page polls; it re-tries every 15 s and restarts on login. Nothing on screen changes except speed.

#### v0.0.143

v0.0.143: Live updates (SSE), Stage 1 of 4 -- server side only, nothing in the page uses it yet. New GET /api/events keeps one connection open per page and pushes step-job changes: on connect a full snapshot of every tracked job, then only what changed -- new output as an append (tracked by a new per-job out_seq character counter bumped in _job_append_output, so the 64 KB output cap's head-trimming can't desync it), a full resend when a job starts over or finishes (its final output is authoritative), status/result changes, and 'gone' for pruned jobs. Wake-up: _job_append_output and job finish notify a shared condition so output goes out within ~0.15s (bursts coalesced), with a 1s tick as a safety net for any other state change. Keep-alive comment every 15s; retry hint 5s. Login re-checked every loop -- Logout / Log out all devices sends a 'bye' event and closes the stream. At most 4 streams at once; a 5th gets 503 and the page keeps polling. Same session-cookie auth as every GET (behind _require_auth); no CSRF header needed because it only reads. Existing polling is unchanged.

#### v0.0.142

v0.0.142: SVXLink USRP audit fixes, Stage 4 of 4 -- verification + changelog for v0.0.139-141, no code changes. py_compile; node --check on the ASSEMBLED _JS global; every new/changed shell command checked with dash -n (the job engine runs shell=True, i.e. /bin/sh); the build step's switch check run against a scratch tree both ways (switch present -> continues, absent -> stops with exit 1); the 'USRP part built' check run both ways (no files -> NOT FOUND exit 1, file present -> FOUND + settings path); the purge's package step run both ways (unknown package -> skipped, installed package -> purge); install list numbered 1-11 with unique ids; purge list identical under all three options with every automatic step before every optional one; every step id resolves via _svx_lookup_step. BENCH-ONLY on 652702/652703: an actual fork build (that the fork's switch builds UsrpLogic, where its files land, and whether the fork installs its own svxlink.service copy), the svxlink user starting the hand-made unit.

#### v0.0.141

v0.0.141: SVXLink USRP audit fixes, Stage 3 of 4 -- one purge for the SVXLink tab (standing rule, applied now that this tab is being worked on). New _svxlink_purge_steps_all() replaces the separate package and USRP-build purge lists; all three dropdown options (Bookworm, Trixie, USRP fork) show the same list: stop & disable both svxlink and svxlink-usrp, purge svxlink-server only if dpkg knows it (installed or settings-left -- skipped cleanly otherwise, so a USRP-only node no longer needs the apt path), autoremove, then the v0.0.122 clean-up steps, then optional steps not run automatically: apt config (/etc/svxlink, /var/spool/svxlink), USRP build files under /usr/local, the hand-made svxlink-usrp unit, the source folder, and Cockpit. Tab warning updated.

#### v0.0.140

v0.0.140: SVXLink USRP audit fixes, Stage 2 of 4 -- after-build steps. New step 5 'Check the USRP part was built' (read-only; fails loudly if no USRP files landed under /usr/local, shows where UsrpLogic.conf is -- /usr/local/etc/svxlink/svxlink.d/UsrpLogic.conf for this build, not the /etc path the audits quote -- and explains that SvxLink's send port must be Analog_Bridge's listen port and the reverse, all on 127.0.0.1). New step 6 'Create the svxlink user' as a Run button (idempotent; also pre-creates /var/log/svxlink and /var/spool/svxlink owned by that user, since the service runs as svxlink and could not write them otherwise) -- replaces the old type-it-yourself useradd note on the unit card. Clone step note now names f5vmr/svxlink_usrp as an alternative to run by hand (Bookworm-only, asks questions, so not runnable from here). Audit 3's sample UsrpLogic.conf values not copied (unverified). Install list is now 11 steps.

#### v0.0.139

v0.0.139: SVXLink USRP audit fixes, Stage 1 of 4 -- build step. (1) The build now runs from the fork's src/ folder (SvxLink's CMakeLists.txt lives there, not at the top of the download -- the old step would have failed at cmake). (2) Adds -DWITH_CONTRIB_USRP_LOGIC=ON, the switch that actually builds the USRP part (without it you get plain SvxLink). (3) Before cmake, the step checks the fork's own CMake files for that switch name and stops with a clear message if it is missing -- cmake would otherwise just warn and build without USRP. (4) -DCMAKE_BUILD_TYPE=Release. (5) libssl-dev added to build dependencies. Kept on purpose: /usr/local install prefix (audits used /usr and /etc, which would overwrite the apt package's files).

#### v0.0.138

v0.0.138: Overview tab now shows what is installed -- ASL3, DVSwitch, USRP2M17, SVXLink and Ampersand. New read-only _detect_installed_products() (one dpkg-query for all packages, one systemctl show for all units, plus key-file checks; cached 20s so the 5s Overview poll stays light) reports each one as Installed / Needs repair (half-installed package, or DVSwitch bundle with empty working parts) / Leftovers (removed but config, unit files or folders left) / Not installed, with version, running services and masked units. Shown in a new full-width 'Installed software' card with an Open-tab button per row. No mutations.

#### v0.0.137

v0.0.137: Audit fixes, Stage 5 of 5 -- verification + changelog for v0.0.133-136, no code changes. py_compile; node --check on the ASSEMBLED _JS global; recovery 2 run against a REAL dpkg (scratch --root/--admindir with dependency pairs split the way the old batches split them): the v0.0.132 command fails with 'dependency problems', the v0.0.133 command finishes and the audit is clean; keep-masked (re-mask, recorded 0600, never auto-unmasked, never blocks, allowlist + confirm, unkeep hands back to the automatic clear) plus a jsdom pass on its buttons; port move refuses 0, 70000, 8989, 9997, a listening port and non-digits without touching lighttpd.conf, accepts 8081; system jobs carry LogRateLimitIntervalSec=0; Custom package commands hit the masked gate, other Custom commands do not; step 1 plain states for unpacked / not-installed / config-files; login wording; plus every earlier suite re-run (the old 5-at-a-time batch and 'Session expired' assertions retired by design). Separate follow-up, not in this file: instmon's quiesce lock probe uses flock and cannot see apt's POSIX locks (audit item 2) -- needs its own instmon version.

#### v0.0.136

v0.0.136: Audit fixes, Stage 4 of 5 -- wording and tidy-up. (item 6) DVSwitch step 1 shows plain states: 'HALF-INSTALLED -- run Package recovery 2' for unpacked/half-configured/half-installed/trigger states, 'NOT installed' for not-installed, 'removed, settings left behind' for config-files. (item 7) Login screen says 'Logged out' with the real causes instead of 'Session expired' (sessions have not expired since v0.0.129); _helper_busy() (dead since v0.0.129) removed and _check_session's docstring corrected. Changelog corrections, history left as written: (item 8) v0.0.108's '/tmp is mounted noexec' describes that node's image, not a Debian 13 default (systemd's tmp.mount uses nosuid,nodev); (item 9) 'packages mask their units on remove, unmask on purge' holds for packages using the standard Debian systemd helper -- DVSwitch's own scripts may differ, and where analog-reflector's mask on 652700 came from is unconfirmed.

#### v0.0.135

v0.0.135: Audit fixes, Stage 3 of 5 -- (item 4) the 'move the DVSwitch dashboard' step now refuses before editing anything unless the port is 1-65535, not one of the node's own tool ports (_DV_RESERVED_PORTS: 22, 80, 443, 2222, 8080, 8989, 8990, 8991, 9090, 9997, 9999) and not already listening (ss -ltnH); (item 5) system jobs get -p LogRateLimitIntervalSec=0 so journald never drops a long job's output lines; (item 10) Custom-mode package commands on the install tabs now go through the masked-service gate too.

#### v0.0.134

v0.0.134: Audit fixes, Stage 2 of 5 -- keep a mask on purpose (audit item 3). Automatic clearing would undo a deliberate mask on a listed service (apache2, lighttpd, mosquitto, monit, netcheck...) every time a tab opened. Each auto-cleared row on the guard card now also has 'Put the mask back (on purpose)': guard action keep_masked (confirm + root + tab allowlist) runs systemctl mask --now and records the unit in CONFIG_DIR/44helper_guard_keep.json (0600). Kept units are never auto-unmasked and never block a step; the card lists them under 'Left masked on purpose' with a warning that installs needing them will fail, and a 'Stop keeping it masked' button (action unkeep) that hands the unit back to the automatic clear.

#### v0.0.133

v0.0.133: Audit fixes, Stage 1 of 5 -- package recovery 2 dependency order (audit item 1, HIGH). dpkg only resolves dependency order inside ONE --configure call; a package whose dependency is left for a later call fails (verified with a real dpkg run in a scratch admindir). The old 5-at-a-time alphabetical batches and one-at-a-time kernel pass split real pairs (libpython3.13 vs -stdlib, linux-headers-* vs linux-kbuild-*). Now: all ordinary half-installed packages in one low-priority call, then all kernel/firmware/initramfs ones in a second call, then --configure --pending and the audit. 'Repair, then purge' uses the same command, so it gets the fix too.

#### v0.0.132

v0.0.132: Stage 4 of 4 -- verification + changelog for v0.0.129-131, no code changes. py_compile; node --check on the ASSEMBLED _JS global; live ThreadingHTTPServer session tests (1-year cookie at login and on refresh, a session idle 10 days with nothing running still valid, /api/logout_all needs a session, ends every session, clears the store and sends exactly one clearing cookie, a helper restart keeps logins, a reboot (store gone) ends them, Logout unchanged); system-job engine against fake systemd-run/systemctl/journalctl (install-tab package step runs as 44helper-job-<key> at normal priority with no quiet mode, a second Run attaches instead of duplicating, non-package steps keep the in-process runner, a unit started before a simulated restart is re-adopted with its earlier output replayed and its real result recorded, unknown keys stay unknown, Update quiet jobs still pause/restore at low priority); jsdom for the help box (pkg_health -> recovery 2/3/1, generic failure -> apt-running check, masked -> guard card, a single box per step, removed on success, buttons switch to the Update tab and highlight the card, 'Back to DVSwitch step 6' returns and highlights the step); plus the v0.0.101-128 suites re-run (the v0.0.112 idle-expiry assertion retired by design). BENCH-ONLY: re-adoption across a real systemctl restart of 44helper mid-install, and the year-long cookie in a real browser.

#### v0.0.131

v0.0.131: Stage 3 of 4 -- 'What to do next' after a failed install step. New _JS_JOBHELP; the six install tabs' FinishStep functions open a help box under a failed INSTALL step's output (and remove it on success). The steps match the failure: refused for broken packages (gate pkg_health, or dpkg 'interrupted'/'unpacked'/'in a mess' text) -> recovery 2, 3, 1, then re-run; masked -> jump to the tab's red guard card; install failed -> is apt still running?, recovery 2, recovery 1, re-run; helper lost track (logout/restart, no result) -> same plus 'run step 1 to see how far it got'; DVSwitch web-server clash text -> pointer to the clash steps. Each repair line has a button that switches to the Update tab, loads it if needed, scrolls to the matching card and highlights it; a 'Back to <tab> step N (title)' button (dismissable) then sits at the top of the Update tab and returns to the failed step, highlighted. Nothing runs from these buttons -- the cards' own Run + confirm do.

#### v0.0.130

v0.0.130: Stage 2 of 4 -- package steps can no longer be cut off. The v0.0.106 quiet package-job runner is generalised into _unit_job_worker(quiet, low_priority): every package-changing step on the six install tabs (install, purge and Custom) now runs as its own transient systemd unit via _start_unit_job, not as a child of 44helper; Update-tab quiet jobs use the same engine. Unit names are derived from the job key (44helper-job-<key>): a second Run while it runs attaches instead of duplicating; after a 44helper restart _job_status() finds the unit (one cached systemctl list-units call) and _adopt_unit_job() re-attaches, replaying its journal output, following it to the end and recording the real result -- so the page reconnects instead of showing 'unknown' or a stuck 'Running...'. A leftover finished unit with the same name is stopped/reset before a new start. Quiet mode + low priority stay opt-in (Update tick box); install-tab jobs run at normal priority. Non-package steps keep the old in-process runner.

#### v0.0.129

v0.0.129: Stage 1 of 4 -- 44helper logins never time out (44helper only). _check_session accepts any known session with no expiry check (the stored time is last-use bookkeeping); _issue_session no longer prunes; _sessions_load restores every saved session. The cookie is now Max-Age 365 days (_SESSION_COOKIE_MAX_AGE) at login and on every refresh, so closing the browser doesn't log out. A session ends on Log out, the new 'Log out all devices' header link (POST /api/logout_all -- session + CSRF required, confirm in the UI, clears every session and the store, clears this browser's cookie), or a reboot (the store stays in /run -- logins deliberately do NOT survive a reboot). Password, lockout and CSRF unchanged.

#### v0.0.128

v0.0.128: Stage 5 of 5 -- verification + changelog for v0.0.124-127, no code changes. py_compile; node --check on the ASSEMBLED _JS global; Fix-broken command order checked (configure -a first, ';' join, still package-changing and exempt from the health gate); recovery 11 run under /bin/sh against fakes -- audit-listed missing list/md5sums packages picked up (header continuation lines ignored -- a real bug caught by the test), cached copy used when present, apt-get download when not, a failed download reported with exit 1, reinstreq packages still handled; quiet restore failure shows status + last journal lines + the port-in-use hint while other services still restart; the combined repair command healthy -> exit 0, still broken -> exit 1 with 'purge will NOT be started'; repair dispatch needs confirm and stops on uncleared masks; jsdom through the real Purge toggle: a pkg_health refusal shows 'Repair, then purge', a clean repair re-runs the full purge (all 8 automatic steps incl. cleanup) to 'complete', a failed repair stops with nothing purged; plus the v0.0.101-123 suites re-run. BENCH-ONLY: the combined repair and apt-get download against a genuinely damaged package on a real node.

#### v0.0.127

v0.0.127: Stage 4 of 5 -- 'Repair, then purge'. _pkg_health_gate refusals now carry gate:'pkg_health' (the masked gate carries gate:'masked'). When a tab's purge-all sequence stops on a pkg_health refusal, all six install tabs' purge summaries show a 'Repair, then purge' button (repairThenPurgeOffer). After a confirm it POSTs /api/repair/action {start, confirm:true} (session auth + CSRF, root-gated): the masked autofix for the Update list runs first, then _repair_cmd() as a quiet-mode package job (own systemd unit, low priority, services restored after) -- dpkg --configure -a, recovery 10's batched configure, recovery 11's reinstall-with-download, a second configure pass, and a final dpkg --audit that decides success, each part in its own subshell. The button's console shows the still-running badge + live output; on success the purge sequence is re-run automatically (decided with the user); if anything is still broken it stops and nothing is purged.

#### v0.0.126

v0.0.126: Stage 3 of 5 -- quiet mode explains a service that will not come back. When a restore start fails, _qm_failure_details() adds the service's status lines (systemctl status -n 0, first 6) and its last 15 journal lines, indented under the FAILED line, plus one plain-language hint when the cause is obvious (address/port already in use -> probably a second copy of the same tool; missing file; permission denied). The lines flow into the Quiet mode card output and the package job output, which both already print _qm_off's text. (asl_dvs_dashboard on 652700 was the trigger.)

#### v0.0.125

v0.0.125: Stage 2 of 5 -- recovery step 11 fetches missing files itself. It now also picks up packages dpkg --audit lists as missing their list/md5sums control file (qemu-user on 652700), not only reinstreq ones; when apt's cache has no .deb it runs apt-get download into /tmp/44helper-debs (download-only, so it works while dpkg is broken) and re-installs from that; a failed download is reported plainly and the step fails.

#### v0.0.124

v0.0.124: Stage 1 of 5 -- Update step 2 'Fix missing/broken packages' now runs dpkg --configure -a before apt install -f. On 652700 the step failed at once with 'dpkg was interrupted, you must manually run sudo dpkg --configure -a' -- apt refuses everything until an interrupted install is finished. Joined with ';' so apt -f still runs if one package will not configure; harmless when nothing is pending. The step gains a warning note explaining the order.

#### v0.0.123

v0.0.123: Masked-service guard rail, Stage 6 of 6 -- verification + changelog for v0.0.118-122, no code changes. py_compile; node --check on the ASSEMBLED _JS global; engine tests against a fake systemctl (tab-only detection, Debian's intentional masks never listed or touched, automatic unmask + disable, --runtime masks, non-root refusal, install refused while a mask cannot be cleared, purge never blocked, Update gate only on package-changing steps, autofix-then-run); live ThreadingHTTPServer (401/403, check, turn_on confirm + tab allowlist + cross-tab refusal, removal from the cleared list); recovery hint under /bin/sh; purge-cleanup placement on all 12 purge lists (after the automatic steps, before optional ones, renumbered, ids unique) and its four commands executed against fakes (rc purge by tab pattern only, unmask tab services only incl. runtime, broken-link removal by tab name only + daemon-reload, read-only report); jsdom: guard card blocked/cleared/all-clear states, install buttons locked and kept locked across re-renders, unlocked after clearing, Turn on posts with confirm, Update tab locks only package-changing steps, Services MASKED tag, DVSwitch purge auto-run including the cleanup steps; plus the v0.0.101-117 suites re-run. BENCH-ONLY: the automatic clear and the remove-masks-then-purge-unmasks behaviour against real Debian packages on 652700/652702/652703.

#### v0.0.122

v0.0.122: Masked-service guard rail, Stage 5 of 6 -- purge cleanup. _add_purge_cleanup() adds four steps to every purge list on the ASL3, DVSwitch, SVXLink (all 3 options), M17, Ampersand and Cloudflare tabs, after the tab's own automatic steps and before its optional ones (renumbered): purge this tab's removed-but-not-purged (rc) packages by name pattern; unmask this tab's own services only (_GUARD_TAB_UNITS -- never Debian's intentional masks); remove broken links in /etc/systemd/system named after this tab's services (+ daemon-reload when any went); and a read-only 'still left behind' report (packages in any state, masks, service files, known folders). DVSwitch purge list now also names analog-reflector and ircddbgateway; mosquitto left to autoremove so it only goes when nothing else needs it.

#### v0.0.121

v0.0.121: Masked-service guard rail, Stage 4 of 6 -- Update tab + recovery messages. The Update tab's check already covers the union of every install tab's services and runs automatically before every package-changing Update step, recovery steps 10/11 included (Stages 1 + 3), so a mask like analog_reflector's is cleared before dpkg --configure ever reaches it. Recovery step 10 now prints a plain hint whenever a batch or a kernel/firmware package fails -- what 'is masked' means, the exact unmask command, and that masks on the helper's own tab services are cleared automatically -- and the package health gate's refusal says the same.

#### v0.0.120

v0.0.120: Masked-service guard rail, Stage 3 of 6 -- the card. New _JS_GUARD: a guard card is inserted at the top of the ASL3, DVSwitch, SVXLink, M17, Ampersand, Cloudflare and Update tabs; clickTab() triggers an automatic check (POST /api/guard/action check) and a 60s timer re-checks whichever of those tabs is showing. States: all clear (muted one-liner with the time); cleared automatically (amber, lists each unmasked-and-left-off service with a confirm-gated 'Turn on' button); blocked (red, the services that could not be cleared, the unmask command, 'Check again'). While blocked, guardApply() disables that tab's install Run buttons (id prefix <tab>-btn-install_; on Update only the steps _mark_pkg_change() flags as package-changing) and a MutationObserver re-applies it whenever the step list re-renders; purge buttons are never touched. Services tab: build_services_status adds a masked flag from the same single systemctl call and the row shows a red MASKED tag.

#### v0.0.119

v0.0.119: Masked-service guard rail, Stage 2 of 6 -- routes. POST /api/guard/action behind the existing session auth + X-Requested-With CSRF check: {tab, action:'check'} runs the automatic clear and returns still_masked / fixed / blocked / lines for the tab card; {tab, action:'turn_on', unit, confirm:true} enables --now a previously-cleared service -- root-gated, confirm-gated, only units on that tab's own list, refused while the unit is still masked, and it drops the unit from the card's 'cleared, left off' list once on. Unknown tab/action refused.

#### v0.0.118

v0.0.118: Masked-service guard rail, Stage 1 of 6 -- check, automatic clear, and the block on the node. _GUARD_TAB_UNITS lists each install tab's OWN services (ASL3, DVSwitch incl. analog_reflector/ircddbgateway(d)/mosquitto/monit/lighttpd/netcheck, SVXLink, M17, Ampersand, Cloudflare) plus 'update' = their union; Debian's intentional masks (sudo, hwclock, cryptdisks, x11-common, alsa-utils) are never on any list. _guard_masked_all() is one systemctl list-unit-files --state=masked,masked-runtime call. _guard_autofix(tab), as decided with the user, clears masks AUTOMATICALLY as 'unmask & keep off' (unmask [--runtime for runtime masks], then disable, daemon-reload), logs each one, re-checks, and records the result in _GUARD_LAST for the tab card. _masked_gate() runs it before every install-mode step on the six install tabs and before every package-changing Update step; if anything on the list is still masked the step is refused (gated) with the unmask command. Purge steps are never blocked. Why masks survive purges (found on 652700): Debian packages mask their own units on remove and unmask only on purge.

#### v0.0.117

v0.0.117: Stage 7 of 7 -- verification + changelog for v0.0.111-116, no code changes. py_compile; node --check on the ASSEMBLED _JS global; Python: build-command detection and elapsed_sec; live ThreadingHTTPServer session tests (cookie Max-Age refreshed on authenticated responses, not on public or logout responses; expired session kept alive by a running job and by quiet mode, expires when idle; hashed 0600 store in a 0700 dir; restore after a simulated restart; logout clears it); DVSwitch commands and the new web-clash / recovery commands executed under /bin/sh (dash, as the job engine runs them) against fakes -- CLASH detection, no-op without a clash, lighttpd disable, port move with backup + validation + digits-only port, batch order light -> kernel/firmware one at a time -> pending, stop on failure, reinstall from cache or name the apt command; health gate refusing on dpkg --audit output on both the Update tab and an install tab, exempting recovery/fix steps and read-only apt; jsdom: badge format, 6 simulated minutes offline never failing with back-off, OK once the node reports done, login-screen wording while a job runs, Cockpit popup cancel/confirm on ASL3/DVSwitch/SVXLink/M17, DVSwitch tab card counts and the identical purge for both options, quiet checkboxes now on 6 Update steps; plus the v0.0.101-110 suites re-run. BENCH-ONLY on a real node: the session file surviving an actual systemd restart of 44helper, lighttpd moving ports on a real ASL3+DVSwitch node, and the recovery steps against a genuinely interrupted upgrade.

#### v0.0.116

v0.0.116: Stage 6 of 7 -- package safety net. Health gate: _pkg_health_gate() runs a read-only dpkg --audit (60s cap) before any package-changing command on every install tab (_dispatch_tab_action) and on the Update tab; if dpkg lists unfinished/broken packages the step is NOT run and the reply says not to reboot and to use Package recovery 9-11 first. Exempt: Update's fix-broken, reconfigure, apt-running check and the recovery steps; if the audit itself cannot answer, the step is allowed. Recovery steps appended to the Update tab: 9 check (running package jobs + dpkg --audit, read-only, do-not-reboot warning), 10 finish half-installed packages (status U/F/W/t from dpkg-query) 5 at a time at nice 19 / ionice best-effort 7, kernel/firmware/initramfs last one at a time, then --configure --pending, stop on first failure, re-audit), 11 re-install packages flagged reinstreq from the .deb already in /var/cache/apt/archives (names the apt command when no copy exists). 10 and 11 are quiet-mode eligible, ticked by default.

#### v0.0.115

v0.0.115: Stage 5 of 7 -- DVSwitch + ASL3 web-server clash. ASL3's Allmon3 runs on apache2 and the DVSwitch dashboard on lighttpd; both default to port 80, so the second to start fails and restart-loops (seen on 652700). Trixie step 1 now also reports who holds port 80 (ss -ltnpH), lighttpd's state and NRestarts count, and prints CLASH when apache2 is active and lighttpd is installed. Two optional steps appended to BOTH install options (Bookworm 9-10, Trixie 11-12), each with its own confirm_text popup and a guard that exits 0 doing nothing when there is no clash: turn lighttpd off (DVSwitch keeps working, only its web page goes), or move lighttpd to a chosen port (default 8081, digits only) -- backs up lighttpd.conf once to .44helper-bak, rewrites or appends server.port, validates with lighttpd -tt before restarting.

#### v0.0.114

v0.0.114: Stage 4 of 7 -- DVSwitch tab: one purge for both install options. New _dvswitch_purge_steps_all() replaces the separate Bookworm/Trixie purge lists; both dropdown keys now return the same 7 steps (ids dv_purge_* + purge_cockpit): stop & disable whichever DVSwitch services exist, purge all DVSwitch packages (bundle, dvswitch, -base, -dashboard, -menu, -monit, analog-bridge, mmdvm-bridge, md380-emu), autoremove, remove the dvswitch.org source, then three optional steps not run automatically -- /opt config + logs, old third-party script leftovers (now also /tmp/bookworm), and Cockpit (with its v0.0.113 popup). The first step's note and _DVSWITCH_WARNING say the purge covers both options. Other tabs unchanged (same rule applied to each when it is next worked on).

#### v0.0.113

v0.0.113: Stage 3 of 7 -- confirmation popup on every '(Optional) Stop & purge Cockpit'. _cockpit_purge_step() (the one shared builder behind the ASL3, DVSwitch, SVXLink and M17 purge lists) now carries confirm_text: remove Cockpit for the WHOLE node?, anything else using it loses it, a Cockpit web-terminal session in use right now will cut off partway. The six install-tab run functions (asl3/dv/svx/m17/amp/cfRunStep) show a step's confirm_text as its own popup before the usual 'Run this on the node?' confirm; Cancel on either stops it. Generic, so any future step can opt in with the same field.

#### v0.0.112

v0.0.112: Stage 2 of 7 -- login does not expire while something is running. Causes found: (a) the session cookie was set once at login with Max-Age=2h and never refreshed, so the browser dropped it 2h after login even though the server slid the expiry on every request; (b) sessions lived only in memory, so any 44helper restart logged everyone out. Fixes: _require_auth marks the request and _send re-sends Set-Cookie with a fresh Max-Age on every authenticated <400 response (not when a Set-Cookie is already being sent, e.g. logout); _check_session honours a session past its expiry while _helper_busy() (any job running, or quiet mode on -- which covers a quiet package job in its own unit), after which the normal 2h sliding timer applies; sessions are keyed by SHA-256 of the token and mirrored to /run/44helper/sessions.json (dir 0700, file 0600, tmpfs so gone at reboot, 44helper's own file -- still no SSO with dashboard/sysmon), written on login/logout/expiry and at most once a minute for slides, reloaded in main() before the socket binds. UI: poll loops never give up (v0.0.111), so after a re-login they reconnect by themselves; the login screen says a job is still running when a poll was active in the last 15s.

#### v0.0.111

v0.0.111: Stage 1 of 7 -- 'still running' badge, no browser give-up, builds unbounded. New _JS_JOBUI helpers used by all 10 poll loops (Full/Split tunnel steps, tunnel convert preview, Router Install, ASL3, DVSwitch, SVXLink, M17, Ampersand, Cloudflare, Update): the badge/console now reads 'Still running . 12m 34s' (elapsed, counting up, h/m/s, with a dot that alternates each second) and the time comes from _job_status's new elapsed_sec (node-side started_at), so reloads and reconnects show the true running time. The 30s POLL_FAIL_GIVEUP_MS is now Infinity in all 9 loops that had it: a lost connection shows 'Still running on the node . reconnecting...' and retries with jobPollDue() backing off from every 0.5s to every 10s; a step only ends when the node reports done/unknown. Backend: _effective_timeout() also returns None for build commands (_is_build_cmd: make/cmake/ninja/meson/./configure); the 15-minute limit stays for other non-package commands, as decided.

#### v0.0.110

v0.0.110: Stage 3 of 3 -- verification + changelog for v0.0.108-109, no code changes. Regression: py_compile; node --check on the ASSEMBLED _JS global; bash -n on every DVSwitch step command; the new DVSwitch commands executed against fake sudo/apt/dpkg-query/systemctl reproducing 652700's state (bundle installed, parts missing, empty /opt, only analog_bridge unit): step 1 reports each part correctly, install names the parts and re-installs exactly the empty ones with --force-confmiss (none when files are present; stops on an apt failure), enable enables what exists and fails naming the rest, purge disables per unit; quiet-mode plan with mixed-case unit names, monit/lighttpd/stfu tiering and the never-list; netcheck scan picking the loaded spelling; quiet package job carrying best-effort/7; plus the v0.0.101-107 Python and jsdom suites re-run (DVSwitch test-install assertion updated for the new component list). BENCH-ONLY on a real node: the --force-confmiss re-install actually restoring Analog_Bridge.ini from the package, and md380-emu running on arm64.

#### v0.0.109

v0.0.109: Stage 2 of 3 -- service-name and priority fixes. Quiet mode: unit matching is now case-insensitive (fnmatchcase on lowercased names), so both analog_bridge.service and Analog_Bridge.service are paused; monit.service joins the watchdog tier (dvswitch-monit auto-restarts DVSwitch services, which would undo a pause), lighttpd.service joins the web-tools tier (the DVSwitch dashboard runs on it; 652700 showed it restart-looping) and stfu.service the radio tier. Quiet package jobs now use IOSchedulingClass=best-effort + IOSchedulingPriority=7 instead of idle: on 652700 an idle-class install was starved of disk time by still-running services until the node locked up. Netcheck card: _NETCHECK_BRIDGE_UNITS was capitalised only (Analog_Bridge/MMDVM_Bridge/STFU) but the dvswitch.org packages ship lowercase names, so the scan looked at units that do not exist; it now accepts both spellings and _netcheck_bridge_units_present() reports whichever is loaded. The Services tab rows were already lowercase and are unchanged.

#### v0.0.108

v0.0.108: DVSwitch tab fixes from the 652700 bench session, Stage 1 of 3. Findings: the dvswitch-server bundle was installed (Bookworm repo on Trixie arm64 -- confirmed working) but mmdvm-bridge and md380-emu were never installed and analog-bridge's /opt folder was empty; `systemctl enable a b c` aborted on the first missing unit; the repo script failed with 'Permission denied' because /tmp is mounted noexec. Changes (Bookworm + Trixie): step 1 (Trixie) now reports per part -- package installed?, /opt files present?, service found? -- and no longer calls apt-cache (it could hang while apt rebuilt its cache); repo download/run steps skip themselves when the dvswitch.org source is present and run the script via `sudo bash`; the test install and install steps name the parts (dvswitch-server analog-bridge mmdvm-bridge md380-emu), and install re-installs any part whose /opt folder is empty with --force-confmiss so deleted files and .ini config return; enable acts on the services that exist and fails naming the missing ones; purge disables per-unit and now also purges dvswitch, dvswitch-dashboard, dvswitch-menu and dvswitch-monit.

#### v0.0.107

v0.0.107: Quiet mode, Stage 4 of 4 -- verification + changelog, no code changes. Regression on this file: py_compile; node --check on the ASSEMBLED _JS global; engine tests against fake systemctl/pkill (tier order, never-list, mandb placement, 0600 state written per stop, already-on, reverse restore, abort-and-restore on a stop failure, restore-failure reporting, crash-recovery sweep, deferred sweep while a package unit runs, real fcntl lockf held by a child detected and refusing, concurrency guard); live ThreadingHTTPServer (401 unauthenticated, 403 without X-Requested-With, on/off/status round trip, reboot needs confirm, banner + card in the rendered page); package-job tests against fake systemd-run/journalctl (Nice/idle/RemainAfterExit/noninteractive on the unit, stop -> run -> restore order, progress lines filtered, exit status read, unit reset-failed, restore after a failed job, job refused when quiet cannot start, manual quiet left on, unticked and non-eligible steps take the old path); jsdom for the card, banner, reboot button and the per-step checkbox; plus the v0.0.101-103 suites re-run. One bug found and fixed during Stage 3: select() on a buffered text pipe misses lines already pulled into Python's buffer, so the journal follower now reads the raw fd. The older _job_worker uses the same select+readline pattern -- lines there are only delayed, not lost (EOF drains them), left as-is. BENCH-ONLY on 652700/652702/652703: the real unit names matched by the tier patterns (sysmon/dashboard/instmon/svx_dashboard/ircddbgateway), Asterisk and the bridges coming back after a long pause, journald actually streaming a transient unit's apt output live, and the startup sweep waiting correctly when 44helper is restarted mid-upgrade.

#### v0.0.106

v0.0.106: Quiet mode, Stage 3 of 4 -- package steps run in quiet mode. Update tab steps fix_missing, dpkg_configure, upgrade and full_upgrade carry quiet_eligible and render a 'Run in quiet mode' checkbox, ticked by default; the Run POST sends quiet:true/false. With quiet on (and the command a mutating apt/dpkg one), _start_quiet_apt_job/_quiet_apt_worker: turns quiet mode on (refusing to run the package job if that fails), records the job unit in the quiet state file, runs the command via systemd-run as its own transient unit 44helper-apt-<ts> with Nice=19, IOSchedulingClass=idle, DEBIAN_FRONTEND=noninteractive and RemainAfterExit=yes, streams output by following the unit's journal (never a pipe -- a pipe would SIGPIPE the upgrade if 44helper died), reads ExecMainStatus, stops + reset-fails the unit, then restores node services in a finally block. If quiet mode was already on by hand it is left on. The v0.0.104 startup sweep's wait-for-job_unit path covers a 44helper restart mid-job. Unticked, the step runs exactly as before. Low priority applies only in quiet mode, as decided.

#### v0.0.105

v0.0.105: Quiet mode, Stage 2 of 4 -- Update tab card + banner. GET /api/quiet/status (active/since/paused list, or the would-pause plan when off, plus a stop/restore command preview) and POST /api/quiet/action {on|off|reboot}, both behind the existing session auth + X-Requested-With CSRF check with no new auth code. reboot requires confirm:true + root and is scheduled via systemd-run --on-active=3 so the reply gets out first. Update tab: a 'Quiet mode' card at the top (state pill, command preview that switches between what On will stop and what Off will restore, Turn on / Turn off buttons that disable during the request, a Reboot node button shown only after a restore failure, with a double confirm). A red sticky 'NODE SERVICES PAUSED' banner under the header on every tab, polled every 10s from _startApp (so never before login) and refreshed with the Update tab. JS written with no backslash escapes (String.fromCharCode(10) for newlines) to stay clear of this file's triple-quoted-JS escaping trap.

#### v0.0.104

v0.0.104: Quiet mode, Stage 1 of 4 -- engine only, nothing visible in the page yet. Modelled on instmon's quiesce. _qm_resolve_plan() orders ACTIVE units into 4 tiers -- watchdogs & timers (asl_dvs_watchdog*, asl3-update-nodelist/astdb, man-db timers), background disk users (PCP pmie/pmlogger/pmproxy/pmcd, packagekit, man-db.service, plus pkill mandb), suite web tools (sysmon, dashboard, instmon, svx/m17 dashboards), radio services (asterisk, bridges, md380-emu, svxlink[-usrp], ircddbgateway) -- never 44helper, wifimon, ssh, cockpit, networking, firewalld or systemd core. _qm_on() refuses while apt/dpkg hold their locks (fcntl.lockf probe -- apt uses POSIX record locks, which flock cannot see), stops in tier order writing the state file (CONFIG_DIR/44helper_quiet_state.json, 0600) after every stop, and on any stop failure aborts and restores what it had paused. _qm_off() starts exactly the recorded list in reverse and clears the state; failures are reported with a reboot suggestion, no retry loop. _qm_startup_sweep() runs in main() before the socket binds: restores a left-on quiet mode, or waits for a still-running package unit first. Decisions: sysmon stopped, wifimon kept.

#### v0.0.103

v0.0.103: package commands are never killed partway through. Trigger: a live Update-tab 'apt upgrade' (121 packages, 223 MB) hit the 900s cap and the engine killed it mid-unpack of libc6/python3.13/a new kernel, leaving dpkg half-configured -- while the timeout text claimed it was 'not stuck'. (1) _is_apt_mutating()/_effective_timeout(): any mutating apt/apt-get/aptitude verb or dpkg action runs with NO timeout on every tab and in Custom mode, applied centrally in _start_shell_job and _run_shell_line, so per-step 'timeout' values no longer matter for these (read-only apt update/apt-cache/apt list keep theirs). (2) Timed-out non-apt jobs now stop the whole command: jobs run in their own session and _stop_process_tree() sends SIGTERM to the group (sudo relays it even under use_pty), then SIGKILL after 10s -- previously only the shell was killed, which could orphan children. (3) _timeout_message rewritten: no more 'not stuck' after a kill; a (now-unreachable) apt-change case gives do-not-reboot recovery steps; read-only apt and other commands say plainly they were stopped. (4) dpkg '(Reading database ... N%' progress lines are filtered from job output (they flooded the 64 KB buffer); the final files-installed line is kept. (5) Update tab step 2 gains a read-only 'Is apt still running?' option (pgrep), listed first, above the existing dpkg --configure -a recovery.

#### v0.0.102

v0.0.102: verification + changelog for v0.0.100-101, no code changes. Lean regression: py_compile; node --check on the ASSEMBLED _JS global; module import with step-catalog checks (DVSwitch install/purge x bookworm/trixie: unique ids, contiguous nums, _dv_lookup_step resolves the new tx_ steps, optional steps auto:False; SVXLink USRP purge auto flags; branch default svxlink-usrp); and a 9-assertion jsdom pass (Trixie shows 10 cards with the simulated-install gate and no old-script command, Bookworm unchanged at 8, SVXLink dropdown bookworm/trixie/usrp/custom, USRP branch field defaults to svxlink-usrp, Trixie Run posts {mode,distro,step_id} with the X-Requested-With header). All green. Still BENCH-ONLY: Bookworm DVSwitch packages on Trixie, and the USRP fork build, on 652702/652703.

#### v0.0.101

v0.0.101: DVSwitch Trixie path rebuilt. The third-party yo8aiv/install-dvswitch-trixie script failed at 'cd MMDVM_Bridge/src' and could never succeed: DVSwitch's MMDVM_Bridge/Analog_Bridge GitHub repos are filesystem mirrors of prebuilt per-arch binaries (no source, no Makefile) and DVSwitch/md380-emu does not exist. Its two steps (and the v0.0.98-era unbounded build timeout they needed) are removed. New Trixie install (10 steps): read-only pre-flight (arch + whether the dvswitch.org source is already present + apt-cache policy), fetch/run the official dvswitch.org Bookworm repo script (skip if present), apt update, a SIMULATED install (apt-get install -s, exits non-zero on unmet deps) as a safety gate, the real dvswitch-server install, enable services, then the existing Cockpit/config steps. Trixie purge now reuses the Bookworm apt-based purge (ids re-prefixed tx_) plus one optional non-auto step removing leftovers of the old script. _DVSWITCH_WARNING and two SVXLink notes that referenced the old Trixie build reworded. BENCH-ONLY: whether the Bookworm packages resolve on Trixie -- confirm on 652702/652703.

#### v0.0.100

v0.0.100: tidy-up pass, no new features. (1) Version lineage recorded: an intermediate copy labelled 0.0.98 (the 'notimeout' file) carried one unversioned change -- the DVSwitch Trixie build step's timeout set to None (unbounded) -- which v0.0.99 already contains; that copy is retired and this file continues from the v0.0.99 svx_usrp lineage. (2) SVXLink USRP fork: branch default corrected 'usrp' -> 'svxlink-usrp' (the 'usrp' branch does not exist on github.com/dl1hrc/svxlink; 'svxlink-usrp' confirmed present via git ls-remote 2026-09-27; 'tetra-usrp' is a different project). (3) Travel node corrected 652703 -> 652702 in four notes (652702 is the Pi Zero 2W travel node, 652703 is the Pi 4 radio node). (4) usrp_purge_source now auto:False, matching the v0.0.99 changelog's stated rule that the USRP purge only auto-runs the service stop.

#### v0.0.99

v0.0.99: SVXLink tab gains a third 'USRP fork' script option alongside Bookworm/Trixie, reusing the distro-dropdown-repurposing trick (bookworm/trixie/usrp are now flat sibling keys in _SVXLINK_SCRIPTS rather than nested under a distro), rendered via a new extra_options param on the shared _render_install_panel (ASL3/DVSwitch keep only their original two dropdown options; the extra slot is empty string for those two call sites). Builds Adi Bier/DL1HRC's UNOFFICIAL fork (github.com/dl1hrc/svxlink, editable branch field defaulting to 'usrp') from source, which adds a UsrpLogic module so SvxLink can speak the USRP protocol to this fleet's existing DVSwitch Analog_Bridge/MMDVM_Bridge — not merged upstream (sm0svx/svxlink PR #547). 9-step install: read-only conflict pre-flight (apt package + svxlink.service state), build deps (same list as sm0svx's own InstallSrcHwRpi wiki), clone (editable branch field), configure+build+install in one step (CMAKE_INSTALL_PREFIX=/usr/local, SYSCONF_INSTALL_DIR=/usr/local/etc — deliberately NOT /usr and /etc, so it can't file-collide with an apt-installed svxlink-server even though the two still can't run simultaneously), a read-only locate-installed-files step, a manual (not auto-run) systemd-unit card since a third-party fork's CMake install layout can't be trusted blindly, then the existing callsign-config/Cockpit steps reused with a new conf_path/svc parameterization on _svx_config_field_step (previously hardcoded to /etc/svxlink/svxlink.conf + svxlink). 4-step purge, NOT auto-run beyond stopping the unit (no apt package backs this, so blind rm of /usr/local paths needs a human's OK). Build step timeout is None (unbounded, same fix just applied to DVSwitch's Trixie build card) since a full SvxLink source build reliably exceeds DVSwitch's much smaller UsrpLogic-only build's already-long estimate. SECURITY flag carried into the build step's note: a PR #547 reviewer found UsrpLogic's UDP unpacker throws uncaught on a sub-32-byte crafted datagram (process crash), unpatched as of last review — note recommends loopback-only binding, never added to a firewalld zone or routed over the tunnel, echoing the existing loopback-only port-role convention. BENCH-ONLY (flagged in _SVXLINK_WARNING + the clone/build step notes, not exercisable from the build sandbox): the exact branch name on the fork, the build actually completing on real hardware, and the installed-unit layout the locate step is meant to surface — confirm on 652702/652703. Verified: py_compile, AST duplicate-function scan (none), module import + _svx_lookup_step exercised for both new install/purge keys, extra_options wiring confirmed present only on the svxlink panel call site.

#### v0.0.95-98

v0.0.95-98: new Cloudflare tab (install helper for a Cloudflare Tunnel / cloudflared as a persistent, OUTBOUND-ONLY connector) built in four staged versions. A local web service (asl_dvs_dashboard 8989, sysmon 9999, instmon 8990, or this 44helper) becomes reachable over the internet with NO inbound port-forward and no public IP. Rides the shared async-job engine (_dispatch_tab_action, tab_prefix='cf'); the 'distro' slot is repurposed as the METHOD ('token' = persistent dashboard-managed cloudflared.service from a Zero Trust tunnel token [default]; 'quick' = throwaway TryCloudflare foreground test tunnel), the same trick M17 used for 'standard' and Ampersand for 'server'/'hub'. The local config.yml ingress method is out of scope; no Custom mode. v0.0.95 backend: _CF_PREFLIGHT_CMD (read-only pre-flight + WireGuard-coexistence guardrail), _CF_INSTALL_APT_CMD (shared apt install, with key-rotation + Signed-By-conflict notes), _CF_TOKEN_INSTALL_BLOCK (the token paste-by-hand manual_block), the step builders, _CF_SCRIPTS (install/purge x token/quick), _cf_lookup_step, _dispatch_cf_action, _route_cf_script, and /api/cf/script (GET) + /api/cf/action (POST) behind the same session-cookie auth + X-Requested-With CSRF gating with no new auth code. token install = 5 steps (pre-flight, install cloudflared, service-install manual_block, verify, dashboard-hostname note [manual]); token purge = 3 (uninstall service, remove package, optional /etc/cloudflared creds removal carrying auto:False so the sequencer skips it). quick install = 3 (pre-flight, install, foreground quick-run [manual]); quick purge = 1 (remove package). v0.0.96 UI+JS: _CF_WARNING, _render_cf_panel (method dropdown), _JS_CF (cloned from the proven _JS_AMP source text -- manual_block/manual render kinds and all escaping verbatim -- renamed amp->cf with the fetch URLs [/api/cf/*], job-key prefix ['cf_'] and default method ['token'] retargeted; zero residual amp tokens, the &amp; entity preserved), the TABS/_PANEL_RENDERERS entries, the .tab.t-cloudflare colour rule (a new Cloudflare-orange accent distinct from amp's orange), and refreshCF() in init. v0.0.97 reference tables + security: cloudflared.service added to _SERVICE_UNIT_DEFS (group 'Cloudflare Tunnel'); 7844/udp documented in _PORTS_REFERENCE (reference-only) and _PORT_ROLES ('outbound-only', which is in _PORT_ROLES_NEVER_EXPOSED). Deliberately NOT added to _SERVICE_PORT_DEFS -- cloudflared has no inbound listener, so a _local_port_listening() row would read 'inactive' forever and mislead. Two design tensions drive the tab (both in _CF_WARNING + the backend header): (A) it BYPASSES the firewall -- nothing opens inbound, so firewalld/the Ports tab cannot see or flag the exposure, and for the token method the ingress mapping lives server-side in Cloudflare, so this tool CANNOT enumerate what a running connector exposes (only 'connector active -> check the dashboard'); hence a prominent auth-or-Access warning. (B) WireGuard coexistence -- cloudflared (outbound daemon, edge 7844/udp, no inbound listener) and wg0 never conflict; the only interaction is egress routing (clean under no/split tunnel; under a full tunnel the edge connection rides wg0 through the 44Net gateway, working only if it NATs outbound + passes 7844). The guardrail is DETECT + WARN, never block, inside the read-only pre-flight (classify wg0 from `wg show`/wg0.conf, confirm with `ip route get 1.1.1.1`, emit a verdict), keeping 'works in any combination' true. SECRET HANDLING: the token install is a manual_block (not engine-run) so the token never reaches the Actions Log (cloudflared still stores it at rest in the unit / /etc/cloudflared by design -- dashboard-regenerable, so acceptable); deliberately NOT backed up to the instmon library (regenerable, unlike the wg0 key). BENCH-ONLY (flagged in the tab warning + backend comment, not exercisable from the build sandbox): the apt repo line / signing-key URL / package version (Cloudflare rotated keys, old key removed 30 Apr 2026 -- the fresh cloudflare-main.gpg fetched here is the current one, required on Debian Trixie/RPM), the full-tunnel egress path (that the 44Net gateway NATs/passes 7844), the wg-classify verdict against a real full-tunnel node, and the quick tunnel printing a reachable *.trycloudflare.com URL -- confirm on real hardware (652702/652703). Verified each stage: py_compile; node --check on the ASSEMBLED _JS global; a backend exercise (catalog shape, step kinds, lookup, dispatch guards -- unknown-distro/empty-command/unknown-step rejected, 30s/900s timeouts), with the pre-flight + apt commands checked by `bash -n` and the pre-flight run read-only in the sandbox (none/split/full/other wg-classify branches); and a 20-assertion jsdom UI pass (token 5 cards / quick 3 cards, manual_block textarea + manual/run-button presence, method-dropdown switch, run POST body {mode,distro,step_id} + CSRF header, pill->OK on completion, purge double-confirm auto-running exactly the 2 non-optional steps with a 2/2 summary, clipboard copy of the token block).

#### v0.0.94

v0.0.94: hotfix -- the v0.0.93 netcheck fix buttons posted {action: ...} to /api/pi_install/action, but _dispatch_pi_install_action keys the simple-action lookup on 'step' (as every sibling card -- DNS/AllowedIPs/reflector -- already does), so every netcheck fix returned 'Unknown step/action: /netcheck_fix_unit'. _pnPost now posts {step: action, ...extra}. Root cause the tests missed: the v0.0.93 auth/CSRF probe hand-wrote a body carrying BOTH step and action so it passed, and the jsdom assertions checked body.action; both now assert on step, and the auth probe sends the JS-shaped step-only body. No behavior change beyond routing the six netcheck actions (fix_unit/fix_bridge/fix_target/enable_waitonline/revert/restart) to their handlers. Re-verified: py_compile, node --check on the assembled _JS, jsdom (fix buttons post step=<action>), and in-process auth/CSRF with the real step-only body reaching the handler.

#### v0.0.93

v0.0.93: netcheck drop-in fixes (Stage 2 of the netcheck troubleshooting card; mutating). Builds on the v0.0.92 read-only scan: each fix the scan says applies now has a confirmed button, and scan_netcheck reports our_dropin markers + a fixes summary so the UI only offers what's applicable. Mechanism is systemd drop-ins at /etc/systemd/system/<unit>.d/44helper-netcheck.conf (world-readable 0644, atomic write) so a package update can't clobber them and Revert is a file delete. Actions (root-gated, idempotent, daemon-reload + re-scan to verify, synchronous via /api/pi_install/action under the existing auth+CSRF gating): action_netcheck_fix_unit writes a netcheck drop-in (Type=oneshot, RemainAfterExit=yes, After=/Wants=network-online.target) for the Type=notify-without-sd_notify + missing-ordering case; action_netcheck_fix_bridge (per bridge) resets Requires= and re-adds every entry EXCEPT netcheck then adds Wants=netcheck + After=netcheck network-online.target, so the bridge starts even if netcheck fails while unrelated Requires are preserved (systemd can't drop a single list entry otherwise); action_netcheck_fix_target auto-edits the probe target the user chose (default 1.1.1.1) -- backs the script up to the instmon library via _compare_before_write first, then swaps ONLY the identified target token (byte-for-byte elsewhere, preserving mode), validating the new target as IP/hostname; action_netcheck_enable_waitonline enables the backend-correct wait unit only (re-derives the backend server-side, never trusts a client-named unit, refuses on unknown backend); action_netcheck_revert deletes all our drop-ins + restores the script from the library backup + daemon-reload; action_netcheck_restart restarts netcheck + the loaded bridges (warned: can drop an active bridge with the tunnel up). Confirmed decisions applied: full-tunnel intended permanent; drop-ins under /etc; auto-edit the probe target. UI: fix buttons render inside the existing troubleshooting card from data.fixes (only applicable ones shown; bridge buttons wired via data-nc-bridge to avoid onclick string args; a target input defaulting to 1.1.1.1; Revert shown once anything is applied; Restart always, warned) with an action-output console. BENCH-ONLY (not exercisable from the build sandbox, flagged in-card + backend comments): the drop-ins' actual effect on boot ordering, the script auto-edit against the real netcheck script, and the restart behavior must be confirmed on real hardware (652702/652703) -- especially that the loosened bridges now come up when netcheck fails, and that repointing the probe to a through-tunnel target actually clears the boot failure. Verified: py_compile, node --check on the assembled _JS, backend exercise with mocked systemctl/filesystem (drop-in content + path for unit and per-bridge Requires-reset-preserving-others, script backup + single-token repoint with mode preserved + invalid-target refusal + unidentified-target refusal, backend-correct wait-online enable + unknown-backend refusal, revert removes drop-ins + restores script, restart argv, fixes-summary applicability, idempotent re-apply), in-process auth/CSRF gating on the new actions, and a jsdom pass (only-applicable fix buttons render from data.fixes, bridge buttons post the right unit, target input feeds the post, confirms fire, revert appears only when applied).

#### v0.0.92

v0.0.92: netcheck bridge-startup diagnostic (Pi Install tabs, read-only; Stage 1 of the netcheck troubleshooting card). From the netcheck handoff: with a full tunnel up, netcheck.service can fail/time out at boot and drag down the DVSwitch bridges (Analog_Bridge/MMDVM_Bridge/STFU) gated on it. A collapsed 'Troubleshooting: bridge startup (netcheck)' card is rendered after the Enable-tunnel step on BOTH tabs, with kind-appropriate framing (Full: this is the likely fix; Split: production split-tunnel usually does not trigger this since DVSwitch stays off the tunnel -- only needed if bridges have actually failed). This stage is READ-ONLY: scan_netcheck() inspects the units and script via lightweight unlogged subprocess.run (systemctl show of netcheck + the three bridges for Type/Result/After/Requires/Wants/FragmentPath/DropInPaths, ExecStart -> script path -> heuristic probe target/timeout and whether it signals readiness, network backend + matching wait-online unit, wg-quick@wg0 presence, /lib-vs-/etc) and returns a verdict list that NAMES each problem and why it matters: Type=notify with no sd_notify (systemd marks it failed on clean exit), missing After=network-online.target, bridges hard-gated by Requires= AND After= vs Requires-only, backend/wait-unit, /lib package-managed units (fixes will land as /etc drop-ins). Exposed read-only, session-gated: GET /api/pi_install/netcheck_scan and /api/pi_install/netcheck_journal (last-N boot log, on demand). No mutations, nothing root-gated -- the drop-in fixes (netcheck Type/ordering, Requires->Wants on the bridges, auto-repointing the probe target, backend-correct wait-online) come in Stage 2. Decisions locked for Stage 2: full-tunnel is intended permanent if it works; fixes via systemd drop-ins under /etc; auto-edit the netcheck probe target. Verified: py_compile, node --check on the assembled _JS, backend exercise with mocked systemctl/journalctl (unit-fact parsing, notify-without-ready + missing-ordering + hard-gated verdicts, script target/timeout heuristics, backend detection, absent-netcheck path), in-process auth/CSRF/session gating on the new GET routes, and a jsdom render of the card on both tabs (kind framing, scan populates verdict + unit table, journal on demand).

#### v0.0.91

v0.0.91: Firewall-tab quick port-control set. A new zone-parameterised 'Quick port control' card on the Firewall tab, alongside the existing 44NetConnect/router-forward cards. build_firewall_status now also reports zones (--get-zones), default_zone, active_zones (--get-active-zones parsed to zone->interfaces), wg0_zone (--get-zone-of-interface=wg0) and panic (--query-panic); all read-only introspection uses lightweight unlogged subprocess.run per the cross-cutting convention. New actions on _dispatch_firewall_action (/api/firewall/action, behind _check_auth+_check_csrf): fw_inspect_zone (read-only --list-all, no root), and root-gated fw_add_port_runtime (--zone=<z> --add-port, NO --permanent so it self-reverts on reload -- the safe no-confirm test path), fw_promote_port (targeted --permanent --add-port + --reload for ONE port), fw_remove_port (runtime + permanent + reload), fw_commit_all_runtime (blanket --runtime-to-permanent, a separate explicit button), fw_reload, fw_add_service_zone/fw_remove_service_zone (validated against --get-services), fw_change_interface/fw_remove_interface (--change-interface, safer than --add-interface), and fw_panic_off (--panic-off recovery; --panic-on is intentionally never exposed). Zone dropdown from --get-zones with the 44NetConnect zone pinned top and active-zone/interface + default-zone shown; preset fill-buttons for IAX2 4569/udp, EchoLink/SvxLink 5198-5199/udp, VOTER/RTCM 1667/udp and the configured DVSwitch Mobile port. Guardrails reuse the v0.0.89 role catalog: a loopback-only port is blocked outright in any zone (backend-enforced, not just UI), and a mgmt-LAN risky-if-public port (AMI/dashboards/Cockpit) is allowed but red-flagged. Every posted zone is validated against the live --get-zones set; ports via _valid_port_proto; interface/service names by regex. Verified: py_compile, node --check on the assembled _JS global, backend exercise with mocked subprocess (zone-parameterised add/remove, runtime-vs-permanent argv shapes, targeted promote vs blanket runtime-to-permanent, guardrail block/warn, zone/port validation refusals, panic-off, inspect), in-process ThreadingHTTPServer auth/CSRF gating on the new routes, and a jsdom pass (zone select + pin, presets, runtime->permanent, panic query/off, guardrail block).

#### v0.0.90

v0.0.90: Full-tunnel-only outbound reflector ports (Full Tunnel tab). New step-4b card, rendered ONLY on the Full tab (right after the 4a DNS/MTU card; omitted entirely under split tunnel), for the digital-voice reflector destinations the node dials OUT to. Under a full tunnel (AllowedIPs 0.0.0.0/0) that egress rides wg0, so each 'rule' is a firewalld *direct* rule on the OUTPUT chain scoped to -o wg0 -- an egress ALLOW, never an inbound zone opening. _REFLECTOR_EGRESS_CATALOG (grouped, single canonical _reflector_egress_rule_args builder): M17 17000, YSF 42000, P25 41000, NXDN 41400, D-STAR DPlus 20001/DExtra 30001/DCS 30051, MMDVM/XLX 62030 (all confirmed) plus opt-in, UNVERIFIED-against-live-reflector entries BrandMeister DMR 62031, DMR+/HBlink 55555 (collision note), and XLX/URF interlink 10002/10017. Loopback-only ports are deliberately excluded (outbound destinations only). status_wg_reflector_egress reads one --get-all-rules (lightweight subprocess.run, not _run_argv) and marks each catalog port applied/not; action_wg_add_reflector_egress is root-gated, idempotent (queries each rule before adding, reloads once, re-reads to verify), rejects any selection naming a port outside the catalog, and defaults an empty selection to the confirmed set; action_wg_remove_reflector_egress reverses it (empty selection = full cleanup). Both run synchronously via /api/pi_install/action under the same auth+CSRF gating as set_dns/repair_allowed_ips; not job-routed. BENCH-ONLY (flagged in-card + backend comment, not exercisable from the build sandbox): the 62031 and 10002/10017 entries must be confirmed against a live reflector on real hardware (652702/652703). Verified: py_compile, node --check on the assembled _JS global, backend exercise of the egress-rule build sequence with mocked subprocess (add builds the exact --add-rule argv per selected port, idempotent skip on --query-rule hit, single reload, catalog-guard rejection, remove/cleanup path), and a jsdom render of the 4b card on the Full tab (grouped catalog, confirmed vs opt-in markers, apply/remove wiring) plus confirmed absence on the Split tab.

#### v0.0.89

v0.0.89: Per-system firewall ports check (Ports tab) + per-tab notes. The Ports tab now attaches a structural role to every reference port -- the fact the raw exposed/listening bits can't express: peer-inbound (must be reachable in the 44Net tunnel zone), mgmt-LAN (management UI/API, LAN-only, never in the tunnel zone), loopback-only (inter-process on 127.0.0.1, never needs any zone opening), or outbound-only (egress to a reflector/master, never an inbound opening). Roles live in a static _PORT_ROLES side-table keyed by port/proto; no new probing -- build_ports_status still reuses _pi_exposed_port_set/_firewalld_zone_info/_local_port_listening. _port_verdict(role, exposed, running) classifies each row OK / needed-but-not-open (a running peer-inbound port not open in the current exposure mechanism) / over-exposed (a mgmt/loopback/outbound port that IS exposed -- the security finding, generalising the old public-only 'mismatch') / not-listening (service down). refreshPorts() now groups rows by system with Role and Verdict columns; over-exposed rows keep the red highlight. Per-tab note 'Check firewall posture on the Ports tab after install' added to the ASL3/DVSwitch/SVXLink/M17/Ampersand tab warnings. Verified: py_compile, node --check on the assembled _JS global, role-classification + verdict unit tests, over-exposed detection against a seeded firewalld zone, and a jsdom grouping/verdict render.

#### v0.0.88

v0.0.88: Split-tunnel AllowedIPs repair (Split Tunnel tab). New step-4b card (rendered only on the Split tab, right after the 4a DNS/MTU card) that detects a wg0.conf still carrying the portal default AllowedIPs = 0.0.0.0/0 and, on one click, rewrites ONLY the [Peer] AllowedIPs line to the 44Net split set 44.0.0.0/9, 44.128.0.0/10. Whitespace/byte-preserving: _wg_repair_allowed_ips_text edits the matched line's value in place via splitlines(keepends=True) + a whitespace-capturing regex, never a full rebuild, so the private key, endpoint, DNS/MTU managed blocks, comments, indentation and exact line endings are untouched. Idempotent (no-op once narrowed; refuses any non-full shape). status_wg_allowed_ips classifies shape no-conf/none/full/split/narrowed-other and feeds build_pi_install_status; action_wg_repair_allowed_ips is root-gated, backs up to the instmon library via _wg_write_conf, and re-parses to verify shape==split. Runs synchronously via /api/pi_install/action (file write only, no exec), inheriting the same auth+CSRF gating as paste_config/set_dns; not job-routed. Confirm dialog before writing. Verified: py_compile, node --check on the assembled _JS global, backend exercise (full-to-split rewrite with byte-for-byte preservation of all other lines incl. CRLF, idempotent re-run, already-split no-op, narrowed-other/none refusals, multi-value 0.0.0.0/0+::/0 case), in-process ThreadingHTTPServer auth/CSRF gating on the new step, and a jsdom render of the 4b card on the Split tab across all shapes plus confirmed absence on the Full tab.

#### v0.0.87

v0.0.87: WireGuard DNS/MTU control on the Full & Split tunnel tabs. New step-4a card (rendered right after Paste config on both tabs) with three DNS mechanisms, sequenced by robustness on systemd-resolved: resolvectl-in-PostUp full (resolvectl domain %i ~. — all DNS via the tunnel resolver) and split (~ampr.org ~44.in-addr.arpa — only 44Net names), plus a bare DNS = line fallback for classic resolvconf/openresolv systems. Fixes the classic full-tunnel DNS breakage (AllowedIPs=0.0.0.0/0 routes DNS into wg0 where the old resolver is unreachable). Managed lines live in a marked block inside [Interface] (# 44helper-dns-begin/end, # 44helper-mtu-begin/end) so they are unambiguously reversible without touching user lines; resolvectl and DNS= are mutually exclusive (setting a mode removes the old block first). DNS servers are strictly IP-validated (ipaddress.ip_address) before being interpolated into the root-run PostUp shell command — no hostnames, no shell metacharacters. The DNS = line mode preflights for the resolvconf command and refuses if absent (wg-quick up would otherwise fail and tear the interface down); resolvectl modes need no resolvconf. Optional MTU field (1280-1500, blank/off removes). Backend action_wg_set_dns/action_wg_set_mtu run synchronously via /api/pi_install/action (file write only, no exec), inheriting the same auth+CSRF gating as paste_config; status_wg_dns feeds build_pi_install_status. Verified: py_compile, module import, node --check on the assembled _JS global, backend exercise of all four DNS modes + MTU (set/verify/revert/idempotent, IP validation, resolvconf/resolvectl preflight refusals), and a jsdom render of the 4a card on both tabs.

#### v0.0.83-86

v0.0.83-86: new Ampersand tab (install helper for the Ampersand-ASL project, github.com/Ampersand-ASL) built in four staged versions. v0.0.83 backend — _AMP_SCRIPTS catalog (install/purge x server/hub), _amp_lookup_step, _dispatch_amp_action on the shared async-job engine (tab_prefix='amp', 'distro' slot repurposed as the product 'server'/'hub' like M17 did with 'standard'), plus /api/amp/script (GET) and /api/amp/action (POST) behind the same auth+CSRF gating. v0.0.84 UI — _AMP_WARNING, _render_amp_panel (product dropdown), _JS_AMP (cloned from the proven _JS_M17, custom mode removed), TABS/_PANEL_RENDERERS entries, .tab.t-amp (orange), refreshAmp() in init. amp-server = 6 install steps (conflict pre-flight, deps, udev manual_block, S3 download, foreground first-run, systemd manual_block) + 5 purge; amp-hub = 5 install (conflict pre-flight, wget, opaque install.sh, env manual_block, enable) + 5 purge. v0.0.85 conflict avoidance + reference tables — each card leads with a read-only 'Check for conflicts' step (Ampersand REPLACES Asterisk; contends for IAX 4569/udp + node number + web UI 8080); added Ampersand rows to _SERVICE_UNIT_DEFS, _SERVICE_PORT_DEFS, and _PORTS_REFERENCE. v0.0.86 changelog/docs/regression. Release dates pinned in editable fields (amp-server 20260610, amp-hub 20260225) with CHANGELOG links. BENCH-ONLY (not exercisable from the build sandbox, flagged in the tab warning + backend comment): the S3 tarball fetch/extract, amp-hub's bundled install.sh behavior, and the authored systemd unit + udev rule -- verify on real hardware (652702/652703). Verified per stage: py_compile, node --check on the assembled _JS global, in-process ThreadingHTTPServer auth/CSRF gating on both routes, and an 18-assertion jsdom UI pass (card counts/order, manual_block textareas, purge double-confirm, run POST payload+CSRF header, clipboard copy).
