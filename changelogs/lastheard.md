# Last Heard changelog

Current file: `lastheard_v0_7_1_20261216.py`. Newest entries first.

## 0.7.1 (2026-12-16)

- **Hide / Show on the network cards.** Each network card on the Settings tab has a Hide button in its header that folds the card down to its name and status; Show opens it again. Only the fields are hidden: they are still saved, and Save, Undo and Remove work as before. The browser remembers which cards are folded (its own storage, nothing on the node). This is a release: new page behaviour.

## 0.7.0 (2026-12-16)

- **Now part of the suite.** The file follows the repo's rules (no comments, versioned file name) and installs like the other tools: `sudo python3 lastheard_v0_7_0_20261216.py --install` puts it in `/usr/local/lib/asl_dvs/lastheard`, links `/usr/local/bin/lastheard.py`, starts `lastheard.service` through the shared launcher and opens port 8992 in ufw or firewalld; `--uninstall` takes it away and keeps the settings. instmon can install and update it (instmon 2.127.0).
- **Settings moved** to `/etc/asl_dvs/lastheard.json` (0600) and the caches to `/run/asl_dvs/lastheard`. A 0.6.0 file in `/etc/lastheard/lastheard.json` is read once and the next Save writes the new place.
- **HTTPS** with the node's shared certificate (`/etc/asl_dvs/tls/node`, made once if the node has none), like Node Talker and Node Recorder. Plain HTTP is still answered from the Pi itself; from the network it is sent to the https address. The `--cert` and `--key` switches are gone. `"server": {"https": false}` in the settings file turns HTTPS off.
- **Login follows the suite's common model** (standard tier): 12 hours idle, the cookie renewed about hourly while in use, tokens kept only as hashes, a root password change ends every session, and **Log out ends every session** and every open live stream. Wrong passwords wait 5 s, doubling to 300 s, after 5 mistakes (was a flat 5 minutes). The checking of the password is the suite's shared one (PAM, else `/etc/shadow`).
- **Not open to the internet** by default: a request from outside the LAN or through a proxy is refused unless `"server": {"allow_wan": true}`.
- **Errors carry a `message`** like every other tool. Actions need the `X-Requested-With` header (was `X-LH`).
- **Fixed: a feed being restarted could still write.** After Save, an old feed that was waiting on the network could add rows or a status to the new one; a stopped feed now adds nothing, and its connection is closed at once so it ends quickly.
- **Fixed: a logged-out page kept its live stream.** The stream now checks its session every 15 seconds and ends when the session does (unless View without login is on).
- **Fixed: a table cell without `</td>`** (common on last-heard pages) was lost and moved every column after it one to the left.
- **Fixed: ASL3 rows of a long transmission** were marked as ended after 5 minutes while the station still talked; the ASL3 feed now ends its own rows, also when it stops.
- **Fixed: a blank number field** (poll, history, rows kept) refused the Save; it now keeps the saved value.
- **Fixed: "clear" for the AMI secret** only worked when the secret field was sent too.
- **Fixed: talkgroup names** were cached by network, so a changed names address kept the old names for a day; the cache now follows the address.
- **ASL3 AMI port** left at 0 (the new default) takes the port from `manager.conf`; before, 5038 was always used.
- Checks of the AMI user: a saved user without a secret takes the secret from `manager.conf` when the names match.
- **The shared Node Control look**: the suite's colours, Readex Pro, font sizes, amber title bar, upper-case tabs and buttons, cards and the shared login screen (`ci/check_repo.py` now checks it). The header says "Last Heard".
- Tests: `ci/test_lastheard.py` (parsers, settings, a fake Asterisk, a fake socket.io feed, login, logout and the live stream); Last Heard is in the server, security, install, page and logout tests.

## 0.6.0 (2026-12-16)

- Login with the root password, its own session cookie, optional HTTPS (`--cert`, `--key`), "View without login".

## 0.5.0 (2026-12-16)

- Settings tab: four slots, per-network feed settings, extra networks.

## 0.4.0 (2026-12-16)

- Hams United column and the "html" feed type (a last-heard page's table).

## 0.3.0 (2026-12-16)

- ASL3 column: this node's own key-ups through Asterisk's manager interface.

## 0.2.0 (2026-12-16)

- TGIF column and the "json" and "socketio" feed types.

## 0.1.0 (2026-12-16)

- First version: the server, the tabs and the live BrandMeister feed.
