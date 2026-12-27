# DMR_1701_Gateway changelog

Current file: `dmrgate_v0_1_0_20261227.py`. Newest entries first.

## 0.1.0 (2026-12-27)

The first version: a page that turns a Baofeng DM-1701 with RadioFoundry firmware into a DMR hotspot on BrandMeister. A second DMR handheld talks through it.

- **Its own Pi.** The DM-1701 is plugged into the Pi with its USB cable. There is no AllStarLink, no DVSwitch and no AMBE stick in it. It refuses to install its services next to DVSwitch or next to another MMDVMHost or DMRGateway.
- **Radio tab:** frequency (with a note for satellite segments and for the edges of the US amateur bands), color code, the five power steps, call sign, DMR ID and hotspot number, how often the call sign goes out in Morse, and the longest transmission. Saving restarts the hotspot.
- **BrandMeister:** the server and the hotspot password. The password is kept on the Pi in a file only root can read and is never sent back to the page or shown in the logs. **Forget password** deletes it and stops the hotspot. Talkgroups are picked on the handheld, on timeslot 2.
- **DM-1701 card:** whether the hotspot runs, the USB port, the firmware, the call going on now, the last call, the BrandMeister sign-in with the reason when it fails, and today's totals.
- **Install card:** gets the build tools, builds MMDVMHost and DMRGateway from their source and starts both at boot, each step with its state. Install carries on from the last finished step. **Build again** gets the newest MMDVMHost and keeps the hotspot running until the new build is ready. **Reset** removes what a failed or stopped install left and never touches a working one or your settings.
- **System tab:** processor, temperature, memory and SD card, the three services, the logs, the network, a read-only test of the SD card, and restart or shut down of the Pi (each asks first).
- A radio that comes back on another USB port is picked up again within half a minute.
- The hotspot programs run without root, and get their settings files from systemd.
- Login, sessions, certificate, launcher and look are the suite's shared ones. Port 8988, https.
- Not in this version: other networks, favorites, tuning from the page, and Last Heard.
- **Not tested yet on a Pi or with a radio.** DMRGateway was built by the Install card and signed in to a stand-in BrandMeister server, with calls passed both ways, and the services ran under systemd. MMDVMHost itself has not been run with this tool: a stand-in took its place, and its settings file and the log lines the page reads follow its published examples.
