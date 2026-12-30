# Handoff: DM-1701 hotspot with YSF, NXDN, P25 and M17 rooms

Written 2026-12-29 for another agent. It describes DMR_1701_Gateway 0.25.0 and the changes that make the four
DMR2xxx cross-mode programs work with it. It stands alone: you do not need the conversation it came from.
How to use the finished gateway is in the manual, `docs/Node_Controller_DMR_1701_Gateway_Manual.pdf`.

## 1. What this is

A Raspberry Pi and a Baofeng DM-1701 radio with RadioFoundry firmware make a DMR hotspot. A second DMR handheld talks
through it. On top of the DMR networks (BrandMeister, TGIF) it reaches YSF, NXDN, P25 and M17 rooms.

- **The radio only ever carries DMR.** RadioFoundry's hotspot link refuses the other modes. All cross-mode work is on the Pi.
- **RadioFoundry and MMDVM-Host are not changed.** Nine other programs are changed a little, before they are built.
- `dmrgate`, a single Python file, downloads, changes, builds, configures and runs all of it, and serves the web page
  (https, port 8988).

| | |
|---|---|
| Repository | https://github.com/kd8pgk/ASL-DVS (public) |
| Gateway script | `dmrgate_v0_25_0_20261229.py`, in the top folder. Every release renames the file, so look for `dmrgate_v*.py`. Line numbers here are those of 0.25.0. |
| Changelog | `changelogs/dmrgate.md`. Versions 0.12.0 to 0.20.0 tell how each mode was added. |
| Tests | `ci/test_dmrgate.py` |

### What has worked on the air

On a Pi Zero 2 W: YSF room 44444, an NXDN room, P25 parrot and room 9050, M17 ECHO and an M17 room. BrandMeister and TGIF
work as well. The radio report of 0.24.0 has been tried only with a made-up radio.

## 2. Where the changed files are

**The gateway keeps no changed source files, neither in the repository nor on the Pi.** The changes are pairs of old and new
text inside the gateway script. At build time the script:

1. downloads the original source at one fixed commit,
2. replaces each old text with the new one (each old text has to be there exactly once),
3. builds the program as the user `nobody`,
4. copies the finished program to its place and deletes the source.

| What | Where |
|---|---|
| The edits | `dmrgate_v0_25_0_20261229.py`, lines 201 to 1008: `GATEWAY_EDITS`, `YSF_EDITS`, `LINK_EDITS` (DMR2YSF), `NXDN_EDITS`, `NXLINK_EDITS` (DMR2NXDN), `P25_EDITS`, `P25LINK_EDITS` (DMR2P25), `M17_EDITS`, `M17LINK_EDITS` (DMR2M17) |
| The two rewritten voice files | same place: `P25_VOICE` and `M17_VOICE` (`MBEVocoder.h`, `MBEVocoder.cpp`) |
| Commits and build flags | `PROGRAMS`, line 1009 |
| The code that applies them | `edit_source()` and `step_build()` |
| **The same changes as patches** | **`patches/` in this folder.** Made from the script; each gives files identical to what the script makes. The gateway does not read them, so a change to the script needs new patches here. |
| Finished programs on the Pi | `/usr/local/lib/asl_dvs/dmrgate/hotspot/bin/` |
| Build folder on the Pi | `/var/lib/asl_dvs/dmrgate/build/`. Each program's source is deleted once it is built. |
| Settings on the Pi | `/etc/asl_dvs/dmrgate/`: `dmrgate.json` and the `.ini` files (mode 0700, holds passwords) |
| Room and ID lists on the Pi | `/var/lib/asl_dvs/dmrgate/` |

If an edit no longer fits, a DMR2xxx program is not built and the page says why. DMRGateway and the four mode gateways are
built unchanged instead, and the page names what is then missing.

## 3. How the parts connect

```
handheld --RF--> DM-1701 --USB--> MMDVM-Host --> DMRGateway --> BrandMeister, TGIF, ... (internet)
                                                     |
                                                     +--> DMR2YSF  --> YSFGateway  --> YSF room
                                                     +--> DMR2NXDN --> NXDNGateway --> NXDN room
                                                     +--> DMR2P25  --> P25Gateway  --> P25 room
                                                     +--> DMR2M17  --> M17Gateway  --> M17 room
```

To DMRGateway, each DMR2xxx program is one more DMR master on 127.0.0.1. All ports are UDP on 127.0.0.1, except the last column.

| Mode | Prefix | DMR2xxx listens for DMRGateway | DMRGateway's own port | DMR2xxx, mode side | Mode gateway | Port to the internet |
|---|---|---|---|---|---|---|
| YSF | 7 | 62053 | 62054 | 62055 | 62056 | 62057 |
| NXDN | 9 | 62058 | 62059 | 62060 | 62061 | 62062 |
| P25 | 1 | 62063 | 62064 | 62065 | 62066 | 62067 |
| M17 | 15 | 62068 | 62069 | 62070 | 62071 | 62072 |

MMDVM-Host uses 62052 and DMRGateway 62051. The usual 62031 and 62032 are avoided because DVSwitch's MMDVM_Bridge uses them.
The MMDVM-Host, DMRGateway, YSFGateway, NXDNGateway and P25Gateway builds need an MQTT broker: mosquitto on 127.0.0.1:1883.

### Numbers on the handheld

- **TG 9, slot 2** is the room or talkgroup picked on the page. This is the normal way to use it.
- **Prefix and number** reaches a room directly: 7000052 is YSF room 52, 9022022 is NXDN room 22022, 1009050 is P25 room 9050.
- **Prefix and zeros** leaves the room: 7000000, 9000000, 1000000, 15000000. DMRGateway turns these into TG 4000.
- **M17 numbers** are made from the name. For `M17-XYZ` and a module, with `A`=0 to `Z`=25 and `0`=26 to `9`=35:

  `number = 10000 + (X*1296 + Y*36 + Z) * 26 + module` (module `A`=0 to `Z`=25)

  M17-USA C is 700770, so 15700770 on the handheld. ECHO is 1. The gateway's `room_num()` and `roomOf()` in the
  DMR2M17 patch have to agree.

## 4. What was changed, and why

Line counts are added / removed. The commit is the one the patch fits.

| Patch | Program and commit | Lines | Needed because |
|---|---|---|---|
| `01` | DMRGateway `4513514` | 59 / 8 | It waited 10 s before each sign-in, and quit when one server name was not found. Now 0.2 s, and names are looked up in the background. |
| `02` | YSFGateway `2aaaa24` | 4 / 0 | It gave up on a room that stopped answering. It also did not tell the room when it stopped. |
| `03` | DMR2YSF `7328c9e` | 16 / 6 | It linked only rooms in its talkgroup list. A disconnect was dropped when repeated. The first call after a change of room lost its start. An unknown caller showed with your own ID. |
| `04` | NXDNGateway `8923086` | 17 / 0 | Its log did not say when a room is linked or lost. |
| `05` | DMR2NXDN `7328c9e` | 73 / 4 | An unknown caller showed with your own ID. It also adds `VoiceLevel` (dB, in `[DMR Network]`). |
| `06` | P25Gateway `0e549af` | 17 / 0 | As NXDNGateway. |
| `07` | DMR2P25 `7328c9e` | 224 / 154 | It turned the voice into sound and coded it again, with a library that runs ARM code. It mixed up the two callers, never ended a call that broke off, and used a whole processor core. |
| `08` | M17Gateway `c72b989` | 72 / 15 | It could not go back to a room after a disconnect, kept a room's old address, and allowed no ending on the call sign. |
| `09` | DMR2M17 `7328c9e` | 383 / 104 | It ran only on some kinds of Pi, reached one fixed room, and spoiled the call after one that broke off. |

`07` and `09` include the two rewritten `MBEVocoder` files. Commit `7328c9e` is https://github.com/juribeparada/MMDVM_CM.

**In all four DMR2xxx programs** (`MMDVMNetwork.cpp`): after a restart, the program answers DMRGateway's ping with `MSTNAK`,
so DMRGateway signs in again within seconds. Without it, a restarted program can stay unreachable.

**The voice:**

| Mode | From the handheld | To the handheld |
|---|---|---|
| YSF, NXDN | The same voice coder as DMR, repacked | The same |
| P25 | Parameters carried across with OP25's code, no sound in between | The same |
| M17 | Parameters to Codec 2, no sound in between | Codec 2 to sound, then coded for DMR |

## 5. Build it

On Debian or Raspberry Pi OS:

```bash
sudo apt-get install -y g++ make git ca-certificates libmosquitto-dev nlohmann-json3-dev mosquitto
```

```bash
./build.sh
```

`build.sh` gets each original at its fixed commit, applies the patch and builds all ten programs into `bin/`. Set `JOBS=1` on a
Pi with 512 MB of memory. It does not install or start anything.

Things to know:

- MMDVM-Host is built as published. No patch.
- DMR2P25 and DMR2M17 need OP25 next to `MMDVM_CM` (`../../op25` from the program's folder), at commit `3fbe812`, unchanged.
- M17Gateway needs `-DHAVE_LOG_H`.
- The original Makefiles of DMR2P25 and DMR2M17 want `md380_vocoder`, `imbe_vocoder` and `mbe` libraries. The patches remove that need.

**The normal way** is to let the gateway do it. This installs the testing version of `dmrgate` only; the page's Install card builds the rest:

```bash
curl -fsSL https://raw.githubusercontent.com/kd8pgk/ASL-DVS/main/bootstrap.sh | sudo ASL_DVS_CHANNEL=testing bash -s -- --tools=dmrgate
```

## 6. Settings

`examples/etc/` has every `.ini` file as the gateway writes it, with the placeholder call sign `N0CALL`, ID `1234567` and password
`CHANGE-ME`. In that example, YSF room 52 is picked and the other networks are quiet.

**The rules in DMRGateway.ini that matter:**

```ini
[DMR Network 3]
Name=DMR2YSF
Address=127.0.0.1
Port=62053
Local=62054
TGRewrite=2,9,2,52,1
TGRewrite=2,7000001,2,1,999999
TGRewrite=2,7000000,2,4000,1
```

1. TG 9 on the handheld is room 52, both ways. Only the picked network has this line.
2. 7000001 and up is room 1 and up.
3. 7000000 is TG 4000, the disconnect.

**A quiet network** has `TGRewrite=1,1,2,1,16777215` as its first line. That sends its calls to slot 1, which MMDVM-Host has turned
off. The network stays signed in, but is not heard. Without this, two networks fight over the one slot.

**Room lists** (`examples/rooms/`):

- YSF, NXDN and P25 take JSON with only the rooms in your favorites and the ones picked lately. M17 takes `NAME host port` lines, all reflectors.
- **Give YSFGateway a list it can write to.** It opens the file for reading and writing. With a read-only list it has no rooms at
  all, and no room links. This was the reason that YSF did not work at first.
- `own_id.txt` is `ID<tab>CALL`. A Pi with less than 900 MB of memory gets only this one, because the whole ID list takes about 46 MB.

**Services** (`examples/systemd/`): each program runs as a `DynamicUser` and gets its settings through `LoadCredential`. The mode
gateway's service copies the room list to `/run/dmrgate-<mode>/` before it starts, which is the writable copy above. The
DMR2xxx service is `PartOf` its mode gateway, so both restart together.

## 7. How a pick works

`tune_cycle()` in the gateway script:

1. Send a disconnect (TG 4000) to the network in use.
2. Write the new `DMRGateway.ini` and restart only DMRGateway. For a room, the mode gateway gets a new list if it changed.
3. Wait until that network is signed in.
4. Send a disconnect to the new network, then a short DMR call on TG 9. The network or room starts sending after that call.

The call in step 4 is a UDP packet to DMRGateway with MMDVM-Host's port as its sender (`key_up()`), so it needs root. The radio does not
transmit for it. Editing the `.ini` and restarting is not enough: nothing comes back until something keys up on TG 9.

DMRGateway also keeps the slot for 10 s after a call from the handheld and 7 s after one from a network. A key-up inside that time
to another network is lost, so the gateway waits first (`slot_held()`).

## 8. Test it

The gateway's tests have made-up masters and rooms and run the real programs against them. They reach no real network.

```bash
B=/path/to/bin
ASL_TEST_MMDVMHOST=$B/MMDVM-Host ASL_TEST_DMRGATEWAY=$B/DMRGateway \
ASL_TEST_YSFGATEWAY=$B/YSFGateway ASL_TEST_DMR2YSF=$B/DMR2YSF \
ASL_TEST_NXDNGATEWAY=$B/NXDNGateway ASL_TEST_DMR2NXDN=$B/DMR2NXDN \
ASL_TEST_P25GATEWAY=$B/P25Gateway ASL_TEST_DMR2P25=$B/DMR2P25 \
ASL_TEST_M17GATEWAY=$B/M17Gateway ASL_TEST_DMR2M17=$B/DMR2M17 \
python3 ci/test_dmrgate.py RealGateway RealYsf RealNxdn RealP25 RealM17 RealAll
```

Run them as root, with nothing else using ports 10000 and up. RealM17 and RealNxdn take about 2.5 minutes each. Two groups of tests are left out
unless you ask for them:

- `ASL_TEST_SLOW=1` adds four tests of 1 to 2 minutes each: a room that goes silent and comes back.
- One DMRGateway test runs only when the program lies next to its changed source. Point `ASL_TEST_DMRGATEWAY` at `work/DMRGateway/DMRGateway`.

**Result on 2026-12-29**, on an x86-64 machine without a network, with the ten programs that `build.sh` had made from the patches:

| Tests | Result |
|---|---|
| RealGateway | 17 of 17 passed |
| RealYsf | 4 of 4 passed |
| RealNxdn | 7 of 7 passed |
| RealP25 | 5 of 5 passed |
| RealM17 | 9 of 9 passed |
| RealAll, with the tests of the radio report | 15 of 15 passed |

That includes the five tests that are left out by default. These tests have a made-up radio. They say nothing about how it sounds on the air.

**On the air**, start with an echo: BrandMeister private call 9990, a YSF or NXDN or P25 parrot room, M17 ECHO (it runs on the Pi and needs no
reflector). Do not send test traffic to rooms that people use.

## 9. When something does not work

| What you see | Look at |
|---|---|
| No reply from the radio | On the radio: Settings > Connections > Hotspot allowed. USB ID is 1FC9:0094, 115200 baud. |
| "Unable to load/parse JSON file" in the YSF log | The room list is not writable for YSFGateway (section 6). |
| Two networks cut each other off | A network that is not in use lacks the quiet line (section 6). |
| A network signs in and drops, again and again | Another hotspot or node uses the same DMR ID and hotspot number. A server keeps one sign-in per number. |
| Nothing is heard after a pick | Nothing keyed up on TG 9 yet, or it keyed inside the 10 s (section 7). |
| The hotspot does not start next to an AllStar node | DVSwitch services hold ports and the DMR ID. The gateway stops them (`DVS_UNITS`). |
| A handheld next to the radio is not decoded | Too strong a signal. Lowest power, more distance, or a RadioFoundry from December 26, 2026 or later. |
| Parrot says that your voice is low | `VoiceLevel` 3, 6 or 9 in the `[DMR Network]` part of the YSF (since 0.36.0), NXDN, P25 or M17 link, or in the `[DMR Network N]` part of DMRGateway (since 0.36.0). |
| An M17 reflector turns you away | It may not have that module. There is no "all modules" for a hotspot. |

Logs: `journalctl -u dmrgateway -u mmdvmhost -u dmrgate-ysf -u dmrgate-dmr2ysf` and the same names with `nxdn`, `p25` and `m17`. **Copy all** on the
page's System tab takes all of them without the passwords.

## 10. If you change something

Read `CLAUDE.md` in the repository first. It is binding there. In short, for this tool:

- Change the edits in the gateway script, not a built source. The gateway sees that its edits changed (`edits_id()`) and the page offers **Update**.
- Every change gets a new version, a new file name, an entry in `changelogs/dmrgate.md`, and new names in `README.md` and `ci/test_servers.py`.
- No comments or docstrings in the script. Run `python3 ci/check_repo.py --base origin/main`.
- Many functions are exact copies from Last Heard, Node Talker and others. The check fails a copy that differs.
- To move to a newer upstream commit, change the commit in `PROGRAMS`, check that every edit still fits, build, and run section 8.
- Never put a real call sign, DMR ID or password into a file of the repository. The settings on the Pi hold passwords.

## 11. Licenses

- MMDVM-Host, DMRGateway, the four mode gateways and MMDVM_CM are under the GNU GPL, version 2 (some files: or later). The changes here are to that code.
- OP25 is GPL version 3 or later. Some files in DMR2P25 and DMR2M17 are version 2 only, and that does not go together with version 3 in a program
  that is passed on. **So build DMR2P25 and DMR2M17 on the machine that uses them, and do not give out the finished programs.** The patches and the
  sources can be passed on.
- The gateway script is CC BY-NC 4.0. The Credits card on its Edit tab names everyone.

## 12. Limits

- One slot, one call at a time. Simplex: the handheld and the DM-1701 share one frequency.
- One room at a time. A pick leaves the room you are in, and joins the new one.
- 0.23.0 to 0.25.0 have not been on a real Pi yet.
- D-Star, POCSAG and FM are off. FCS rooms for YSF and XLX for DMR are left out.

## In this folder

| | |
|---|---|
| `HANDOFF.md` | This text. `docs/Node_Controller_DMR_1701_Gateway_Handoff.pdf` is made from it: `cd docs/src/dmrgate_handoff && node build.mjs`. |
| `patches/` | The nine changes, for `git apply` in each program's repository |
| `build.sh` | Gets, changes and builds all ten programs |
| `examples/etc/` | The settings files, with placeholder values |
| `examples/rooms/` | The room lists and the ID file, with placeholder values |
| `examples/systemd/` | The ten services |
