# DMR_1701_Gateway changelog

Current file: `dmrgate_v0_41_0_20261230.py`. Newest entries first.

## 0.41.0 (2026-12-30)

**Gateway Mobile has the same tabs as the dashboard: Gateway, System and Edit.** Only the page changed: nothing to press on the Install card, and no new app to
install.

- **Gateway:** three buttons above one list pick **Favorites**, **Last heard** or **Through this gateway**. Favorites is first. The list has more room: the
  second "Favorites" title is gone and Power is one line.
- **System** is new on the phone: Power, the readings, Services, Network and Logs, as on the dashboard. Messages no longer send you to a web browser for it.
- **The Last Heard tab is gone.**
- **Updates** is directly above **Library** on the Edit tab, on the dashboard and on the phone.
- **Text size** on the phone has a slider for each of the three lists and for System.

## 0.40.0 (2026-12-30)

**The lists are on the Gateway tab, and everything you set up is on the Edit tab.** Only the page changed: nothing to press on the Install card.

- **Gateway tab:** the favorites are on the left half and **Last heard** or **Through this gateway** on the right half. Two buttons above the right half
  pick which of the two shows; Last heard is first. Both halves scroll with the page. In a narrow window the list is below the favorites.
- **The controls of the favorites stay in place**, from the network menu to Transmit off, over the full width as before. The list buttons stay as well when
  the window is tall enough. The line about Start is now at the top of the favorites list.
- **The Last Heard tab is gone.** The last heard list is read while it shows on the Gateway tab.
- **Edit tab:** **SD card**, **Updates**, **Other services on this Pi**, **Voice test** and **Library** came over from the System tab, with their state in the
  title bar.
- **Power** is one line under the tabs on System and Edit, and stays there while the page scrolls. The System tab keeps the readings, Services, Network and Logs.
- After an update from the Edit tab the page loads itself again, unless something typed there is not saved yet.
- A control reached with the keyboard is no longer hidden behind the bars at the top and the bottom.
- **Gateway Mobile** keeps its three tabs. Its Edit tab has the same new cards and the Power line.

## 0.39.0 (2026-12-30)

**The page stays in reach while you scroll, and the System tab is short.** Only the page changed: nothing to press on the Install card.

- **The title and the tabs stay at the top** while the page scrolls. On the Gateway tab **On the air now** stays under them. On a very short window
  (a phone held sideways) only the tabs stay.
- **System tab:** every card has **Show** and **Hide** and starts hidden, with its state in the title bar, such as "3 of 3 running". **Update** can be
  pressed while its card is hidden. **Library** is a card of its own.
- **Last heard tab:** on a computer or a tablet **Last heard** and **Through this gateway** are side by side, each with its own scrolling, with tighter
  rows and the same columns. The explanation of each is behind its **Help** button.
- **Favorites on the Gateway tab** no longer scroll inside their card; the whole list scrolls with the page. Notices stay at the bottom of the window
  until the list ends.
- **Edit tab:** the cards close when you leave the tab. Favorites not saved yet and a half typed network are kept, and the Install card stays open while an
  install runs or when a step failed.
- **DMR2DSTAR on the Edit tab:** **Save** is right below the voice switches, as on the other cards. The tone sliders and the repeaters follow it.
- **Text size** has a slider for each of Gateway, Favorites, Last heard, Through this gateway, System and Edit. The three lists go from 25 to 150 %. They
  start at the size you had set for their tab.
- Through this gateway also shows the name and place of a caller when the user ID list has them.
- Gateway Mobile keeps its layout.

## 0.38.0 (2026-12-30)

**Your voice is brought to an even level and cleaned up on the way out,** on YSF, NXDN, P25, D-Star, M17 and every DMR network. Press **Update** once on the Install card.

Under **Your voice** on each network's card are three new switches. All are on; turn one off if your voice gets worse there.

- **Automatic level** brings your voice to an even loudness, up or down, and goes on learning while you talk. It starts from the choice above (as it comes to
  +9 dB) and stays between -12 and +20 dB. A very quiet voice is up to 14 dB louder within 5 seconds of the first call. The noise between words does not count as voice. M17 is kept 2 dB lower, because it distorts first.
- **Quieter pauses** turns the noise between words down by 10 dB. It opens again at once when you speak, and leaves the soft parts of a quiet
  voice alone.
- **Loud word control** holds back the loudest words, so they do not distort.
- **The log** tells what was done: "-34 dB, -23 dB in the room, automatic +11 dB". The advice to raise your mic gain is left out when Automatic level makes up for it.
- **On the bench** (6 recorded voices in 6 languages, scored for how well speech is understood, 1 is best): loud voices went from 0.79 to 0.93 on P25, from
  0.86 to 0.93 on D-Star and from 0.63 to 0.82 on M17. With noise behind the voice P25 went from 0.62 to 0.75 and M17 from 0.54 to 0.68. Quiet clean
  voices stay within 0.01. On a DMR network the score stays the same: the voice gets an even level there and is not converted. YSF and NXDN use the same
  level control on the same voice coder.
- **Fixed on P25, D-Star and M17: a short thump at each key-up.** A radio marks its first pieces as silence, but they can carry a loud level, and the
  conversion made that sound. It was up to 16 dB louder than the voice after it. Silence now stays silent, and Automatic level no longer lifts it.
- **The log** leaves those pieces out of "in the room", so a slider or Automatic level shows its real effect.
- **Fixed on NXDN and YSF:** a call right after a disconnect could go to no room at all, because its start was lost behind pieces of the disconnect. Seen on
  the bench in 2 of about 80 tries on NXDN.
- After a change of the slider or a switch on a DMR network's card, the keyboard focus stays where it was.

## 0.37.0 (2026-12-30)

**Roll back to one of the last three versions**, in the library of the Updates card on the System tab.

- **The last three versions you used stay in the library,** next to the one that runs. Update used to delete them. A version that you downloaded but
  never installed takes no place, and a locked one is always kept and does not count.
- **Roll back** on such a version puts that version of the page back, with the hotspot programs it had. Nothing is downloaded and nothing is built. The
  hotspot is off the air for a few seconds. After a roll back the newer version has a **Go forward** button.
- **You choose the settings:** keep the ones you have now, or go back to the ones from when you last used that version (networks, favorites, sliders).
  Those copies are readable for root only, because they hold your network passwords.
- **When the older version does not run,** the one you had comes back by itself, with its programs and settings.
- **The source code of the kept versions stays on the Pi too.** When a kept program is damaged, it is built again from there, without the internet.
- It counts from this version on. A version from before 0.37.0 that is still in the library has **Install** as before, and may ask for **Update** on
  the Install card.
- Install Monitor 2.134.3 keeps the same versions when you update from there. An older Install Monitor deletes them.

## 0.36.0 (2026-12-30)
**Press Update on the Install card once** (Edit tab). Until then the new sliders and the M17 change do nothing.
- **YSF has a "Your voice" slider too,** on the DMR2YSF card of the Edit tab: As it comes, +3, +6 or +9 dB, as NXDN, P25, D-Star and M17 have. At
  "As it comes" the voice still goes over unchanged. On the test bench +9 dB made a voice that came in at -18 dB arrive in the room at -10 dB. The YSF log tells the
  level in the room and gives the same hints as the other modes. After the slider is moved, your next call joins the same room again by itself.
- **Every DMR network has a "Your voice" slider,** on its card of the Edit tab: As it comes, +3, +6 or +9 dB, for BrandMeister, TGIF and any
  other network. It raises only the loudness value inside each piece of your voice, so nothing is decoded and the sound stays the same. The voice you
  hear is not changed. Two networks on one server share the slider. Moving it signs in to the networks again, which takes a few seconds.
- **Your voice keeps more of its treble in the M17 rooms.** The M17 voice decoder makes everything below 1000 Hz louder, so your voice sounded dull in the
  rooms. The gateway now sends that part a little softer and the rest up to 5 dB louder. A loud voice gets less of it, so that it does not
  lose loudness. The voice you hear from other M17 stations stays the same.
- **The Network card of the System tab shows the digital voice modes** that are switched on: YSF, NXDN, P25, D-Star and M17, each with the room it is in.
- **The Voice test card has a Copy the results button.** It shows when a test is done, next to **Test the voice**.

## 0.35.0 (2026-12-30)
**Press Update on the Install card once** (Edit tab). Until then room changes can still be missed, and the log has no voice line.
- **Transmit and receive no longer go dead after a room change.** This was a fault of 0.34.0. When your handheld keyed up while the page was changing the room,
  the page sent the disconnect to the network you left later, about 11 seconds after you stopped talking. That disconnect reserved the time slot for the old network, and for
  10 seconds nothing you said reached the room and nothing from the room reached you. The page no longer sends that disconnect while the old gateway program is
  installed. After **Update** it is sent, and it no longer blocks anything. Checked both ways on the test bench.
- **A disconnect is no longer ignored.** When a room change cut your call off right after its first piece, YSF, NXDN and D-Star took the next disconnect for a
  repeat of that call, and the room stayed linked.
- **The missed room change is fixed.** When you went from a DMR network to one room and seconds later to another, and keyed up
  early both times, the gateway could stay on the old room. A disconnect that your handheld cut short had reserved the time slot for
  the network you had just left, for 10 seconds, and your call to the new room was thrown away. A disconnect now always
  gets through and never holds the slot. The case that failed before now works on YSF, NXDN, P25, D-Star and M17.
- **Changing networks is quicker** after a disconnect that was held back: it goes out about 2 seconds after you stop talking, not 10.
- **A second line for each call tells how the voice was.** It is in the log of each mode, below the line with the length and the losses, for every
  call with at least half a second of voice:
  - **the level** of the voice, and for P25, D-Star, M17 and a raised NXDN voice also the level **in the room**, so you can see how much the
    conversion changed it;
  - **bass and treble** in the room or at your radio, and before the conversion. 0 dB is an average voice, measured from the announcements in eight languages
    that come with DMRGateway. They help to set the D-Star sliders;
  - **buzz**, the part of the voice made of tones, after and before the conversion. The rest is hiss. The bigger the difference, the more robotic it sounds;
  - **noise** between words, or "no noise between words";
  - **a hint** at the end when something can be done about it, such as "Set your voice to +6 dB." or "Raise the mic gain or speak closer."

  YSF and NXDN carry the voice over unchanged, so their line has the level, the noise and the hint only.
- **Keep my next echo call** is a new button on the Voice test card of the System tab. Pick an echo or parrot room, press it, key up within 2 minutes and
  say one short sentence. The gateway keeps the voice data of that one call, before and after the conversion, so the same call can be played through the
  converter again on a test bench. It is kept only when you press the button, stays on this Pi, and the next one replaces it. **Copy the echo call**
  copies it as text. It holds your voice, call sign and ID, so give it only to someone you trust.
- The loudness in the call line of P25, D-Star and M17 is now measured from the voice itself. It used to make calls from M17 look up to 7 dB quieter than they were.

## 0.34.0 (2026-12-30)
- **Keying up right after you pick a room now lands on that room.** If the handheld keyed up in the first second or so after a
  pick, the call could go out before the gateway was signed in again, and the gateway stayed on the old room until the next
  key-up. NXDN did this most often; D-Star did it at times. The page now waits for the new sign-in after a restart, and when your
  handheld was first it passes on the start of your call again. On the test bench, single key-ups from 0 to 2.8 seconds after
  the pick reached the new room on YSF, NXDN, P25, D-Star and M17.
- **Known limit:** it can still miss now and then. In a test of 464 picks, all with a key-up 0.8 to 2.4 seconds after the pick,
  the gateway stayed on the old room 9 times. The cause is not found yet. Pick the room again when the card shows the old one.
- **The page no longer drops a disconnect when you talk over it.** A disconnect that the page sent while your handheld was talking got mixed with your
  voice. The room could stay linked while you were already on another network. The page now holds the disconnect back while you
  talk and sends it when you stop. The log on **This page** says so.
- The page no longer sends its own key-up after your handheld has stopped its disconnect.
- **D-Star restarts sooner.** When the D-Plus sign-in server does not answer, DStarGateway cannot stop by itself. It is now ended
  after 3 seconds instead of 10. Nothing has to be pressed on the Install card.

## 0.33.0.1 (2026-12-29)
- The Credits card names DM32-nxdn-p25, the firmware for the DM-32 handheld by lyra XE1POC (donttellmeimcute).

## 0.33.0 (2026-12-29)
- **The page stops its own key-up when your handheld keys up.** After you pick a room or press Start, the page
  sends a disconnect and a short key-up of its own, about three seconds in all. A handheld that keyed up in that time was
  mixed with it: the room could get broken-up voice, and the log cut the call in pieces and counted losses that
  were not there. Now the page listens for the handheld, ends its own call at once and hands over. On the test bench, the
  room hears the handheld within a quarter of a second on YSF, NXDN, P25, D-Star and M17, and nothing is lost.
- The page says so when it happens, and so does the log on **This page**.
- The disconnect that goes to the network you leave is still sent whole.

## 0.32.0 (2026-12-29)
- **The copied log starts with the sliders.** Copy all shows where the voice
  sliders are: your voice for NXDN, P25, D-Star and M17, and the bass and treble
  for D-Star. Copy does the same for the mode on the screen. YSF has no slider.
- **Copy all modes** is a new button on the Logs card of the System tab. It copies
  the logs of all the modes that are on, one after the other, with their sliders
  at the top. It is hidden while no mode is on.
- The D-Star log leaves out the list of REF reflectors, about a hundred lines at
  each sign-in, so there is more room for the calls.

## 0.31.0 (2026-12-29)

**P25 and M17 voices are clearer, the log tells more about each call, and a Voice test card checks the converters.**

- **P25, voices you hear.** Quiet pieces of a voice were often given up on, and the piece before was played again: 28% of all pieces in
  the test recordings. That no longer happens. The pitch and the loudness are also closer to what was sent. The voices
  now go through the same conversion as D-Star since 0.30.0. On a scale where about 4.5 is perfect, the score went from 3.3 to 3.7.
- **P25, your voice.** A rounding mistake in the P25 coder made the voice up to 2 dB too loud and blurred its tone, and loud voices were
  cut off before the coder saw them. Both are fixed: from 3.0 to 3.5.
- **M17, voices you hear.** They are no longer turned into sound and back on the way. High voices, above about 300 Hz, came out three
  to six times too low and too quiet. That is fixed. Voices are now as loud as they were sent, about 2.5 dB quieter than
  before, because the extra loudness made them clip. From 2.2 to 2.9, which is what the M17 codec itself reaches.
- **M17, your voice** is not changed. M17 has its own top at -12 dB, so leave its louder setting at **As it comes**.
- **The line for each call** has three new figures, when there is something to tell. **Repeated** counts the pieces that could not be
  read and were filled with the piece before. **dB jumps** is how much the conversion makes the loudness jump from one piece to the
  next: below 1 is even, above 2 can be heard as a warble. **At the top** is how much of the voice was as loud as the
  codec can go: turn the slider or the louder setting down when it is high.
- **Voice frames** and **lost** now count pieces of 0.02 seconds for every network and both ways, so they can be compared.
- **New card on the System tab: Voice test.** It runs a made-up voice of known loudness, pitch and tone through the converter
  of each network on this Pi, both ways, and shows passed or failed. It takes a few seconds. Nothing goes on the air or to a network. The
  result is also written to this page's log, so it is in **Copy all**.
- **Press Update on the Install card after this update.** The five DMR2 programs are built again.
- D-Star is not changed: the voice data it makes is the same as in 0.30.0, bit for bit. YSF and NXDN carry the same voice codes as DMR, so
  there is nothing to convert.
- Tested with the real programs on one computer, with recordings from real voice chips, and the Voice test also with programs built
  for the Pi's processor. Not tried on a Pi or with a P25 or M17 radio yet.

## 0.30.0 (2026-12-29)

**D-Star voices warble less, in both directions.**

- **The loudness no longer jumps from one piece of sound to the next.** The voice is carried between DMR and D-Star in pieces of
  0.02 seconds. The tone and the loudness of a piece were picked one after the other, and what was lost in the tone came out as
  a change in loudness. They are now picked together, by what matters most to the ear, so a piece is as loud as it was. With
  recordings from real voice chips, the average jump fell from 1.5 to 0.4 dB for voices you hear, and from 1.7 to 0.6 dB for yours.
- **The bass and treble sliders now do what they say.** The loudest overtones were cut off on the way, more so with the sliders up. With
  loud recordings, +6 dB on both made the voice only about 2 dB louder, and it warbled more. It now gets about 5 dB louder and stays
  even. **If your sliders are up, press Back to 0 after this update** and start again from there.
- **Very loud voices** still lose a little when you send: the D-Star format cannot go as loud as DMR. A real D-Star voice chip has the
  same limit.
- It needs a little more processor time during a D-Star call, about 0.1 milliseconds for each piece on the test computer.
- **Press Update on the Install card after this update.** DMR2DSTAR is built again.
- YSF, NXDN, P25 and M17 are not changed.
- Tested with the real programs on one computer, with recordings from real voice chips. Not tried on a Pi or a D-Star radio yet.

## 0.29.0 (2026-12-29)

**The log tells how each call went, for YSF, NXDN, P25, M17 and D-Star.**

- **One line at the end of each call,** in the log of its network on the System tab, and so in **Copy all**. For example:
  `Call in from W9NOID, 12.4 seconds, 620 voice frames, 3 lost, 1 pause (longest 0.24 seconds), 0.3% wrong bits, loudness -21 dB`.
  **Call in** is a voice from the room. **Call out** is your own voice, as it came from the hotspot radio.
- **Lost** counts the voice frames that never arrived. **Pause** is a gap of more than 0.15 seconds. Both point at the
  internet line for a call in, and at the radio link for a call out.
- **Wrong bits** are errors that were found in the voice data. P25, M17 and NXDN rooms send no check
  data, so a call in from them does not have this figure.
- **Loudness** is worked out from the voice data, to within about 3 dB. A normal voice is about -20 dB. Above -13 dB the line adds
  "(too loud)", and below -30 dB "(quiet)". A call with no voice in it says "only silence".
- **Broke off** at the end means that the call stopped without a proper ending.
- **Press Update on the Install card after this update.** The five DMR2 programs are built again to write these
  lines. Until then everything works as before, without them.
- Tested with the real programs on one computer. The loudness was checked against recordings from a real voice chip. Not tried on a Pi yet.

## 0.28.0 (2026-12-29)

**D-Star voices sound right, with bass and treble sliders, and the source code is kept between updates.**

- **D-Star no longer sounds thin and tinny.** The open table that the voice conversion used for D-Star has three wrong guesses: the
  pitch, the number of overtones, and how much one piece of sound carries over into the next. Compared with recordings from real
  D-Star voice chips, voices from D-Star came out 11 to 13 dB too weak in the bass and half a semitone too low, and yours went out
  too boomy and off pitch. With the three put right, the tone is within 1 dB of the chip from low to high, in both directions.
- **Less buzz.** D-Star can only switch a quarter of the sound at a time between voice and hiss. The conversion now picks the closest
  match for the whole piece of sound and sets the loudness to fit it, so less hiss turns into buzz.
- **Bass and treble** are four new sliders on the DMR2DSTAR card, on the Edit tab: two for the voice you hear and two for your voice in
  the D-Star rooms, from -12 to +12 dB. They save by themselves. ECHO plays your voice through all four, so it is the place to try
  them. **Back to 0** sets them all back.
- **The voice level on the DMR2DSTAR card changes only your own voice now,** as its text says. It also changed the voice you hear.
- P25 and M17 use the same voice coder with other tables, and are left as they were.
- **The source code of the programs is kept on this Pi,** about 10 MB for all of them. An update used to download it again each time.
  Now only what changed is downloaded, and Build again needs no internet. A kept copy that is damaged is noticed and downloaded
  again. Reset after a failed install, and removing the hotspot programs, remove it.
- **Fewer writes to the SD card.** With 1.5 GB of memory free or more, the programs are built in memory. A Pi Zero 2 W has less, so
  it still builds on the card.
- **Press Update on the Install card after this update.** DMR2DSTAR is built again for the new sound.
- Tested with the real programs on one computer, with recordings from real voice chips. Not tried on a Pi or a D-Star radio yet.

## 0.27.0 (2026-12-29)

**D-Star repeaters: link to the gateway of a repeater, not only to a reflector.**

- **Repeaters** is a new part at the bottom of the DMR2DSTAR card, on the Edit tab. Type the repeater's call sign, pick its module,
  and press Save repeater. The repeater is kept, and it goes into your D-Star favorites. The page and the programs do the spacing
  that D-Star wants between the call sign and the module.
- **Link over D-Plus or DExtra.** D-Plus is what most repeaters use, and the one to try first. It only takes call signs that are
  registered for D-Star.
- **The address can stay empty with D-Plus.** The sign-in that this Pi already does for REF reflectors also brings the addresses of
  repeaters. If the repeater is not found that way, or for DExtra, type its address: a name or an IP address. A web address that you
  paste is cut down to its name. A name is looked up each time the repeater is called, so an address that changes is no problem.
- **Each repeater has its own numbers** on prefix 2, after those of the reflectors. The first one you save has 2088000 for module A,
  2088001 for module B and so on, the second one starts at 2088026. A number stays the same until you remove the repeater. The list
  holds 20 repeaters.
- After that a repeater works like any other D-Star room: in the favorites, in the box on the Gateway tab (`W1AW B`), in Find a room,
  and from the handheld.
- **What you say goes out on the repeater's own frequency,** and you hear everything the repeater is linked to. Connect and Start
  do not key the repeater: the short call that makes the link is not passed on.
- **Change** and **Remove** are next to each repeater. Remove takes its favorites too. A repeater that TG 9 is on has to be left first.
- The page says when a repeater turns this Pi away, closes the link, or can't be found.
- ircDDB stays off, so nothing is reported there.
- **Press Update on the Install card after this update.** DStarGateway and DMR2DSTAR are built again for this.
- Tested with the real programs against stand-in repeaters on one computer, over both kinds of link. Not tried on a real repeater yet.

## 0.26.0 (2026-12-29)

**DMR2DSTAR: D-Star reflectors on your DMR handheld. Also a fix for M17 and P25 rooms.**

- **DMR2DSTAR** is a new card on the Edit tab, just above DMR2M17, off until you press Turn on. Its two programs, DStarGateway and
  DMR2DSTAR, are built when you press Update on the Install card.
- **A room is a reflector and a module,** such as XRF012 and Mod-A. Search the reflector, press it, and pick the module in its
  dropdown menu, as with M17. You can type `XRF012 A` or `XRF012A` too.
- **XRF, DCS and REF reflectors** are in the list, about 2,300 in all. XLX reflectors are listed under their XRF and DCS numbers.
  Names that end in a letter instead of a number are left out.
- **REF reflectors only take call signs that are registered for D-Star.** The program signs in to the D-Star server with your call
  sign for them. XRF and DCS reflectors do not ask for it.
- **ECHO** plays back what you say. It runs on this Pi and needs no reflector, so try it first.
- **It uses prefix 2.** Each room has a number that never changes: XRF012 A is 2010312 on the handheld, and 2000000 leaves the
  room. A network that has prefix 2 keeps it until you turn DMR2DSTAR on; then it gets another one, and the page says so. A new
  network gets prefix 2 only when 8, 4, 6, 3 and 10 to 14 are taken.
- **When a reflector closes the link** the page says so, and Start calls it again. A reflector that does not answer is called
  again by itself.
- If you key up while somebody on the reflector is talking, your call does not go out.
- **Your voice in the rooms** can be 3, 6 or 9 dB louder, as in the P25, NXDN and M17 rooms.
- Callers are shown by call sign, with the DMR ID from the ID list when it has one.
- The always-last networks are now DMR2YSF, DMR2NXDN, DMR2P25, DMR2DSTAR and DMR2M17, in that order.
- The System tab has a D-Star log with Copy, and the two services. Reset and Remove cover D-Star as well.
- **DMR2DSTAR is made on your Pi** from DMR2M17 of the MMDVM_CM project, with a D-Star side written for this gateway. The voice goes
  both ways with the same part of the OP25 project as DMR2P25 and DMR2M17, so no AMBE chip is needed. Like those two it is built for
  use on your Pi and is not given out as a finished program.
- DStarGateway is built with a small stand-in for the parts of the Boost library it uses. That saves a large download and some
  memory. Its largest file still needs about 283 MB to build, so that step is slow on a Pi Zero 2 W.
- D-Star repeaters (a call sign and a module) cannot be linked yet, only reflectors. ircDDB, APRS and routing by call sign are off.

**Fixed: the start of a call could get lost in M17 and P25 rooms** when one caller came right after another. The two programs threw
away what was waiting when a call ended. DMR2P25 also put one leftover piece of voice behind every call. Both are changed, so
**Update** on the Install card builds DMR2M17 and DMR2P25 again if you have them.

Not tried yet: a real D-Star reflector, a Pi, and a real handheld. The tests ran the real programs against stand-ins for XRF and DCS
reflectors, and REF was tried against a stand-in on the bench.

## 0.25.0 (2026-12-29)

**On the Gateway tab, every notice is below the favorites list and has an OK button.**

- Three things could show there: the banner above the tabs, the line under **On the air now**, and the small box at the bottom of the
  screen. All three now show directly under the Favorites card, the answer to your last press first. Nothing covers the list, and
  the list no longer moves down when a notice comes.
- **OK**, or a click anywhere on the notice, takes it away. It stays away until there is something new to say. The answers to a
  press still go away by themselves after 5 seconds, or 9 for an error.
- When an answer would be outside the window, the page moves just far enough to show it.
- In Gateway Mobile the list gives up some height for the notices. The app itself needs no update.
- The other tabs are as they were. Questions, such as the one before a restart of the Pi, are still a box in the middle.

## 0.24.0 (2026-12-29)

**The DM-1701 card shows what the radio says about itself.**

- Just before the hotspot starts, the gateway asks the DM-1701 a few questions over the same USB cable (RadioFoundry's debug link)
  and lets go of the port again. The **DM-1701** card on the Edit tab then shows:
  - **Firmware build**: the release, who built it, its commit and its date.
  - **Battery** (or the supply voltage), only if the radio reports one. It is as it was when the hotspot started.
  - **Hotspot last ended**: closed by the Pi, ended on the radio, the USB connection lost, or nothing heard from the Pi.
  - **Radio last started**: switched on, or restarted by its watchdog, a crash or low voltage, and when.
  - **Last crash**, if the radio kept one.
- **Copy all** has the same lines and **the DM-1701's own log**, with the time of each line. The radio hands each line out once, so
  the gateway keeps them until the Pi restarts (the newest 12,000 letters or so).
- **Nothing on the radio is changed.** Three questions are used: the version, the status pages and the log. No command that keys up,
  tunes, writes or restarts the radio is in the program.
- **It never holds up the hotspot.** A radio that does not answer costs about a second, a slow one 4 seconds, and the hotspot starts
  in any case. An older RadioFoundry without this link only gets the line "The radio gave none".
- After the update, the gateway renews the hotspot's service by itself and restarts the hotspot once, when nobody is talking. The
  hotspot programs are not built again.
- It has been tried with a made-up radio only. Which of these lines a real DM-1701 gives is not known yet.

## 0.23.0 (2026-12-29)

**Two networks on the same server become one when you import from your node.**

- **Copy from your node** (Copy talkgroups and Load the file): when your node has a network twice, such as TGIF and TGIF 2, the
  gateway keeps the first and puts the talkgroups of both under it, the first list first. A talkgroup that is on both is kept once,
  with its name from the first. All BrandMeister servers count as one network, as before.
- **Two cards that are here already** are joined by the import too, if their server is in it: the second card's favorites move to
  the first, and the second card goes away. The first keeps its name and password; without a password it takes the second's. A
  talkgroup tuned on the second is tuned on the first.
- The card grows by 10 rows at a time, so two full lists show 20. The list still holds 120 favorites over all networks.
- The message says which networks were joined, how many talkgroups were listed twice, and how many did not fit.
- **Following Node Controller** on the same Pi no longer adds a second card for a server that has one, and never removes a card by
  itself. A network you removed or whose password you forgot here does not come back under its second name. A network that gets a
  new name in Node Controller is still followed.
- When the network shown on the Gateway tab goes away, its menu moves to the tuned network, not to the first in the list.

## 0.22.2 (2026-12-29)

**The Favorites list looks like Node Controller's.**

- The first column is the favorite's place in the list (1, 2, 3) on every network, as in Node Controller. It was the talkgroup
  or room number, and an M17 room such as KCW A did not fit there and went to a second line.
- The talkgroup or room number is in the text that shows when the mouse is over the row, and on the Edit tab. A favorite
  saved without a name still shows its number as its name.
- A long name stays on one line and ends in "...".
- The selected row has Node Controller's color for the network's mode: blue for BrandMeister and TGIF, purple for YSF and M17,
  lime for NXDN, orange for P25. It is amber and gold while someone talks, as before. The green dot has the same glow.
- The network names in the dropdown menu above the list have the same colors, the ones of Node Controller's tabs. On a phone the
  open menu is drawn by Android, which shows its own colors; the closed menu has the network's color there too.
- Fixed: on a phone, the selected row sat 4 pixels to the right of the others.
- Find a room on the Edit tab still shows the room numbers.
- Gateway Mobile: no **Log out** button in the title bar, and the gateway's name and the uptime no longer overlap there. Large
  text on the phone puts the uptime on a line of its own when there is no room beside the name. In a web browser the button
  stays; it also logs the phone out, as before.

## 0.22.1 (2026-12-29)

**Less work for the Pi while the page is open.**

- The Gateway and Last Heard tabs refresh every 2 seconds. With all four room networks built and 20 recent calls, one refresh
  opened 1,085 files, nearly all of them the same ten files again and again. It is 65 now, and the number no longer grows with
  the calls in the list. A refresh takes about a tenth of the time it took.
- The check that runs in the background every 3 seconds, also with no page open, does less than half the work it did.
- The networks in use, their prefixes and the talkgroup on TG 9 are worked out once per refresh and passed on, not again in
  each function.
- The settings files for YSF, NXDN, P25 and M17 share the parts they have in common. The files on the Pi stay the same, letter
  for letter, so this update restarts only the page, not the networks.
- Fixed: a settings file changed by hand, with a private call as the last talkgroup on a YSF, NXDN or P25 network, stopped that
  network's files from being written.

## 0.22.0 (2026-12-29)

**Text size for each tab, and Power on three tabs.**

- The Edit tab has a card **Text size**, above Install, with a slider for each tab: Gateway, Last Heard, System and Edit, from 25 % to
  100 %. The whole tab gets smaller with its text, so more of it fits on the screen.
- The sizes are kept in the web browser, so a phone and a computer can differ. The Text size card itself stays at full size.
- The **Power** card (Restart Pi, Shut down) is now also at the bottom of the Gateway and Edit tabs, also in Gateway Mobile.
  It is still on the System tab.
- Before a restart or a shutdown, the page says so if favorites on the Edit tab are not saved yet.

## 0.21.0 (2026-12-29)

**Switches for the node's other services.**

- The System tab has a card **Other services on this Pi**, with a switch each for ASL3 (Asterisk), Allmon3, DVSwitch, USRP2M17 and
  SvxLink. It is there only when at least one of them is installed. One that is missing says "Not installed".
- **Off** stops the service and keeps it off after a restart. It asks first and says what stops with it.
- **On** starts the services that ran before you turned it off, and they start with the Pi again if they did before.
- DVSwitch and SvxLink are several services under one switch. If one of them has failed, the card names it. If they were turned
  off somewhere else, the page can't tell which ones to start, and says so.
- DVSwitch can't be turned on while the hotspot runs: press Transmit off first. Transmit on turns DVSwitch off again, as before.
- Uninstalling DMR_1701_Gateway turns back on what was turned off here. Reset on the Install card leaves ASL3, Allmon3, USRP2M17
  and SvxLink as they are.
- Copy all, on the Logs card, names these services and their state.
- **The notices about DVSwitch are gone,** from the top of the page and from the Install card. Its state is on the new card.

## 0.20.0 (2026-12-29)

**DMR2M17: M17 rooms on your DMR handheld.**

- **DMR2M17** is the last card on the Edit tab, off until you press Turn on. Its two programs, M17Gateway and DMR2M17,
  are built when you press Update on the Install card.
- **A room is a reflector and a module,** such as M17-USA and Mod-C. Search the reflector, press it, and pick the module
  in its dropdown menu. The Gateway tab has the same menu beside the box you type in.
- **ECHO** plays back what you say. It runs on this Pi and needs no room, so try it first.
- **There is no "All Modules".** A hotspot asks an M17 reflector for one module, and @ALL is not one of them. It is only
  the address a call carries inside the module you are in.
- The room list names the reflectors, not their modules. A module that a reflector does not have shows as "The reflector
  turned this Pi away".
- **An ending for your M17 call sign** (Hotspot settings, while DMR2M17 is on): two letters, for example N0CALL-AB.
  The rooms then see it on this gateway and on your voice. It tells it apart from your other node. A call sign and its ending have
  9 characters in M17, so it needs a call sign of up to 6.
- **It uses prefix 15.** Each room has a number that never changes: M17-USA C is 15700770 on the handheld, and 15000000
  leaves the room. The card tells the number of your first favorite. While DMR2M17 is off, a DMR network can use prefix 15.
- **Your voice in the rooms** can be 3, 6 or 9 dB louder, as in the P25 and NXDN rooms.
- **Both programs are changed before they are built.** DMR2M17 as published runs on some kinds of Pi only, reaches one
  room, and can spoil the call after one that broke off. M17Gateway as published does not go back to the room you just
  left, and keeps a room's old address after it moved.
- The voice from the handheld goes to M17 without being turned into sound, with the same part of the OP25 project as
  DMR2P25. The voice from M17 is turned into sound and coded again.
- DMR2YSF, DMR2NXDN, DMR2P25 and DMR2M17 are always the last four networks, in that order.
- The System tab has an M17 log with Copy, and the two services. Reset and Remove cover M17 as well.
- **Correction to the Credits card and to 0.18.0.** It said that DMR2P25 as built on your Pi is under the GNU GPL
  version 3. Four of its files are under version 2 only, and that does not go together with version 3 in a program that is
  passed on. So DMR2P25 and DMR2M17 are built on your Pi, for use there, and neither is given out as a finished program.

Not tried yet: a real M17 room, a Pi, and a real handheld. The tests ran the real programs against a stand-in for a reflector.

## 0.19.0 (2026-12-28)

**Six more prefixes: 10 to 15.** One digit ran out quickly, because TGIF, DMR2YSF, DMR2NXDN and DMR2P25 have their own.

- Pick one under "Prefix on the handheld" when you add or edit a network. On a network with prefix 12, TG 9050 is 12009050 on
  the handheld. Calls from it show the same way.
- To dial such a number, the handheld has to take talkgroups of 8 digits. Connect and the favorites on this page work
  with any handheld, because it stays on TG 9.
- A new network gets a free single digit first, then 10 to 15, and last the 9 or 1 of a mode that is off.
- 15 is the last full one: a DMR talkgroup number ends at 16777215.
- Your networks keep the prefixes they have. If you go back to 0.18.0 or older, a network with a prefix from 10 up is left
  out there, so give it a single digit first.

## 0.18.0 (2026-12-28)

**DMR2P25: P25 rooms on your DMR handheld, and a louder voice for the P25 and NXDN rooms.**

- **DMR2P25** is a card on the Edit tab below DMR2NXDN, off until you press Turn on, and it works the same way:
  search a room, save it as a favorite, then pick it on the Gateway tab. Its two programs, P25Gateway and DMR2P25,
  are built when you press Update on the Install card.
- **It uses prefix 1.** Room 22022 is 1022022 on the handheld, and 1000000 leaves the room.
- **The voice goes from one mode to the other directly.** DMR2P25 as published turns the voice into sound and codes
  it again; here the parts of the voice are carried across. That part comes from the OP25 project, so DMR2P25 is
  built on your Pi, for use there. The Credits card names everyone. (Corrected in 0.20.0.)
- **DMR2P25 is changed before it is built,** in the same places as DMR2NXDN: a caller without a DMR ID no longer
  shows with somebody else's, and it is signed in again within seconds when it is restarted alone.
- **Your voice in the rooms** (on the DMR2NXDN and DMR2P25 cards while they are on): as it comes, or 3, 6 or 9 dB
  louder. Use it when the rooms, or a parrot, say that you are too quiet. What you hear stays the same. A change
  restarts that one program, so wait 15 seconds before you talk. A voice that is loud already gains less in the P25
  rooms, because there is a top to what P25 can carry.
- **DMR2NXDN has to be built again once** for this, if you use it: press Update on the Install card. It keeps running
  as before until then.
- **A prefix that is not in use is free.** While DMR2NXDN or DMR2P25 is off, its prefix (9 or 1) can be used by a DMR
  network; it is offered last. Turning the mode on takes the prefix back, moves that network to a free one and says so.
- The System tab has a P25 log with Copy, and the two services. Reset and Remove cover P25 as well.

DMR2YSF and the DMR networks are as they were.

## 0.17.2 (2026-12-28)

**Room for 120 favorites, your own NXDN ID and name, and a wrong warning gone.**

- **Favorites:** the list held 60 in all; it now holds 120 in all, over every network.
- **NXDN ID** (Edit tab, Hotspot settings card, shown while DMR2NXDN is on): type another ID, for example a second one for this gateway. Empty works as before: the ID is found by your call sign. If the list gives the typed number to someone else, the DMR2NXDN card says so.
- **NXDN name ending** (same place): an ending such as `2` makes this gateway `CALL-2` in a room's list of linked nodes, so two of your nodes can be told apart. Call sign and ending have room for 10 characters together. When you talk, people still see your call sign and NXDN ID.
- **Fixed: a false warning about another node.** Picking a new YSF or NXDN room restarts that mode's program on this Pi. After three such picks in 15 minutes the network said "Another hotspot or node may be using the same DMR ID and hotspot number". DMR2YSF and DMR2NXDN no longer say that; the other networks still do when it fits.
- **Fixed: a pick that got lost.** For 10 seconds after a handheld call to another network, DMRGateway lets nothing through to your pick's network, but the page still said "Keyed up". Connect, Start and Disconnect now wait those seconds out first.

## 0.17.1 (2026-12-28)

**The amber notices are gone from the Gateway tab.** The boxes of the signal path say it instead:

- A pick that has not started yet: "Press Start, or key up once" on the handheld's box, or "Change it to TG 9" when
  the handheld was last on another talkgroup.
- A handheld that is not on TG 9, and a lost signal, are marked there as before. What to do about a lost signal is
  on the DM-1701 card on the Edit tab.
- "Plug the DM-1701 into the Pi" and "Transmit is off" no longer show above the Gateway tab. The DM-1701 box says
  it there; the other tabs still have the line.

A line above the tabs stays for what only it can say: something is missing in the settings, a program has to be
installed or updated, DVSwitch is running again, or the Pi does not answer.

Gateway Mobile keeps its notices, because it has no signal path.

## 0.17.0 (2026-12-28)

**Credits.** A new card at the bottom of the Edit tab names everything the gateway uses and the people who made it:
RadioFoundry, the hotspot programs, the libraries and the font, the lists the page reads, and Claude AI.

- Each entry has its copyright line, a link to the source and a link to the license text. Where no license was found,
  the entry says so.
- It says which programs the gateway changes before it builds them.
- It starts hidden, like the other cards. Show opens it.

**Gateway tab:** the Favorites card has the full width. It shows about half a window of favorites, and scrolls.

**Last Heard tab:**

- The Last heard card has the full width. Its list scrolls inside the card, and the column names stay in view.
- The Networks card is gone; the System tab has one. When a network's list can't be read, a line above the list says so.
  With an empty list, that line also names the networks without one.
- The Through this gateway card is here now, below Last heard.
- The Copy button of the Networks card is gone with it. Copy all on the System tab still has the Last Heard states.

The phone app shows the same cards as before, with Credits added on Edit.

## 0.16.0 (2026-12-28)

**DMR2NXDN: NXDN rooms on your DMR handheld.** It is a card on the Edit tab below DMR2YSF, turned off until you
press Turn on, and it works the same way: search a room, save it as a favorite, then pick it on the Gateway tab.

- **Turning it on** gets the room list (about 230 KB) and the NXDN IDs (about 1.1 MB). Its two programs,
  NXDNGateway and DMR2NXDN, are built when you press Update on the Install card (about 150 KB of source); the
  programs that are there already are not built again. The Slow internet switch covers these downloads too.
- **It uses prefix 9.** Room 22022 is 9022022 on the handheld, and 9000000 leaves the room. A network of yours that
  had prefix 9 moves to a free one, and the page log says so. With no free prefix it keeps 9, and DMR2NXDN can't
  be turned on until a network is removed.
- **The rooms see your NXDN ID** when your call sign is in the public list. Without one they see the last five
  digits of your DMR ID. The card says which.
- **DMR2YSF and DMR2NXDN can both be on.** Connect leaves the room you are in and joins the other one.
- **The page says how the room is doing:** calling, linked, or not answering (told after about a minute; it
  is called again every 5 seconds).
- **A caller without a DMR ID** shows with the call sign or number the room sent, not with your own ID.
- **The System tab** has an NXDN log with Copy, and the two services. Reset and Remove cover NXDN as well.
- Four small changes are made to the source of the two programs before they are built: NXDNGateway writes in its
  log when a room is linked and when it stops answering, and tells the room when it stops; DMR2NXDN gives
  the room's number for an unknown caller, and is signed in again within seconds when it is restarted alone.

**DMR2YSF is as it was.** Its files, services and programs do not change with this version, so a linked room stays
linked while the page updates.

**The limit of 20 networks** no longer counts DMR2YSF and DMR2NXDN.

## 0.15.0 (2026-12-28)

**DMR2YSF: rooms can be linked now.** In 0.12.0 and 0.13.0 no room could be linked on a node: the card said
"Room 44444 is not loaded" and there was no audio.

- YSFGateway opens its room list for reading and writing. Its service may only read it, so it had no rooms
  at all ("Unable to load/parse JSON file" in the YSF log). The service now gets its own copy each time it
  starts. The programs are not built again.
- The page updates the two YSF services by itself, within about 15 seconds of its own update, unless a room is
  linked or a call is on. Then pick the room, or press Start.
- The DMR2YSF line on the DM-1701 card says so when the room list can't be read.

**The DM-1701 card has a Copy button** for everything on it.

**A line that drops is not blamed on your DMR ID.** When other networks drop within 15 seconds of each other, it
was the internet line, and "Another hotspot or node may be using the same DMR ID" does not show.

**Slow internet: Auto, On or Off,** a switch on the Install card.

- **On** is for a slow line, or one that drops:
  - It downloads only the files the build needs, in groups of 20. MMDVM-Host is about 0.4 MB instead of
    1.6 MB, because its list of user IDs is left out. The built programs are the same.
  - A dropped line is waited out (15 tries in a row without progress, up to a minute apart) and the
    download goes on where it was.
  - What has arrived is kept after a stop or a failure. Install, Update or Build again carries on from
    there; Reset clears it.
  - The Debian packages are all downloaded before the first one is installed. A package list less than a
    week old is used as it is, and refreshed when a package on it is gone. The limits of 20 minutes and one
    hour are 12 hours.
- **Auto,** the default, tests the line before the first download (62 KB from this project's page on
  GitHub). Under 30 KB a second it works as On, and so it does once a download breaks off. The card
  says what it measured. Nothing is tested when nothing has to be downloaded.
- **Off** is as before: each program whole, in one go.
- The switch can be pressed while an install runs and counts from the next download on.
- **This page log says how an install ended,** with the reason when it failed. Before, it only said that one
  had started, and the reason was gone once the next try wrote over that step's output.
- The page's own update (System tab) already carried on after a drop and has no switch.

## 0.14.0 (2026-12-28)

**The Radio tab is gone; its cards are on the Edit tab.** The tabs are Gateway, Last Heard, System and
Edit.

- **Edit is one column:** Hotspot settings, DM-1701, the networks with their favorites, Add a network,
  Copy from your node, User IDs and servers, Config files and Install.
- **Hotspot settings and DM-1701** have a **Show** / **Hide** button and say the main thing in their title
  bar: the frequency, color code, call sign and DMR ID, and whether the radio is there. Hotspot
  settings opens by itself while the call sign or the DMR ID is missing. It keeps its own Save.
- **Install** is the last card. While there is something to install or update it is the first one and
  opens by itself, and a new install opens the page on Edit.
- The messages that named the Radio tab name the Edit tab. The bar under the networks says **Favorites
  not saved yet**, so it is not taken for the hotspot's settings.
- Gateway Mobile gets these three cards on its Edit tab too. The app needs no update.

The Gateway tab:

- **Start, Disconnect and Transmit off are one row** of the Favorites card, equally wide, under the
  network, the number, Connect and Save. All three wait while the network list is open over them.
  Gateway Mobile has Disconnect and Transmit off in that row, and Connect behind the number.
- **The chain from Your handheld to the network** is at the bottom, below Favorites and Through this
  gateway. The yellow notes stay above the cards.
- Gateway Mobile on a small phone held sideways: the yellow note no longer covers the On the air now
  card.

Show and Hide:

- **Copy from your node** and **User IDs and servers** have the button too. Show or Hide is the last
  button of its card's title bar.
- **Every card with a Show / Hide button starts hidden,** the network cards included.
- Download and Update on the User IDs and servers card open it, so the progress is in view. Turning
  DMR2YSF on opens its card, and so does saving a talkgroup from the Gateway tab under its network.

## 0.13.0 (2026-12-28)

A network is picked from lists instead of typed.

- **Name** is a list of the networks in the DMR host file of Pi-Star: BrandMeister, TGIF, FreeDMR,
  FreeSTAR, ADN, AmComm, Ham United, QuadNet and DMR+ first, then the smaller networks, whose
  servers are grouped by name. The last choice, **Type my own**, takes any name. A second network of
  the same kind gets a number behind its name, which can be changed.
- **Server** lists only the servers of the picked network, and ends in **Type my own** too. A
  network with one server is filled in.
- **Password:** empty for BrandMeister and TGIF, which give you your own. For the others it is the
  one the host file has for that server, or `passw0rd`. A password you typed is never replaced.
- The host file (about 80 KB) is fetched by itself when a network's settings are opened, and the
  YSF room list when you press in **Find a room**. You can type meanwhile, and when a list does not
  come the card says why.
- **A new install starts with BrandMeister, TGIF (prefix 5) and DMR2YSF (prefix 7).** Nothing is on
  the air until your call sign, your DMR ID and a password are in. DMR2YSF is on there, so Install
  builds its two programs too; Turn off on its card leaves them out. A node that is set up already
  keeps its own list.
- Networks taken over from Node Controller fill the empty TGIF row, whatever their name is there.
- **Settings** of a network without a password puts the cursor in the password box.
- **The Gateway tab shows the network that is tuned** when you come back from Last Heard, or from any
  other tab. While you are on the Gateway tab, the list stays on the network you picked.
- A server that is in the host file twice is counted once.

## 0.12.0 (2026-12-28)

YSF (System Fusion) rooms on your DMR handheld, through DMR2YSF, the way WPSD and Pi-Star do it.

- **DMR2YSF** is a new card on the Edit tab, always there and off until you press **Turn on**.
  The list of YSF rooms (pistar.uk, about 1,800 rooms) then downloads by itself, and the Radio tab
  offers **Update**, which builds two more programs, YSFGateway and DMR2YSF. The programs
  that are there already stay as they are, and no more system packages are needed.
- **Find a room** searches the list by name, number or country; press a room to add it to the
  favorites. On the Gateway tab, pick DMR2YSF and a room, and Connect and Disconnect work as they do
  for a talkgroup. Only the rooms in your favorites and the one that is picked are loaded.
- **Prefix 7 is kept for YSF:** 7000052 on the handheld goes to room 00052, and 7000000 leaves the
  room. **Prefix 5 is kept for TGIF.** A network saved with one of them moves to a free prefix, and
  the page's log says so.
- The card shows the room it is linked to. A room that stops answering is called again every 2
  minutes.
- A caller whose call sign has no DMR ID shows with the call sign on this page. The handheld shows
  the room's number for that caller, not your own ID.
- A Pi with less than 900 MB of memory gives DMR2YSF only your own ID, since the whole list takes
  about 46 MB there. Callers then show the room's number on the handheld, and their call sign here.
- The YSF log is under Logs on the System tab and in Copy all; the two services are on the Services
  card; YSFGateway.ini and DMR2YSF.ini are in the config file editor. Turn off, Reset and
  uninstall take the services and their files away.
- Small fixes to the two programs while they are built: a room's number works without a talkgroup
  list, a disconnect always goes through, a call right after a change of room keeps its start, a
  room is told when this Pi leaves it, and DMR2YSF is signed in again after a restart.
- **Not yet tried on the air:** this was tested with the real programs and a stand-in room.

## 0.11.1 (2026-12-28)

A warning when the DM-1701 loses the handheld's signal in the middle of a call.

- **The Gateway tab says so**, under the signal path: when it happened, how many seconds
  of the call went out, and what to try. Before, only the radio log showed it, so a
  parrot that played back one second looked like a network that dropped.
- The most likely cause with a handheld in the same room is a signal that is too strong.
  RadioFoundry builds before December 26, 2026 stop hearing a strong signal about a
  second into the call, until the handheld unkeys. On the first node a 40 dB attenuator
  cured it, on TGIF and on Ham United.
- The warning goes away after the next call from the handheld that ends as it should, or
  after 15 minutes.
- The signal path marks the handheld in amber with "Signal lost", and **Last call** in the
  DM-1701 card says "signal lost" too.
- **Copy all** says after how many seconds the signal was lost.
- In Gateway Mobile, the line at the top of the screen says it, in fewer words.
- No new build of the hotspot programs is needed.

## 0.11.0 (2026-12-28)

A phone layout for Gateway Mobile, the new Android app (`dmrgate-android/`). In a web
browser nothing changes.

- When the app opens the page, the tabs are **Gateway**, **Last Heard** and **Edit**, along the
  bottom of the screen. Radio and System stay on the dashboard, in a web browser.
- **Gateway** shows On the air now and Favorites only. **Transmit off** is on the On the air now
  card. The favorites fill the rest of the screen and scroll in place. Save is left out (add
  favorites on the Edit tab), and so is Start: connect again to repeat the key-up.
- A line at the top says what is wrong, for example a network that is not signed in, since the
  signal path is not shown. On the Last Heard tab it names a network whose list can't be read.
- **Last Heard** shows the Last heard card, with its heading and Pause always in view.
- **Edit** has the same cards in the same order. The tabs make room while the keyboard is open.
- The phone's Back button closes an open box or file first, then goes to the Gateway tab, and
  asks once more before it leaves favorites that are not saved.

## 0.10.0 (2026-12-28)

A **User IDs and servers** card on the Edit tab: calls show who is talking, and a new
network's server can be picked from a list.

- **Download** gets two lists: the user IDs of radioid.net (about 17 MB, 320,000 IDs), with a
  progress bar, and the DMR host file of Pi-Star (pistar.uk, 80 KB). A download that stops
  goes on where it was.
- **Call signs and names instead of numbers.** The Gateway tab shows the call sign for each
  DMR ID, and for the call on the air also the name and place. The Last Heard tab fills in
  the names the networks leave out.
- **Servers to pick from.** The Server box of Add a network offers about 340 servers, and
  only the picked network's when the Name box holds one of BrandMeister, TGIF, FreeDMR,
  FreeSTAR, ADN, AmComm, Ham United, QuadNet or DMR+. Picking one fills in its port, its name
  if that is empty, and the network's shared password if the list has one. BrandMeister and
  TGIF always need your own password. XLX reflectors are left out.
- **Update daily** is on: once the lists are here, they are renewed once a day, at night between 2
  and 6 and only while nobody talks. A Pi that is off at night gets it later. **Only when I
  press** turns this off.
- **Remove** deletes both lists. The page shows DMR IDs as numbers again; your networks stay.
- An answer that is not the list is refused and the old list stays. If one list fails, the
  other is still renewed, and the card says why.
- The user IDs are kept sorted in `/var/lib/asl_dvs/dmrgate/radioid.txt` and read from the card,
  so they take no memory. The servers are in `DMR_Hosts.txt` in the same folder.

## 0.9.0 (2026-12-28)

One press tunes a talkgroup, Disconnect moved into the Favorites card, the card shows its
empty places, and an **Updates** card on the System tab.

- **Connect does the whole tune.** Pressing Connect, a favorite or a call on the Last Heard
  tab sends a disconnect (a call to TG 4000) to the network in use, switches this Pi to the
  new talkgroup, sends the new network a disconnect and keys up on the talkgroup. Start is
  no longer needed after a pick. It stays, to do the key-up again.
- The other networks used since the last disconnect, for example by keying up on them with
  the handheld, get a disconnect too, one after the other. Each of those takes about 10
  seconds longer, because the gateway holds its radio side on one network after a call.
- If the key-up can't be sent (transmit off, the network not signed in), the talkgroup is
  still picked and the message says what to do. If someone already talks on the new
  talkgroup, the page says that it is connected and sends nothing.
- **Disconnect is under the network list** in the Favorites card. It is off while that list
  is open, so a press next to the list does not disconnect.
- **The Favorites card shows its empty places** as blank rows of the same size, 10 for each
  network or as many as the Edit tab has. It is as tall as the Through this gateway card,
  and its list scrolls, with a scroll bar at the side.
- **Updates card**, between SD card and Power. It works like this page's card in Install
  Monitor, with Install Monitor's own functions: **Check GitHub**, **Update** (downloads the
  newest version into the library), and in the library **Install**, **Edit**, **Download**,
  **Delete** and **Lock** for each version, and **Upload a file**. Both tools use the same
  library, `/var/lib/asl_dvs/instmon/library/dmrgate`.
- **Install puts the old version back** if the new one does not start or stops again within
  15 seconds. The hotspot stays on the air, and the page reloads by itself afterwards.
- The Stable or Testing channel follows Install Monitor when it is on the Pi. Without it,
  the card has its own switch.

## 0.8.0 (2026-12-28)

A **Config files** card at the bottom of the Edit tab, a Save button under each list of
favorites, a Pause button on the Last heard card, Node Controller's colors in the
Favorites card, and a Disconnect that works during a call.

- **Edit the gateway's files from the page.** Press Show on the card, then Edit next to
  `DMRGateway.ini`, `MMDVM-Host.ini` or `dmrgate.json`. The file opens in a full window,
  as in SysMon's ASL-DVS tab, with Find, Save, Copy, Reload and Close.
- **Your changes last.** The gateway writes both `.ini` files again after each pick or
  save. Lines you change, add or remove are now kept and put back each time. A line of a
  network stays with that network. If you later change the same setting on the page, the
  page's value counts and your line ends; the page log says so.
- The card shows how many lines are changed by hand in each file, and **Undo my changes**
  puts the page's own lines back.
- **Saving restarts the hotspot** if the file changed, and asks first.
- **A mistake is not saved.** The message names the line and the editor goes to it.
  `dmrgate.json` is checked like the page's own forms. A file that changed after you
  opened it is not written over.
- Three things are refused, with the place to change them: a network's Name, adding or
  leaving out a network in `DMRGateway.ini`, and the radio's port, which the page finds by
  itself. Comments are not kept in the `.ini` files.
- The files show the hotspot passwords, so they open only when you are logged in.
- **Each list of favorites has its own Save button.** It does the same as the one in the
  bar: one press saves the favorites of all networks.
- **Pause and Resume on the Last heard card**, as in Last Heard. Pause holds the list
  still so you can read it or press a talkgroup, and counts the new calls beside the
  button. Resume shows the newest list at once. Switching between My talkgroups and
  Everything resumes too. The Networks card goes on updating while the list is held.
- **Favorites card: the colors are Node Controller's.** The talkgroup you selected is
  blue with a bar at its left edge. While someone is talking on it, the row is amber and
  its name is gold.
- **Disconnect works while someone is talking.** One press now does two things. This Pi
  stops playing the networks at once, and it stays silent after a restart too, even when
  the network goes on sending the talkgroup. Then the page sends the disconnect (a call to
  TG 4000) to the network by itself, also in the middle of a call. Before, it had to wait
  for silence and for a press of Start.
- The Pi plays again when you pick a talkgroup, or key up on one with the handheld.
- **Start sends the disconnect before the new talkgroup**, as Node Controller does before
  it tunes, so the old talkgroup is let go first.
- **Start no longer waits for a call on another talkgroup to end**, so a new pick gets you
  off a busy one. It still waits while somebody talks on the talkgroup you picked.
- A talkgroup that is set as static on the network's own website comes back when you use
  that network again. Take it off there.
- **Fixed: the Favorites card kept its old list** when the favorites or networks were
  changed in another window or on another device. Every open page now follows within a few
  seconds. Changes you have not saved yet are kept.
- The page log names the network that was saved.
- No new build of the hotspot programs is needed.

## 0.7.0 (2026-12-28)

Several networks on one server, such as TGIF and TGIF 2, work side by side.

- **Networks on the same server have the same prefix.** TGIF 2 gets TGIF's. New servers
  still take the next free prefix. Changing the prefix of one changes it for all on that
  server. Saved networks are matched at the first start: the one without a prefix
  decides, or else the first in the list.
- **They share one sign-in.** Each card used to sign in by itself with the same hotspot
  ID, so the server could drop one of them. Now the gateway signs in once per server,
  with the server name and password of the card in use. The other cards say whose
  sign-in they share.
- **All BrandMeister servers count as one network**, whichever address is used.
- Each card keeps its own name, password and favorites.
- **More than one BrandMeister network is taken over from Node Controller.** Before, only
  the first was. The list holds 20 networks on up to 10 different servers (was 10
  networks). Favorites stay at 60 in all.
- A direct call from the handheld to the server in use no longer restarts the networks to
  switch between two cards of that server.
- Last Heard reads a server's list once, for all its cards.
- In a network's Settings, the prefix follows the server as you type it.
- No new build of the hotspot programs is needed.

## 0.6.0 (2026-12-28)

A **Start** button on the Gateway tab, just above Disconnect.

- **Start keys up for you.** After a pick, press Start instead of keying up once on
  TG 9. The page sends the network about one second of silence under your DMR ID, on
  the talkgroup you picked. After Disconnect it sends the disconnect the same way.
- It goes from this page to DMRGateway on the Pi and out to the network, as if the
  hotspot had heard your handheld. The DM-1701 does not transmit for it.
- **It waits for the network to sign in**, up to 20 seconds, so it can be pressed right
  after a pick. If the handheld keyed up on another network since, the picked network
  is brought back first.
- **It sends nothing, and says why,** when no talkgroup is picked, transmit is off,
  someone is talking, the network is not signed in, or the pick changed meanwhile.
- Keying up on TG 9 by hand works as before. The messages name both ways.
- The handheld still has to be on TG 9 to hear the calls.
- Start is a block of its own. Picking and Disconnect do not depend on it.
- No new build of the hotspot programs is needed.

## 0.5.0 (2026-12-28)

The Edit tab works like Node Controller's Edit page, in this page's own look.

- **Each network has its own card with its favorites under it.** BrandMeister's are
  under BrandMeister, TGIF's under TGIF, and so on. The one long list is gone.
- **You type right in the rows.** Each network shows ten rows, each with a name and a
  talkgroup number, in two columns. A full network gets a **10 more rows** button. A
  phone shows the filled rows and one empty one. The limit stays 60 favorites in all.
- **One Save and one Reload** for all the favorites. Rows that are not saved yet are
  amber, and a bar at the bottom of the screen says "Changes not saved yet". What you
  typed is kept while the page refreshes, when you open another tab, and when you save
  a network's settings. Reload asks before it drops changes.
- The arrow moves a row up and the red X clears it, as before, but only Save writes it.
- **Hide and Show** on each network, copied from Node Controller. A network that is
  turned off starts hidden.
- **Settings** opens the network's server, password, prefix and on/off inside its own
  card. Its **Save network** button restarts the hotspot; saving favorites does not.
- **The hotspot password is shown in plain text there**, the saved one too, as on Node
  Controller's Edit page. Anyone logged in to this page can read it. It is no longer a
  password box, so browsers do not offer to save or fill it. The logs and Copy all
  still hide it, and the login screen is as before.
- The top of each card shows the network's state, its prefix and how many favorites it
  has. A network with a prefix says how its numbers look on the handheld.
- Several numbers typed the handheld's way (5009050 for TGIF 9050) can be saved at once.
  Each is corrected, and the message names up to three of them.
- **The Install card on the Radio tab has Hide and Show.** It starts hidden once the
  hotspot programs are installed, and opens by itself for an install, an update or a
  failed step.
- **The Gateway tab lists the favorites of one network at a time:** the one chosen in
  the box above them. It opens on the network in use.
- **Save** on the Gateway tab puts the number in the next empty row of its network on
  the Edit tab, ready for a name.
- Saved favorites are kept.

A pick that does nothing now says why:

- **A clear warning when the handheld is not on TG 9.** A pick only works on TG 9.
  When the handheld keys up on another talkgroup after a pick, the Gateway tab says
  so in amber, names the talkgroup the handheld used, and asks to change it to TG 9.
  Before, this was one line of small grey text. The signal path marks the handheld
  the same way and shows the number that is on the handheld.
- The warning also covers a pick of the same talkgroup the handheld calls directly.
  With TGIF 9050 picked, its calls come out on TG 9, so a handheld left on TG 5009050
  may stay silent.
- Right after a pick, the page says which talkgroup the handheld was last on, when
  that was not TG 9.
- **The handheld's number for a talkgroup is understood.** 5009050 typed for TGIF is
  picked or saved as 9050, and the page says so. This is only done for a network with
  that prefix: on BrandMeister the number stays as typed, and private calls are never
  changed. Favorites that are already saved are left as they are.
- A number that looks like one with a digit missing, such as 509050 on TGIF, is still
  picked as typed, with a note that 9050 may be the one you want.
- **Last Heard messages in plain words.** A site that does not answer was logged as
  `_ssl.c:975: The handshake operation timed out`. It now reads "Last Heard:
  BrandMeister: No answer from the feed address", so it is not taken for the hotspot's
  own sign-in.
- **Copy all** says which talkgroup the handheld last keyed up on.

No new build of the hotspot programs is needed.

## 0.4.4 (2026-12-28)

- The function that sets up a network's Last Heard list, shared with Last Heard,
  now leaves the time zone empty itself, except for Ham United (Last Heard 0.84.1).
  Nothing changes on the page: the Gateway already emptied it.

## 0.4.3 (2026-12-28)

One missing server name no longer drops every network.

- **DMRGateway looks up server names in the background.** The original program
  looks each name up once at the start and quits when one is not found, so every
  network dropped and signed in again, over and over. The build now changes this:
  the other networks stay signed in, and the missing name is tried again every 10
  seconds. When it is found, that network signs in without a restart.
- A slow name lookup no longer holds up the other networks. In a test with a
  lookup that took 8 seconds, the other network was signed in after half a second
  and its calls passed as usual.
- **Update** on the Radio tab. This fix needs a new build of DMRGateway on the Pi.
  When the installed one is older, the page says so, and **Update** builds only
  that program. The hotspot keeps running until the new build is ready, and then
  restarts. A stopped or failed update leaves the installed programs as they were.
  The Install card is at the top of the Radio tab while an update waits.
- The message for a name that is not found says what happens to the other networks,
  for the old build and for the new one.
- The signal path on the Gateway tab says "quiet" only for a network that is signed
  in.

## 0.4.2 (2026-12-28)

Fixes from an outside audit of 0.4.1 and from reading the whole tool again.

**The network in use**

- **A private call no longer switches the networks.** Private calls pass on the
  network without a prefix whether it is quiet or not. In 0.4.1 a private call to
  the parrot could restart the network program and cut off the answer.
- **A restart waits for a call it would cut off.** When the rules have to change,
  the page looks again just before the restart. It waits while the handheld talks,
  during a private call, and while the network in use is on the air. A call from
  the network that is about to go quiet does not hold it up.
- **A pick is never overwritten.** A talkgroup picked on the page while the radio's
  log was being read could be undone by an older key-up.
- **When the network in use is removed or turned off,** the picked network takes
  over. Before, all networks came through again.
- Restarting one hotspot program writes only that program's settings file. Before,
  a restart of the radio program could save new network rules without the network
  program reading them.

**Other fixes**

- With no hotspot log lines yet, the page searched the system log three times
  every 2 seconds. It now does the full search once and then only looks for new
  lines.
- The passwords are hidden in **This page's log** too, not only in the other two.
- Lines that are not plain text show in the logs instead of being left out.
- The built program is copied into place only if it is the file the build user
  made, never through a link.
- The SD card test works on a card smaller than 4 MB, and says so when the card's
  size is not known. Before, it could report "Read 0 MB with no errors".
- A settings file with an impossible number in it no longer stops the page from
  starting.

- When a server's name is not found, the page now says that the other networks
  cannot stay signed in either: DMRGateway stops when one name is missing, and
  tries again every 10 seconds.

**Audit findings that were not faults.** The audited copy was cut short: the file
in the repository is complete and has `_systemctl`, the rest of the page and the
command line. A double quote in a hotspot password is fine, because DMRGateway
removes only the outer quotes; a test signs in to a network with such a password
through the real program. **Log out** ends every session on purpose, in all the
tools.

## 0.4.1 (2026-12-27)

The first run on a real radio showed two problems. Both are looked at here.

- **One network at a time on the radio.** With two or more networks on, the radio
  now gets the calls of one: the one you picked, or the one you keyed up on last
  with the handheld. The others stay signed in and quiet. Before, BrandMeister
  went on sending TG 91 after a pick on TGIF, because BrandMeister keeps a
  hotspot on its last talkgroup. While it was busy, DMRGateway gave the slot to
  TG 91, so TGIF 9050 was not heard and a key-up on TG 9 did not reach TGIF.
  This was repeated in a test with the real DMRGateway, and the same test passes
  now.
- **Any other talkgroup still works from the handheld.** Key up on it and its
  network becomes the one in use after a few seconds, while the networks sign in
  again. Key up on TG 9 to go back to the pick. With no pick and nothing keyed
  yet, all networks come through as before. Private calls to you on the network
  without a prefix always come through.
- **The page says which network is in use**: in the signal path on the Gateway
  tab and in the DM-1701 card on the Radio tab.
- **A connection that keeps dropping is explained.** When a network loses its
  sign-in three times in 15 minutes, the page says that another hotspot or node
  may be using the same DMR ID and hotspot number.
- **Logs.** The Logs card on the System tab has the same terminal box as the
  install steps. The Reset output and the Networks card on the Last Heard tab
  have their own **Copy** button. **Copy all** takes the three logs, the state of
  each network and the pick in one go; the passwords are left out.
- An update brings the running gateway to the new rules by itself; nothing has to
  be built again.

## 0.4.0 (2026-12-27)

A Last Heard tab, and an Install card that shows each step the way 44helper does.

- **Last Heard tab:** who is talking on your DMR networks, newest first, with the time, call sign and name, talkgroup and length. A call in progress says Now.
  - **My talkgroups** shows your favorites and the talkgroup picked now. **Everything** shows the whole of each network that is on.
  - Press a talkgroup to connect to it; it asks first.
  - The calls come from the networks' own public lists, read the way Last Heard reads them: BrandMeister, TGIF, FreeDMR, FreeSTAR, QuadNet, AmComm, ADN and Ham United. The tab says so for a network with no public list. Last Heard itself is not needed.
  - The lists are read only while the tab is open, and for about 45 seconds after. Your call sign and passwords are not sent to those sites.
- **Install card** (Radio tab, first while the hotspot is not installed): every step has its own output box that fills while it runs and follows the end unless you scroll up.
  - **Progress bars** for the package downloads and installs, the download from GitHub, and the build ("file 31 of 85").
  - **Copy** takes a step's commands and output, to paste into a message. **Copy command** takes only the commands, ready to paste into a terminal on the Pi. The System tab's log has Copy too.
  - **Reset** is always there. It lists what it would remove and what it keeps, then asks. With a working install it says there is nothing to reset.
  - **Check again** looks for the radio once more.
  - When a build gives no output for 15 minutes, its bar says it may have stalled. **Stop** ends it.
- **Not tested yet on a Pi, with a radio, or on the real networks and their lists.**

## 0.3.0 (2026-12-27)

It works with Node Controller when that is on the same Pi. It still works alone: nothing here is needed to run it.

- **Node Controller's DMR networks are used.** When `/etc/asl_dvs/asl_dvs.conf` is on this Pi, its DMR networks are added to the Edit tab with their servers and passwords, and marked "from Node Controller". A change made in Node Controller is followed within half a minute. The file is only read, never changed.
  - A network that has talkgroups in Node Controller is on; the others are added turned off. Example addresses (`example.com`) are left out.
  - A network you set up here yourself keeps its own server and password. So does one whose server or password you change here. One you remove, or whose password you forget, does not come back by itself.
  - The list still holds 10 networks. The log names any that did not fit.
- **Copy talkgroups** (Edit tab, shown when Node Controller is there) adds its DMR and STFU talkgroups to the favorites. It also brings back networks you removed. Loading a file works as before.
- **DVSwitch is turned off when the hotspot starts.** Before, the install refused a Pi with DVSwitch. Now its services (Analog_Bridge, MMDVM_Bridge, md380-emu, STFU and the YSF, P25, NXDN and D-Star gateways) are stopped and no longer start at boot, so the node's digital modes stop. The Install card says so before you press Install. AllStarLink, M17, SVXLink and Zello are left alone.
  - Uninstalling DMR_1701_Gateway, or **Reset** after a failed install, turns back on what was on.
  - If something starts DVSwitch again, the page says so. The next start of the hotspot turns it off.
- **Other local ports:** MMDVM-Host and DMRGateway talk to each other on UDP 62051 and 62052 (they were 62031 and 62032, which MMDVM_Bridge uses). An installed hotspot moves to them at its next change.
- **Not tested yet on a Pi, with a radio, or on the real networks.** The whole install was run in a sealed Linux system with the real programs, a stand-in radio, stand-in DVSwitch services and Node Controller settings.

## 0.2.0 (2026-12-27)

More networks, favorites, and tuning from the page.

- **Gateway tab**, the one the page now opens on: who is talking and for how long, the way the call takes (handheld, DM-1701, this gateway, network), the favorites, and the last 20 calls through the gateway.
- **Tuning from the page.** Leave the handheld on TG 9, slot 2, and pick a favorite or type a talkgroup number: TG 9 now reaches it, and its calls come back on TG 9. Key up once so the network starts sending it; the page says so until you have. `9990#` picks a private call, such as the BrandMeister echo test.
- **Any other talkgroup keyed on the handheld goes straight through**, and the page shows it. The last one used is the one the network sends.
- **Disconnect** sends TG 9 to TG 4000, which drops the talkgroup on BrandMeister once you key up. **Transmit off** stops the program that runs the radio, and **Transmit on** starts it again. It also comes back when the Pi restarts.
- **Up to 10 DMR networks at once**, set on the new **Edit tab**: name, server, hotspot password, prefix, and on or off. BrandMeister and TGIF have their addresses filled in. One network takes the handheld's talkgroups as they are; each of the others has a prefix digit, so with prefix 5 the handheld's 5031665 is TG 31665 on that network. The BrandMeister card moved here from the Radio tab, and the settings of 0.1.0 are taken over.
- **Favorites:** up to 60, added, moved up and removed on the Edit tab. Four BrandMeister ones are there to start with.
- **Copy from your node.** Load the file that Node Talker's **Favorites file, Download** button gives. It adds the DMR and STFU favorites and the networks they need, with their passwords. A network that is already set keeps its own. The file is read once and not kept.
- **Changing the talkgroup takes about a quarter of a second.** It restarts only DMRGateway, which signs in to the networks again; the radio stays on. DMRGateway waits 10 seconds before its first sign-in, so the Install card now changes two lines of its source (`DMRNetwork.cpp`) before it builds it. **If 0.1.0 already built the programs, press Build again once.** Without it everything works, but each change takes about 10 seconds.
- Each network has its own sign-in state, and the System tab checks each one's server. Every network's password is kept out of the page and the logs.
- The favorites and networks are read and checked with Node Talker's own functions, copied exactly and held by the repository check.
- Not in this version: Last Heard.
- **Not tested yet on a Pi, with a radio, or on the real networks.** The real DMRGateway was run with the files this tool writes against two stand-in networks: picks, prefixes, private calls and their answers, and Disconnect's TG 4000.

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
