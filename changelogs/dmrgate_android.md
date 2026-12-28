# Gateway Mobile changelog

Current version: `0.1.0`. Newest entries first.

## 0.1.0 (2026-12-28)

First version: DMR_1701_Gateway (`dmrgate_v*.py`) on your phone, built from Last Heard Mobile 1.0.0, with the look of Node Talker Mobile.

- **A list of your gateways.** A gateway is a name, an address, a port (8988 by default) and HTTPS (on by default). Tap one to open it; press and hold for Edit, Delete and Forget its certificate.
- **Three tabs along the bottom,** as in Node Talker Mobile: Gateway, Last Heard and Edit. The gateway's page draws them (DMR_1701_Gateway 0.11.0 or later); an older gateway shows its full page.
- **Locked to the gateway.** The app opens nothing but the gateway's own page. Any other link opens in the phone's browser. The gateway's own certificate is trusted by its SHA-256 fingerprint, and a changed one is asked about again.
- **Back** closes an open box or file, then goes to the Gateway tab, then to the list of gateways. It warns first if favorites on the Edit tab are not saved.
- **Choose a file** works on the Edit tab, for copying talkgroups from your node's file.
- Retry and Back when the gateway can't be reached, and Keep the screen on.
- No sound and no microphone: you talk and listen on the handheld. The only permission is the network. While the app is in the background the page asks the gateway for nothing.
- Signed with the key kept in the repository (`dmrgate-android/app/debug.keystore`).
