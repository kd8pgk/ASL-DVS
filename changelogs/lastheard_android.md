# Last Heard Mobile changelog

Current version: `1.0.0`. Newest entries first.

## 1.0.0 (2026-12-16)

First version in the repo: a phone window onto Last Heard (`lastheard_v*.py`) on your nodes, rewritten in Kotlin from the 1.0.0 Java source and made to look and work like Node Talker Mobile.

- **Same look as Node Talker Mobile:** its colours, theme and launcher style, a three-second welcome screen with the licence link, a node list with Add node, press and hold for Edit, Delete and Forget its certificate, Keep the screen on, the app version and the credit line.
- **Several nodes** instead of one address. A node is a name, an address, a port (8992 by default) and HTTPS (on by default, as Last Heard 0.7.0 serves HTTPS). A pasted web address fills in the scheme and port; its path and query are dropped, and IPv6 addresses in brackets work.
- **Certificates:** the node's own certificate is trusted per node by its SHA-256 fingerprint, shown with the command that prints it on the Pi, and a changed one is asked about again. Only the node's own address is ever offered; a certificate error from any other host is refused (1.0.0 could pin a certificate for any host the page reached).
- **A failed load shows Retry and Back** over the page instead of sending you back to the address screen; a stopped page process is reported and reopened on Retry.
- **Back** goes back in the page, then to the node list, also on Android 13 and later with predictive back (the old `onBackPressed` is not called there when the app targets Android 16).
- **Links:** callsign and node links open in the phone's browser, and only `http` and `https` links leave the app (1.0.0 handed any scheme to Android). File and content access in the page are off, mixed content is refused, and pop-up windows are not opened.
- No permission but the network; no backup of the app's data.
- `versionCode` is worked out from the version like the other apps (1.0.0 had a fixed 1), signed with the key kept in the repository (`lastheard-android/app/debug.keystore`).
