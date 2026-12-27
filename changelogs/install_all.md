# Installer (install_all) changelog

Current file: `install_all_v7_12_0_20261227.sh`. Newest entries first.

## 7.12.0 (2026-12-27)

Last Heard and DMR_1701_Gateway can be installed and are kept up to date. This is a release: two new tools, and a rule for a Pi that has only DMR_1701_Gateway.

**Last Heard**

- It is part of the whole suite, like Node Recorder and Pibrary: a first install, a replace and `--suite` install it. So [3] Full replace adds it to a node that does not have it.
- On its own: `--tools=lastheard`, `INSTALL_LASTHEARD=1`, or [4] Component install, which asks (no is the default). An upgrade updates it when it is installed and does not add it. `--download-only` fetches its file.

**Pi-Piper**

- The plan, the backup, the reset, the start check and the line that repeats a run now include Pi-Piper. It was installed and updated before, but left out of these.
- `INSTALL_PIPER_DASHBOARD=0` now also leaves it out of the whole suite. It was ignored there.

**DMR_1701_Gateway**

- **Install:** `--tools=dmrgate`, or [4] Component install, which asks (no is the default). It needs its own radio, so it is never part of a first install, `--suite`, a replace or `--download-only`, and those do not mention it.
- **Update:** once installed, it is updated with the other tools.
- **A Pi with only DMR_1701_Gateway** (wifimon and Install Monitor may be there too) does not get the node tools from an update or a replace. `--suite`, `--core`, `--tools=` or Component install still add them.

## 7.11.0 (2026-12-24)

Every step that can wait shows its output, a progress bar and a stall warning. This is a release: how apt, git and each tool's `--install` are run changed.

- **Live output** for apt (no longer `-qq`), the GitHub connection and downloads, the manuals and every tool's `--install`.
- **Progress bar:** apt's own percentage for packages; "step N of M" across the tools being installed; elapsed seconds.
- **Stall warning:** after 20 s with no output or progress, "No data for N s. It may have stalled." Nothing is stopped; Ctrl+C still stops the run. `ASL_DVS_STALL_SEC` changes the 20.
- Without a terminal (instmon, logs) a status line is printed every 20 s instead of a moving bar.
- git and apt error messages are now shown instead of hidden.

## 7.10.0 (2026-12-11)

Old copies retired (phase 4). This is a release: the installer no longer migrates a config from before Node Controller kept it in `/etc/asl_dvs/`.

- **`/etc/dvswitch/dvswitch.conf` is no longer copied** to `/etc/asl_dvs/asl_dvs.conf` on a first install. With no `asl_dvs.conf` the installer asks for the callsign and node number, as on a new node. Node Controller 9.3.129-pi02w no longer does this copy either.

## 7.9.0 (2026-11-21)

Pi-Piper TTS is on by default in the suite installer. This is a release: a new optional tool and a changed default.

- **On by default.** Pi-Piper TTS is installed without a question, interactive or not. Set `INSTALL_PIPER_DASHBOARD=0` to skip it.
- **Not in `--core`.** `--core` still installs only the Dashboard, SysMon, wifimon and 44helper.
- **Options.** `--tools=piper_dashboard` and `INSTALL_PIPER_DASHBOARD=1` select it as before. Its port (8765) is read from `/etc/asl_dvs/piper_dashboard.conf` when present.
- **Nothing else changes.** Terminal Monitor is still asked about on its own.

## 7.8.0 (2026-11-16)

Node Monitor (port 7777) is an optional tool of the installer. This is a release: the installer's behaviour changed. It is a common tool, so this applies to the Pi Zero 2 W and the full build alike.

- **Asked like Node Recorder and Pibrary.** A fresh install, a `--suite` run or `INSTALL_NODEMON=1` installs it; without one of those an interactive run asks "Install Node Monitor? [y/N]" and a run with no terminal skips it. `--core` leaves it out, and `--tools=nodemon` (with `--action=components`) installs it on its own.
- **Its file** `nodemon*.py` is found in the library, downloaded from the stable channel and installed with its own `--install`, like the other optional tools. Node Monitor's port is read from `/etc/asl_dvs/nodemon.conf` after the install.
- **A full upgrade does not add it**, as with the other optional tools; an installed Node Monitor is updated.
- Nothing else changes.

## 7.7.0 (2026-11-14)

A start menu, the Pi it runs on, a planned run with a reset step, and a reset-only repair. This is a release: the installer's behaviour changed. It is a common tool, so this applies to the Pi Zero 2 W and the full build alike.

- **Hardware first.** Each run shows the Pi it is on (`/proc/device-tree/model`). On a Pi Zero 2 W the Dashboard and SysMon are the Pi Zero 2 W builds (`nodecontrol_pi02w`, `sysmon_pi02w`); on any other Pi the full builds. The order is unchanged: `--build=pi02w|full` (new) or `DASH_VARIANT`/`SYSMON_VARIANT`, then the installed copy, then the model. When the installed copy is the other build, the run says so; an interactive run asks whether to switch (default no), and a run without a terminal keeps the installed build.
- **Start menu** (interactive runs): `[1]` Full first install (the whole suite and the manuals; default on a fresh node), `[2]` Full upgrade (installed tools to the newest build of the channel, never older; config kept; nothing added; default on an installed node), `[3]` Full replace (reinstall every tool even when identical, complete the suite, refresh the manuals), `[4]` Component install (tool by tool, as `c` was), `[5]` Reset only, `[q]` Quit. A choice that does not fit (1 on an installed node, 2, 3 or 5 on a fresh one) is asked again. The old keys still work: `y`, `c`, `i` (replace), `u` (upgrade), `n`/`q`. Terminal Monitor is still never part of a full install. instmon is installed when it is missing, as before, and not replaced otherwise (it updates itself).
- **Plan with keyed steps.** Before anything changes, the run lists `[A]` back up (installed files that are replaced, into `/etc/asl_dvs/install_backup/<time>/`, last three kept), `[B]` install, `[C]` manuals, `[D]` RESET, `[E]` check and `[F]` start, the tools and files in each, and what is left out. `Go ahead? [Y/n, or letters to leave out, e.g. C]`: only `C` and `D` can be left out; for a replace, leaving out `D` needs `skip` typed, since a replace without the reset is the usual cause of a bad start. It then prints the line that repeats the run without questions.
- **[D] RESET.** Stops the installed tools in reverse start order, waits for each to stop (and stops one again if its restart rule brought it back), clears failed marks (`systemctl reset-failed`), and deletes the saved sign-ins: the shared `/run/asl_dvs/auth_session.json` (only once the Dashboard and SysMon are both stopped, since a running one would write it back), 44helper's `/run/44helper/sessions.json`, and Terminal Monitor's stale lock files. Everyone signs in again. A service you stopped stays stopped; a stopped-by-you mark on a running service is ignored, as before. A service Quiet System paused is left alone. When instmon is the program running the installer (its Install button), instmon is not stopped. The root password, its hash and the lockout counters are not touched.
- **[E] Checks before each start** (when the reset ran): the file passes a syntax check (now without writing a `__pycache__` folder), the tool's port is free (waits up to 5 s; a port another program holds is named with its owner), and its config is readable text (a damaged one is reported and left in place, never moved or reseeded; a Dashboard config without `asl_node` or `callsign` gets a warning only). A tool that fails is not installed this time and not started; the others go on, and the end of the run lists it.
- **[F] Start and check.** One `daemon-reload`, then each tool in order (Dashboard, SysMon, wifimon, 44helper, Pibrary, Node Talker, Node Recorder, Terminal Monitor, instmon) is started if it is not running and checked; on a Pi Zero 2 W, Node Talker and Node Recorder wait a moment first. A tool that does not start is reported with the last lines of its log instead of a bare warning, and the run does not hang (each start is bounded).
- **[C] Manuals.** A full first install and a full replace (and a component install, when asked) download the manuals instmon shows (`ASL-DVS_*_Manual.pdf` and `ASL-DVS_*_Guide.pdf` in `docs/`, up to 64 MB each) into instmon's library (`instmon_library/docs`), by the same rules as instmon: the file must match GitHub's file list and be a PDF, an identical file is not downloaded again, and a manual you deleted in instmon stays deleted (a replace asks whether to restore them). instmon's first-fetch mark is written. Offline, the step is skipped.
- **`--reset-only`** (and `[5]`): the reset, the checks and the start on a running node, with a before and after table. Nothing is installed or downloaded. It refuses on a node with nothing installed, and ends with exit status 1 when a tool did not start.
- **Unattended runs:** `--non-interactive --action=first|upgrade|replace|components`, `--tools=a,b,c` (with `components`; `manuals` is an item), `--build=pi02w|full`, `--reset`/`--no-reset`, `--no-manuals`, `--steps=` (only `C` and `D` can be left out). Without a terminal the reset runs only when asked for; `--action=replace` without a terminal needs `--reset` or `--no-reset`.
- **Compatible:** without a terminal and without `--action` or `--reset-only` (instmon's Install button, scripts, the one-line install piped without a terminal) the run is the same as 7.6.0: no menu, no plan, no reset. An interactive fresh run with `--core` or `--suite` also runs as before. `bootstrap.sh` needs no change.

Tests: `ci/test_installers.py` (74 tests). New: the menu on a fresh and an installed node, Enter, the old keys, a choice that does not fit, upgrade adds nothing and never downgrades, replace reinstalls, backs up and completes the suite, replace without a terminal needs a reset choice, dropping the reset from a replace needs `skip`, the printed line repeats the same plan, a run without flags as 7.6.0, `--steps`; reset only (sign-ins cleared, stopped-by-you kept, an old mark ignored, menu 5, an empty node, instmon running the installer, Quiet System, a unit that will not start, a port in use, a damaged config, an upgrade that holds a tool); manuals (saved, not a PDF, deleted kept out, `--no-manuals`); a Pi Zero 2 W, another Pi, an installed full build on a Pi Zero 2 W. The test stand-in for `systemctl` learned `reset-failed` and a unit that will not start.

## 7.6.0 (2026-11-12)

A fresh node gets the whole suite. This is a release: the installer's behaviour changed.

- **Fresh node: the whole suite is the default.** When none of the Dashboard, SysMon, wifimon, 44helper, Node Talker, Node Recorder, Pibrary or Terminal Monitor is installed (instmon alone does not count), the installer asks once: "Install the whole suite? [Y/n/c]". Enter or `y` installs the Dashboard, SysMon, wifimon, 44helper, Node Talker, Node Recorder and Pibrary (and instmon when it is missing), downloading what is not on the Pi, with no version questions: the newest file of each is used. `c` goes tool by tool as before. `n` quits.
- **Without a terminal** (`--non-interactive`, or run from another program) a fresh node also gets the whole suite. **`--core`** keeps a fresh install to the Dashboard, SysMon, wifimon and 44helper, with the optional tools only when asked for (`INSTALL_*=1`), as 7.5.0 did.
- **Terminal Monitor is unchanged:** never part of the suite. It keeps its own question (default no), `--with-termon` or `INSTALL_TERMON=1`.
- **Needed programs are offered, not just installed.** Preflight lists what is missing of git (downloads), openssl (the HTTPS pages of Node Talker, Node Recorder and Terminal Monitor) and iproute2 (the port checks) and asks once: "Install … with apt? [Y/n]". No to git carries on with the files on the Pi and does not ask again. A missing python3 gets the same offer instead of stopping. Without a terminal nothing changed: git is installed when a download needs it, and the others get a warning naming the package.
- **"Existing installation" sees every tool.** A node with only Node Recorder, Pibrary or Terminal Monitor is no longer called a fresh install, and the list shows them.
- **`bootstrap.sh`** (new, see its changelog) is the one-line install: `curl -fsSL https://raw.githubusercontent.com/kd8pgk/ASL-DVS/main/bootstrap.sh | sudo bash`.
- Compatible: on a node that has any tool installed the run is as before. The one change for scripted runs is on a fresh node, where the optional tools are now installed unless `--core` is given.

Tests: `ci/test_installers.py` (47 tests). New: a fresh node with and without a terminal, `--core`, Enter, `c` and `n` at the question, yes to Terminal Monitor, a node with only an optional tool, a fresh download from the stable list; git missing with yes and with no, several missing programs in one question, a run without a terminal; and nine for `bootstrap.sh`. The question tests run the installer on a pseudo-terminal with a stand-in `apt-get`.

## 7.5.0 (2026-11-10)

Last step of the "available but opt-in" plan. This is a release: the installer's behaviour changed.

- **Terminal Monitor, Node Recorder and Pibrary are optional items,** like Node Talker. A tool that is not installed is skipped unless you ask for it: `INSTALL_TERMON=1` (or `--with-termon`), `INSTALL_NODERECORDER=1`, `INSTALL_PIBRARY=1`, or a yes at the prompt (the default is no). The Terminal Monitor prompt says it gives a root shell to anyone on the LAN who knows the password. Each is found, downloaded if missing, syntax-checked, port-checked (new installs), installed with its own `--install`, checked and listed with its address (Terminal Monitor and Node Recorder show `https://`). An installed one is updated like wifimon or 44helper.
- **`--suite`** asks for Node Talker, Node Recorder and Pibrary without prompting. It never asks for Terminal Monitor: that always needs its own yes (`--with-termon`, `INSTALL_TERMON=1` or the prompt).
- **`--download-only`** fetches the files of every tool that is not installed (Dashboard and SysMon in the build for this Pi, wifimon, 44helper, Node Talker, Node Recorder, Pibrary, Terminal Monitor) into the instmon library for the chosen channel (`ASL_DVS_CHANNEL`, Stable by default) and installs, enables and starts nothing. Installed tools, and tools that already have a file in the library, are not touched. On Stable a tool that is not on the stable list yet is not downloaded ("has no stable build yet"), where the normal run still falls back to the newest file on main for the core tools; the new optional tools are strict on Stable in every mode. It fails if GitHub cannot be reached and refuses to run with `--offline`. The same checks as before apply: the stable list's commit and blob, a syntax check, and the Pi Zero 2 W or full build.
- **A service you stopped stays stopped.** In an update or reinstall of a tool that was already installed, the installer asks first: is the service not running, and either marked stopped by you in instmon (Stop) or disabled? Quiet System's own pauses do not count, and a service that is running (even with an old mark) or that merely crashed is updated and started as before. A stopped one is installed and then stopped again (and disabled again if it was disabled); the check at the end says "stopped, as you had it" instead of warning that it did not start. Applies to every tool the installer installs. A tool's own `--install` still starts its service for a moment before it is stopped again.
- `ASL_DVS_GIT_URL` points the download at another git address (a mirror, or a local copy for tests). The default is unchanged.
- The addresses printed at the end no longer start with "ASL-DVS" in the Dashboard and System Monitor lines.
- Compatible: with no new flag or variable the run is as before, apart from the three new optional items being skipped when they are not installed.

Tests: `ci/test_installers.py` (26 tests, run as root on a clean machine with stubbed services and a local git repo standing in for GitHub): the optional tools skipped unless asked for, the variable and the flag, the suite with and without Terminal Monitor, an installed tool updated, nothing found; stopped-by-you in every case (running, marked, disabled, crashed, Quiet-paused, old mark, damaged mark file, optional tools); download-only on Stable and Testing, an installed tool left alone, a file already in the library, a list entry that does not match, no network, `--offline`.

## 7.4.0 (2026-10-20)

- **Node Listen is now Node Talker.**
  - The installer finds either file (`nodetalker*.py` or `nodelisten*.py`),
    downloads under the stable key `nodetalker`, and sees Node Talker as
    installed whether it runs as `nodetalker` or as the older `nodelisten`
    service.
  - It reads the port from `nodetalker.conf`, or from `nodelisten.conf`
    before the update.
  - `INSTALL_NODETALKER=1` installs it non-interactively; `INSTALL_NODELISTEN`
    still works.
  - Over Node Listen, Node Talker's own `--install` moves the settings and
    retires the old service.
- **Going back to Node Listen.** When the file you pick is a `nodelisten*.py`
  and Node Talker is installed, the installer runs Node Talker's
  `--uninstall` first. This keeps the two from running side by side on port
  8993. The settings and favorites stay.
- Prompts, headers and the summary say Node Talker.

## 7.3.1 (2026-10-20)

- **No silent downgrade.** When an installed tool with no file on the Pi is
  updated from GitHub, the download's version is compared with the installed
  one. If the download is older (for example stable wifimon 5.34.0 over an
  installed 5.39.0.1), the installer says so and asks "Install the older
  version? [y/N]". No removes the download and leaves the tool as it is.
- **A failed stable download no longer falls back to `main`.** If the stable
  build can't be fetched or doesn't match `channels/stable.json`, that tool is
  skipped with a warning. `main` is used only for a tool that has no stable
  build at all (Node Listen today), or with `ASL_DVS_CHANNEL=testing`.
- **Copies in `/tmp` don't stop a download.** The check for a missing file
  ignores `/tmp`, where the installer stages copies from earlier runs. Those
  copies are still listed when you pick a version.
- The `channels/stable.json` file name, commit and blob are checked before use
  (a plain file name, hex commit and blob ids). Its Python helpers run with
  `python3 -I`.

## 7.3.0 (2026-10-20)

- **Downloads missing files from GitHub.** For each tool it looks in the usual
  places (the script's folder, the current folder, `/root`, `/home/pi`, the
  `sudo` user's home, `/tmp` and the tool's instmon library folder). A tool with
  no file there is downloaded from `github.com/kd8pgk/ASL-DVS` into its instmon
  library folder, then picked and installed as before.
  - The Dashboard and SysMon download the build the installer already chose
    (Pi Zero 2 W or full).
  - Channel: stable by default (the file and commit in `channels/stable.json`,
    checked against its blob). A tool with no stable build yet uses the newest
    file on `main`. `ASL_DVS_CHANNEL=testing` takes every file from `main`.
    `ASL_DVS_REPO` sets another repo.
  - Each download gets a syntax check and a build check (`-pi02w` or not). A
    file that fails is removed and that tool is skipped.
  - git is installed (`apt-get install git`) only when a download is needed
    and git is missing. If git or GitHub can't be reached, the installer goes
    on with the files it has.
  - A tool that is installed but has no file is left as it is. Interactive runs
    ask "Download the stable build from GitHub and update …? [y/N]". Runs
    from instmon (non-interactive) never update it this way.
  - Node Listen: the "Install Node Listen?" question is asked even with no
    local file, since it can be downloaded.
  - `--offline` (or `--no-download`) turns downloads off.
- **Installs instmon** when `/usr/local/bin/instmon.py` is missing, before the
  other tools, from a local `instmon*.py` file or from GitHub. It shows in the
  port check, the startup check, the URLs and the service commands. An installed
  instmon is left alone (it updates itself).

## 7.2.0 (2026-10-18)

- **Node Listen** (`nodelisten_v….py`, port 8993) is a new, optional step after
  44helper.
  - Already installed: it is found, version-picked and updated like the other tools.
  - Not installed: the installer asks "Install Node Listen? [y/N]" (default no) when a
    `nodelisten*.py` file is around. Non-interactive runs skip it unless
    `INSTALL_NODELISTEN=1` (or `y` / `yes` / `true`) is set.
  - It installs with the file's own `--install`, checks its port (read from
    `/etc/asl_dvs/nodelisten.conf`, default 8993), and shows in the existing-install
    list, the startup check, the URLs and the service commands.
- Moves to the three-part version numbers (7.1 -> 7.2.0).

## 7.1 (2026-10-12)

- Renamed `install_all_v….sh` (was `install_asl_dvs_v….sh`); the title line
  instmon reads is now `# install_all.sh  v7.1`. instmon 2.43.0 runs it as the
  installer.
- The Dashboard is now `nodecontrol`: files `nodecontrol[_pi02w]_v….py`, unit
  `nodecontrol.service`, program `/usr/local/bin/nodecontrol.py`. The installer
  finds the old `asl_dvs_dashboard[_pi02w]_v….py` files too, and on a node not
  yet switched it shows and checks `asl_dvs_dashboard`.
- 44helper is found as `44helper_v….py` as well as `asl_dvs_m17_44helper_v….py`.
- The file search takes several names per tool (and several to leave out).
- Installing an old-named Dashboard over `nodecontrol` (for example going back a
  version) first stops and removes `nodecontrol.service`, its
  `/usr/local/bin/nodecontrol.py` link and `/usr/local/lib/asl_dvs/nodecontrol/`,
  so two dashboards never share port 8989 and nothing stale is left.
- The startup check and the service list at the end name whichever Dashboard
  unit is installed after the run.
- Tested in a container with `systemctl` and `ss` stubbed, starting from a node
  installed from the previous files (`asl_dvs_dashboard.service`, 44helper
  0.0.180): the update moves the Dashboard to `nodecontrol.service` and renames
  44helper; a second run finds everything up to date; installing the old
  Dashboard over it retires `nodecontrol` cleanly and a run after that sees the
  old Dashboard as installed; `uninstall_all` then removes everything.

## 7.0 (2026-10-12)

Every tool now installs itself the same way, so the installer only finds the
files and hands each one to its own `--install`.

- The Dashboard and SysMon are installed with `python3 <file> --install`, the
  same as wifimon and 44helper already were. Each tool puts its file in
  `/usr/local/lib/asl_dvs/<tool>/`, links `/usr/local/bin/<tool>.py` to it, and
  writes, enables and restarts its own unit. Before, the installer copied these
  two over the `/usr/local/bin` path itself and wrote its own unit
  (`Restart=on-failure`, no systemd watchdog), which differed from the tools'
  own.
- Callsign and node setup on a new node, and moving an old
  `/etc/dvswitch/dvswitch.conf`, still happen here, before the tool installs.
- The installer no longer writes `/usr/local/bin/asl_dvs_launch.py`; the tools
  that use it write it. Its copy of the launcher text is gone.
- 44helper is found at `/usr/local/bin/44helper.py` (44helper 0.0.180 and
  later), or at `/opt/44helper/asl_dvs_m17_44helper.py` on an older install.
- wifimon's page (port 8991) is listed with the other URLs at the end, and its
  start is checked on that port.
- Removed: the M17/Zello dashboard and SVX Dashboard steps (no longer in the
  repo). Removing an old Watchdog stays.
- Tested in a container with `systemctl` and `ss` stubbed: an update over an
  old layout (Pi Zero 2 W Dashboard in the old flat folder, plain SysMon and
  wifimon in `/usr/local/bin`, 44helper in `/opt`), a second run that finds
  everything up to date, and a fresh full-build install that writes both seed
  configs.

## 6.6 (2026-10-06)

- Launcher version 2 (`/usr/local/bin/asl_dvs_launch.py`, the same file every ASL-DVS `--install` writes) adds three memory savers, each with an off switch. Create the file and restart the service to turn one off; delete it and restart to turn it back on.
  - `python3 -OO`: drops docstrings from the loaded code. Off: `/etc/asl_dvs/launch_no_optimize`
  - `MALLOC_ARENA_MAX=2`: at most 2 malloc pools instead of up to 8 per CPU core. Off: `/etc/asl_dvs/launch_no_arena_cap`
  - `malloc_trim`: 1 minute after start, then every 5 minutes, freed memory is handed back to Linux. Off: `/etc/asl_dvs/launch_no_trim`
  
  The service files are unchanged: the launcher starts Python once more with `-OO` and `MALLOC_ARENA_MAX` (same PID, so systemd notify and watchdog are not affected). The launcher itself is comment-stripped too.

- Repo copy is comment-stripped. The change history that was in the file's comments now lives in this changelog. The title line (`# install_asl_dvs_dashboard.sh  v6.6 ...`) stays: instmon reads the script's version from it.


## Earlier history

Carried over unchanged from the comments of the files below.

### install_asl_dvs_v6_6_20261006.sh (header comments)

```text
install_asl_dvs_dashboard.sh  v6.6  (2026-10-06)
Build: common (all nodes, including Pi Zero 2 W)
Installs or updates:
  ASL-DVS Node Control Dashboard  (port 8989)
  ASL-DVS-M17 Node Control Dashboard (M17/Zello fork, port 8989)
  ASL-DVS SysMon                  (port 9999)
  wifimon  — WiFi/voltage watchdog (no web UI, no port)
  44helper — 44Net Connect / firewall / router dashboard (port 9997)
  SVX Dashboard — standalone SVXLink node controller (port 8991)
  (asl_dvs_watchdog is retired as of v6.4 -- an installed copy is
   removed, see the v6.4 note below)

  Dashboard and its M17/Zello fork are two separate builds of the SAME
  role — pick whichever one file you actually deploy on a given node,
  not both. They share port 8989 and (not by accident) the exact same
  config file, /etc/asl_dvs/asl_dvs.conf; running both at once on one
  node will fight over the port. This installer will happily stage and
  install both if both are found, but it does not stop you from doing
  that, so don't unless you've moved one to a different port yourself.

Usage:
  sudo bash install_asl_dvs_dashboard.sh
  sudo bash install_asl_dvs_dashboard.sh --non-interactive   (or --auto, -y)

Searches the current directory, common locations, AND the instmon
web installer's staging library for:
  asl_dvs_dashboard*.py
  sysmon*.py
  wifimon*.py
  asl_dvs_m17_44helper*.py
Each component is optional — any subset may be installed.

v5.3: Added the instmon library subfolders to the discovery search
path (${INSTMON_LIBRARY_DIR:-/etc/asl_dvs/instmon_library}/dashboard
and .../sysmon), so files staged via instmon's "Upload & stage"
button show up here too, without needing to be copied to /tmp or
/root by hand first. Override the library root with the
INSTMON_LIBRARY_DIR env var if instmon is configured with a
non-default path on this node.

v5.4: Added a non-interactive mode. Previously every `read -r -p
... </dev/tty` prompt would just hang forever when this script was
run from a backgrounded subprocess with no attached terminal --
exactly what instmon's "Run Script" button does (Python's
subprocess.Popen gives it no tty). Non-interactive mode is
auto-detected whenever stdin isn't a terminal (covers the instmon
case with zero cooperation needed from the caller), and can also be
forced manually with --non-interactive / --auto / -y for testing.
In this mode:
  - version selection always takes the newest staged file
  - "reinstall anyway?" on an up-to-date file defaults to skip (n)
  - operation mode defaults to "update" if an existing install is
    found, "install" otherwise (never prompts, never quits)
  - first-run callsign/node/label prompts are replaced by the
    AUTO_CALLSIGN / AUTO_NODE / AUTO_LABEL environment variables.
    If a first-run config is needed and AUTO_CALLSIGN or AUTO_NODE
    is missing, the script dies with a clear message instead of
    hanging -- there's no safe default identity to invent.

v6.0: Added wifimon and 44helper as installable components, so this
is now the single entry point for the whole fleet instead of just
dashboard+sysmon.

  DESIGN NOTE — dashboard/sysmon vs. wifimon/44helper install path:
  Dashboard and sysmon are installed the original way: this script
  copies the binary and writes the systemd unit itself (write_service()
  below). wifimon and 44helper are NOT installed that way — instead
  this script shells out to each script's own embedded
  `python3 <file> --install`. Reason: those two already ship a correct,
  self-contained installer (own bin path — /usr/local/bin for wifimon,
  /opt/44helper for 44helper — own service unit content, e.g. wifimon's
  Nice/OOMScoreAdjust priorities), and reimplementing that in bash would
  mean maintaining two copies of each unit file that could drift apart.
  Both self-installers were audited safe for unattended use: 44helper's
  --install has no interactive input() calls anywhere in its path;
  wifimon's install_service() only reaches an interactive prompt when
  stdin is a tty (guarded internally), so it never hangs when this
  script runs non-interactively. Both self-installers' `enable --now`
  bug (the same STFU-visibility-class bug found in the dashboard —
  re-running --install was a no-op on an already-active service,
  leaving the old process in memory) is fixed as of wifimon v4.4,
  asl_dvs_dashboard v7.777, sysmon v6.5.4, and 44helper v0.0.11 — this
  installer's own "install all, including silent auto-install" promise
  depends on that fix, so treat any of the four falling below those
  versions as a blocker, not a cosmetic issue.

  wifimon has no web UI/port; its config (WiFi networks/PSKs) is
  intentionally NOT seeded by this installer — that stays wifimon's
  own job via --setup-wifi, run manually after install. 44helper's
  config also self-initializes with defaults on first run; no identity
  seeding needed for either (AUTO_CALLSIGN/AUTO_NODE only apply to
  dashboard/sysmon, unchanged from v5.4).

v6.1: Added asl_dvs_watchdog as a fifth delegated self-installer,
  same pattern as wifimon/44helper — this script never writes its
  unit files directly, it shells out to the watchdog's own
  `bash <file> --install`. Unlike wifimon/44helper the watchdog has
  no persistent daemon of its own (it's a oneshot + timer pair), so
  there's no equivalent of the "enable --now is a no-op on an
  already-active unit" bug class to worry about here — every timer
  firing re-execs whatever binary currently sits at
  /usr/local/bin/asl_dvs_watchdog.sh, so a fresh --install always
  takes effect on the very next check regardless of what was running
  before. No identity seeding needed (no config file at all).

v6.2: Added the M17/Zello dashboard fork (asl_dvs_m17_dashboard.py) as
  a sixth delegated self-installer, now that it ships its own
  --install/--uninstall (as of its own v7.753-zello) instead of the
  old manual-cp-only deploy path. It follows the exact same delegation
  pattern as wifimon/44helper/watchdog above: this script only
  discovers, stages, and syntax-checks the file, then shells out to
  `python3 <file> --install`, which does its own copy + symlink +
  service unit (Type=notify, WatchdogSec=30) + enable + restart. No
  identity seeding here either — it shares asl_dvs.conf with the
  regular dashboard and reads/writes it the same way that dashboard
  does, so if a seed config was already written for one fork the other
  picks it straight up with no separate prompt.

v6.3: Added SVX Dashboard (svx_dashboard.py) as a seventh delegated
  self-installer, same pattern as wifimon/44helper/M17-dash above: this
  script only discovers, stages, and syntax-checks the file, then shells
  out to `python3 <file> --install`, which does its own copy + symlink +
  service unit + enable + restart (see svx_dashboard's own
  install_service()). Own, separate config file (not the shared
  asl_dvs.conf), so no identity seeding. Port 8991 — deliberately chosen
  to avoid instmon's own 8990, which svx_dashboard's PORT constant used
  to collide with before that was fixed upstream.

v6.4: asl_dvs_watchdog retired.  The dashboard's own unit already has
  Restart=always + WatchdogSec=30 (systemd restarts it if it dies or
  hangs), so the external curl watchdog added little, and v2.2 of it
  restarted a healthy v9.x dashboard every ~50 s because /api/status
  now needs a login.  This installer no longer finds, stages or
  installs asl_dvs_watchdog*.sh; instead, on every run, it stops,
  disables and deletes any installed watchdog timer/service (including
  instance-suffixed ones) and /usr/local/bin/asl_dvs_watchdog*.sh.
  Staged copies in the instmon library are left alone and ignored.

v6.5: SysMon and Dashboard build choice.  Each now comes in two builds
  that match the same file pattern: the full one (sysmon_v*.py,
  asl_dvs_dashboard_v*.py) and the lighter Pi Zero 2 W one
  (sysmon_pi02w_v*.py, asl_dvs_dashboard_pi02w_v*.py, VERSION
  "x.y.z-pi02w").  Picking the newest file by date could put either on
  either kind of Pi, so the build is chosen first, per component, and
  only that build's files are offered:
    1. SYSMON_VARIANT / DASH_VARIANT = pi02w or full, if set;
    2. otherwise the build already installed (its VERSION line);
    3. otherwise pi02w on a "Raspberry Pi Zero 2 W" (device-tree
       model), full on anything else.
  Every ASL-DVS file names its build in a header line: "Build: Pi Zero
  2 W fork of vX.Y.Z" for a fork (also _pi02w_ in the file name and
  -pi02w on its VERSION) or "Build: common (all nodes, including Pi Zero
  2 W)" for a tool every node runs.
  No file of the chosen build found -> that component is not installed
  (with a warning saying how to override); the other build is never
  substituted.
  A Pi02w build is started through /usr/local/bin/asl_dvs_launch.py
  (written here, same file the Pi02w builds' own --install writes):
  run directly, Python compiles the whole file on every start and keeps
  that memory (sysmon ~54 MB, dashboard ~45 MB); started through the
  launcher it is imported, so Python saves the compiled copy in
  __pycache__ and reuses it (~26 MB and ~25 MB, twice as fast to start).

v6.6: Launcher version 2 (the same file every ASL-DVS --install writes):
  three memory savers, each with an off switch -- python3 -OO (drops
  docstrings from the loaded code; off: /etc/asl_dvs/launch_no_optimize),
  MALLOC_ARENA_MAX=2 (at most 2 malloc pools instead of up to 8 per CPU
  core; off: /etc/asl_dvs/launch_no_arena_cap) and malloc_trim every 5
  minutes (freed memory handed back to Linux; off:
  /etc/asl_dvs/launch_no_trim).  Create the file and restart the service
  to turn one off.  The service files are unchanged; the launcher starts
  Python once more with -OO and MALLOC_ARENA_MAX (same PID).
```
