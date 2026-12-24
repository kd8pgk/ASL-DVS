# Terminal Monitor (termon) changelog

Current file: `termon_v0_2_11_20261224.py`. Newest entries first.

## 0.2.11 (2026-12-24)

Installing a package shows a progress bar and says when it stops moving. This is a release: how apt is run changed.

- **Install:** apt's percentage as a bar, the seconds elapsed, and after 20 s with nothing new "No data for N s. It may have stalled." Nothing is stopped by the warning.
- `apt-get update` is no longer run with `-qq`, so its lines appear.
- **Login:** the cursor goes to the password box whenever the login screen shows (`login_focus_inject`).

## 0.2.10 (2026-12-11)

Old copies retired (phase 4). This is a release: files the tool used to keep for old versions are no longer written or read.

- **Node Listen service name retired.** Only `nodetalker.service` is checked (the `nodelisten.service` name is an alias of it).

## 0.2.9 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Saving settings keeps what it does not know.** The settings file is now updated in place with the shared `ini_update` (`shared/confio.py`): the tool's own keys get their new values and any missing key is added at the end of its section, while comments, other sections and keys this version does not know are left as they were. A key that a newer version wrote is no longer dropped when an older version saves. A file that cannot be read as settings at all is still written fresh. A line break in a value is folded onto one line, so a value can never add a key or a section.

## 0.2.8 (2026-12-01)

Shared file writing and firewall code. This is a release: these functions changed.

- **File writes** use the shared `atomic_write` from `shared/confio.py` through a small `_atomic_write` that still makes the folder first. A rewritten file keeps its owner, the temporary file gets a random name and is never followed through a link, and the folder is synced after the rename.
- **Firewall** opening and closing use the shared `firewall_backend`, `open_firewall_port` and `close_firewall_port`. A failing `ufw` or `firewall-cmd` is still reported as a firewall message instead of stopping the install or the port change (`_fw_open` and `_fw_close` catch it). The message for no active firewall when closing now reads "so there is no 7878/tcp rule to close".

## 0.2.7 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `_verify_account_password` is now a one-line wrapper around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is logged and the login is refused, as before. A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** (`sd_notify`) is the shared `sd_notify`: a 2-second send timeout and a True/False answer. A failed notify is no longer written to the log (the watchdog would repeat it every few seconds).

## 0.2.6 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check did not hold a lock around it, so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.

## 0.2.5 (2026-11-13)

Terminal Monitor's login sessions follow the common model (`shared/confio.py`, the same code as the other tools). This is a release: the server's session rules changed.

- **Tier: strict.** A session ends after 2 hours without use and never lasts more than 12 hours in all, as before. The session store now uses the shared code: only a hash of each key is kept, at most 50 sessions, and the optional "bind to the address" switch still works.
- **Any Sign out ends every session** and closes every terminal. The separate "Sign out everywhere" button and its `/api/logout_all` route are gone.
- **A password change ends every session.** The helper (which can read the shell account's password entry) hands the page only a one-way stamp of it; if the helper cannot answer, the last stamp is kept.
- **Kept stricter on purpose** (Terminal Monitor gives a root shell): the cookie is still a browser-session cookie with no Max-Age (it ends when the browser closes), and failed logins still double up to 15 minutes (the common model's cap is 5 minutes), group an IPv6 /64 as one source, and slow every login when many sources fail at once.
- **Nothing else changes.** Same password, same login request.

## 0.2.4 (2026-11-09)

- **btop++ starts at 100 ms instead of 2000 ms.** The Monitor page now starts btop with `--update 100`, so its refresh rate is 100 ms from the first screen (btop's own header shows `100ms`). It is btop's starting rate only: the user's own `btop.conf` is not changed (checked: btop writes `update_ms = 2000` back on exit), and the `-` and `+` keys in btop still change it while it runs.
- **Setting.** `btop_update_ms` in `/etc/asl_dvs/termon.conf` (default 100, kept between 100 and 10000; anything else falls back to 100). Restart the monitor program to apply a change.
- **Older btop is safe.** The first time, termon asks the installed btop whether it knows `--update` (`btop --help`). If it does not, or the check fails, btop is started plain, as before. top and htop are not changed.
- **Cost to know about.** At 100 ms btop sends about ten times more screen data (measured: 618 KB against 63 KB in 4 seconds, about 150 KB/s) and uses more CPU on the node and in the browser than at 2000 ms. On a Pi Zero 2 W raise `btop_update_ms` if the page feels slow.
- This is a release: Python behaviour changed.

Tests: btop started with `--update 100` by default, a configured rate used, range clamping, an older btop without the option started plain, a failing help check, top unchanged, the support check made once, the real btop 1.3.0 accepted the option when installed (`ci/test_termon.py`).

## 0.2.3 (2026-11-09)

Fix: the page did not answer from the LAN on a node with an active firewall. Node Talker, Node Recorder and Pibrary open their own port when they install; Terminal Monitor did not, so ufw or firewalld refused the connection ("Unable to connect" in the browser) while instmon's Go button, which tests from the node itself, stayed enabled. This is a release: Python behaviour changed.

- **`--install` opens the port.** After the services start it opens the configured port (7878 unless changed) in the active firewall and prints what it did. ufw (rule `PORT/tcp`) and firewalld (the default zone, now and permanently) are supported; firewalld wins if both are there. With no active firewall, or a ufw whose default already allows incoming traffic, it changes nothing. If the firewall refuses, the install still finishes and says to open the port by hand.
- **`--uninstall` closes it.** Only the termon port rule is removed; other rules are left alone. It says so when the port was not open.
- **Changing the port in Setup moves the rule.** The new port is opened first, then the old one is closed, so the page is reachable on the new address as soon as it restarts. The same-port case touches nothing.
- Existing nodes: run `sudo python3 termon_v0_2_3_20261109.py --install` once, or open the port by hand (`sudo ufw allow 7878/tcp`, or `sudo firewall-cmd --permanent --add-port=7878/tcp && sudo firewall-cmd --reload`).
- Same behaviour and the same functions as Node Talker's firewall code; the rule opens the port to any source, as theirs does. Terminal Monitor itself still refuses anything that is not on the LAN.

Tests: ufw and firewalld stubs that keep real state (`ci/fixtures/firewall/bin`): open once, already open, other rules untouched, default-allow, refusal reported not raised, inactive ufw, firewalld, both installed, no tools, port change and same port (`ci/test_termon.py`); install and uninstall with the ufw stub checking the rule and the printed line (`ci/test_install.py`).

## 0.2.2 (2026-11-09)

Release C of the hardening plan: install checks, a quieter front door and cleanup. Python and page JavaScript behaviour changed, so this is a release.

- **The root helper checks its own file.** It runs this file as root, so at start it refuses to run if the file, or any folder above it, belongs to someone other than root or can be changed by group or others (a sticky folder such as `/tmp` is fine above a root-owned file). Followed through symlinks.
- **`--install` checks its source first.** It refuses a file that group or others can write, or that belongs to anyone but root or the user running `sudo`, before it touches anything on the node. After copying it compares the SHA-256 of the copy with the source, makes the install folder and the copy root-owned and 0755, and stops if they differ.
- **Quieter front door.** `/api/health` answers only `{"ok": true}` and `/api/whoami` only `ok` and `logged_in`; no name or version. The page no longer carries the version (it appears after sign-in, from Setup). The `Server` header says `http`, with no software name or Python version, also on error replies.
- **Terminals left behind.** The helper records each terminal's process number and start time in `/run/termon-helper/pids.json`. A new helper ends any that are still running with the same start time (a reused process number is left alone). The unit has `TimeoutStopSec=10`. Checked: a terminal ends when the web side goes away (its pty hangs up), including a hard kill of the web process. A program that ignores the hangup, such as one started with `nohup`, is still ended by the helper's control group when the service stops.
- **Not changed here, on purpose:** checking the file against the repo's SHA-256 before installing it from the installer or instmon. Those are common tools shared with the full build; it is a separate change.

Tests: the file and folder rules (modes, owner, symlink, sticky), refusing a writable `--install` source before touching the system, quiet health and whoami and headers, the pid record and the leftover kill (a reused number is left alone, garbage in the file is ignored), a terminal ending when its master closes (`ci/test_termon.py`).

## 0.2.1 (2026-11-09)

Release B of the hardening plan: certificate trust and session limits. Python and page JavaScript behaviour changed, so this is a release.

- **Certificate fingerprint.** The Setup card shows the certificate's SHA-256 fingerprint. It is also written to the journal at start and printed by `--install`, so you can compare it with what the browser shows the first time you accept it. It is not on the login page on purpose: a man in the middle would show their own.
- **Download and replace.** A Download link (`/api/cert.pem`, needs a sign-in, certificate only, never the key) for installing it on a phone. A "New certificate" button asks the root helper to make a new one; the old one is kept until the new one exists, the key stays 0600 and owned by the web user, and the page restarts.
- **Absolute session limit.** A sign-in now also ends 12 hours after it started, whatever its activity. The 2-hour idle limit stays. The Setup card says both.
- **Sign out everywhere.** A button in Setup ends every sign-in, in every browser, and closes every terminal.
- **Tie a sign-in to its address.** An option in Setup, off by default. When on, a sign-in used from another address (IPv6 compared by /64, IPv4-mapped addresses as IPv4) is ended at once and logged. Switching networks on a phone then means signing in again, which is why it is off by default. Saved as `bind_session_ip` in the config.
- **`style-src 'unsafe-inline'` stays.** Tried without it in Chromium: xterm.js and the page's own styles produced dozens of violations. Script execution (`script-src`) is the part that is locked to a nonce.
- Compatible with 0.2.0 configs and helpers; without the new helper requests, the new Setup buttons answer "Unknown request" and the rest works.

Tests: absolute and idle limits, sign out everywhere, address binding (IPv4, IPv6 prefix, mapped addresses, switch saved and applied), fingerprint against `openssl`, download, replacement and a failed replacement keeping the old certificate (`ci/test_termon.py`).

## 0.2.0 (2026-11-09)

Release A of the hardening plan from the audit follow-up: who runs what. Python and page JavaScript behaviour changed, so this is a release.

- **Two processes.** `--install` now sets up two services. `termon-helper.service` runs as root and does only the privileged work: checking the password, starting the terminal, signalling it, apt installs, and saving settings. `termon.service` is the web page, TLS and sessions; it runs as an unprivileged system user (`termon` by default, `User=` in the unit) with `NoNewPrivileges`, an empty capability set, `ProtectSystem=strict`, `ProtectHome`, `PrivateTmp` and only IP and Unix sockets. A parsing bug in the HTTP, TLS or JSON code now lands in that user, not in root.
- **The helper channel.** A Unix socket at `/run/termon-helper/helper.sock` (mode 0600, owned by the web user), checked again with `SO_PEERCRED` on every connection (only root and the web user). One JSON request per connection. The helper never takes a command line from the web side: it picks `bash -l` or one of `top`, `htop`, `btop` itself, signals only processes it started (HUP and KILL), and the terminal's pty comes back to the web process as a passed file descriptor. A wrong password through the helper is slowed down after three failures in a minute. The helper reaps children whose web side vanished after five minutes.
- **Shell account.** New Setup row "Shell account". Empty means root, as before. Set to a normal user, sign-in checks that user's password (PAM, or the shadow hash if python-pam is missing), the shell and the monitor programs run as that user (own groups, home directory, owned pty, controlling terminal), and root comes from `sudo -i`. Changing it asks for that account's password, signs everyone out and closes every terminal. Refused: root's uid under another name, an account with no login shell, the web service user, an unknown name. A wrong password counts toward the same lockout as sign-in. The Setup card shows what sudo allows that account (password asked, no sudo, or a warning for `NOPASSWD`, which is as strong as root).
- **Web service user.** New Setup row "Web service user". The helper creates it as a system account with no login shell if it does not exist, refuses root, the shell account and accounts that can log in, gives it the TLS key, rewrites `termon.service`, reloads systemd and restarts the page.
- **Audit trail.** Audit lines name the account, so with a normal shell account sudo's own log records who ran each privileged command.
- **Started by hand as root,** `termon.py` still runs in one process with the same behaviour and tests as 0.1.7 (shell account and web user settings still apply to the shell, but not to the web side).
- **Config file** `/etc/asl_dvs/termon.conf` is now world-readable (0644) because the web user reads it; it holds no secrets. It has two new keys, `shell_user` and `web_user`.
- `--install` creates the user, the certificate (owned by the web user) and both units. `--uninstall` removes both units and keeps the config and the user.
- Compatible with 0.1.7 configs. Needs `useradd` (Debian and Raspberry Pi OS have it).

Tests: helper channel, passed descriptors, signal limits, shell account (a real throwaway user: uid, tty, session), web user, unit hardening, install and uninstall with the second unit and the user, all in `ci/test_termon.py` and `ci/test_install.py`. Also run by hand: helper as root and the web side as an unprivileged user, signing in as another user over HTTPS with the shadow-hash check, and a shell as that user in the browser.

## 0.1.7 (2026-11-08)

Answers the external security audit of termon 0.1.5 (`Security Audit Report - termon v0.1.5`) and a review of 0.1.6. The tool is added to the repo with this version. This is a release: Python and page JavaScript behaviour changed.

Findings fixed:

- **H1, no TLS.** termon now serves HTTPS by default. On first start it creates a self-signed certificate (EC P-256, 10 years, names and LAN addresses of the node) in `/etc/asl_dvs/termon_tls/` (folder 0700, key 0600), the same way Node Talker does. The session cookie is then `__Host-termon_session` with `Secure`. If HTTPS is on and no certificate can be made (no `openssl`), termon does not start; it never falls back to clear text by itself. `https = false` in `/etc/asl_dvs/termon.conf` turns HTTPS off, and the log then warns that the password and terminal travel in clear text. A plain-HTTP request to the HTTPS port gets no answer. Open `https://<node address>:7878/` and accept the certificate once.
- **H2, DNS rebinding.** Already closed in 0.1.6 (Host allowlist, one Host header, Origin and Sec-Fetch-Site checks on POST). Kept, and now covered by tests, including a duplicate Host header and a refused Host on a method other than GET or POST.
- **H3, lockout bypass by IPv6 rotation.** Lockouts are keyed on the /64 prefix for IPv6 (an IPv4-mapped address uses its IPv4 key), so rotating addresses inside one prefix shares one count. The lockout ceiling is 900 s (was 300 s). A global speed bump was added: after 20 failed sign-ins from any source in 5 minutes, each further wrong password is answered 2 s late. It never refuses a correct password, so it cannot lock the administrator out (see M1). The tracking table has a hard cap and drops the oldest unlocked entries first.
- **H4, shared root password, no audit trail.** The terminal is a root shell by design, so the account model is not changed. Sign-ins (and failed ones), lockouts, terminal opens and closes (who, from where, how long, exit code), package installs, port changes and allowed-name changes are now written to the journal and to syslog (`termon`, facility authpriv). Commands typed are not logged.
- **M1, lockout used against the administrator.** Kept per source on purpose; the new global limit slows guessing and does not lock anyone out. The cap on the tracking table means a flood of addresses cannot evict a locked source before unlocked ones.
- **M2, opening a terminal closed everyone's.** Opening a terminal replaces only that login's own terminal. Different logins keep theirs, up to 4 terminals at once (the next one is refused with 409). Sign out, session expiry and the page's close request still end only the owning login's terminal.
- **M3, `pty.fork()` in a threaded process.** The shell and monitor programs now start with `subprocess.Popen` on a pty (the child makes itself a session leader, takes the pty as its controlling terminal and execs; no Python code runs between fork and exec in the threaded server). Descriptors are closed by `close_fds`, so the listening socket is still never inherited.
- **M4, other HTTP methods skipped the checks.** Every method now goes through the same gate (LAN, proxy headers, Host) and is then answered 405 with `Allow: GET, POST`, with the security headers. Malformed requests and parser errors (`send_error`) also carry the security headers and a JSON `message`.
- **M5, Transfer-Encoding.** Any `Transfer-Encoding` header is refused with 501. A request needs exactly one `Content-Length`, plain ASCII digits (so `1_0`, `+2` and spaces no longer parse).
- **M6, `unsafe-inline` scripts.** The page script and style blocks carry a per-response nonce and `script-src` is `'self' 'nonce-...'` with no `unsafe-inline`. `style-src` keeps `'unsafe-inline'` because xterm.js writes its own style elements and the page uses style attributes; script execution is what the audit asked to close. Added `object-src 'none'`, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy: same-origin`. The page's close-on-unload request is now a keepalive `fetch` (a beacon cannot send the new header below).
- **M7, `sh -c` in the installer.** `apt-get update` and `apt-get install` run as two argument lists, no shell. The package is still checked against a fixed list first. A failed update stops the install.
- **M8, unanchored `termon*.service` glob.** `--install` and `--uninstall` remove only units named `termon.service` or `termon-<name>.service`, and only unit files whose `ExecStart` runs termon (or links).

Found in review, fixed:

- A password containing a NUL byte was cut at the NUL by the C `crypt` call, so a correct password followed by `\0junk` signed in. NUL is refused.
- Every POST needs `X-Requested-With: XMLHttpRequest` (page requests send it), on top of the JSON content type, `SameSite=Strict`, Origin and Sec-Fetch-Site checks.
- Peers outside the LAN are dropped at accept, before the TLS handshake or any parsing. The gate in the handler stays.
- Error replies use the `message` key (repo convention for new tools); the page reads `message`.
- Cleanup timers for closing terminals are daemon threads.

Not changed, and why: the password is the node's root password (the tool's purpose is a root terminal on the node; a separate unprivileged account would remove what it is for). The audit's Low items L1 to L10 are not itemized in the report; the review above covers what the source showed.

Tests: `ci/test_termon.py` (new), and termon is in the server and security tables.

## 0.1.6 (2026-11-08)

- Idle limit: a session ends 2 hours after its last click or keystroke. The output stream and its reconnects no longer keep it alive. Ending a session (sign out or expiry) closes its terminal. The session cookie has no Max-Age.
- Host header check against DNS rebinding: IP addresses, localhost, this node's names and names saved in Setup (Allowed names) are accepted; any other name, and a missing or duplicate Host header, gets 403. Origin and Sec-Fetch-Site check on every POST. Referrer-Policy is now same-origin.

## 0.1.5 (2026-11-08)

- Security audit fixes. Password checks run one at a time, so parallel guesses cannot outrun the lockout. Sockets time out after 30 s, at most 64 connections are served at once, and the accept backlog is 64, so a flood of half-open requests no longer holds threads forever. Shells and apt no longer inherit systemd service variables (NOTIFY_SOCKET, WATCHDOG_*, INVOCATION_ID, LISTEN_*).

## 0.1.4 (2026-11-08)

- Fix `--install` refusing to run when started with sudo. The check now only counts termon server processes (Python), not sudo or the installer itself, so only the server is stopped and only a shell inside a termon server is refused.

## 0.1.3 (2026-11-08)

- One terminal at a time: opening one closes any other. Single-instance lock (`/run/termon.lock`): a second copy refuses to start. `--install` and `--uninstall` remove the existing termon units, unit files, install folder and link, and kill other termon processes with their children first. Config is kept. `--install` refuses to run inside a termon shell.

## 0.1.2 (2026-11-08)

- Fix "too many terminals" after page reloads. One shell and one program per login: opening again replaces the old one. Sessions with no page attached are closed after 10 minutes. The page sends a close request when it unloads.

## 0.1.1 (2026-11-08)

- Setup card can be collapsed. It starts collapsed on each page load; the state is not saved.

## 0.1.0 (2026-11-08)

- New tool. Built on Node Talker 0.10.24's server, root login, config and install code. Two pages: Monitor (top, htop or btop; opens the program chosen last time) and Terminal (root bash shell over a PTY).
- xterm.js 5.3.0 and xterm-addon-fit 0.8.0 are embedded (gzip+base64, sha256 checked). Copy-output buffer is kept in the browser only.
- Setup card: install htop, btop or procps (top) with apt, and change the port (default 7878).
- LAN only: loopback, RFC 1918 and link-local peers. Tailscale 100.64.0.0/10 and fd7a:115c:a1e0::/48 are refused. Requests carrying proxy headers are refused.
- Session transport is Server-Sent Events for output and POST for input (stdlib only; no WebSocket). Login tickets last 60 s.
- `--install` does not edit rpt.conf. It reports Node Talker feed hooks that are still present.
