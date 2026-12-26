# Node Talker Mobile changelog

Current version: `0.17.20`. The app is in `android/`; its version is `appVersion` in `android/app/build.gradle.kts`. Newest entries first.

## 0.17.20 (2026-12-26)

- **Live text is removed.** The speech to text panel under the node page, its Start, Copy, Save and Clear buttons, the list of call signs heard, and the **Show live text** box on the Nodes screen are gone. Pi-Piper turns incoming audio into text now.
- The app no longer looks for the phone's speech recognition service.
- Listening, Talk, the headset button and everything else are unchanged. The microphone permission stays: Talk needs it.

## 0.17.19 (2026-12-24)

The talk channel could fail with "Trust anchor for certification path not found" while the page itself loaded.

- The app had no saved certificate for the node, because Android's page view remembered an earlier **Trust** and did not ask again. It now asks again whenever none is saved, and saves your answer.
- The talk and listen connections read the node's saved certificate on every retry, not only when they first start.
- Not yet tried on a phone.

## 0.17.18 (2026-12-22)

Sound cues for the headset button, so you know what it did with the screen off.

- **One high beep:** you are on the air, talk now.
- **Two low buzzes:** not transmitting (the node is busy or refused, waiting after receive, the talk channel is not open, or no headset mic).
- **Two quick beeps:** 10 seconds left before the guard time or the node's time-out.
- **Three falling tones:** the transmission ended by itself (guard time, time-out, lost connection, lost mic, PPT locked).
- Letting go of the button makes no sound. The Talk button on the page is unchanged.
- The beeps play in the headset, at call volume while transmitting and media volume otherwise.
- Not yet tried with a real headset.

## 0.17.17 (2026-12-22)

- **The node list works in landscape.** The list is on the left and the buttons and settings on the right, and that side scrolls, so nothing at the bottom is cut off. Upright it looks the same, and the buttons scroll if they do not fit (a small screen or large text).
- The add and edit node box scrolls too.

## 0.17.16 (2026-12-22)

Fixes to the headset button and the phone mic switch.

- **A refused key-up can no longer leave the mic on.** Starting and stopping a transmission now take turns, so a "busy" answer that arrives while the mic is opening stops it.
- **The headset button uses only the headset's mic.** It never falls back to the phone's. With the headset mic, the node is keyed when the mic is live, so there is no silence on the air first. No mic within 3 seconds: nothing is sent.
- **Turn the phone mic off** also stops a transmission on the phone's mic when Bluetooth connects in the middle of it.
- **The headset button waits after receive** like the Talk button (4 seconds, unless that is turned off). It goes by the audio the app is playing, so it needs App audio listening.
- Ticking the push-to-talk box asks for Android's Bluetooth permission. The button test never transmits. A late release of the headset button cannot stop a newer transmission.
- Not yet tried with a real headset.

## 0.17.15 (2026-12-22)

A switch to turn the phone's mic off while Bluetooth is in use.

- **Turn the phone mic off while Bluetooth audio is connected** (new, off by default, never turned on by itself), in the **Bluetooth audio** box. With it on and Bluetooth audio connected, transmit sends only the headset's mic. If there is no headset mic, or it is lost or not there within 3 seconds, transmit stops and says so; it never falls back to the phone's mic.
- **App audio only:** with Page audio the browser chooses the mic.
- Not yet tried with a real headset.

## 0.17.14 (2026-12-22)

Hold to talk from the headset button.

- **Headset button is push-to-talk** (new, off by default), in the **Bluetooth audio** box: hold a BlueParrott's button to transmit and release it to stop. It acts on the press and release the headset sends (`+ANDROID BP,PTT,P` and `R`); tap and long-hold events are ignored.
- **When it works:** only while the app's talk channel is open (App audio, logged in, push-to-talk set up), including with the screen off.
- **Stops by itself** on the guard time of the last Talk press (60 s before the first one), or when the headset disconnects.
- **Headset mic:** the app asks Android to use the headset's microphone while the button is held.
- Not yet tried with a real headset.

## 0.17.13 (2026-12-22)

Headset button test.

- **Test headset button**, in the **Bluetooth audio** box on the node list: lists the key and headset events Android gives the app when a headset button is pressed (media buttons, keys, vendor headset commands). It only shows them; nothing is keyed. A button that talks only through its maker's own software will show nothing.
- Not yet tried with a real headset.

## 0.17.12 (2026-12-17)

Last Heard on a swipe. This version takes Node Talker 0.17.12's number (the app skips 0.17.11).

- **Swipe right on the Connect tab** (finger left to right), or tap **Last Heard** at the top of Connect, and Last Heard slides in from the left in its phone columns. Node Talker's tabs stay at the bottom: tapping Connect, Listen or Setup closes Last Heard and goes to that tab. **Back** also returns to Connect.
- **Swipe left to go back**: on Last Heard's title and tab rows, its Active now column and its Settings page, or in the network columns once they are at the last column (before that a left swipe moves to the next column, as it always did).
- **Only when Last Heard runs.** Node Talker 0.17.12 tells the page whether Last Heard is running on the node and on which port; with it stopped there is no swipe and no button. An older Node Talker gives no swipe.
- **Its own WebView**, laid over the Node Talker page above its tab bar (`LastHeardPane.kt`). Node Talker's page is not reloaded, so listening, talking and the link go on underneath. Last Heard is paused while hidden and picked up again when shown.
- **Locked to Last Heard.** It opens the same host the app reached Node Talker on, at Last Heard's port. Only that origin loads in it; other links open in the phone's browser (http and https only). No file or content access, no new windows, no downloads, every permission refused. Its page gets one function from the app, `NtPane.back()`, and nothing of Node Talker's bridge.
- **Certificate.** A certificate the app already trusts for the node (the shared node certificate, the pinned one or the address-fallback one) opens it with no question. Otherwise the app asks once, like the first connect, and keeps that fingerprint with the node (`lh_pin`). On the address fallback an unknown certificate is refused. **Forget certificate** forgets this one too.
- **Not from away.** Through the away address only Node Talker's port reaches the node, so the swipe is off there.
- **Tunes from Last Heard** go from Last Heard to Node Talker on the node itself (Last Heard 0.20.0), as in a browser.
- Tests: `LastHeardLinkTest` (the target address, the away and bad-port refusals, the origin match and the certificate decisions). Not yet tried on a real phone: CI builds and lints it.

## 0.17.10 (2026-12-14)

Live text: what the node plays is turned into text on the phone. App-only change; it takes Node Talker's next number (Node Talker is 0.17.9).

- **Turn it on** on the Nodes screen: **Show live text under the node page**. It is off by default; with it off nothing changes.
- **A panel under the node page** shows each line with the phone's time ([19:05:12] ...), the words still being heard in grey, and **Start**/**Stop**, **Copy**, **Save** (a .txt through the file picker) and **Clear**. It keeps the newest 500 lines, in memory only; nothing is written unless you press Save.
- **Callsigns heard.** Each finished line is searched for callsigns, written (`KD8PGK`) or spoken in phonetics or letters (`kilo delta eight papa golf kilo`, `W 1 A W`), with the same rules as Node Recorder 0.23.0 (`Calls.kt`, a Kotlin port). A **Heard:** row above the text lists them in the order first heard, with how often (`W1AW ×2  KD8PGK`). **Copy** and **Save** put a table first (callsign, first and last heard, times), then the lines; **Clear** empties both. At most 200 callsigns, in memory only.
- **On the phone only.** The app hands the audio it already plays (8 kHz, raised to 16 kHz) to Android's on-device speech recognizer through a pipe (`EXTRA_AUDIO_SOURCE`, a segmented session that restarts itself). The microphone is not used and no audio or text leaves the phone. It works while the sound is muted.
- **Needs Android 13 or newer** and a phone with on-device recognition; otherwise the panel says so. When the phone has no speech model for its language yet, the app asks Android to download it once and tries again in 30 s. After 5 failures in a row it stops and says why.
- The manifest now declares the speech recognition service it looks for (`<queries>`), which Android 11 and later need. No new permission and no library.
- Not yet tried on a real phone: the build was checked by CI only.

## 0.14.4 (2026-11-23)

The address fallback now also works for an `https` node that has no trusted-certificate pin. App-only change; Node Talker is still 0.14.3.

- **Learns the certificate.** While a node opens by its host name with a certificate the phone already accepts, the app saves that certificate's fingerprint with the node (`lan_pin`), next to the address.
- **Checks it on the address.** When the host name does not answer, the app connects to the saved address and accepts only that exact certificate; any other certificate is refused with the usual message and nothing is saved. A pin you trusted yourself is used first when there is one.
- **A renewed certificate** (for example a Let's Encrypt one) is learned again the next time the node opens by name; until then the address fallback is refused for that node.
- **Nothing else changes.**

## 0.14.3 (2026-11-23)

The app can reach a node by its address when the host name does not resolve. This version takes Node Talker 0.14.3's number.

- **Learns the address.** While a node opens by its host name, the app asks Node Talker (`/api/internet`, key `lan_ips`, which comes from wifimon 5.58.0) for the node's private IPv4 address and saves it with the node.
- **Uses it as a fallback.** When the host name does not answer, the app tries the saved address before the away address. It does this only for an `http` node or an `https` node with a pinned certificate, because an address cannot pass the normal certificate name check. A node saved by an older app has no address until it has opened once. An older Node Talker simply gives no address.
- **Nothing else changes.**

## 0.13.0 (2026-11-23)

An away address for each node, so a phone can reach its node from outside the home network through a tunnel (Node Talker 0.13.0's Internet access). This version takes Node Talker 0.13.0's number.

- **Away address.** Edit a node and fill in **Away address** (for example `https://node.example.com`), or leave it empty. The node's row shows it under the home address.
- **Which one is used.** Each time the app opens the node, connects to listen, reconnects after a drop, talks, reports or sends its log, it first tries the home address for 1.5 seconds. If nothing answers there, it uses the away address. The answer is kept for 30 seconds, and forgotten at once when a connection drops, so leaving or reaching home Wi-Fi is noticed on the next try. The page's title adds "(away)" while it is the away address.
- **Learned from the node.** On the home address, after the page has loaded and you are logged in, the app asks the node for its tunnel address (`/api/internet`) and saves it as the away address when the node says internet logins are allowed and the address is an `https://` one. It checks at most every 10 minutes and replaces an address it learned itself. An address you typed is never replaced. A quick tunnel's address changes when the tunnel restarts, and the app can only learn the new one while it is at home.
- **Each address has its own login.** The page, the listening and the microphone use the away address's own session, so you log in once on it.
- **Certificates.** The away address must have a normal, trusted certificate (a Cloudflare Tunnel does). If it does not, the page is refused instead of asking to trust it, and nothing is saved as the home address's certificate.
- **No settings to turn on.** A node with no away address behaves exactly as before.
- **Tests.** New unit tests for choosing between the addresses, how long the answer is kept, and when a learned address is stored or left alone.

## 0.12.1 (2026-11-23)

A web address typed into the Add node box now means what it says. This is the first step toward reaching a node through a tunnel from outside the home network.

- **The bug.** `https://node.example.com` with no port was saved with the form's port, 8993, so a node behind a tunnel (or any https site on the standard port) could not be added from its address. It now uses the scheme's own port: 443 for `https://`, 80 for `http://`. An address that names a port keeps it.
- **`host:port` works without a scheme.** `pi.local:8993`, `node.example.com:443` and `[::1]:9000` are split into host and port. A plain host, with the port and the https box left to the form, is as before.
- **Tidier parsing.** Anything after the host (a path, a query, a login part) is ignored, and an address with another scheme or a port that is not a number is refused as a bad address.
- **Tests.** New unit tests for each of the forms above. The address parser no longer depends on Android's `Uri`, so the tests run without a device.
- The version takes the next Node Talker number, as an app-only change.

## 0.12.0 (2026-11-23)

Listening in the app adapts to the connection, fills short gaps, and the microphone filter is better. This version takes Node Talker 0.12.0's number.

- **The buffer adapts.** The Buffer setting is now the most the app will hold. The app measures how evenly the audio frames arrive (the same smoothed deviation Node Talker's page uses) and, after about 3 seconds, holds as little as 0.1 s on a steady link and up to the setting on an uneven one. It changes only on quiet frames: one is dropped to shrink the delay, or a short silence is added to grow it, so speech is not cut.
- **Short gaps are filled.** When the next frame is late, the app continues the last voiced sound for up to 60 ms, fading out, instead of going silent, and blends the first 4 ms of real audio back in. The refill after a longer gap is as before. Concealed frames are not counted in the receive statistics.
- **A better microphone filter.** When the phone records at 16 kHz or 48 kHz, the app lowers it to 8 kHz with a 33- or 193-tap Kaiser-window filter instead of a 63-tap Hamming filter. The old filter let noise between 3.4 and 4.6 kHz fold back into the voice band; the new one is more than 60 dB down there, flat through the voice range and about 3 dB down at 3.4 kHz, and it computes only the samples it keeps. A phone that records at 8 kHz uses the 33-tap version of the same filter.
- **No new settings.** There is nothing to switch; Node Talker's page has the on and off switches for its own listening.
- **Tests.** New unit tests for the jitter estimate, the frame policy, the concealment and the filter.
- Built in CI only; not run on a phone yet.

## 0.11.2 (2026-11-22)

The **Node Controller** and **InstMon** buttons in the page's title bar open the node's own page again, instead of the browser's about page.

- **The cause.** Those buttons call `window.open('', name)` first and set the address afterwards. The app had multiple windows switched off, so that blank window loaded `about:blank` in the page itself; the app treated it as a link to another site and handed it to the browser, which showed its own about page (Opera, in the report).
- **The fix.** The app now accepts a window the page opens on a tap or click, waits for the address the page gives it, and opens that address in the browser. The window is dropped at once, or after 15 seconds if it never gets one. A window the page opens without a tap is refused. The same path serves every `target=_blank` link in the page (Node Mon, DVSwitch, Cockpit, the SysMon link).
- **Only web addresses leave the app.** An address that is not http or https (such as `about:blank`) is ignored and no longer sent to the browser.
- The version takes the next Node Talker number, as an app-only change.

## 0.10.39 (2026-11-11)

- **The private release key is rolled back.** 0.10.27 added signing with a private key kept in the repository secrets. Those secrets were never set, and the key is not wanted for now, so the workflow and the Gradle build no longer look for it: every build, published or not, is signed with the shared key in `android/app/debug.keystore`, as up to 0.10.26. The stopgap note from earlier today is gone with it.
- **Installs over every published build.** All published builds so far, from 0.3.1 to 0.10.38, are signed with that same shared key (certificate SHA-256 `96112b8a…6a33be`), and the version only goes up, so this one installs over any of them and keeps your nodes and settings. Only a build you made yourself with a different key needs an uninstall first.
- The release title no longer says "shared key"; the notes still say how the APK is signed.
- The app itself is not changed.

## 0.10.38 (2026-11-11)

- **The app sends the Quick Key Guard setting with each key-up.** Node Talker 0.10.37 added a 2 s silent lead and a 2 s silent tail when Quick Key Guard is on. Until now the app did not send the setting, so the server used the copy saved on the Pi. The app now passes on the page's choice (`qk` in the `key` request), so the setting on the phone is what counts.
- **No early audio during the lead.** When the server answers with a lead, the audio buffered while keying up is dropped instead of sent; the server would discard it anyway.
- Needs Node Talker 0.10.38 for the page to pass the setting. With an older page the app sends the key-up as before and the server uses the Pi's copy.
- No new permission. Tests: `KeyOpTest` (the key-up message with and without the setting).
- Published with the shared key, like 0.10.33.

## 0.10.33 (2026-11-10)

- **The mic limiter looks ahead.** The limiter in Node Talker Mobile's mic path (the Leveler) now holds the audio back 16 samples (2 ms at 8 kHz) and watches the 16 samples ahead, so it has turned the gain down by the time a sudden peak reaches the output, instead of clamping the peak after it arrived. The ceiling is still about -1 dBFS (peaks stay at or below 0.9 of full scale). It adds 2 ms to the mic path and only when the Leveler is on. The same change is in the Node Talker page's mic path (0.10.33).
- No new permission, no new call, no change to signing or the release workflow.
- Tests: `DspTest` has two new cases (the 16-sample delay, and the gain already down for the first samples of a sudden peak) and the ceiling check allows 0.9.

## 0.10.29 (2026-11-10)

- **More Bluetooth detail, only when you ask (stage 2).** New calls `bluetoothDetail()` and `bluetoothDetailAsk()` back the **Show more Bluetooth detail** button in Node Talker's Phone card. Pressing it asks Android for the Bluetooth permission (`BLUETOOTH_CONNECT`, shown as "Nearby devices"). Once allowed, the card shows whether Bluetooth is on, the phone's Bluetooth name, whether LE Audio and LE Audio broadcast are supported, what is connected on the call headset, music, hearing aid and LE Audio profiles, and the paired devices (name, class, link type). Read-only: the app connects to nothing and changes nothing. Device addresses are not read.
- **A new permission, asked late.** The manifest adds `BLUETOOTH_CONNECT` (Android 12 and later) and `BLUETOOTH` for Android 11 and older (no prompt there). The app does not ask for it at start or when Listen runs; only the button asks. The Bluetooth audio card from 0.6.0 still needs no permission. `uses-feature` marks Bluetooth as not required, so the app still installs on phones without it.
- **Not read:** the audio codec and a device's battery level. Android keeps both from apps.
- Needs Node Talker 0.10.29 on the node for the button; an older page never calls it.
- Tests: the JSON the detail call returns, with and without the permission (`BluetoothDetailJsonTest`).

## 0.10.28 (2026-11-10)

- **The page can read the phone's Bluetooth details.** A new `bluetoothInfo()` call gives Node Talker's Phone card a Bluetooth section: whether the phone has Bluetooth and low energy, each connected Bluetooth audio device (kind, name, output or microphone, sample rates, channel counts, encodings), where call audio goes, whether Bluetooth call (SCO) and music (A2DP) audio are on, the audio mode, the media and call volumes and the last connect or disconnect.
- **No new permission.** Everything comes from Android's audio service, so the app's permissions are unchanged. Details that need the Bluetooth permission (adapter state, connected profiles, codec) are left for a later version.
- Needs Node Talker 0.10.28 on the node to show it; an older page never calls it.
- Tests: the JSON the call returns (`BluetoothJsonTest`).
- **Gradle wrapper added** (`gradlew`, `gradlew.bat`, `gradle/wrapper/`), pinned to Gradle 8.14.3, the version the workflow uses, so a local build matches CI. The workflow still uses its own Gradle install.

## 0.10.27 (2026-11-09)

- **Builds are signed with a private release key.** Until now every build was signed with the key committed in `android/app/debug.keystore`, which anyone can read, so anyone could make an APK that Android accepts as an update to the app. The workflow now signs the published APK with a key kept in the repository secrets and publishes nothing when they are missing. It prints the signing certificate's SHA-256 in the log and fails if the APK carries the shared key. Pull-request and local builds still use the shared key so they build without secrets.
- **Needs one uninstall.** Android does not install an app over one signed with a different key. A phone with 0.10.26 or older must uninstall the app first (note your nodes, as they are kept inside the app), then install this build. After that, updates install over each other as before.
- No change in what the app does. The version takes the next number after Node Talker's 0.10.26.

## 0.10.21 (2026-11-06)

- **Network changes are logged with their time.** The app notes each change in the phone's network type (wifi, cell, eth, other or none) with the local clock time, keeps the last 8, and sends them with its next report as `net_log`. A failed send keeps them for the next try.
- **The app times its last report to the node.** The time from starting a report to the node's answer is sent with the next report as `probe_ms`. It includes opening a new connection when one is needed, so it is a sample, not a continuous probe.
- Needs Node Talker 0.10.21 on the node to show these; an older node ignores the new fields.
- Tests: the change log (its format, the newest entries kept, the order when a failed send is put back) and the probe and log in the report (`NetLogTest`, `PlayStatsTest`).

- **The talk channel now tries every address a node name gives.** A name such as `MagicBox.local` often resolves to several addresses (an IPv6 link-local one and the IPv4 one). The talk channel took only the first and gave up if the phone could not use it, with "failed to connect to MagicBox.local", while Listen worked from the same phone and host because Android's own HTTP code tries each address in turn. Now the talk channel does too: IPv4 first, then global IPv6, then link-local IPv6, with the same 8 seconds in all. If every address fails, the message names the host and the addresses it tried.
- **Copy for the page's Log card.** A new `copyText` lets the page hand the app text to put on the phone's clipboard (up to 500,000 characters), used by the Copy log button in Node Talker 0.10.20. A web view's own clipboard is not reliable, so the app does it.
- **The whole error is reported to the node.** A talk-channel failure sent only the first 40 characters of its error to the node, so a long address was lost from the log. It now sends up to 300 characters (`SocketErrors.detail`). Node Talker 0.10.20 keeps them all; an older node still cuts at 40.
- The address fix needs nothing on the node; Copy log and the full error need Node Talker 0.10.20, and an older page never calls it.
- Tests: the order, the fall-back past a dead address, and the failure messages and reasons (`DialTest`).

## 0.10.19 (2026-11-06)

- **The app now reports talk-channel failures.** Before, a try at opening the talk channel that failed was kept inside the app and retried quietly, so the page showed "Opening the talk channel..." and nothing else, and the node never heard of it. Now every failed try is sent to the page at once with its reason, and to the node as a `talk_fail` event (and `talk_up` when it works again), at most one failure report a minute. The page shows the reason; the node logs it.
- **Failed sends while transmitting are no longer swallowed.** If the key-up, a pre-key frame, a microphone frame or the unkey cannot be sent, the app tells the page ("Lost the talk channel while transmitting") and closes the dead socket so the talk channel reconnects at once, instead of dropping audio until the connection timed out.
- **The same reasons on both sockets, and more exact ones.** Listen and Talk sort errors as `timeout`, `connect`, `tls` (certificate), `reset`, `closed`, `http`, `login` or `other`. Certificate and connection-reset errors used to be filed as "other". The receive-health report sends them to the node.
- A start or stop of the talk channel no longer changes the Listen log's "was listening" mark, so a talk failure cannot make the app report a listen session as killed.
- Needs Node Talker 0.10.19 on the node to show the reasons on the page and to log them; an older node ignores the new events.
- Tests: the error sorting, the report rate limit and the typed HTTP errors (`SocketErrorsTest`, `WsClientTest`).

## 0.10.15 (2026-11-05)

- **Saves the Data file from Node Talker.** A new `saveFile` lets the page hand the app a file it built (the Data card's download); the app asks where to save it with Android's Save dialog and says when it is saved. Before, the app passed such a download to a browser, which could not open it, so nothing was saved.
- Needs Node Talker 0.10.15 on the node; an older page never calls it.

## 0.10.14 (2026-11-05)

- **About 120 ms less delay when the app plays.** Android's playback buffer is now 80 ms instead of 200 ms. The receive buffer in the app's Audio settings (300 ms by default) still absorbs the network, and the app keeps reporting underruns to the node, so the receive-health check shows it if a phone needs more.
- **The check and the balancer can set the app's receive buffer** (new `setBufferMs`), so their advice on dropouts and delay works in app audio. The change takes effect at once without reconnecting.
- Needs Node Talker 0.10.14 on the node to use it; an older page never calls it.
- Audit (2026-11-05), all measured: the page and the app filter the microphone before going to 8 kHz (aliasing at least 83 dB down; the page's filter is -3.6 dB at 3.4 kHz, the app's -6 dB); the app's mic chain matches the page's to 5e-14; the Pi's 300 Hz high-pass and notch remove CTCSS tones; the page's smooth-playback upsampler keeps images 52 dB down. Receive delay before this build: page about 250 ms plus 80 ms of squelch-tail look-ahead on the Pi, app about 500 ms plus the same 80 ms.

## 0.10.13 (2026-11-05)

- **The page's Mic settings now work in app audio.** The page sends its voice filter, radio voice, noise gate, leveler and noise suppression with every key-up, and the app applies them with the same code as the page (checked sample by sample against the page's own filter: the difference is below 1e-13). Gain already worked. Noise suppression, echo cancellation and automatic gain are applied by Android's voice microphone, and only when "Phone's echo and noise filter" is on in the app's Audio settings. Before, only the gain reached the app.
- **The live check and Automatic balancing work in app audio.** While a check runs, the app sends the page what it receives (level, peak and the two correlations per 20 ms, plus how much sound is below 300 Hz) and what it sends (level, peak, limiter and gate per 20 ms), about ten small messages a second, only while a check is running. The page measures them exactly as it measures its own audio, so speech level, peaks, squelch tails, tones and hum, noise above background and limiter use all show up. The check no longer asks you to switch to Page audio.
- **"Sent audio" check box.** It now means: always use one fixed clean-up and ignore the Mic settings on the page. Leave it off to follow the page's Mic settings (the new behaviour). The "Received audio" check box is unchanged: an extra clean-up on the phone, after the node's RX cleanup.
- **The phone's noise gate follows the speech level and ignores low tones.** Its thresholds are now set 20 dB under the speech it hears (limited to -58 to -40 dBFS), so a quiet station is no longer chopped, and it listens above 300 Hz only, so a CTCSS tone left over after the node's cleanup cannot hold it open.
- **The page can see the app's settings.** The phone panel in Node Talker shows "Phone also cleans received audio", "Sent audio: fixed clean-up", whether sent audio follows the Mic settings, and the real microphone rate (8, 16 or 48 kHz).
- 17 unit tests for the filters (was 8).
- Needs Node Talker 0.10.13 on the node for the page side: an older page shows no new rows and the check still asks for Page audio. An older app with the new page keeps working: the page falls back to what it did before.

## 0.10.12 (2026-11-04)

- **Clean-up filters, for received and sent audio.** The Audio dialog has two new check boxes under "Clean-up filters", both off by default: "Received audio" (the audio the phone plays) and "Sent audio" (the phone's microphone before it goes to the node). When on, each path runs a high-pass at 150 Hz (cuts rumble), a low-pass at 3.4 kHz (cuts hiss above speech), a gentle lift around 2.5 kHz for clearer speech, and a squelch that mutes between words (opens at -40 dBFS, closes at -46 dBFS, holds for 80 ms, with short fades so words are not clipped).
- **The microphone is filtered before it is reduced to 8 kHz.** Before, a 16 kHz or 48 kHz microphone was reduced by averaging neighbouring samples, which let higher sounds fold back into the voice band. Now a low-pass at 3.4 kHz runs first, every time, whatever the microphone rate. Nothing changes in what is sent: still 8 kHz, 16-bit, mono.
- Playback and the spectrum use the filtered audio when the received-audio check box is on.
- Changing the check boxes restarts the listen feed, as the other audio settings do.
- Filtering is done on the phone; the node is unchanged. CTCSS (sub-audible tone) removal for a radio on the Pi is a separate change and is not in this version.
- 8 more unit tests for the filters (39 in all), run in CI.

## 0.10.11 (2026-11-03)

From the audit of Node Talker and Node Talker Mobile with a test server.

- **A message split over several frames is now put back together.** Before, the talk channel delivered the first part and dropped the rest. Pings that arrive between the parts are still answered. A message over 1 MB, a part with nothing to continue and a new message started before the last one ended are refused. The node never splits messages today, so nothing changes in use.
- **The app checks the node's answer to the talk channel request.** It now verifies the `Sec-WebSocket-Accept` key and refuses a node whose answer does not match, with "bad answer from the node". Every Node Talker version computes it, so nothing changes with a real node.
- **The app no longer retries every second against a node that accepts and then drops at once.** The wait between tries (listen feed 1 s, talk channel 2 s, up to 10 s) now goes back to the start only after a connection stayed up for 5 s. Before, any connection reset it, so a feed that opened and closed straight away was retried every second for ever.
- More unit tests: 31 in all (the talk channel, the node address helpers and the new wait rule), run in CI.
- Works with any Node Talker. Node Talker 0.10.10 also drops a listener that stops reading after 20 to 26 s instead of about 4.5 minutes.

## 0.10.10 (2026-11-03)

- **Unit tests.** The app now has JVM unit tests for the talk channel (`WsClient`) and the node address helpers (`Node`): the upgrade request, the refusal messages, masked frames at every length form, reading text, answering pings with pongs, close frames, and the frame-size limits. They run in CI (`testReleaseUnitTest`) before the APK is built. JUnit 4 is a test-only dependency; the APK does not include it.
- **Talk channel uses `java.util.Base64`** for the WebSocket key instead of `android.util.Base64`. The bytes sent are the same; the change lets the tests run on the JVM.
- **Known gap, found by the tests:** a text message split over continuation frames is not put back together (the first part is delivered and the rest is dropped). The node never splits messages, so nothing is affected today. Kept as an ignored test until it is fixed.
- No change in what the app does for the user.

## 0.10.9 (2026-11-03)

- **The version number now follows Node Talker.** From this build the app's version is Node Talker's (0.10.9), so the two are easy to compare. Numbers may be skipped or repeated apart: an app-only change takes Node Talker's next number. The jump from 0.6.5 is deliberate. The internal version code is now `X*1000000 + Y*1000 + Z` (it was `X*10000 + Y*100 + Z`), so it keeps rising and does not collide when a patch number passes 99. 0.10.9 is 10009, above 0.6.5 (605), so it installs over the old app.
- **Spectrum when the app plays the audio.** The app computes the spectrum from the audio it is about to play (512 samples, Blackman window, 128 bars from 0 to 4 kHz, the same dB range and smoothing as the browser) and sends it to the page about 25 times a second, but only while the Listen tab is showing, Spectrum is on and audio is playing. Nothing is sent over the network.

## 0.6.5 (2026-11-03)

- **The app records why the feed connects and disconnects.** Every start and stop of listening is saved on the phone and sent to the node (Log tab and `nodetalker_listenlog.jsonl`) as user or system with a reason: the button, the notification's Stop, a headset button, page auto-start, the balancer run, Bluetooth connecting or leaving, a changed sound setting, login rejected, or the service destroyed by Android. Details for system events: screen, app in front, Doze, battery saver, battery optimisation, standby bucket, network.
- **If Android kills the app while it was listening**, the next launch notices (it saved "listening" and the app never said stop) and records "process killed" with Android's own exit reason (for example low memory or excessive resource use) on Android 11 and later.
- **Light on a slow link.** A few hundred bytes per event, only when one happens. Events wait in the phone (up to 200) until the node can be reached.
- Needs Node Talker 0.10.8 on the node; an older node ignores the events.

## 0.6.4 (2026-11-03)

- **The receive-health report now says what the phone's connection was doing**, to tell a phone problem from the Pi's or the internet. It adds: Wi-Fi or mobile data, Wi-Fi signal, frequency and slowest link speed, network changes, battery saver, idle mode, VPN and metered; and for the listen stream: reconnects with the reason (timeout, connect, closed, http), time to first audio, and the longest time audio stopped arriving.
- **Light on a slow link.** Nothing extra is sent: the same small report goes out every 30 seconds only when something happened, plus one short report every 2.5 minutes when all is quiet (about 250 bytes). The phone's signal is read locally every 5 seconds. No probing and no new requests.
- Needs two new permissions without any prompt: network state and Wi-Fi state. No location permission; the Wi-Fi name is not read.
- Nodes older than Node Talker 0.10.7 ignore the new values.

## 0.6.3 (2026-11-02)

- **Receive health can tell the phone's connection from the phone itself.** The report the app sends to the node every 30 seconds now says it comes from the Android app, and splits its underruns in two: those where the audio ran out (the connection) and those where the phone's player fell behind while audio was waiting (the phone itself). It also reports the longest time playback was interrupted. The listen stream is marked as the app's, so the node can see how much audio was waiting to be sent to the phone.
- Nodes older than Node Talker 0.10.3 ignore the extra values and show the report as before.

## 0.6.2 (2026-11-02)

- **Receive health "Phone / browser" row now fills on the phone.** Listen plays audio inside the app, so the node page had nothing to count and the row stayed empty. The app now counts its own underruns, queue resets and silence while it plays, and reports them to the node every 30 seconds. Counting starts 3 seconds after play begins and pauses while muted or when another app holds the audio. Nodes older than Node Talker 0.10.0 have no such row; the app stops reporting to them.

## 0.6.1 (2026-10-28)

- **Bluetooth settings on the Bluetooth card.** Three settings, all off by default, so nothing changes until you turn one on:
  - **Start Listen when a Bluetooth device connects.** Starts Listen on the node you used last.
  - **Stop Listen when the Bluetooth device disconnects.** Listen stops when no Bluetooth output is left.
  - **Start Listen again when the device returns, if a disconnect stopped it.** Only available with the stop setting on.

  These work while the app is open or Listen runs. Android may refuse to start Listen from the background; if it does, tap Listen on the node page. The settings need no Bluetooth permission.

## 0.6.0 (2026-10-28)

- **Bluetooth audio card (read only).** The node list has a Bluetooth button that opens Bluetooth audio. It shows, as Android reports them while the app is open:
  - the Bluetooth audio device and its profile (call headset, music, or other);
  - whether a Bluetooth microphone is connected;
  - the output Node Talker uses (Bluetooth, wired headset, earpiece or phone speaker);
  - the last connect or disconnect, with its time, from the moment the app opened;
  - the media and call volumes, each as a step of its maximum;
  - a note that headset buttons are ignored while Listen or Talk runs.

  The card updates while it is open. Nothing in it needs a Bluetooth permission; the app's permissions are unchanged.

## 0.5.3 (2026-10-28)

- **Node Talker holds the phone's media session while it runs.** Android sends the resume from a Bluetooth connection to the app that holds the media session, so another player (such as VLC) no longer starts its last podcast when a speaker connects. Node Talker ignores play, pause and stop from that session, so headset buttons do nothing while the app runs. The session lasts while Listen or Talk runs; once the app has stopped, Android's resume can reach other players again.

## 0.5.2 (2026-10-28)

- **Listening resumes when another app lets go of the audio.** If another app (a Bluetooth app, navigation, a music app) held the audio when Listen started, or took it while listening, Node Talker stayed silent until you tapped Listen again. It now asks Android to wait for the audio and starts again on its own once the other app lets go.

## 0.5.1 (2026-10-28)

- **Speaker or earpiece is set on the node page.** The choice moved from the app's Audio settings to the Setup card's Headset / audio output card, as "Sound through (app audio)". The app's Audio settings no longer have the Output choice. Changing it there restarts listening at once.
- **The page can read the app's settings.** The app reports its output, receive buffer and microphone filter, so the Phone card shows them.

## 0.5.0 (2026-10-28)

- **Louder listening, three ways.** All three are in the audio settings (Audio settings on the node list):
  - **Output hints.** "Speaker / media volume" is marked louder, and "Earpiece / call volume" quieter. Keep the phone's media volume up for speaker listening.
  - **The page's volume slider works above 100 % in the app.** The slider runs to 200 %. Before, the app stopped at 100 %, so the top half did nothing. Above 100 % now adds up to +6 dB (200 % is +6 dB, the same as in a browser).
  - **Extra loudness (new setting, off by default).** Adds 0 to 12 dB in 1 dB steps, applied with the platform's `LoudnessEnhancer` on the playback session. It works in both speaker and earpiece mode. The slider's extra and this setting add together, capped at 18 dB. Saving the settings restarts listening so the new value applies at once.

## 0.4.0 (2026-10-27)

- **The splash welcomes KD8PGK.** It opens with "Welcome to the KD8PGK Node
  Talker Mobile" above the icon, and "Licensed under CC BY-NC 4.0" below it.
  Tapping the license line opens the license page.
- **The name stays on one line.** Every "Node Talker Mobile" in the app's
  text is joined with non-breaking spaces, so it never wraps.

## 0.3.4 (2026-10-27)

- **The node list now names the repository's license, CC BY-NC 4.0**
  (Attribution-NonCommercial), the same as the `LICENSE` file. 0.3.3 said
  CC BY 4.0 by mistake. Tapping it opens the CC BY-NC 4.0 license.

## 0.3.3 (2026-10-27)

- **Splash screen:** the app opens on its icon, centered on the app's dark
  background, for three seconds, then shows the node list. Opening the app
  from its notification goes straight to the node page, as before.
- **Credits and license on the node list:** "By KD8PGK · Built with Claude AI
  (Anthropic)" and "Licensed under CC BY 4.0" under the app version. Tap the
  license to open it on creativecommons.org.

## 0.3.2 (2026-10-27)

- **No more debug build.** The APK is now a release build, named
  `NodeTalker-0.3.2.apk` (no `-debug`), and the app is no longer debuggable.
  It is signed with the same key as 0.3.1, so it installs over it and keeps
  your nodes and settings.
- Fixes from a code audit:
  - **The page closing no longer closes the app.** If the phone ran low on
    memory or the page's display process stopped, the whole app closed; it
    now shows "The page stopped" with Retry.
  - **Opening the talk channel for another node stops the old node's
    receive cleanly**; before, it stopped but still showed as playing.
  - **The talk channel can't be left open by a race** when it is closed just
    as it finishes connecting.
  - **Stopping receive no longer closes the audio stream on the main
    thread**, which some Android versions refuse.
  - **A microphone that stops working no longer spins the CPU.**
  - **Saving a download** shows an error instead of closing the app if
    Android refuses the chosen file.

## 0.3.1 (2026-10-21)

- **Renamed Node Talker Mobile** (was Node Talker for Android): the name
  under the icon, on the node list and on the releases. The package, the
  release tags (`android-vX.Y.Z`) and the APK file name stay the same.
- **Updates install over the old app.** Test builds were signed with a debug
  key made fresh on each build machine, so Android refused to install one
  over another ("app not installed" / package conflict). Every build is now
  signed with the same debug key, kept in `android/app/debug.keystore`
  (password `android`, as Android's own debug key). Uninstall once to get
  0.3.1; later builds install over it and keep your nodes and settings.

## 0.3.0 (2026-10-21)

- **Phase 3: transmit in the app** (needs Node Talker 0.6.11; app audio).
  The page's push-to-talk button keys through the app, which opens the talk
  channel itself and sends the phone's microphone (8 kHz), so:
  - push-to-talk works on a plain `http://` node too (a browser needs HTTPS
    for the microphone);
  - a tap-to-talk transmission carries on with the screen locked.
- It always unkeys on release, when the page's guard timer runs out (the
  app keeps that time itself), when a phone call or other audio takes
  over, and when the talk channel drops; the node's own time-out and busy
  lock still apply.
- Receive is muted while talking and comes back 1 s after.
- Notification shows "Ready to talk" and "Transmitting".
- **Audio settings:** "Phone's echo and noise filter" for the microphone (on
  by default; turn it off if the audio sounds choppy or muffled).
- Asks for the microphone the first time push-to-talk is used.
- **Background play everywhere:** another app playing sound (music, video)
  no longer pauses receive; only a phone call (or a voice assistant)
  does. Hold-to-talk unkeys when the screen goes off or you switch apps
  (the button can't be held); tap-to-talk keeps going.
- **Battery** button on the node list: opens Android's setting to let Node
  Talker run in the background, with a warning while battery saver may stop
  it. Page audio's setting now says it stops when the screen goes off.

## 0.2.1 (2026-10-21)

- **Fix:** a node saved as plain HTTP whose Node Talker uses HTTPS opened in
  the phone's browser (Node Talker sends plain HTTP on to HTTPS, and the app
  took that for an outside link). The app now follows it, switches the node
  to HTTPS and saves that; the certificate question follows once.

## 0.2.0 (2026-10-21)

- **Phase 2: receive in the background ("app audio", the default).** With
  Node Talker 0.6.10 or later, Listen on the page plays through the app,
  which keeps playing with the screen locked or the app in the background.
  - A notification shows the node and its state (connecting, listening,
    reconnecting, paused) with **Stop**; tapping it opens the node.
  - Reconnects by itself (1 s, then up to every 10 s) if the stream drops.
  - Pauses for a phone call or other audio and carries on after.
  - Keeps Wi-Fi awake while listening.
  - Push-to-talk on the page mutes it; the page's volume slider sets it.
- **Audio settings** (node list): app audio or page audio (as in a browser,
  for when app audio sounds bad); receive buffer 100–1000 ms (default
  300 ms; raise it if audio breaks up); speaker (media volume) or earpiece
  (call volume). Changes apply at once to a node that is playing.
- Android 13+ asks once to show notifications.
- An older Node Talker (without the page side) keeps page audio.

## 0.1.0 (2026-10-21)

- **First build (phase 1: the shell).** Sideload only, signed with a debug key.
- **Nodes:** a list of saved Node Talker addresses (name, address, port,
  HTTPS). Tap to open; press and hold to edit, delete or forget the
  certificate. A full URL can be pasted in the address field.
- **The page:** a node opens its Node Talker page and nothing else. Links to
  any other address (LH, Node Controller, InstMon) open in the phone's
  browser. The app adds `NodeTalkerApp/<version>` to the browser name it
  sends, so a future Node Talker can tell it is inside the app.
- **Certificate:** a node on HTTPS with Node Talker's own certificate asks
  once, showing its SHA-256 fingerprint and the command to check it on the
  Pi. The app remembers it, opens the node without warnings after that, and
  stops with a warning if the certificate ever changes.
- **Plain HTTP** to a node works (Android blocks it unless the app allows it).
- **Microphone** for the page (page audio, HTTPS only, as in a browser):
  Android asks once for the permission.
- **Favorites file:** Download saves through Android's file picker; Upload
  picks a file.
- **Keep the screen on** while a node is open (on the node list).
- Android 8.0 and newer; targets Android 16.
