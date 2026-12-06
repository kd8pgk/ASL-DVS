# Pi-Piper TTS changelog

Current file: `piper_dashboard_v0_10_0_20261206.py`.

## 0.10.0 (2026-12-06)

**Send to a node over USRP (TX only).** This is a release: a new way to put a clip on the air.

- **Beside Play on node, not instead of it.** The node picker under Outputs gets an entry "Node 1921 by USRP (TX only)". On air then sends the clip to the node's USRP channel as 20 ms packets (160 samples, the same header and key-down frames Node Talker uses), paced in real time, and only ever sends: Pi-Piper never opens the listen port (34018), which Node Talker reads. It needs no sounds directory. The same on-air length limit applies. **Stop sending** ends it early with the key-down frames.
- **Settings, "Send to a node over USRP".** TX node (blank = off, 1921 is Node Talker's transmit node), USRP host (loopback only), send port (32018, the port the node's USRP channel listens on), level (-30 to 6 dB), what to do if the node is keyed (wait up to N seconds, or refuse). The listen side is shown for reference only, read from rpt.conf. Turning it on asks the same "this transmits on your node" question; the settings are saved in the `[radio]` section (`tx_node`, `tx_host`, `tx_port`, `tx_gain_db`, `tx_busy`, `tx_wait`) and as `--tx-*` options.
- **Checks before every send, shown on the page.** From rpt.conf: node 1921 exists and listens on the port set here. From `rpt show variables`: it is linked to the node and nobody is keying it (Node Talker's push-to-talk, for one). It refuses with a reason when the node is missing, the ports differ or it is not linked (start Node Talker, which links it), and waits or refuses when it is keyed. If the key state can't be read it sends anyway and says so.
- A 10 ms fade at each end and a hard limit at full scale keep the clip from clicking or clipping at the node. One clip is sent at a time.
- New routes: `GET /api/radio/tx`, `POST /api/radio/usrp`, `POST /api/radio/usrp/stop`. Node Talker, Node Controller and the other tools are unchanged.

## 0.9.3 (2026-12-05)

**Cancel a run.** The Stop button (it only worked for Stream) is now **Cancel** and also shows during **Run (save WAV)**. It calls the new `POST /api/cancel`, which sets a flag the run and the stream check between sentences: the run stops after the sentence being spoken, the half-written WAV is removed, the page says "Cancelled" and the progress state reads `cancelled`. A cancel with nothing running does nothing, and the flag is cleared at the start of every run, so it cannot cancel the next one. Loading a voice cannot be interrupted; the cancel takes effect right after it. This is a release: the page script and a route changed.

## 0.9.2 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is now logged before the `/etc/shadow` check is tried (it was silent). A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** (`sd_notify`) is the shared `sd_notify`: a 2-second send timeout and a True/False answer.
- **Launcher** writes go through the shared `launcher_write`, the shared atomic write, as before; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.9.1 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check held no lock around it (and loaded libcrypt again for every login), so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.

## 0.9.0 (2026-11-30)

License check card. This is a release: a new route and a new card.

- **License check card.** The Install engine / voices panel has a new **License check** card with a **Check licenses** button. Nothing runs until it is pressed. It is a rough check, not legal advice.
- **Engine.** Reads the installed `piper-tts` package data and the latest release on PyPI, and shows both when they differ (older Piper releases were MIT; current ones are GPL-3.0-or-later).
- **Installed voices.** For each installed voice it reads the dataset from the voice's `.onnx.json`, fetches the voice's `MODEL_CARD` from the voice catalog URL and looks for a license line. If the card has none, a small built-in dataset table is used and marked "verify". Each row is open, copyleft, restricted (non-commercial or research-only) or unknown, with a link to the voice's model folder.
- **Offline and limits.** If an online lookup fails, the rest of the check uses local and built-in data only and says so. At most 60 voices are checked; fetches are capped at 256 KB and 10 seconds. Results are cached for an hour in memory.
- **Route.** `GET /api/license` (login required; `?refresh=1` skips the cache).
- **Tests.** Embedded tests cover the verdicts, the card parser, the route with mocked lookups, and the offline fallback.

## 0.8.1 (2026-11-21)

The file starts with the `#!/usr/bin/env python3` line and the coding line, like the other tools. This is a release: instmon refuses a Python file that has no `#!` line, so the Update button, the GitHub check and Full Update could not download 0.8.0.

- **Shebang.** Added at the top of the file. Nothing else changes.

## 0.8.0 (2026-11-21)

Progress bar, legacy installs, and a longer log. This is a release: the Run card has a progress bar, the engine card can hide, and the installer reuses an existing Piper.

- **Progress bar.** The Run card shows how many sentences of the run are done. It counts sentences, so it is an estimate, and it fills completely when the run finishes. Run and Stream both report it (`/api/progress`).
- **Existing installs.** Before installing, the engine looks in the usual places (`/root/piper/venv`, `/home/*/piper/venv`, `/opt/piper/venv` and others) for a venv that already has `piper-tts`, and uses it instead of reinstalling. The same check runs at startup. An old `piper` command-line program alone is not enough, because this dashboard needs the Python package, so the engine card stays visible in that case.
- **Engine card.** The Engine card is hidden once the engine is installed or found in an existing install.
- **Terminal output.** The install log keeps 180 lines (was 60) and its box is three times as tall.
- **Tests.** The export test's expected size follows the run's output (the engine's streaming output, not the one-second fixture).

## 0.7.0 (2026-11-21)

Settings tab, and saving output to a Pibrary drive. This is a release: the page has a second tab, and generated WAV files can go to Pibrary.

- **Settings tab.** Bind address, port, GPU, preload voice, voice catalog URL, play on node (node numbers, sounds directory, longest clip, Asterisk command). Saving validates every field on the server and writes `/etc/asl_dvs/piper_dashboard.conf` atomically. Changes take effect on the next restart (Restart service to apply).
- **Play on node.** Turning it on (node numbers set while blank) asks for confirmation on the page and again on the server (409 until confirmed). Nothing transmits from the Settings tab.
- **Save output to Pibrary.** When the Pibrary service is running, the drive list is Pibrary's own library root and extra roots (read from `/etc/pibrary/pibrary.conf`, no Pibrary change). Generated WAV files go to `<drive>/audio/TTS`. If Pibrary is stopped, the drive is missing or not writable, the file goes to the local output folder and the Run page says why.
- **Config format.** Adds a `[pibrary] root` key. Other keys are unchanged.

## 0.6.0 (2026-11-21)

Installs like the rest of the suite, and self-update is removed. This is a release: the install layout, the config file and the unit changed.

- **Install layout.** The program is `/usr/local/lib/piper_dashboard/piper_dashboard.py`, linked from `/usr/local/bin/piper_dashboard.py`. The unit starts it through the shared launcher (`/usr/local/bin/asl_dvs_launch.py`, identical in every tool), as Node Monitor does. `--install` and `--uninstall` are the suite's commands; `--purge`, `--run-as`, `--destdir` and `--apply-staged`/`--rollback` are gone.
- **Config.** `/etc/asl_dvs/piper_dashboard.conf` (was `/etc/piper_dashboard.ini`). Default bind is `0.0.0.0` (the sign-in protects every page). Data stays in `/srv/piper_dashboard`, and the engine venv is `/srv/piper_dashboard/venv`.
- **Firewall.** `--install` opens the port with the suite's firewall helper; `--uninstall` closes it. Shared code from `shared/confio.py`.
- **Self-update removed.** The service runs as root, so an uploaded update would run as root. Updates come through instmon instead.
- **Launcher.** The unit uses the shared launcher text, so the test that checks it passes and the unit runs under the suite's launcher.

## 0.5.0 (2026-11-21)

Login, security headers and the root password check. This is a release: the service now runs as root (as Pibrary does) and every page and API route needs a sign-in, except the page itself and the status line.

- **Sign-in.** The root password, checked through PAM when the `pam` module is present and otherwise against `/etc/shadow` (crypt). Shared session and lockout code from `shared/confio.py` (standard tier: 12 h idle, cookie refreshed about hourly, 5 s doubling to 300 s lockout after 5 wrong tries).
- **Sign out ends every session.** A new session is the only way back in after a sign-out.
- **Password change ends sessions.** The session is tied to the root shadow hash.
- **Requests.** Every POST needs the `X-Requested-With: XMLHttpRequest` header (403 otherwise). The update route keeps its own token.
- **Headers.** `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` and a Content-Security-Policy on every reply.
- **Status line.** Without a sign-in `/api/status` returns only the version and engine state (the watchdog probe uses it).
- **Service user.** Defaults to root. `--run-as` still accepts another user, but a non-root user cannot read the shadow file, so sign-in will not work for it.

## 0.4.0 (2026-11-21)

First version in the repo: a web dashboard for a Piper TTS install (piper-tts pip package) on a node.

- **Voices.** Pick a voice and browse the Hugging Face voice catalog (md5 and size checked, `.part` files, atomic rename).
- **Text.** Run from a file or pasted text. Save a WAV, or stream raw PCM with a prebuffer and Stop.
- **Export.** 8 kHz ulaw, sln or 8 kHz WAV from a saved WAV.
- **Play on node.** Off by default. Needs `[radio] nodes` and `sounds_dir`; checks the node list, the 8 kHz file and the clip length.
- **Self-update.** Off by default. Needs `[update] enabled` and a token. An upload is checked, not run, and staged. A root step copies it into a new version.
- **Install.** `--install`, `--uninstall [--purge]`, `--destdir`, `--apply-staged`, `--rollback`, `--selftest`.
- **Root step is a snapshot.** The unit's root `ExecStartPre` runs `/opt/piper_dashboard/root/piper_dashboard.py`, a copy made by the installer. Updates change only `lib/` and `current`, which the service user cannot write.
- **Purge is exact.** The installer records the service user and whether it created it in `/etc/piper_dashboard.user`. Purge removes that user's venv, and the user itself only if the installer created it.
- **Validation.** A non-finite length, noise or W scale falls back to the default.
- **Restart.** A failed restart in the installer prints the status line and the journal hint instead of a traceback.
