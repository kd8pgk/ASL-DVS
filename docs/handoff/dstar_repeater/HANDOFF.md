# Handoff: D-Star repeater links for Node Controller and DVSwitch

Written 2026-12-30 for another agent. It tells how DMR_1701_Gateway links to a D-Star repeater, and how to get the same link from a node with
Node Controller and DVSwitch. It stands alone: you do not need the conversation it came from. Nothing in Node Controller, SysMon or
DVSwitch has been changed yet.

## 1. The short version

- DVSwitch's own D-Star program, ircDDBGateway, can already link to a repeater. Node Controller already sends the right command with the right spacing.
- What was missing is the **address** of the repeater. D-Plus brings it, without ircDDB: set `dplusEnabled=1` and `dplusLogin` in
  `/etc/ircddbgateway`, with a call sign that is registered for D-Star.
- Node Controller says "link sent" even when nothing happens. ircDDBGateway accepts every link command and does not report a failure.
  It does tell the state of the link when it is asked. Section 5 has the code for that.
- **Sound is a separate matter.** For D-Star, a node with DVSwitch most likely needs an AMBE stick or an AMBE server. Section 6 has a way around that.

Do section 4 first. It is settings only, and it may be all that is needed.

## 2. Call signs, spacing and addresses

A D-Star name is always 8 characters. For a repeater the last one is the module letter, and spaces fill the gap. In this section `·` stands for one space.

| What | Form | `W1AW`, module B |
|---|---|---|
| Repeater module, the thing to link to | call filled up to 7, then the module | `W1AW···B` |
| Its gateway, the name that addresses are stored under | call filled up to 7, then `G` | `W1AW···G` |
| Link command in the UR field, and in `dvswitch.sh tune` | call filled up to 6, then the module, then `L` | `W1AW··BL` |
| Unlink command | 7 spaces, then `U` | `·······U` |

- The `G` is never typed or sent. The program makes it to look up the address. A user picks the module, mostly A, B or C.
- `W1AW·B`, `W1AWB` and `W1AW··B` are all wrong. ircDDBGateway takes them without a word and links nothing.
- Node Controller builds the first and third form right (`_dstar_link_target()`, `_dstar_link_str()`).

**Two kinds of link.** Most repeaters use D-Plus (UDP port 20001). It only takes registered call signs. Some use DExtra (UDP port 30001).
The program picks the kind from the place where it found the address:

| Where the address comes from | Kind of link | Needs |
|---|---|---|
| D-Plus sign-in: a list of all active reflectors **and repeaters**, at the start and every 6 hours | D-Plus | `dplusEnabled=1` and a registered `dplusLogin` |
| `DPlus_Hosts.txt` | D-Plus | `dplusEnabled=1` |
| `Gateway_Hosts.txt`, in the home folder only | DExtra, or D-Plus if the sign-in lists the repeater too | |
| ircDDB | DExtra, unless the D-Plus sign-in lists the repeater too | an ircDDB server that knows the repeater |

The last row explains links that never came up: with D-Plus off, ircDDB finds the repeater, but the program then calls it over DExtra.
A repeater that only speaks D-Plus does not answer that.

## 3. How the gateway does it

DMR_1701_Gateway uses DStarGateway, a newer relative of ircDDBGateway, with ircDDB off. It has done repeater links since 0.27.0, and a real
contact through a D-Plus repeater was made with it.

- The changes to DStarGateway are `DSTAR_EDITS` in `dmrgate_v*.py`. `CCacheManager::setHost()` keeps a typed address per repeater and looks its name up
  again for each call. `findRepeater()` tries that first, then the D-Plus list.
- An unknown repeater gives the log line `... is unknown, ignoring link request`. The original says nothing.
- The program answers with its link state when it is asked, so the page can show "Linked to", "Calling" or "turned this Pi away".
- `star_says()` turns the log lines into those texts. The repeater list is on the DMR2DSTAR card: call sign, module, D-Plus or DExtra, and an
  address that may stay empty.

DVSwitch needs none of these program changes. Its remote control gives the link state (section 5), and a hosts file holds a typed address (section 4).

## 4. DVSwitch: the settings

In `/etc/ircddbgateway`. SysMon can edit it and restart the service: ASL-DVS tab, D-Star card.

| Key | Value | Why |
|---|---|---|
| `dplusEnabled` | `1` | Signs in and gets the addresses. It is `0` in the original file. |
| `dplusLogin` | the registered call sign | **Do not leave it empty.** The sign-in then uses `gatewayCallsign` and works, but the repeater is sent an empty name. |
| `dextraEnabled` | `1` | For repeaters and XRF reflectors that use DExtra |
| `gatewayCallsign`, `repeaterCall1` | the call sign | |
| `repeaterBand1` | one letter | The node's own module |
| `remoteEnabled` | `1` | Node Controller needs it to read the link state |
| `remotePassword`, `remotePort` | set | Do not forward this port on the router |
| `ircddbEnabled` | as it is | Not needed for D-Plus repeaters |

See what is set now. This leaves the password out:

```bash
grep -E '^(gatewayCallsign|repeaterCall1|repeaterBand1|dplusEnabled|dplusLogin|dextraEnabled|remoteEnabled|remotePort|ircddbEnabled)=' /etc/ircddbgateway
```

After a change:

```bash
sudo systemctl restart ircddbgatewayd
```

The sign-in worked when the log says `Registered with auth.dstargateway.org using callsign ...`:

```bash
sudo grep -hE 'Registered with|Loaded|Locking|Link|D-Plus link|DExtra link' /var/log/ircddbgateway/ircDDBGateway*.log | tail -20
```

That line only means that the server answered. The addresses come with it, but only the `REF` ones are written to the log.

**A repeater that the sign-in does not bring** gets a line in `DPlus_Hosts.txt`: call sign, address, and `L` to keep the sign-in from changing it.

```
W1AW    192.0.2.10    L
```

- The address can be a name. It is looked up once, when the service starts, so restart the service when it changes.
- The program reads this file in the home folder of the user it runs as, and then in its data folder. The log line `Loaded ... from` names the file.
  Prefer the home folder: an update of the reflector lists may write over the data folder. `systemctl show -p User ircddbgatewayd` tells the user; empty is root.
- For a DExtra repeater, use `Gateway_Hosts.txt` in the same home folder.

No port has to be opened on the router for links that the node starts.

## 5. Node Controller: what to change

In the pi02w build only, `nodecontrol_pi02w_v*.py`. The names are those of 9.3.136. The full build has the same code, but `CLAUDE.md` forbids
changing it unless the owner names it.

**Now.** `_do_dstar_family_connect()` sends `LNK` over the remote control and reports success as soon as it is accepted. The bench shows
"accepted" for a wrong spacing, an unknown repeater, D-Plus switched off, a refusal and a repeater that is silent.

**The fix.** Ask with `GRP` and the node's own module name. The answer is `RPT`, the name (8), the reconnect setting (4), the start-up link (8), and then 24 bytes
for each link: name (8), kind (4), linked (4), direction (4), dongle (4). The numbers are little-endian; kind 0 is DExtra and 1 is D-Plus.

| Answer to `GRP` | Meaning | In the log |
|---|---|---|
| The repeater, linked 1 | Linked | `D-Plus link to W1AW   B established` |
| The repeater, linked 0 | Called, no answer. The program keeps calling. | |
| No link | Refused | `D-Plus link to W1AW   B was refused` |
| No link | Address not known, D-Plus off, or wrong spacing | only `Linking ... to W1AW   B` |

`examples/node_controller_link.py` has the four functions, tested against ircDDBGateway:

1. `_ircddb_rc_ask()` is the log-in and one question, taken out of today's `_ircddb_rc_link()`.
2. `_ircddb_rc_link()` does what it does now. It gets the settings as `rc`, so its callers change a little.
3. `_ircddb_rc_links()` returns the links and whether each one is up.
4. `_dstar_gateway_wait()` asks every half second, for at most 6 seconds.

Then, in `_do_dstar_family_connect()`, after a link over the remote control:

- **Linked:** report it as linked, with the repeater's name.
- **Not linked:** unlink (`_ircddb_rc_link(rc, "")`), call `_tune_dropped(page)`, and return the reason. An unknown repeater would otherwise stay shown as tuned.
- **Remote control off:** there is nothing to ask. Keep the tune string, and say that the link can't be checked.
- Keep the `CQCQCQ` tune after the link. Without it the next transmission still carries the last command, such as the unlink.

Also change the text "the gateway must be on ircDDB and have module ...". Better: "No answer from W1AW B. Check that D-Plus is on and signed in (SysMon, D-Star card), and
that the repeater has module B."

**SysMon** (`_dstar_gw_checks()` in `sysmon_pi02w_v*.py`):

- Add a row for D-Plus: pass with `dplusEnabled=1` and a `dplusLogin`, warn with an empty one, fail when it is off.
- The DExtra row says that gateway links need DExtra. That is true only for DExtra repeaters.
- The ircDDB row says that gateway call signs can't be found without ircDDB. With D-Plus on they can.

**Not needed at first:** a field for a typed address. Add it only when a repeater is missing from the sign-in. It would write `DPlus_Hosts.txt` and restart the
service, which drops any link.

## 6. The sound

Linking and sound are two things. A link can be up while nothing is heard.

- D-Star has its own voice code. As far as its documentation goes, Analog_Bridge's software coder is for DMR, YSF and NXDN only. For D-Star it
  uses an AMBE stick (ThumbDV, DVstick 30) or an AMBE server, set in the `[DV3000]` part of `Analog_Bridge.ini`. SysMon's Hardware tab shows a stick.
- **Check this on the node before any other work.** If a reflector such as `REF001 C` gives sound both ways, a repeater will too.

**Without a stick: the gateway's converter as one more DMR network.** DMR2DSTAR takes a DMR sign-in like any DMR server, and changes the voice in software.
MMDVM_Bridge can sign in to it, and Analog_Bridge then works in DMR with the software coder it already has.

```
Analog_Bridge --DMR--> MMDVM_Bridge --DMR sign-in--> DMR2DSTAR --> DStarGateway --> repeater
```

This was tried on the bench with a stand-in for MMDVM_Bridge, not with DVSwitch itself. The sign-in worked, a call on TG 88001 linked to module B of the first
repeater in the list, voice went both ways, and TG 4000 unlinked. What it takes:

| Part | How |
|---|---|
| Programs | DStarGateway and DMR2DSTAR, built from the changes in `dmrgate_v*.py` (`PROGRAMS`, keys `dstar` and `dstarlink`). There is no patch file for them yet. |
| `DMR2DSTAR.ini`, `[DMR Network]` | `LocalPort`: a free port. `RptPort`: the `Local` port of the `[DMR Network]` part in `MMDVM_Bridge.ini`. It answers no other port. |
| `DMR2DSTAR.ini`, `[D-Star Network]` | `Repeaters=W1AW,KB9XYZ`: your repeaters, in order |
| Node Controller | One more DMR network: any password, address `127.0.0.1:` and that `LocalPort` |
| Talk groups | First repeater: 88000 for module A, 88001 for B. The second starts at 88026. TG 4000 unlinks. Reflectors have numbers too: the `DSTAR` part near the top of the gateway script works them out. |

- ircDDBGateway and DStarGateway use the same ports. Only one of them can run on a Pi. This way replaces ircDDBGateway.
- The gateway tool (`dmrgate`) itself does not belong on the node: it stops the DVSwitch services.
- The sound is the gateway's: usable, a little robotic. A stick sounds better.
- Build the programs on the machine that uses them, and do not give out the finished DMR2DSTAR. Its parts have licenses that do not go together in a program that is passed on.

It is more work than a stick. Ask the owner before you start on it.

## 7. Test it

**On the bench**, with made-up repeaters and a made-up sign-in server. It never reaches a real one: it refuses to run where there is a network.

```bash
sudo apt-get install -y build-essential git libwxgtk3.2-dev
```

```bash
git clone https://github.com/g4klx/ircDDBGateway && cd ircDDBGateway && git checkout f9f233f && make BUILD=release ircDDBGateway/ircddbgatewayd
```

```bash
printf '127.0.0.1 localhost\n127.0.0.200 auth.dstargateway.org\n' > /tmp/bench_hosts
```

```bash
sudo unshare -n -m sh -c 'ip link set lo up; mount --bind /tmp/bench_hosts /etc/hosts; exec python3 examples/repeater_bench.py /path/to/ircDDBGateway/ircDDBGateway/ircddbgatewayd'
```

Give the last command from this folder, with the path to your build. No network and the other hosts file hold for that one command only. Result on 2026-12-30:

| Case | Link command | State after it |
|---|---|---|
| D-Plus on, ircDDB off, no hosts file | accepted | linked over D-Plus |
| Repeater that is inactive or not in the list | accepted | no link |
| D-Plus off | accepted | no link |
| Wrong spacing, three kinds | accepted | no link |
| `dplusLogin` empty | accepted | linked, but the repeater got an empty name. A real one may refuse that. |
| Address in `DPlus_Hosts.txt` | accepted | linked over D-Plus |
| Repeater that refuses | accepted | no link |
| Repeater that is silent | accepted | called, not linked |
| Address in `Gateway_Hosts.txt`, D-Plus off | accepted | linked over DExtra |

Commit `f9f233f` is from August 2020, before the program needed a message broker. DVSwitch may ship another version. The remote control is the same in the newest one.

**On the air**, in this order. Do not test on a repeater that is in use, and ask its owner if in doubt: what you say goes out on its frequency.

1. Section 4: settings, restart, `Registered with` in the log.
2. A `REF` reflector: link, sound both ways, unlink.
3. The repeater: link, read the log, listen first. Then one short call with the call sign.
4. Unlink, and see in the log that it left.

## 8. When something does not work

| What you see | Look at |
|---|---|
| No `Registered with` line | `dplusEnabled`, the network, and TCP port 20001 going out |
| Registered, but no link and no `refused` line | The repeater is not in the list or is off the air. Try a line in `DPlus_Hosts.txt`. Check the spacing. |
| `was refused` | The call sign is not registered for D-Star, `dplusLogin` is empty, or the repeater does not have that module |
| Called, never linked | Wrong address, or a DExtra call to a D-Plus repeater. Is D-Plus on? |
| Linked, no sound | Section 6. Then the module: each one is a frequency of its own. |
| The link comes back or jumps | `reflector1` and `reconnect1` in `/etc/ircddbgateway` set a fixed link |
| It worked on the gateway, not on the node | Both use the same call sign and the same internet address. Link the repeater from one of them at a time; two at once has not been tried. |

## 9. Rules for the work

Read `CLAUDE.md` in the repository first. It is binding there. In short:

- Pi Zero 2 W build only. Every change gets a new version, a new file name, a changelog entry, and new names in `README.md` and `ci/test_servers.py`.
- No comments or docstrings in scripts. Run `python3 ci/check_repo.py --base origin/main` and the tests that `CLAUDE.md` names for routes.
- Tools stay compatible across versions: Node Controller has to work with an older SysMon, and the other way round.
- Never put a real call sign, password or DMR ID into a file of the repository. The call signs here are examples.
- Send no test traffic to real repeaters, reflectors or sign-in servers from a bench.

## In this folder

| | |
|---|---|
| `HANDOFF.md` | This text. `docs/Node_Controller_DStar_Repeater_Handoff.pdf` is made from it: `cd docs/src/dmrgate_handoff && node build.mjs dstar_repeater`. |
| `examples/node_controller_link.py` | The functions of section 5 |
| `examples/repeater_bench.py` | The bench of section 7 |
