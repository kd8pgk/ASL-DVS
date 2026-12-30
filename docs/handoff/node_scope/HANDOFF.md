# Handoff: Node Scope, a meter and voice dashboard

Written 2026-12-30 for another agent. It stands alone: you do not need the conversation it came from. Read `CLAUDE.md` in the top folder first: its
rules are binding. **This is a plan. No part of it has a go, and nothing in it has been built,** apart from the test scripts in `bench/`.

## 1. The short version

- **Node Scope** is a new web tool. It shows the sound live at every point between the radio, Asterisk (ASL), DVSwitch and the gateway, and logs it.
- **The meaning comes first, the number second.** Every meter says in words what it means, whether it is good, which box caused it and what to do. A
  number without that is not finished. Section 3 is the heart of this plan.
- It **listens in from outside**, on the packets that the programs already send each other. No setting changes, and when it stops the audio goes on.
- It reads the ASL and DVSwitch **settings** next to the meters, says which one causes a problem, and can change it, with Undo.
- It has a part for the **digital voice codecs**: what each one does to the voice, and voice cleaning before the codec.
- The **gateway** (DMR_1701_Gateway) also becomes a page in Node Controller Desktop. That part stands on its own.

## 2. What the owner decided

| Question | Answer |
|---|---|
| Name | **Node Scope** |
| What to meter | Everything that can be metered |
| Is the gateway on the same machine as the ASL node? | **No.** So each machine runs its own Node Scope (section 11) |
| A Listen button at each point? | **Yes** (section 8) |
| Keep the last 200 call reports? | **Yes.** Numbers only, no sound |
| Does the log survive a restart? | **Yes** (2026-12-30; this replaces "cleared at a reboot"). Section 10 |
| A go for phase 1? | **No, still planning** (2026-12-30) |
| The look | **The Node Controller style** (2026-12-30) |
| The visual scopes | **A Scope tab of their own** (2026-12-30). Which pictures go on it: asked, see section 3.6 |
| What it is for | "We want a live scope as well as robust logging. But it's the interpretation of the data. What each meter means." (sections 3 and 10) |
| Whose fault, the internet or this node? | **Say which, and only what we can prove** (2026-12-30). Section 3.7 |
| Wi-Fi on the Pi Zero 2 W | **Counts as this node's own side** (proposed, 2026-12-30; the owner to confirm). A weak Wi-Fi link shows as ours, not the internet's |
| Which codec input matters | **The one in front of the codec**, in both directions (2026-12-30). Section 3.8 |
| An Apply button for a suggested setting? | **Yes,** with a backup and Undo (section 7) |
| The gateway in the desktop app? | **Yes** (section 12) |
| Digital voice | "We want to be able to adjust and improve audio codecs used in digital voice" (section 9) |

Proposed, not confirmed: port **8994** (free; 8988 to 8995 are otherwise taken), service `nodescope`, file `nodescope_vX_Y_Z_YYYYMMDD.py`, a common tool in the
**Node control** group. It works alone, on the ASL node and on the gateway's machine, and shows only what it finds there.

## 3. What it shows, and what it means

### 3.1 The screens

| Tab | What is on it |
|---|---|
| **Live** (home) | On top one sentence: what is happening now and whether it is good. Under it the boxes in a line with a meter on each wire. Tap a wire to open it on **Scope** |
| **Scope** | The visual scopes (sections 3.5 and 3.6) |
| **Calls** | The last 200 calls. Each one starts with its verdict in words; tap it for the meters, wire by wire |
| **Log** | What happened and when, in words, with the numbers behind it (section 10) |
| **Codecs** | One row per digital mode: which codec, which program codes it, the voice before and after, the voice cleaning switches (section 9) |
| **Advice** | What is wrong, which setting causes it, **Apply** (section 7) |
| **Setup** | What was found, the link to the other machine, on and off switches, install and remove |

### 3.2 How a meter reads

Every meter has the same four parts, and the first two are always visible:

1. **The word:** Good, Low, Too loud, Noisy, Choppy, Nothing to judge. With a color, never by color alone.
2. **What it means here, now:** "DVSwitch makes the voice too loud: the top of the sound is cut off."
3. **The number, with its good range drawn on the scale,** so that it can be read without knowing the unit.
4. **Tap for more:** what this meter is, what moves it, what to do, how sure it is and what it was worked out from ("42 seconds of voice in 3 calls").

**How sure:** *Measured* is from the sound itself. *Estimated* is from the loudness value inside the codec, 1 to 3 dB off. *Counted only* means packets without a level.

### 3.3 What each meter means

**dB here** counts down from the loudest sound the system can carry, which is 0. So -10 is louder than -20. 6 dB is twice the size on the scope; about 10 dB sounds twice as loud. The limits come from the tools that are there, so that
all of them say the same: **G** is the gateway's call line, **N** is Node Talker's Audio check and receive health. **S** is a starting value from general experience, to be set on the owner's node.

| Meter | What it tells you | Good | Not good, and what it means | From |
|---|---|---|---|---|
| **Voice level** | How loud people are while they talk. Pauses do not count | -24 to -14 dB | Above -13: too loud, the next box or the codec will distort. Below -30: too quiet, noise comes up with it | G, N |
| **Peak** | The loudest single moment | -12 to -3 dB | Above -1: no room left. Far above the voice level is normal for speech | N, S |
| **Cut off (clipping)** | How much of the voice hit the top and lost its shape. It sounds harsh, and turning it down later does not repair it | 0% | Above 1%: a gain **before** this point is too high | N |
| **Flat tops** | The same damage, but under the top: it was cut off earlier and turned down since | 0% | The fault is in a box before this one, or at the station that talks | S |
| **At the top** (digital) | The codec cannot go louder. The digital form of cut off | under 5% | Above 20%: turn the voice down before the codec | G, S |
| **Background** | What is left in the pauses: hiss, hum, a fan, a car | below -60 dB | Look at the next meter, not at this one alone | G |
| **Voice above background** | How far the voice stands out. The best single figure for clean sound | 25 dB or more | Under 15: noisy. Codecs turn that noise into warble and robot sound | N, S |
| **Low hum** | Sound under 300 Hz against the rest: mains hum, a tone squelch | under -25 dB | Above: the tone filter is off, or a bad ground | N |
| **Bass, treble** | The color of the voice against an average voice, which is 0 | within 6 dB | Little treble: dull (de-emphasis twice, or missing pre-emphasis). Much treble: thin and sharp. A **change** across one box matters more than the value | G, S |
| **Stations apart** | The difference between the loudest and the quietest station | under 8 dB | Above 10: you reach for the volume knob. Automatic level is the cure, not a gain | N |
| **Lost** | Pieces of sound that were sent and never came | 0; under 1% is not heard | 1 to 5%: clicks and short holes. Above 5%: words are missing | S |
| **Longest gap** | The longest hole while someone talks | under 60 ms | 60 to 150 ms: a click. Above 150 ms: a syllable is gone | N, G |
| **Jitter** | How unevenly the pieces arrive. It is not heard by itself: the buffer hides it until it runs empty | under 60 ms | Above: gaps follow. The line or the Wi-Fi, not the audio settings | N |
| **Delay across a box** | How long this box holds the sound | the same each call | Growing during a call: a buffer that fills up | S |
| **Key-up to sound** | From the first keyed piece to the first voice | under 0.5 s | Longer: the first word is cut off | S |
| **Wrong bits** (digital) | Bits the radio path spoiled. Most are repaired | under 1% | 1 to 3%: some bubbling. Above 5%: it breaks up. The radio path, never a gain | S |
| **Damaged pieces** (digital) | Pieces that could not be repaired. The piece before is played again | under 1% | A robot sound for a moment, then a hole | S |
| **Loudness jumps** (gateway) | How much the conversion makes the loudness hop | under 1 dB | Above 2: a warble | G |
| **Buzz** (gateway) | How much of the voice is tone and not breath, before and after the conversion | nearly the same | Much more after it: robotic. The codec or the coder, not your microphone | G |
| **Gain across a box** | What this box did to the level | what its setting says | A difference: another setting, an automatic level, or an old program that has not read the file | |

### 3.4 Reading them together

One meter shows what is wrong. **The first wire where it goes wrong shows who did it.** Node Scope follows the call from the station to the end, and only the first wire with a new fault gets the blame. The same fault further on is
shown in grey as "comes from before", so one wrong gain does not light up the whole page.

| What the meters show together | What it means | Where to go |
|---|---|---|
| Good before a box, cut off after it | The gain of that box is too high | Its gain, from the table in section 7 |
| Flat tops already on the first wire | The station that talks is distorted. Nothing here can repair it | Nothing to set. Tell them |
| Quiet everywhere, from the first wire on | A quiet station | Automatic level. **Not** a gain: that makes everybody else too loud |
| One mode quiet, the others good | The gain of that mode | Its level in the voice cleaning, or its slider on the gateway |
| Every station a different loudness | People, not settings | Automatic level |
| Good level, but the background is close behind | Noise at the station, or an open squelch | Quieter pauses. A higher gain makes it worse |
| Good level, no loss, a lot more buzz after the conversion | The codec has trouble with this voice | Section 9: cleaner sound in, or another coder |
| Loss and jitter on a link, the wires inside good | The internet line or Wi-Fi | The jitter buffer. No audio setting helps |
| Loss that starts at a wire inside the machine | The machine is too busy or short of power | Processor, heat, power supply |
| Wrong bits high, nothing lost | A weak radio path | Antenna, distance, frequency offset |
| Keyed, but no sound | Wrong ports, or a muted side | The port pair in section 7 |
| Good on every wire, and still bad at the ear | The last piece: the radio, its speaker, the person's hearing | The sound card settings, or the listener's radio |

**It must also say when it cannot tell.** Under 5 seconds of voice: "Too little voice to judge." A suggestion needs three calls that agree. At most two suggestions at a time, in this order: no sound, lost, cut off, level, noise. One
change is made and measured before the next is offered. Node Talker's Audio check works this way already (`chkSuggest`).

**Tried here:** `bench/reading.py` sends one made-up voice down a path of boxes, breaks it in 12 ways (a gain too high, too low, loss, noise, a wrong port, a voice that was cut off before it came in, two faults at once, and so on) and names the right
cause and the right box each time, or says that there is too little to judge. That proves the way of reasoning, not the limits. Those need real calls.

| What was wrong | What it said |
|---|---|
| `usrpGain` at 4 | DVSwitch makes the voice too loud: the top of the sound is cut off. |
| The same, turned down again in the next box | The same sentence: the damage stays, and so does the blame |
| 5% lost on the link, and DVSwitch too quiet | The link loses pieces of the sound. DVSwitch makes the voice too quiet. |
| Two seconds of voice | Too little voice to judge |

### 3.7 Whose fault: the internet or this node

We cannot control the internet, but we can show where a problem first appears. The verdict names the first place we can prove, and never more:

| Where it is seen | What we can say | Words in the verdict |
|---|---|---|
| **Lost or late before the node** (its network port) | Not ours. The node counted what arrived | "Lost on the way in from the internet. Our box is clean." |
| **Arrived late, the buffer held it or did not** | The line is uneven; the buffer decides whether it is heard | "Arrived late. Our buffer held it." / "Arrived late. The buffer ran empty: this is the line." |
| **Arrived in time, lost or damaged inside the node** | Ours: the buffer, the decoder or the box after it | "Lost inside this node. Check the box and the buffer." |
| **Our packets left the node clean** | Only that. What is lost after the node cannot be placed from here | "Our packets left clean. Anything lost after that is outside this node." |

- On the pieces (7) and arrival (8) pictures, one colour is "lost before the node" and another is "lost inside it". Lost after the node is never drawn as ours.
- **Wi-Fi:** the Pi Zero 2 W may be on Wi-Fi. This section counts the Wi-Fi link as the node's own side, so a weak link is reported as ours and the fix (antenna, distance, channel) is offered. The owner is to confirm this.
- To place a loss after the node, the far end or the reflector's own count is needed. Until then it is "outside this node", not "the internet".

### 3.8 Which codec input matters

The codec has two directions, each with its own input and output:

| Direction | Input to the codec | Output of the codec | What can be read on the input |
|---|---|---|---|
| **TX** (your radio, then the codec, then the internet) | Your radio audio: analog, so the full set of pictures | Coded packets to the internet: digital | Level, cut off, noise, background, the full wave. Check this first |
| **RX** (the internet, then the codec, then your radio) | Coded packets from the internet: digital | Decoded audio to your radio: analog, so the full set of pictures | Lost, late and damaged pieces, arrival, and loudness from the gain bits. No wave |

- The input is checked first in each direction. A fault there is marked "comes from before" on the output, so the codec is not blamed for it.
- The full wave can be compared across a codec only on the analog side next to it: radio to box to codec on TX, and codec to box to radio on RX. The gain curve (10) and tone change (11) work there, not across the codec itself.
- **Still to confirm:** the exact tap points against section 4, on the real node and gateway paths.

### 3.5 The live scope

- **All wires at once, on one time line.** The same word can be followed from box to box, so a delay, a hole or a flat top shows where it begins.
- **For the wire you tap** (on Live or on the time line): the waveform, the spectrum and the waterfall (time to the right, low sounds at the bottom, bright is loud). Two wires can lie on top of each other, lined up by the delay between them.
- **Marks with words on the picture:** key-up, end, cut off, a hole, a lost piece. Tap a mark for what it means.
- **Freeze** and go back 60 seconds. Start at key-up. **Save the picture**, with the words and the numbers on it.
- **Listen** on the wires with clear sound (section 8).
- **Digital wires** have no waveform, because there is no sound on them. They show the loudness in steps of 20 ms, the damaged pieces and the lost ones, and say so.
- The sound for the picture is held in the browser only, for those 60 seconds. The Pi keeps numbers.
- Everything live stops when no page is open. The log goes on.

**What the picture means** is a drawer next to it:

| You see | It is |
|---|---|
| Stripes on top of each other that move together | A voice |
| Even grey over the whole height | Hiss: an open squelch or a weak signal |
| A thin steady line at 60 or 120 Hz | Mains hum |
| A thin steady line between 67 and 254 Hz | A tone squelch that was not filtered out |
| Tops of the wave cut straight | Clipping |
| Short black columns | Lost pieces |
| Nothing above about 3400 Hz | Normal: all these links stop there |
| Blocks that hold still for a moment, then jump | A codec that repeats a piece because one was damaged |

### 3.6 The pictures to choose from

`visuals.html` in this folder draws all of them in the Node Controller style, with made-up sound. Open it in a browser; it moves, and **Freeze** stops it. It is a
picture to plan with, not the tool.

| No. | Picture | Works on | Answers | Proposed place | Phase |
|---|---|---|---|---|---|
| 1 | Level meters | Every wire | Which box makes it too loud or too quiet | Live | 1 |
| 2 | All wires on one time line | Every wire | Where a hole, a delay or a cut-off begins | Scope, always on top | 1 |
| 3 | Close-up of the wave | Clear sound | Is the top cut off | Scope | 1 |
| 4 | Spectrum | Clear sound | Too much bass or too little treble, against an average voice | Scope | 1 |
| 5 | Waterfall | Clear sound | Voice, hiss, hum, a tone, a hole | Scope | 1 |
| 6 | Voice and background | Every wire | How clean the voice is | Scope | 1 |
| 7 | Pieces | Every wire | How many were lost or late, and whether in one go | Scope | 1 |
| 8 | Arrival | Every wire | Is it the internet line | Scope | 1 |
| 9 | Who is keyed, and when | Every wire | Why the first words are missing | Calls, inside a call | 2 |
| 10 | Gain curve | Two wires | Does a box only turn it up, cut it off or even it out | Advice | 3 |
| 11 | Tone change | Two wires, clear sound | What a box does to bass and treble | Codecs | 4 |
| 12 | Inside the codec | Digital wires | Is the digital voice as loud as it can go, is it damaged | Codecs | 2 |
| 13 | Stations side by side | Every wire | Is it this station or a setting | Calls | 2 |
| 14 | The day | Every wire | When did it go wrong | Log | 3 |

- **Proposed, not confirmed:** the Scope tab has picture 2 on top for all wires, and under it one large picture of the tapped wire, picked with buttons (**Waterfall**,
  Spectrum, Wave, Background, Pieces, Arrival). On a computer two can stand side by side. Waterfall is the first one shown.
- Pieces and Arrival are the first ones shown on a digital wire, because it has no waveform, spectrum or waterfall.
- The voice-or-hiss row of picture 12 needs more of the codec's bits than the loudness that was tried in section 6. It has not been tried yet.
- **Not possible here:** the radio signal itself (eye pattern, deviation, signal strength). The hotspot hands over only the finished bits.
- **Colors:** blue `#1c9fd0` for sound and pink `#e0609a` for a second wire on the same picture (checked for color blindness). Green, amber and red only for good, watch
  and bad, always with a word. The waterfall is one blue from dark to light.

## 4. Where the sound passes

Read the ports from the settings; these are the usual ones. All on 127.0.0.1 unless it says internet.

**The ASL node, clear sound** (USRP packets, *Measured*). In `rpt.conf`, `rxchannel = USRP/127.0.0.1:A:B` means that the bridge listens on A and Asterisk on B.

| Private node | To the bridge | To Asterisk |
|---|---|---|
| 1999 DVSwitch (Analog_Bridge) | 34001 | 32001 |
| 1917 M17 (USRP2M17) | 34008 | 32008 |
| 1900 SvxLink | 34000 | 32000 |
| 1918 Zello | 34012 | 32012 |
| 1921 Node Talker / Node Recorder | 34018 | 32018 |
| Main node's feed (`outstreamcmd`, only while Node Talker's feed is on) | 6200, plain u-law | |

**The ASL node, digital side** (*Estimated* or *Counted only*):

| From and to | Ports |
|---|---|
| Analog_Bridge and MMDVM_Bridge | DMR 31100/31103, D-Star 32100/32103, NXDN 33100/33103, P25 34100/34103, YSF 35100/35103 (wide 35105), STFU 36100/36103 |
| MMDVM_Bridge and its networks | DMR to the internet 62031 (own port 62032), D-Star 20010/20011, YSF 4200/3200, P25 42020/32010, NXDN 14020/14021 |
| USRP2M17 and its reflector | 17010/17000 |
| md380-emu | 2470 |

**Links:** AllStar over IAX2 on 4569 (u-law and ADPCM *Measured*, GSM level only), EchoLink RTP 5198/5199, phone RTP. `iax2 show netstats` gives round trip,
jitter and loss (`parse_netstats` and `RxHealth` in Node Talker read it already).

**The gateway's machine** (DMR packets, *Estimated*): MMDVM-Host 62052 and DMRGateway 62051, then five ports for each mode program: YSF 62053 to 62057, NXDN 62058
to 62062, P25 62063 to 62067, M17 62068 to 62072, D-Star 62073 to 62077. The DMR networks are at 62031 on the internet.

- The mode logs of the gateway already have one line per call with loudness in and out, bass, treble, buzz and noise (`details` in `CallReport.h`, inside `dmrgate_v*.py`).
  Read those lines rather than working the values out again.
- Its settings in `/etc/asl_dvs/dmrgate/` hold passwords. Node Scope reads the ports and sliders from there and never shows or logs the rest.

**The packets:**

| Packet | Layout |
|---|---|
| USRP, 352 bytes | `>4s7i`: `USRP`, number, memory, keyed, talkgroup, type (0 is voice), mpxid, spare. Then 160 samples, 16 bit **little-endian**, 8 kHz: 20 ms |
| DMR `DMRD`, 55 bytes | [4] number, [5:8] source, [8:11] target, [11:15] repeater, [15] flags (0x80 slot 2, 0x40 private, 0x20 not voice: 0x21 start, 0x22 end), [16:20] call, [20:53] the voice, 60 ms in three pieces, [53] bit errors, [54] signal |
| Analog_Bridge to MMDVM_Bridge ("TLV") | **Not known.** Needs a capture from the owner's node (section 15) |

## 5. How it listens in: tried, works

`bench/capture.py` opens a packet socket (`AF_PACKET`, `SOCK_DGRAM`, so that packets start at the IP header on every kind of interface) and gives the kernel a small port
filter, so only the listed ports reach Python. It needs root, as the other tools have.

- On loopback each packet passes twice. The filter drops the outgoing copy there and keeps it on real interfaces.
- The filter is first tried on a socket that receives nothing. Packets that slipped in before the filter was set are thrown away.
- No `audioop` (gone in Python 3.13) and no numpy. `array` is enough. The browser draws the spectrum.

| Checked here, on a test computer (Xeon, 2.1 GHz) | Result |
|---|---|
| Eight streams at once, 2400 frames | All measured, 2.2% of one core, about 25 µs per frame |
| `bench/selftest.py`: known frames, three left out | 197 seen, 3 lost, -23.0 dB for a sine at -20 dB peak, clipping found |
| The same for DMR packets | 64 seen, 3 lost, no damaged piece |
| **A Pi Zero 2 W** | **Not measured** |

Without a page open, Node Scope does no live metering. The call reports go on and can be switched off.

### 5.1 Radio to node: the test routes

The sound also passes two radios that are not on the same link: the node's own radio, and the owner's handy talkie. Both are examined the same way. The voice is too variable to judge a radio, so the tests use known tones.

**DTMF tones** (697, 770, 852, 941 Hz low; 1209, 1336, 1477, 1633 Hz high; one low and one high per digit) are the reference. What each one tells us:

| Measured on a known tone | What it says | Path |
|---|---|---|
| Level, against what was sent | The audio gain of the radio, before voice is judged | Both radios |
| Twist: high group minus low group | The shape of the radio's audio. A few dB is normal; more or less is a tilt in the response | Both radios |
| Frequency error | A clock or the radio is off. A steady error is the equipment, not the audio | Both radios |
| Length and gaps | Whether short tones survive | Both radios |
| Digits decoded or missed | A pass or fail with a known answer. The node's own DTMF decoder can give the count | Both radios |
| Time from keying to the first tone | Key-up delay, which the voice test cannot measure cleanly | Both radios |

DTMF cannot judge voice quality, codec faults or the voice cleaning. It covers eight frequencies only, so a sweep or voice test is still needed across the voice band. It cannot show deviation without a test set.

**Routes, from the safest to the least:**
1. **Wired, the node's radio alone:** the handy talkie's audio out to the node radio's audio in, through an attenuator, with no air between. This checks the node's radio and its audio chain.
2. **Over the air:** the handy talkie keys the node's radio with the same tones. This adds the air path and the node's squelch and filter. Compare with route 1: a difference is the air.
3. **The node's transmit, looped back:** the node's transmit fed to its own receive through an attenuator. This checks the node's transmit chain with no air. It needs no second radio.
4. **The node's transmit over the air to the handy talkie:** only when the owner says so. A tone sent into the air is heard by anyone on that frequency.

**Be careful:** over the air, DTMF on an AllStar node can run commands. Route 1 is safe to run first. Over the air starts with the node's command decoding off, or with a code that does nothing. The owner gives the go for each over-the-air test.

**Unknown until measured:** the handy talkie's own DTMF level. It is measured, not assumed.

**Tried here:** `bench/dtmf.py` makes DTMF tones, decodes them with the Goertzel method (one filter per tone, which is what a small decoder uses), and measures level, twist, frequency error, length and digits. It passes 8 of 8 on made-up tones: a clean set with +3 dB twist, a frequency 12 Hz high, a high group 8 dB low, noise 25 dB down, a level 6 dB down, a 20 ms tone that must not count, a 40 ms tone that must, and a voice-like mix that must give no digit. The limits for each measure are still to be set on real equipment (S, starting values). Nothing has been measured on a radio.

## 6. The level of digital voice, without decoding: tried, works

DMR, YSF and NXDN voice carries a loudness value in each 20 ms piece. `bench/dmr_level.py` reads it in Python, with the numbers the gateway uses (`CVoiceLevel` in `VoiceLevel.h`).

- **Checked against the gateway:** its own C++ code raised a voice by 3, 6 and 9 dB, and the Python reader saw 2.2, 4.5 and 7.3 dB on average, with a middle value of 3.2, 5.1 and 8.7 dB.
  The rest is real: the test voice has pieces that are already at the top of the scale and cannot go higher (11 to 16% of them).
- So also show **how much of the call is at the top**. It is the digital form of clipping.
- A damaged piece is found by its check code and left out. That count is worth showing too.
- 15 µs per 60 ms on the test computer.
- P25, D-Star and M17 store loudness in other ways. On the gateway take it from the log lines. On the node it depends on the capture.

## 7. Settings: find the cause, then Apply

What is there today: SysMon's **Tune** page edits the sound card settings (`/api/simpleusb/tune`), and SysMon and 44helper check that ports match. No tool reads `usrpAudio`, `usrpGain`, `usrpAGC`, `tlvAudio`, `tlvGain`,
`minTxTimeMS`, `erxgain`, `etxgain`, `telemnomdb`, `telemduckdb` or the IAX jitter buffer, and none compares a setting with the sound.

| What you hear or see | Settings to look at | What the meters add |
|---|---|---|
| Digital voices too loud or quiet on ASL | `Analog_Bridge.ini` `[USRP]`: `usrpAudio`, `usrpGain`, `usrpAGC` | Level and clipping at 32001 |
| You are too loud or quiet on digital | The same part: `tlvAudio`, `tlvGain` | 34001 against the digital side |
| M17 too loud or quiet | `USRP2M17.ini`: `GainAdjustdB`, in **both** parts | 34008, 32008 |
| EchoLink level | `rpt.conf`: `erxgain`, `etxgain` | EchoLink against the main feed |
| Radio dull, thin or too hot | `simpleusb.conf`: `rxmixerset`, `txmixaset`, `rxboost`, `deemphasis`, `preemphasis` | Bass against treble, peaks |
| Choppy links | `iax.conf`: jitter buffer settings and codec order | Loss, jitter, gaps |
| IDs and tones too loud | `rpt.conf`: `telemnomdb`, `telemduckdb` | Tone level against voice level |
| Echo or a loop | `duplex`, `linktolink` | The same sound twice, and the delay |
| Start or end cut off | `rxondelay`, `txoffdelay`, `hangtime`, `minTxTimeMS`, DMR `Jitter` | Key-up to first sound |
| Sound one way only | The port pairs | One wire keyed, the other silent |

**Worth a look on the owner's node first:** the Pi Zero 2 W preset has `usrpGain = 2`, which is +6 dB, and USRP2M17 has +3 dB each way. The preset's copy of DVSwitch's own `/var/lib/dvswitch/dvs/var.txt`
says `usrpGain=4.00`, which is +12 dB. Loud digital voices may clip there, and nothing after that point can repair it.

**Rules for reading**

- Three results: **Wrong**, **Causing a problem** (the meters agree), **Unusual but harmless**. A level suggestion needs several calls, not one.
- `rpt.conf` uses templates (`[1999](node-main)`) and `#tryinclude`. Work out the value that counts, and name the part it comes from.
- When a file is newer than the running program, say so: the meters then show the old setting.
- Read only the keys in the table. Never show a line with a password.

**Rules for Apply**

- One setting at a time. Show the old and new value, what will restart and what that interrupts (an Asterisk or Analog_Bridge restart ends calls and links), and ask.
- Copy the file first, write it with `atomic_write`, keep owner and mode, wait for a quiet channel, restart only what is needed, measure the next calls and show before and after. **Undo** puts the copy back.
- **To change a line, use the way of `_cfgr_set_key` in 44helper.** It was tried on four preset files (`Analog_Bridge.ini`, `USRP2M17.ini`, `rpt.conf`, `iax.conf`) and changed only the one line, with the comment behind the value kept. `ini_update` from
  `shared/confio.py` is **not** safe for these: it starts from an empty text when the file is not a plain ini file, so it returned `Analog_Bridge.ini` and `iax.conf` with everything else gone.
- A value from a template: change the template only after saying which nodes it covers, else add the line to the one node.
- DVSwitch may put a gain back from `var.txt` (check on the node). Then both have to change.
- **The M17 gain cannot simply be applied.** Node Controller, Node Talker and Node Recorder each write a whole new `USRP2M17.ini` at every M17 room change, with a fixed gain of 3 (`_M17_GAIN_DB`, `M17_GAIN_DB`). Either
  those three keep the value that is in the file, or the M17 level is set in the voice cleaning (9.2) and the file stays as it is. The second needs no change in another tool, so it is the better one.
- For the sound card, open SysMon's Tune page rather than writing the file from two places.
- On the gateway's machine write nothing. Point to the slider on the network's card.

## 8. Listen

- A **Listen** button on each point with clear sound: the private nodes, the main feed and u-law links. It needs a login, saves nothing, and has a limit on listeners at once.
- Copy the way of `/api/listen` in Node Talker (`_stream`; plain chunks, `X-Audio-Format: mulaw; rate=8000; channels=1` or `s16le`).
- **On the gateway's machine there is nothing to listen to at first:** everything there is coded voice. Playing it needs a decoder. Later, a small helper can be built from the OP25 code
  that the gateway already downloads and builds. Do not share the node's `md380-emu` for it: it is busy with the live voice.

## 9. Better digital voice

**What cannot change:** the codec itself. Every radio and reflector expects the same bits, so there is no better version, higher rate or wider sound to switch on. What can change is everything around it:

1. the level and the cleanness of the voice **before** the codec. I expect the most from this (figures in 9.1);
2. **which program or chip** does the coding, because they do not sound the same;
3. the voice **after** decoding: level and tone;
4. fewer conversions: DMR, YSF (normal) and NXDN share one codec and pass the voice on unchanged.

| Codec | Modes | Voice data | Known here |
|---|---|---|---|
| AMBE+2, half rate | DMR, YSF normal, NXDN | 2450 bit/s | Loudness value can be read and changed without decoding |
| IMBE | P25, YSF wide | 4400 bit/s | |
| AMBE | D-Star | 2400 bit/s | Cannot go as loud as DMR. A quarter of the sound at a time is either voice or hiss |
| Codec 2 | M17 | 3200 bit/s | Tops out at about -12 dB. Its decoder raises everything below 1000 Hz |

### 9.1 What the gateway already does

It is ahead of the node, so copy from it. For **your own voice**: a level slider, **Automatic level**, **Quieter pauses** and **Loud word control** on every mode, bass and treble on D-Star, more treble on M17, and
corrected coders for D-Star, P25 and M17 (0.28.0 to 0.38.0 in `changelogs/dmrgate.md`; `CVoiceCare` in `VoiceLevel.h`). What cleaning before the codec brought on its bench, scored for how well speech
is understood (1 is best):

| | Before | After |
|---|---|---|
| Loud voice, P25 | 0.79 | 0.93 |
| Loud voice, D-Star | 0.86 | 0.93 |
| Loud voice, M17 | 0.63 | 0.82 |
| Noise behind the voice, P25 | 0.62 | 0.75 |
| Noise behind the voice, M17 | 0.54 | 0.68 |

### 9.2 New on the ASL node: voice cleaning in front of the codec

A small second service, `nodescope-voice`, off until the user turns it on. It sits between Asterisk and Analog_Bridge (34001), Asterisk and USRP2M17 (34008), and on the way back (32001, 32008).
It is separate from the listener, because this part **is** in the audio path.

- **For each mode and each direction:** Automatic level, Quieter pauses, Loud word control, bass, treble. Use the gateway's words, and its aims: -22 dB, M17 -24 dB. The mode comes from `ambe_mode` in `/tmp/ABInfo_*.json`.
- **For voices you hear,** Automatic level evens out loud and quiet stations. The gateway does not do that yet.
- **M17:** the treble correction of the gateway (`BELOW_1K`, `LIFTS`: below 1000 Hz 1.4 dB softer, the rest up to 5 dB louder) can be done here with a plain filter. Not tried.
- **The code is there:** `RxClean` in Node Talker has low cut, automatic level, gate, tone filter and a soft limit. Tried here on its own: a -33 dB sound came up to -20 dB within 2 seconds, at 64 µs per 20 ms
  frame. Bass and treble are two more filters. As two tools would have the same code, list it in `PY_COPIES`.
- When it is on, `usrpGain` and `tlvGain` go to 1.0, or the level is changed twice. Offer that through Apply. For M17, allow for the fixed 3 dB (section 7).

**How it gets into the path without touching any setting** (`bench/insert.py`, tried, works): one firewall rule sends the packets for 34001 to port 34941. The service cleans them and sends them on to 34001 with a mark that
the rule lets pass.

```
table ip nodescope {
	chain out {
		type filter hook output priority raw; policy accept;
		ip daddr 127.0.0.1 udp dport 34001 meta mark != 20051 notrack udp dport set 34941
	}
}
```

- Taking the rule away puts the direct path back at once, with nothing lost. So the unit removes it whenever the service stops (`ExecStopPost`), and a systemd watchdog ends a service that hangs.
- The settings files stay as they are, so the port checks in SysMon, 44helper, Node Monitor and Node Talker still agree. Changing the ports in `Analog_Bridge.ini` instead would confuse them.
- The listener sees the packets at 34941 **and** at 34001: before and after, for free.
- Tried only in a closed-off network on the test computer. Check that `nft` and the kernel parts are on the Pi.

### 9.3 Which coder the node uses

The preset has `useEmulator = false` and `decoderFallBack = true`, so Analog_Bridge codes DMR, YSF and NXDN with its own software. The choices, in `Analog_Bridge.ini`:

| Choice | Setting | For |
|---|---|---|
| Analog_Bridge's own software | as now | DMR, YSF, NXDN. P25: check |
| `md380-emu`, the code of a real DMR radio | `useEmulator = true` | DMR, YSF normal, NXDN |
| An AMBE stick or AMBE server, the real chip | `[DV3000]` | Also D-Star, which most likely needs it (see the D-Star repeater handoff) |

`md380-emu` most likely sounds better than the built-in software and costs more processor time. **That is not checked.** The Codecs tab gets a **Compare** button: it plays one recorded sentence through each choice that is there, off the air, and shows level,
tone, score and processor load. The user then hears both and picks one with Apply.

### 9.4 On the gateway, each its own release and its own go

- Automatic level for the voices **you hear**. Today the sliders and switches work on your own voice only.
- Bass and treble for P25 and M17, as D-Star has them. Not for DMR, YSF and NXDN: the voice goes through unchanged there, and coding it again would cost more than it gives.
- An echo test that scores what comes back (already in `docs/handoff/dmr_1701_gateway/STATUS.md`, section 6).
- D-Star still has "some robot in there" for the owner. The buzz figure in the log is the one to bring down.

### 9.5 The codec bench

No change to a coder without a number before and after. The programs come from `docs/handoff/dmr_1701_gateway/bench/build.py`. **The scoring is not in the repository** and has to be written again: a score for how well speech is
understood, 0 to 1, over several voices and languages, clean, loud, quiet and noisy. It runs on a test computer, so it may use numpy. Speech whose use is allowed goes into the bench, never the owner's own calls.

## 10. The log

It has to answer "what happened last night at nine, and why", days later, without anybody having watched.

| Part | What | How much |
|---|---|---|
| **Calls** | One entry per call: time, mode, room, call sign, length, **the verdict in words**, the meters for each wire, the coder, and the gains that were in use | The last 200, about 140 KB |
| **Events** | A fault begins, a fault ends, a program starts or stops, a setting changes, Apply and Undo, the machine gets hot or short of power. With the numbers from 10 seconds before to 10 seconds after | The last 2000, under 1 MB |
| **Minutes** | One row per wire and minute with sound: voice level, peak, cut off, background, lost, jitter. For trends: "DVSwitch got 4 dB louder on Tuesday" | At most 3.5 MB a day |

**What makes it robust**

- **It never hides its own holes.** When Node Scope was not running, was too slow, or the kernel dropped packets (`PACKET_STATISTICS`), an entry says from when to when it was blind. No entry never means "all was well".
- Each line is complete by itself. A damaged line is skipped and counted, the rest is still read.
- A clock that jumps is written down. Lengths come from the monotonic clock.
- A fault that repeats becomes one entry with a count. Sizes are fixed, and the oldest goes first.
- **The numbers are kept with the words, and the version of the limits too.** When a limit changes, old calls can be read again with the new one, and the log can say "this was judged by the old limit".
- **Before and after:** since each call knows its gains, the log can say "since `usrpGain` went from 2 to 1: cut off from 4% to 0%, 31 calls".
- No sound, no passwords. Call signs and rooms stay on the machine.

**Getting it out:** **Copy report** gives plain text, the meaning first and the numbers under it, for a person or an AI agent. **Download** gives every row as one JSON object per line. While Install Monitor's Suite Log collects, the events go there too
(`suitelog_append`, as Node Talker does). On the gateway's machine the gateway's own call lines are read in and get the same words.

**It survives a restart** (the owner's decision). The log lives in memory, in `/run/asl_dvs/nodescope/`, and is saved to `/var/lib/asl_dvs/nodescope/` (0700, root only), or to a USB drive when there is one:

- once an hour when there is something new, and at a clean stop;
- **within a minute after a fault begins,** at most six times an hour. Saving once an hour alone would lose the last hour before a crash or a power cut, which is the hour that matters;
- 30 days and 20 MB at most, packed, the oldest goes first. Each save is a file of its own, written whole and then renamed, so a power cut spoils one save at most;
- after a start the first entry says how the last run ended: a clean stop, a restart, or no goodbye (a crash or a power cut), and from when to when nothing was seen;
- a full or read-only card stops the saving, not the log, and the Log tab says so.

It is on from the start, with a switch **Keep the log over a restart** and a **Clear** button in Setup. The uninstaller asks before it removes the saved log.

## 11. Two machines

The gateway is on another machine than the ASL node, so each one runs Node Scope.

- **At first:** open both in Node Controller Desktop, side by side.
- **Then one page for both:** one Node Scope reads the numbers of the other. Use the way of `PiLink` in Pi-Piper: own network only, the certificate pinned by its fingerprint, the other machine's login, the cookie in memory only. Numbers only, no sound.
- The same call on both is matched by source ID, talkgroup and start time. Both clocks have to be right. Check that and say so when they are not.

## 12. The gateway in Node Controller Desktop

It does not depend on Node Scope and can go first. A gateway is on its own machine, so the user adds it with **Add node**; the other pages of that entry stay hidden, as stopped tools do.

| File in `desktop/` | Change |
|---|---|
| `src/node.js` | `PAGES`: `{ id: 'gateway', label: 'Gateway', port: 8988, away: false }` |
| `src/logins.js` | `LOGIN_PAGES`: the gateway shares the common login, and `/api/whoami` tells `auth` |
| `src/titlebar.js` | `BARS`: a rule for its title bar in a split. Its title and tabs stay in place since 0.39.0 and measure themselves, so check that the tabs move up when the title is gone |
| `test/` | `policy`, `node`, `titlebar`, `logins`, `smoke`, `audit`, `recover` and `login` list the pages |
| `package.json`, `changelogs/nodecontroller_desktop.md`, `CLAUDE.md` | New version, entry, list of pages |

Also try its saving and loading of files inside the app. The AppImage and the Windows exe go out together. Node Scope becomes a page the same way.

## 13. Phases

| Phase | What | Changes sound? |
|---|---|---|
| **A** | The gateway in the desktop app | No |
| **1** | The listener and the private nodes: the **Live** and **Scope** tabs, every meter with its meaning, the reading of section 3.4, Listen, and the **log** (calls and events) | No |
| **2** | The digital side: DVSwitch and gateway packets with their meters, Codecs tab as a display | No |
| **3** | The settings next to the meters, Advice, Apply with Undo, minutes and trends | Only by Apply |
| **4** | Voice cleaning on the node, the codec bench, Compare | Yes, when turned on |
| **5** | AllStar links, EchoLink, phone | No |
| **6** | One page for two machines, Install Monitor, the installer and uninstaller, the desktop page | No |
| **G** | The gateway's own voice work (9.4), any time | Yes |

The meaning is in phase 1 and in every phase after it. **No meter is released without its line in table 3.3 and a test that breaks the sound and expects the right words.**

A, 1 and G can start independently. 2 needs the capture from the node for the DVSwitch half. 4 should come after 3, so that a wrong level is put right before it is cleaned.

**Say so before touching them** (common tools): Install Monitor, the installer, the uninstaller, 44helper.

## 14. Files and tests for a new tool

Start from `lastheard_v*.py`, the closest tool in form.

- **Shared code:** the login, TLS, firewall, launcher and page functions that `USED_BY` in `shared/confio.py` lists for `lastheard`, copied unchanged, with `nodescope` added there. Standard login tier. Also useful: `ami_credentials`, `rpt_scan`, `tool_ports`.
- **CI:** `SERVERS` in `ci/test_servers.py`, `EXPECT` in `ci/test_security.py`, `TOOLS` in `ci/test_install.py`, all three in the first pull request. `SHARED_LOOK_TOOLS` in `ci/check_repo.py`. A `ci/test_nodescope.py` in `.github/workflows/checks.yml`.
- **Install Monitor (phase 6):** `COMPONENTS`, `INSTALLABLE_CATEGORIES`, `GH_CATEGORIES`, `_LIBRARY_GROUPS`, `FU_ORDER`, `ALLOWED_EXT`, `HOME_SCAN_PATTERN_MAP`, `SL_UNITS` and the upload list.
- **From `CLAUDE.md`:** no comments in scripts, a changelog, the README list, login focus, **Reset** on the install card, popups that stay on screen, Readex Pro and the shared look.
- **Tests worth having:** known frames in and known numbers out (as `bench/selftest.py`), a broken path in and the right words out (as `bench/reading.py`), a log that is cut in the middle of a line, the whole page with a fake node, Apply and Undo on copies of the preset files, the voice service killed in the middle of a call, and no page open means no live metering.

**In `bench/`:** `python3 dtmf.py` checks the DTMF measures on made-up tones (no root, no hardware). `sudo python3 selftest.py` checks the meters (needs `g++`). `sudo python3 capture.py 20` prints what passes on a node for 20 seconds; it only listens and saves nothing.
`python3 reading.py` tries the reasoning of section 3.4 and needs nothing. `insert.py` runs only in a closed-off network: `sudo unshare -n sh -c 'ip link set lo up; python3 insert.py'`.

## 15. Needed from the owner's machines

| What | Why |
|---|---|
| `capture.py` during a call on the Pi Zero 2 W: the last line is the processor load | Not measured on a Pi |
| A short capture between Analog_Bridge and MMDVM_Bridge, one call in each mode used | The packet layout is not known. It holds voice, call sign and ID, so it stays out of the repository |
| `/tmp/ABInfo_*.json` | Does it show the gains in use? |
| `/opt/MMDVM_Bridge/dvswitch.sh help` | Can it change gains without a restart? |
| Whether `var.txt` puts gains back | Decides how Apply works |
| 10 to 20 ordinary calls through `capture.py`, and your own word for each: good, too loud, choppy, noisy | Sets the limits marked **S** in 3.3 by what people hear |
| Is `md380-emu` there, is there an AMBE stick, is `nft` there | Sections 9.2 and 9.3 |
| Byte 54 of a DMR packet from the DM-1701 | Is the signal value ever more than 0? |

Where a DVSwitch setting is described without a source here, it comes from the comments in its own file. The AllStarLink pages on `rpt.conf` were not reachable while this was written.

## 16. How the owner wants it

- Plain words. "Plan only" means no code. The line that asks for a go is in bold.
- The Pi Zero 2 W fork first; the full build is not touched. Light on the Pi.
- Use code that is there, and the functions the suite shares.
- Real call signs, IDs and passwords never go into the repository.
- Finished DMR2P25, DMR2M17 and DMR2DSTAR programs, or a decoder built from the same code, are built on the machine that uses them and not given out (licenses, section 11 of the gateway's `HANDOFF.md`).

**Nothing starts without the owner's go. It can be given for A, for phase 1, for G, or for more than one.**
