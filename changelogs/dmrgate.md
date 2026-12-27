# DMR_1701_Gateway changelog

Current file: `dmrgate_v0_1_0_20261227.py`. Newest entries first.

## 0.1.0 (2026-12-27)

The first version: a page that turns a Baofeng DM-1701 with RadioFoundry firmware into a DMR hotspot on BrandMeister. A second DMR handheld talks through it.

- **Its own Pi.** The DM-1701 is plugged into the Pi with its USB cable. There is no AllStarLink, no DVSwitch and no AMBE stick in it. It refuses to install its services next to DVSwitch or next to another MMDVM-Host or DMRGateway.
- **Radio tab:** frequency (with a note for satellite segments and for the edges of the US amateur bands), color code, the five power steps, call sign, DMR ID and hotspot number, how often the call sign goes out in Morse, and the longest transmission. Saving restarts the hotspot.
- **BrandMeister:** the server and the hotspot password. The password is kept on the Pi in a file only root can read and is never sent back to the page or shown in the logs. **Forget password** deletes it and stops the hotspot. Talkgroups are picked on the handheld, on timeslot 2.
- **DM-1701 card:** whether the hotspot runs, the USB port, the firmware, whether the radio answers and what to check when it does not, the call going on now, the last call, the BrandMeister sign-in with the reason when it fails, and today's totals.
- **Install card:** gets the build tools, builds [MMDVM-Host](https://github.com/g4klx/MMDVM-Host) and [DMRGateway](https://github.com/g4klx/DMRGateway) from their source, each at the version this tool was checked with, and starts both at boot, each step with its state. Install carries on from the last finished step. **Build again** builds both from the start and keeps the hotspot running until the new build is ready. **Reset** removes what a failed or stopped install left and never touches a working one or your settings.
- **System tab:** processor, temperature, memory and SD card, the three services, the logs, the network, a read-only test of the SD card, and restart or shut down of the Pi (each asks first).
- A radio that comes back on another USB port is picked up again within half a minute.
- The hotspot programs run without root, and get their settings files from systemd.
- **Files in the suite's usual places, one folder each:** settings (`dmrgate.json`) and the two hotspot programs' own settings files (`MMDVM-Host.ini`, `DMRGateway.ini`) in `/etc/asl_dvs/dmrgate/` (0700), working data in `/var/lib/asl_dvs/dmrgate/`, programs in `/usr/local/lib/asl_dvs/dmrgate/`. The certificate is the suite's shared one in `/etc/asl_dvs/tls/node/`. Uninstalling keeps `dmrgate.json`.
- **Built from the suite's own functions where one does the job.** Login, web server, install, settings files, unit states, restart and shut down, temperature, power, processor and memory readings are exact copies from the other tools, and the repository check fails a copy that differs (methods of a class too). Services on the System tab use the same words as in Node Talker and Node Controller.
- Login, sessions, certificate, launcher and look are the suite's shared ones. Port 8988, https.
- Not in this version: other networks, favorites, tuning from the page, and Last Heard.
- DMR only. RadioFoundry's hotspot link refuses the other modes, YSF included.
- **Not tested yet on a Pi or with a radio.** The real MMDVM-Host and DMRGateway were built and run with the settings files this tool writes, against a stand-in radio and a stand-in BrandMeister server, with voice calls passed both ways.
