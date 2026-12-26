# RouterFlasher changelog

Current file: `routerflasher_v0_2_11_20261226.py`. Newest entries first.

## 0.2.11 (2026-12-26)

The fixes KindleFlasher 0.1.1 got after an outside review, where RouterFlasher has the same code. This is a release: behaviour changed.

- **Network:** the temporary address is noted on disk before the port is touched, and nothing is changed if it cannot be noted. If the address cannot be set, the port is put back at once (automatic address on Windows included). Restoring no longer reports success when the port could not be checked, or when Windows did not turn the automatic address back on. **Start over** is refused until the network is back.
- **The 30 minute limit** on the temporary address waits while a job runs, so it cannot cut a flash or a wait for the router.
- **Backups** are in a folder that ends in `.incomplete` until every partition is checked.
- **Downloads:** a redirect is checked before it is followed.
- **Requests** with a negative or unreadable length are refused, and `Origin` must match the page's own address and port.
- A job that returns no result fails. The report starts with what failed, was skipped or gave a warning.
- **Tests:** `ci/test_routerflasher.py` now runs in the `checks` workflow. Three of its tests had gone stale since 0.2.9 and 0.2.10; two of those ran the real `apt-get`.

## 0.2.10 (2026-12-24)

Installing missing packages shows its progress. This is a release: how apt is run changed.

- apt's lines appear in the Live log as they happen; before, nothing showed until it had finished.
- A progress bar with apt's percentage, the seconds elapsed, and after 20 s of silence "No data for N s. It may have stalled." Nothing is stopped by the warning.
- The job is read by the shared `stream_job` (`shared/confio.py`, new).
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 0.2.9 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Logs:**
  - **Download the log** now saves the whole log file with its older copy (`routerflasher.log`, `.1`), not only the last 5000 lines in memory. New route `GET /api/log/download` (login required); `/api/log?format=txt` stays.
  - **Copy last 200** (was Copy the full log) on the Full log, and new **Download the log** and **Copy last 200** under the Live log. Copies start with a header line.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.2.8 (2026-12-12)

- **Wait for the router says what answers.** Found on a real run with a second router: after the recovery upload, 192.168.1.1 answered again within a minute, but as the U-Boot upload page, not as the new firmware, and Wait only logged "not back yet" for 480 s. Each time an address answers as something other than the new firmware, the log now names it ("192.168.1.1 answers as U-Boot recovery page").
- **Stuck in recovery mode fails early, with the reason.** If the router stays on the recovery page for 2 minutes, Wait stops and says the new firmware did not start, that reset must not be held or stuck, and that Flash can run again, since the recovery page is still waiting for an image.

## 0.2.7 (2026-12-12)

- **Method A on OpenWrt 25.12 no longer fails a flash that started.** Found on a real run: the router printed "Commencing upgrade. Closing all shell sessions." and began flashing, but it closes the ssh session on purpose, so `sysupgrade` ended with "Command failed: ubus call system sysupgrade … (Connection failed)" and exit code 1, and Flash failed "Flash command started". Wait for the router could then not run. "Commencing upgrade" now counts as started, unless the reply also shows a failed image check or another known error.

## 0.2.6 (2026-12-12)

- **Method B keeps 192.168.1.2 until the router is back.** Found on a real run: the recovery upload was accepted, then Restore this PC's network took 192.168.1.2 off the port before the router had restarted. A freshly flashed OpenWrt router is at 192.168.1.1, so the PC could no longer reach it, and Wait for the router gave up after 480 s. Restore now comes after Verify (the order is Flash, Wait for the router, Verify, Restore this PC's network, Report). While Wait runs, the temporary address is put back if the PC's network manager removes it, and a DHCP renew is asked for only when the port has no address of its own. **Restore this PC's network now** still works at any time.
- **Restore passes when the address is already gone.** "Address not found" from `ip addr del` used to fail "Temporary address removed"; gone is what that test wants, so it passes with "it was already gone".
- **The recovery page's answer is in the log.** Flash now records what the page said after the upload (tags removed, first 160 characters).
- **Quieter full log.** Successful `ip -j` and `ssh -V` calls, made every few seconds by the page's refresh, are no longer written to the log while a job runs. They are still logged when they fail.

## 0.2.5 (2026-12-12)

- **Method A's memory check is fair.** Found on a real run: "Router has room in RAM for the image" failed on a 128 MB router. The router's `/tmp` is in RAM, and an earlier try leaves its copy at `/tmp/fw.bin`, so a second try counted that copy against itself. The check now removes an old `/tmp/fw.bin` first, lets the router drop its file cache, and reads `MemAvailable` (or free + buffers + cache that can be freed, leaving out `/tmp` files) instead of free + all cache. It needs the image size plus 30 % or 8 MB, whichever is more.
- **Short of RAM stops before copying.** The copy used to go ahead after a failed check. Now it stops and names the big files in the router's `/tmp` (they use RAM), and says to restart the router and run Find the router again, or to use Method B, which needs no free RAM on the router. If the router's memory cannot be read, it says so and copies anyway.

## 0.2.4 (2026-12-12)

- **Recovery mode keeps its address.** Found on a real run: Put the router in recovery mode waited 240 s and failed with the temporary address set. Unplugging the router's power drops the link, and NetworkManager then removes every address from the port, including 192.168.1.2, so the recovery page at 192.168.1.1 could not be reached. While it waits the step now checks the port every 2 s and puts 192.168.1.2 back when it is gone, and pings and probes go out that port only.
- **A failed wait says what it saw:** the router started normally instead (reset let go too early), something else answers, the link never went down (power not unplugged, or another cable) or never came back, and how many times the address had to be put back.
- **Full log.** A new card under the live log keeps everything since the tool started (the last 5000 lines): every step's start and end, each test, and each command run during a job with its exit code, time and last lines (and any failed command at other times). **Copy the full log** puts it on the clipboard; **Download the log** saves it as text (`/api/log?format=txt`, login needed). The router password is replaced by `***`. It is also written to `routerflasher.log` in the data folder (owner only, kept to 2 MB plus one old file).

## 0.2.3 (2026-12-12)

- **Ticking "I read the label…" counts at once.** The box was saved only by the Save button, and the page's refresh every few seconds put it back to the saved value, so a tick followed by Run this step on Find the router still failed "Model is confirmed". Ticking or unticking now saves it straight away.
- **Run this step saves first.** A typed router address or password, a chosen port or the tick that has not been saved yet is saved before the step runs. Enter in the router password box saves it too.

## 0.2.2 (2026-12-12)

- **Firmware lookup without internet says why.** When both lookups fail because this PC cannot look up names or reach the internet, the Firmware card explains it: if the PC's default route goes to the router (192.168.8.1 or 192.168.1.1), the cable to the router has taken the internet route and the router has none, so unplug the cable for a moment, look up and download, then plug it back in; or plug the router's WAN port into the home network; or use a file from this PC. Seen on a Linux laptop, where the wired port is preferred over Wi-Fi.
- **No offline-only rows.** The known GL.iNet build that the vendor site did not list (3.216, no published hash) is left out of a lookup that failed for want of internet, since it could not be downloaded either.
- **A failed lookup is not kept.** Only a lookup with no errors is reused for 10 minutes.
- **Find the router looks further when nothing answers.** Two new rows on the card:
  - **Other devices seen on *port*** reads the PC's neighbour table for that port (`ip neigh`, or `Get-NetNeighbor` on Windows) and tries up to four addresses that are not the usual ones. A router someone gave another address (for example 192.168.10.1) is found and used from then on. Otherwise it lists what it saw, to type into Router address, or says nothing has talked on the port (router still starting, or the cable in WAN).
  - **The port asks the router for an address**, shown when the port has no address. Linux: what NetworkManager says about the port (unmanaged, no active connection, still asking, or a fixed "manual" address), with the command or setting that fixes it. Windows: whether the port uses DHCP. Only the port's number reaches PowerShell.

## 0.2.1 (2026-12-08)

- **Access code on Linux too.** Each start prints a new code (`XXXX-XXXX-XXXX`) in the terminal, as on Windows, so a Debian PC that uses only `sudo` and has no root password can sign in. The root password still works; the login box says so.
- **Check this PC installs what is missing.** A new row, **Packages this tool needs**, names the Debian packages that are missing (`openssh-client` for ssh and scp, or when ssh is older than 8.4; `iputils-ping`; `iproute2`; `dhcpcd-base` when there is no DHCP client) with the `sudo apt install` line. While any are missing the card shows **Install missing packages**: it runs `apt-get install -y --no-install-recommends` for those packages only (a fixed list, nothing from the page), runs `apt-get update` once if the package lists are too old to find them, then runs the checks again. Debian only; it needs `sudo`. A missing DHCP client stays a warning.

## 0.2.0 (2026-12-07)

Runs on Windows 11 as well as Debian 13: the same file, the same page and steps. It picks the Windows parts when it starts on Windows. Not yet tried on a real Windows PC.

- **Start it** from Terminal opened with **Run as administrator**: `python routerflasher_v0_2_0_20261207.py`, then open http://127.0.0.1:5555. Needs Python 3.10 or newer from python.org and the Windows OpenSSH Client (Settings > System > Optional features).
- **Sign in with an access code.** Windows has no root password to check, so each start prints a new code (`XXXX-XXXX-XXXX`) in the window; dashes, spaces and letter case do not matter. On Debian the PC's root password still works as before.
- **Ports and addresses** come from PowerShell (`Get-NetAdapter -Physical`, `Get-NetIPAddress`, `Get-NetRoute`, `Get-NetIPInterface`), read once and kept for 3 s. Only the port's number reaches a PowerShell command, never its name.
- **Method B's 192.168.1.2.** Windows cannot mix automatic (DHCP) and fixed addresses on one port, so the port's DHCP is turned off, 192.168.1.2/24 is added for this session only (`-PolicyStore ActiveStore`, gone after a reboot), and both are undone afterwards. A port with a fixed address keeps it. If the tool or the PC stops in between, the change is written to `network-change.json` and the next start puts it back; closing the window also puts it back.
- **Probes stay on the router's port** by sending from that port's own address (`ping -S`, bound sockets). Windows `ping` returns success for "Destination host unreachable", so a reply counts only with a TTL in it.
- **Other Windows parts:** the MAC address from `arp -a`, a new address with `ipconfig /renew`, the ssh password passed by a small `askpass.cmd`, known hosts to `NUL`, `scp` given a bare file name (a `C:\` path looks like a host name to it), no console windows popping up, data in `%LOCALAPPDATA%\RouterFlasher`, and the port is not shared with another program (`SO_REUSEADDR` off on Windows).
- **Check this PC** on Windows looks for Windows 11, administrator rights, ssh, scp, ping, PowerShell, ipconfig and arp, and reads `OpenSSH_for_Windows_9.5p1` versions.

## 0.1.1 (2026-12-07)

Fixes found by running the whole checklist against a test router (`routerlab/`): a router in its own network namespace with busybox and dropbear like the real firmware, a fake `sysupgrade`, a U-Boot recovery page, DHCP, real reboots and real timings.

- **Getting an address back works.** `dhclient -1 -timeout 15` failed every time: dhclient 4.4 (Debian 13) has no `-timeout`. It now runs `dhclient -r` then `dhclient -1`, and tries `dhcpcd` (Debian 13's default for ifupdown) and `networkctl renew` too.
- **The router's own default route is normal.** A GL.iNet router hands out itself as the gateway, so its port carries a default route on a laptop. The port was refused as "your internet connection". A default route that points at the router is now accepted; a port whose default route goes anywhere else is only a warning for Method A and still refused for Method B. The port list shows the gateway instead of "your internet".
- **Port choice.** It prefers the port whose gateway is 192.168.8.1, then the only wired port with no default route. It never picks a port whose default route goes elsewhere, and when the router's port has no link it says so ("is the router switched on?").
- **New firmware on a new network.** After flashing stock to OpenWrt the router moves from 192.168.8.1 to 192.168.1.1 while the PC keeps its 12-hour lease. Wait for the router now asks for a new address every 45 s once 20 s have gone by, instead of only when the port had none.
- **A router that is already back** (the PC was still busy getting an address) is noticed at once instead of after 90 s of waiting for it to go offline.
- **Probes stay on the router's port.** Ping, port checks, the web check and the U-Boot upload are bound to the chosen port, so a home network that is also 192.168.1.x is never probed. When nothing answers, Find the router adds a short-lived 192.168.x.2 address to reach a router in U-Boot or on a fresh OpenWrt, then removes it. Method B's temporary address gets route metric 1024, so it does not take over another port's network.
- **An OpenWrt router with no password** (as after a fresh flash) can be backed up and flashed: the router password is needed only when ssh did not already log in.
- **Method B beside an OpenWrt lease.** A 192.168.1.x address handed out by the router that was found is a warning, not a refusal.
- **Messages.** Tests that pass show what they found, not the hint for a failure; the router state is named in words.
- `ROUTERFLASHER_EXTRA_NICS` lets the test lab use its virtual ports.

## 0.1.0 (2026-12-05)

First version. A dashboard for a Debian 13 PC that puts new firmware on a GL.iNet GL-AR300M16 router (16 MB NOR flash, no NAND), one checked step at a time. It is built on the 44helper pieces: the shared root-password login with the strict session tier (2 h idle, 12 h cap), the shared look and Dark/Light switch, and step cards that run as jobs with a live log. It runs on the PC, not on a node, and is not installed by instmon or the installer.

- **Port 5555, this PC only.** It listens on 127.0.0.1 and refuses any other `Host` or `Origin`. Sign in with the PC's root password. Start it with `sudo python3 routerflasher_v0_1_0_20261205.py`.
- **A checklist with tests.** Eleven steps: check this PC, find the router, firmware, method and network, back up, prepare, flash, restore the PC's network, wait, verify, report. Each step runs its tests and shows pass, warn or fail for each one. A step unlocks only when the steps before it passed. Running an earlier step again clears the later ones. After Flash passes, the steps before it are locked. Flash needs the word FLASH typed.
- **Find the router (Where am I?).** Lists the wired ports, checks the cable and that the port is not carrying the PC's internet, then probes 192.168.8.1, 192.168.1.1 and the port's gateway with ping, ports 22, 80 and 443 and the first page. It names the state: GL.iNet stock, OpenWrt, U-Boot recovery page, an unknown web server, or silence, and suggests Method A or B. The same probe is a button that changes nothing. The model is confirmed over ssh (it must say AR300M and show no NAND in `/proc/mtd`) or by a tick box for the label under the router; a router that says it is something else is refused even with the box ticked.
- **Firmware picker.** Looks up OpenWrt (`.versions.json` and the ath79 `profiles.json`, sysupgrade images of the AR300M16/NOR profiles only, NAND and Lite ignored) and GL.iNet (the model page, `.bin` files only, with a hash found next to the link), and lists the known 3.216 build. The PC downloads (only from openwrt.org and gl-inet.com, https only, redirects to other hosts refused, 24 MB cap), compares the SHA-256 with the vendor's value when there is one, and checks the image: a `.bin` (an `.img` is refused), the file name for this model, the size for the flash, and that it is not a web page. A file with no vendor hash is kept as not verified and needs a tick box. A file on the PC can be added to the library instead. A lookup that fails says so and leaves the file route open.
- **Method A (the router boots).** Logs in over ssh with the router password (held in memory only, handed to ssh through `SSH_ASKPASS`, never on a command line, never in the report). Backup reads every flash partition (except `rootfs`, `kernel` and `rootfs_data`, which are inside `firmware`), including `art`, compares each copy with the router's own `sha256sum`, and saves the settings with `sysupgrade -b`. The image is copied with `scp -O`, then `scp`, then an ssh pipe, whichever works (the ones that failed are shown), compared by hash, and tested on the router with `sysupgrade -T` before `sysupgrade -n -v`. Older routers' ssh algorithms are tried when a modern connection is refused.
- **Method B (U-Boot recovery).** Adds 192.168.1.2/24 to the chosen port (it refuses the port with the PC's default route, and a port already holding another 192.168.1.x address), shows the reset-button steps while it waits for the recovery page, reads the page's upload form, and sends the image to it, trying the usual paths if the form is not readable. The address is removed again after the flash (and by a 30-minute timer, on exit and on SIGTERM), and the port is asked for a normal address; the step lists any address that is not back yet.
- **Wait and verify.** Waits for the router to go offline and come back (on 192.168.8.1 or 192.168.1.1), asks the port for an address if it has none, then checks that it answers, that the firmware looks like the kind flashed, that the MAC address is unchanged and, over ssh when a password is set, the version and the Wi-Fi radio. The report is saved as text and JSON in the data folder.
- **Folders.** `/var/lib/routerflasher/` (`firmware/`, `backups/`, `reports/`) for root; `ROUTERFLASHER_DIR` changes it.
- **Tests.** `ci/test_routerflasher.py` runs the whole flow against a fake router, a fake vendor site and a fake network: both methods, the refusals (NAND router, wrong model, wrong or doctored files, hash mismatch, bad backup hash, rejected image, an unreachable router, a port that is the PC's internet, an address clash), the lookup, the scp fallback with stub `ssh` and `scp`, and the page's login and host guards. The tool is in the server and security tests.
- **Not yet checked on a real router.** The vendor page layouts, the U-Boot upload path and the stock GL.iNet page text follow the vendors' documents and what is known of the router, and they are tried in turn rather than assumed. Check them on the real router before relying on the result.
