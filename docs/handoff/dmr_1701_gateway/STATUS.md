# Where DMR_1701_Gateway stands: 0.41.0, 2026-12-30

For the next session or agent. Read `CLAUDE.md` in the top folder first: its rules are binding. Then this text. `HANDOFF.md` next to it
explains how the gateway works, but it describes 0.25.0; section 2 here lists what it does not know yet. D-Star repeater links have their own
handoff in `docs/handoff/dstar_repeater/`.

## 1. State

- 0.41.0 is on `main` (testing channel). Nothing is half done.
- The missed room change of 0.34.0 is fixed (section 3).
- 0.39.0 to 0.41.0 change only the page; the programs are those of 0.38.0, which passed the gateway's own tests, the 82 tests with the real programs, and the server, security, Install Monitor and CI tests.
- **Bench only:** 0.38.0 to 0.41.0 have not been reported from a real node yet. The owner has run 0.30.0 to 0.37.0 on a laptop node with
  a DM-1701 and a DMR handheld.
- On the air so far: YSF, NXDN, P25 and M17 rooms, their parrots or echo, and a D-Star repeater link. D-Star was called "better, still some robot in
  there" after 0.28.0; 0.30.0 changed the conversion again after that.

## 2. What `HANDOFF.md` does not know (0.26.0 to 0.41.0)

`changelogs/dmrgate.md` has the details.

| Version | Change |
|---|---|
| 0.26.0 | DMR2DSTAR and DStarGateway: XRF, DCS and REF reflectors, prefix 2. Now twelve programs, not ten. |
| 0.27.0 | D-Star repeaters by call sign and module, over D-Plus or DExtra |
| 0.28.0 | Corrected voice table for D-Star, bass and treble sliders. The sources stay on the Pi (`SOURCE_DIR`) and only changes are downloaded. |
| 0.29.0 | One line per call in the log: length, lost frames, pauses, wrong bits, loudness (`CALL_REPORT`, `CallReport.h`) |
| 0.30.0, 0.31.0 | New voice conversion for D-Star, then P25 and M17. Voice test card on the System tab. |
| 0.32.0 | Copy all modes; the sliders at the top of a copied log |
| 0.33.0 | The page's own key-up stops when the handheld keys up (`key_up`, `hand_keyed`) |
| 0.34.0 | Early key-ups reach the new room; an interrupted disconnect is sent later (`leave_net`, `leave_rest`, `leave_late`, `key_turn`); D-Star is ended after 3 seconds when it does not stop |
| 0.35.0 | A disconnect never holds the slot (`GATEWAY_EDITS`, `DMRGateway.cpp`; `slot_opens` on the page); the voice line in the log (`details` in `CallReport.h`, `compare` in the converters); Keep my next echo call (`echo_start`, `echo_listen`) |
| 0.36.0 | `VoiceLevel` for DMR2YSF and for each DMR network of DMRGateway (`VoiceLevel.h` from `VOICE_LEVEL`, shared with DMR2NXDN); M17 treble (`BELOW_1K`, `LIFTS` in `M17_VOICE`); the modes on the Network card (`modes` in `system_view`) |
| 0.37.0 | Roll back: `roll_*` and `swap_job`. `/var/lib/asl_dvs/dmrgate/rollback/versions.json` lists the versions that ran, with their programs, settings and source commits; its `keep` list is also read by Install Monitor 2.134.3. Kept source commits are held by `refs/kept/<commit>` |
| 0.38.0 | `CVoiceCare` in `VoiceLevel.h`, in all six programs: `VoiceHelp` in the ini is 1 (automatic level) + 2 (quieter pauses) + 4 (loud word control). `aim()` is the wanted loudness, -22 dB, M17 -24. DMR2YSF and DMR2NXDN fill up an unfinished call before a new header (`m_part`); before, the header could be read as voice |
| 0.39.0 | Page only: sticky title, tabs and `#air` (`--hh`, `--nh`, `--ah` from a ResizeObserver; off in `.phone`); `sum()`/`worst()` for the state in a System card's title bar; `shutEdit()` when leaving Edit (`netTyped` keeps a typed form); `SIZED`/`sizeOn` for the card sizes |
| 0.40.0 | Page only: `#duo` holds `#favlist` and `#lists` (`#listbar`, `#hcard`, `#callcard`; `showList()`, `listing()`), under the sticky `#favcard` with the controls (`--th`, `--fh`, `--lh`). SD card, Updates, Other services, Voice test and Library are on Edit, which also reads `/api/system`. `.pwrbar` is the Power line. |
| 0.41.0 | Page only: Gateway Mobile uses the dashboard's tabs. `LISTS` has `favs` there (`#lt-favs`, `#favlist` moved after `#listbar`); no `#p-heard`. |

- D-Star ports on 127.0.0.1: DMR2DSTAR listens on 62073, DMRGateway's own port is 62074, then 62075 (DMR2DSTAR, mode side) and 62076 (DStarGateway).
  DStarGateway uses 62077 to the internet.
- `patches/` and `build.sh` are those of 0.25.0. Use `bench/build.py` instead: it takes the edits out of the current gateway script.
- Do not give out finished DMR2P25, DMR2M17 or DMR2DSTAR programs (licenses, section 11 of `HANDOFF.md`).

## 3. The missed room change (fixed in 0.35.0)

From TGIF to room B, and seconds later to room A of the same mode, with an early key-up each time, the gateway stayed on room B: 8 of the 9 misses in 464 picks.

The cause was in DMRGateway. It reserves the time slot for the network of the last call from the radio for `RFTimeout` (10 seconds). The held-back
disconnect to TGIF counted as such a call. When the handheld cut it short, its own call and the page's key-up, both to the room network, were dropped
until the 10 seconds were over. Now a group call to 4000 (with any prefix) clears the slot before it is routed, and again when it ends.

The page shortens its waits after a disconnect only when the installed DMRGateway is the changed one (`slot_opens`: the commit and the edits in `install.json`).
Without **Update** it waits as before.

**The same reservation made 0.34.0 go dead.** Its held-back disconnect (`leave_late`) went out about 11 seconds after the call and reserved the slot for the network
that was left: for 10 seconds nothing got through in either direction. The owner reported it ("something in 34 broke tx/rx"), and the bench shows it on YSF, NXDN, P25 and D-Star.
With an old DMRGateway the page now never sends a late disconnect (`slot_opens` in `tune_cycle`).

**A second cause of missed changes:** a call that is cut after its header left the DMR2xxx program waiting, so it took the header of the next call for a repeat and ignored it
when it was the disconnect (YSF, NXDN, D-Star). `NEW_CALL` counts a header with another destination as a new call. That was also the single miss on NXDN (round 5 of the loop with seed 77).

`pending.py` shows the first case on purpose. Before: M17, D-Star and YSF missed with a pause of 3 seconds. After: all five modes link the right room with 3 and 30 seconds.

## 4. Other limits found on the bench

- YSF: YSFGateway ignores the room for about 1.5 seconds after your own call ends, so the start of a quick reply is lost (seen in a capture, the same in 0.34.0).
- YSF: a call from a room whose very first piece is lost is not heard at all. A fix needs a program edit, so the page would ask for **Update**.
- P25, D-Star and M17 cut a call from a room in two at pauses of about half a second or more. D-Star loses the rest after a pause of 2.5 seconds.
- P25 ends a call early when pieces arrive more than about 80 ms out of order.
- A D-Star and M17 call in one of the owner's logs came out about 3 dB louder than expected. The bench does not show it. Unexplained.
- **M17 treble (fixed on the way out in 0.36.0).** Codec2's decoder, the same one in every M17 radio, raises everything below 1000 Hz. The gateway now sends that part 1.4 dB softer and
  the rest 5 dB louder, or 2.3 dB, or as it is, whichever still fits under the highest loudness that Codec2 can send. Loudness stays within half a dB of 0.35.0. Voices from M17 stations are not changed.
- M17 also makes nearly all of a voice buzz (about 57% before, 88% after): Codec2 has one voiced/unvoiced choice for the whole 20 ms piece, not one per band.
- DStarGateway takes over 10 seconds to stop when its sign-in server is silent or refuses. With no server there it stops at once. A server that answers normally
  was not tried, nor was the 3-second limit under a real systemd.

## 5. The bench (`bench/`)

Loopback only: `run.sh` starts everything with `unshare -n`, so nothing can reach a real network. Never send test traffic to real rooms, reflectors or repeaters.
It needs root, and the build packages that the gateway's own install step uses.

| File | |
|---|---|
| `build.py WORK BIN [names]` | Downloads the twelve programs at their fixed commits, applies the edits of the newest `dmrgate_v*.py` and builds them. Keeps the downloads in `WORK/kept`. |
| `run.sh OUT real TEST` | One group or test of `ci/test_dmrgate.py` with the real programs, such as `RealM17` |
| `run.sh OUT night TEST` | `night.py`: `test_loop` (random picks, key-ups and calls), `test_line` (loss, jitter, doubles, pauses), `test_spoiled` (damaged data), and `NDStar.test_stop` |
| `run.sh OUT early TEST` | `early.py`: a key-up at each of the times in `WAITS` after a pick |
| `run.sh OUT pending TEST` | `pending.py`: the room change of section 3 |
| `run.sh OUT voice TEST` | `voice.py`: plays real speech through a mode, both ways, and prints the call and voice lines. `AUDIO` is a folder with `.ambe` files, such as `WORK/DMRGateway/Audio`, or one kept echo call (the copied text in a `.txt` file). `NAMES`, `BURSTS` and `LEVEL` pick the files, the length and the slider. |

Classes: `NYsf NNxdn NP25 NDStar NM17` in `night`, `EY EN EP ED EM` in `early`, `PY PN PP PD PM` in `pending`, `VY VN VP VD VM` in `voice`. Different modes can run at the same time.
Settings are variables: `LIMIT` (seconds, 900), `NIGHT_MIN`, `NIGHT_SEED`, `NIGHT_FOCUS=1` (key-ups at the weak moment only), `NIGHT_BATCHES`, `NIGHT_WAITS`.
`night` writes one `.jsonl` file per mode; a line with `"kind": "bad"` is a fault. To repeat the loop that found section 3:

```bash
BIN=/path/to/bin NIGHT_FOCUS=1 NIGHT_SEED=77 NIGHT_MIN=25 LIMIT=2400 docs/handoff/dmr_1701_gateway/bench/run.sh /tmp/out night NM17.test_loop
```

## 6. Ideas with no go yet

Ask the owner before building any of these.

- An echo or parrot test from the page that scores what comes back
- Finding repeaters through ircDDB; an AMBE stick for D-Star
- Late entry for YSF calls (section 4)
- Bringing `HANDOFF.md`, `patches/`, `build.sh` and the manual up to 0.41.0
- Node Controller: read the link state after a repeater link, a D-Plus row in SysMon, DMR2DSTAR as one more DMR network for DVSwitch (see the D-Star repeater handoff)

**Said no or not now:** an audio link from the DM-1701 to ASL3, an FM link or relay, a second dashboard, a bench kit for the radio.

## 7. How the owner wants it

- Plain words. No sound, calls or push messages.
- Use code that is there and the functions the suite shares. Settings go to the usual system folders.
- Show/hide sections start hidden. YSF, NXDN, P25, D-Star and M17 come last in lists, in that order.
- A question that needs a go is in bold. "Plan only" means no code.
- Real call signs, DMR IDs and passwords never go into the repository. The tests use N0CALL, W9NOID, W1AW, W9RPT and KB9XYZ.
