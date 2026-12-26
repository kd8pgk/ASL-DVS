# Pi-Piper TTS changelog

Current file: `piper_dashboard_v0_19_0_20261226.py`.

## 0.19.0 (2026-12-26)

**Kokoro reading voices, on a PC.** A more natural voice for listening to text files and proofreading them.

- **Six voices:** Heart (the usual pick), Bella, Michael and Fenrir (American), Emma and George (British). They are in the **Voice** list under "Kokoro, for reading", and work with **Stream** and **Run**.
- **Install** is a card on the Run tab, under **Install engine / voices**: a 329 MB download that carries on where it was after a dropped line, with the steps, the output, copy buttons and **Reset**, like the other install cards. It uses the parts Piper already has, so nothing else is installed; Piper has to be installed first.
- **For listening only.** Piper stays the radio voice. **Send to radio** is off while a Kokoro voice is picked, and the Talk tab keeps using the last Piper voice you picked. Piper itself has not changed.
- **Reads the way the file is laid out:** a short pause after a paragraph, a heading and each list item, and the Markdown marks (`#`, `*`, backticks) are not read out.
- **Length scale** sets the speed (0.5 to 2). The speaker and the Advanced settings are Piper's and are not used.
- It speaks about 3 to 4 times faster than real time on 4 processor threads and uses up to 800 MB of memory, given back by **Unload voice** or after 15 minutes without use.
- **Needs** a 64-bit PC with 4 GB of memory and 4 processor threads. The card is not shown on a Pi.
- Known: some words come out a little wrong ("coax" sounds like "Cokes"). Piper does the same.
- Credits lists Kokoro.

## 0.18.0 (2026-12-26)

**Transcripts tab.** Turns Node Recorder's recordings into text and a PDF. This is the work Node Recorder does today, moved to Pi-Piper; Node Recorder's own transcripts stay as they are for now.

- **Recordings on this computer, or on a Pi.** "This computer" lists what Node Recorder saved here or in Pibrary. **Add a Pi...** takes the address of another node and its Node Recorder password, lists its newest 30 recordings and fetches the one you pick. The listening is done on this computer. Only addresses on your own network (and 44.x) are used. The Pi's certificate is remembered and a changed one is refused. The password is not saved: log in again after Pi-Piper restarts. The fetched recording is removed once it has been read. Finished transcripts stay readable here with the Pi off, not logged in, or removed from the list.
- **Speech engine:** the best one installed, or one you pick (Whisper or Parakeet). Each transmission is a line with its time in the recording.
- **Who keyed up** is shown on each line, from Node Recorder's key-up log (its key-up tracking has to be on) and, on a PC, from the text log of the Learning tab. When the station changes a new line starts. Without either, the transcript says what to turn on.
- **The same filters as the Talk tab:** noise read as words, repeats, sound-alike call signs and Q codes, and hidden words.
- **Clean up with Claude** (optional, with your own Anthropic API key): fixes misheard words, adds punctuation and writes a short summary. Claude is told which station keyed up. Only the text is sent, never the audio. A word changed on a guess is marked `[?]`. The key is kept in a file only root can read; **Use Node Recorder's key** copies the one saved there. If Claude cannot be used, the plain text is kept and the reason is shown.
- **The PDF** goes to `pdf/Transcripts` on the Pibrary drive the recording is on, else on the drive chosen on Settings, else to `Transcripts` in the output folder. It never replaces a PDF that Pi-Piper did not make. It can hold the whole text or only the call signs heard.
- **Read, copy, download, make again, delete.** Deleting a transcript keeps the recording and the saved PDF.
- **Call signs heard:** one list from all the transcripts, with a download.
- **Make one after each new recording on this computer:** off at first. It takes recordings made after it was turned on, two minutes after they are finished.
- One recording at a time, with progress and **Stop**. A recording can be 6 hours at most. The text of the newest 1000 transcripts is kept.
- **MP3, Opus and FLAC** need ffmpeg. When it is missing, the tab offers an install card with the steps, output, copy buttons and **Reset**.
- The tab needs the same computer as the Talk tab's incoming text, so it is not shown on a Pi Zero 2 W. It works on a phone screen.
- The Talk tab's text log notes who keyed up on each line, for the Transcripts tab.
- Credits lists FFmpeg.

## 0.17.0 (2026-12-26)

**Live text without Node Talker.** The Talk tab needs Node Talker or Node Recorder now, not Node Talker only.

- **Incoming audio** comes from Node Talker when it runs, else from Node Recorder 0.25.0. When one stops and the other runs, Pi-Piper changes over by itself. With neither, the Talk tab says to start one of them; with an older Node Recorder it says to update it.
- **Who keyed up** comes from the same tool. Last Heard adds DMR callers and stations behind a hub, as before.
- **Send without Node Talker.** The message is made into a clip and played on the node picked under **Play on node** on the Settings tab, the way the Run tab plays a clip. With no node picked, it says so and puts the text back. The on-air limit of the Run tab applies.
- **It waits for a clear channel** when Node Recorder runs, as it does with Node Talker. With neither tool running it cannot tell, and sends at once.
- **Stop** ends a message that is playing (app_rpt's `cop 24`, which also ends any other announcement on that node).
- **Its own voice is not incoming text.** A clip Pi-Piper plays on the node comes back in the received audio. That part is cut out, does not flash as a signal, and is left out on the Learning tab. This also covers clips played from the Run tab.
- With Node Talker running, sending works as before.

## 0.16.0 (2026-12-26)

**Call sign beside the time stamp.** Each incoming line on the Talk tab shows who keyed up.

- **Linked AllStarLink node:** its call sign and node number, from Node Talker 0.17.21 and the node list on this computer. No internet is needed. AllStarLink names the node, not the person talking, so the node number is always shown.
- **EchoLink:** the station's call and number. **A radio on this node** shows as local radio.
- **A station behind a hub, and DMR, TGIF, STFU and SvxLink callers:** from Last Heard 0.84.0. These can fill in a few seconds later. DMR callers show their name when the network gives one.
- A line shows `-` when nobody could be identified. When two stations fit the same line about equally, none is shown.
- **A new caller starts a new line.** Pieces from two stations are no longer read as one.
- **The call sign helps the text.** When N8FAL keyed up, "8FAL" becomes N8FAL without a question mark, and a sound-alike guess that matches loses its question mark, also when the caller is known only afterwards.
- **Save text** writes the caller as `<N8FAL John>` before the text. The Learning tab reads both the old and the new files.
- **Show who keyed up** on the Talk tab turns it off. It is on at first and saved on the node. A line under the checkboxes says where the call signs come from and what is missing.
- Neither tool is required. With an older Node Talker or Last Heard, or with Last Heard stopped, Pi-Piper works as before and says what to update or start.
- While it transcribes, Pi-Piper asks Last Heard to keep watching what this node is connected to, page open or not. Pause transcribing stops that within a minute.
- Not yet: YSF, D-STAR, P25, NXDN, M17 and Zello callers.

## 0.15.0 (2026-12-26)

The install card from 0.14.0 now covers every install in Pi-Piper.

- **Piper engine (Run tab):** Install piper-tts opens the card with five steps: check, Python tools, Python folder, piper-tts, try it. A piper-tts that is already on the computer is still found and used.
- **Voices (Run tab):** Install starts the download at once and shows it in the card. A dropped line carries on where it was, and the file's checksum is checked at the end. Before, a drop threw the file away.
- **Learning tab models** (small.en, large-v3-turbo, medium.en) use the card too. The Whisper engine is installed with them when it is missing. The Learning tab still opens only on the PC itself.
- **The card opens where you pressed Install,** and opens again after a page reload while an install runs.
- **pip installs** (piper-tts and sherpa-onnx) try again up to three times when the line drops, keep the files that finished, and show the percentage where pip can report it.
- **Reset** (was Start over) clears a failed or stopped install. It asks first, deletes what that install downloaded, and sets every step back to Not run. The Piper folder is deleted only if Pi-Piper made it.
- An install whose last step, Try it, failed now shows Failed, not Installed, so it can be continued or reset.
- When a repeated install starts, the steps still to come show Not run.
- The voice list says why it did not download.
- The Run tab's old job log and Copy last 200 are gone: the card has both. Download log stays.
- Removed routes: `/api/install/engine`, `/api/install/voice` and `/api/learn/model`. The page uses `/api/speech/install` for all of them.

## 0.14.0 (2026-12-26)

An install card for the speech engines, and downloads that survive a slow or broken line. This is a release: installing Parakeet failed on a slow connection.

- **Settings, Speech engine: Install opens a card** with the install in steps, like 44helper's: check, tools, engine, model, try it. Each step shows Not run, Running, OK, Failed or Stopped, the time it took, its command with **Copy command**, and its live output with **Copy output**.
- **Install all** runs the steps in order and stops at the first that fails. **Continue** carries on from there. **Run** does one step. **Copy everything** gives the system, every command and all the output in one block.
- **The output is kept** in `speech/setup.json`, so it is still there after a page reload or a restart. **Details** shows it for an installed engine. **Start over** deletes an unfinished install.
- **A download carries on after a dropped connection.** It tries again by itself, waiting 2 to 60 s, and gives up only after 15 tries in a row that bring nothing. What was downloaded is kept, also after **Stop** or a restart. Before, a drop threw the file away and was reported as a wrong checksum. The checksum is still checked at the end.
- **The progress shows** the amount, the speed and the time left.
- **python3-venv is installed** when it is missing.
- When Parakeet cannot start, the message says why if it can: a missing processor instruction or not enough memory.
- The Learning tab's model downloads also try again after a drop.
- The card shows output only. It is not a terminal you can type in.

## 0.13.0 (2026-12-26)

Pi-Piper has its own Whisper, so live text no longer needs Node Recorder's. This is a release.

- **Settings, Speech engine: Install and Remove for Whisper base.en and tiny.en,** beside small.en and Parakeet. They are kept in `/srv/piper_dashboard/speech/whisper/`.
- **When Node Recorder's Whisper is on the computer, Pi-Piper copies it** (the engine and the model, the model checked against its SHA-1), so nothing is built or downloaded. Node Recorder's files are left as they are. Until Install is pressed Pi-Piper uses Node Recorder's copy, as before.
- **When it is not,** Pi-Piper builds whisper.cpp 1.9.6 (the version Node Recorder uses, its commit checked) once on this computer, with a progress bar, and downloads the model. If build-essential, cmake or git is missing it installs them with apt, in a unit of its own because Pi-Piper's service cannot write to the system folders.
- **small.en and the Learning tab** use the same engine; installing small.en installs the engine too.
- **On a Pi 4** the card now shows base.en and tiny.en with their buttons (it was empty). A computer too small for live text only says so.
- Removing Pi-Piper's last Whisper model also removes the engine. Removing Parakeet no longer clears the whole speech folder.
- An install that is still running shows its progress again when Settings is opened.

## 0.12.0 (2026-12-26)

Two better speech engines for incoming text on a PC, and a Credits tab. This is a release.

- **Settings has a Speech engine card.** It installs and picks what turns incoming audio into text: Whisper base.en or tiny.en (as before, and still the default), **Whisper small.en**, or **Parakeet** (NVIDIA Parakeet TDT 0.6B v2). Nothing changes until **Use this engine** is pressed. The choice is kept in `/etc/asl_dvs/piper_speech.json`.
- **Parakeet** needs nothing from Node Recorder. **Install** makes its own Python environment (sherpa-onnx 2.0.4) and downloads the model (661 MB) at a fixed version, each file checked against its SHA-256, into `/srv/piper_dashboard/speech/`. It runs as a separate low-priority process, uses about 1 GB of memory, closes after 15 minutes without audio and restarts by itself if it stops. It is given the phonetic alphabet as a hint.
- **small.en** uses the whisper.cpp engine from Node Recorder's Setup tab and shares its download with the Learning tab.
- **Call sign lines are checked again** (with Parakeet, when small.en is installed; can be turned off): the line shows at once, and when small.en hears a call sign Parakeet missed, the line is corrected a few seconds later. If both heard a call sign and they differ, the second is added as a guess in ( ). Skipped when the text is more than 20 seconds late.
- **For** 64-bit Debian 12 and 13 systems (Debian, Armbian, MX Linux, Peppermint) with 4 GB of memory and 4 processor threads, Intel, AMD or ARM. A Raspberry Pi keeps base.en and tiny.en. The Learning tab still needs an Intel or AMD PC; it can use Parakeet for the careful listen.
- **Pi-Piper opens on the Talk tab** (it was Run). While the Piper engine is not installed yet it opens on Run, where the install button is.
- **Credits tab:** Claude AI, Piper and eSpeak NG, the Piper voices, Whisper, whisper.cpp, Parakeet, sherpa-onnx, ONNX Runtime and Readex Pro, each with its license.
- **Install** says so when the system was not started with systemd (MX Linux can start either way) instead of failing at the last step, and warns when root has no password, which Pi-Piper's sign-in needs.
- A model download that Hugging Face refuses for too many requests now says to try again in a few minutes.

## 0.11.0 (2026-12-26)

A **Learning** tab, on a PC only, that checks the incoming text against Node Recorder's recordings, and a filter for out-of-place words. This is a release.

- **PC only.** The tab shows on a 64-bit Intel or AMD computer. On a Pi (or any ARM board) it is hidden and its routes answer "Learning runs on a PC, not on a Pi." It is not for a phone or tablet either: a phone's browser does not get the tab.
- **On that PC itself only.** The tab opens at `http://127.0.0.1:8765/`; every other address is refused. The other tabs stay reachable over the network. Settings says where to find it.
- **Out-of-place words:** words nobody says on the air (`crotch`) show as `[?]` in incoming text. **Hide out-of-place words** on the Talk tab turns it off; the list is on Settings (`/etc/asl_dvs/piper_mask.json`). The Learning journal keeps what was really written.
- **It runs by itself.** With **Do this automatically** on (the default), Pi-Piper on that PC listens and keeps the text even with the page closed, picks up each finished Node Recorder recording from the last 14 days that has Pi-Piper text, compares it and tests the filters. It needs one of the larger speech models and waits, saying so, until it is downloaded. **Pause transcribing** still pauses it. The last 10 recordings are kept (2 GB at most), answered ones dropped first.
- **By hand:** pick one from Node Recorder on the same PC, or open a file (WAV, MP3, Opus, FLAC; 6 hours at most). The browser converts it. Node Recorder itself is not changed.
- **Text:** Pi-Piper on a PC now keeps a journal of incoming text (time, length, heard and final text, and why a line was dropped; no audio; 10 MB at most; only while Pi-Piper is listening). It can be turned off or deleted on the tab. Without a journal for that time, text saved with **Save text** on that PC is found and used; a file from elsewhere can be loaded.
- **Compare** lines the two up by their sound (up to 2 minutes apart), listens again with a careful setting and a larger model, and sorts the lines: maybe noise, maybe dropped by mistake, call sign differs, words differ, never shown, same.
- **You decide the doubtful ones:** Play, Noise, Pi-Piper is right, Careful listen is right, or Type it. Answers are kept for later tests.
- **Test filters** tries every Noise floor and Shortest talk setting on those lines, never trading real talk for noise, with a third of the lines kept aside as a check. It also tries a hiss check that is not in the live filter. Nothing changes until **Use the best settings** is pressed.
- **Learned sound-alikes:** a misheard phrase can be tied to a call sign (`net up fail` to `N8FAL`), and is then marked as a guess in incoming text. Kept in `/etc/asl_dvs/piper_alikes.json`.
- Larger speech models (small.en, medium.en, large-v3-turbo) can be downloaded for the careful listen, checked against their published checksums. The live text does not use them.
- Fixed: a refused voice upload could show a connection error instead of the reason.

## 0.10.7 (2026-12-26)

Incoming text knows the call sign formats. This is a release.

- **US calls follow the FCC formats:** K, N or W with 1 to 3 letters after the digit; two-letter prefixes AA-AL, KA-KZ, NA-NZ and WA-WZ with 1 or 2 letters; three letters only after a K or W pair, never starting with X. Endings QRA-QUZ and SOS are never issued. So `NE8FAL` or `KD8XYZ` is not taken for a real call.
- **Overseas calls follow the ITU formats** (one digit after the prefix) with only the prefixes in amateur use, from the AD1C country file. New: prefixes that end in a digit (`S51AB`, `E71AB`, `A61AB`), `C6AGU`, `3DA0AB` and Australia's four-letter calls (`VK3FABC`).
- **The line posts as heard first;** call signs, Q codes and guesses are put in right after, so matching never holds up the live text.
- **An impossible call is compared with known ones:** `AD8PGK` shows as `AD8PGK (KD8PGK?)` when exactly one call heard, or on the node's AllStarLink list, is one sound-alike letter away.
- **The DMR ID list DVSwitch keeps on the node** is used when it is there (`/var/lib/mmdvm/DMRIds.dat`, else `/var/lib/dvswitch/subscriber_ids.csv`): calls worldwide, read in the background, nothing is downloaded. It is so large that a match can be chance, so it only adds or supports a guess in ( ). A line under the boxes shows how many calls each list gave.
- **A spelled call that breaks the format is left as heard,** not cut short to one that fits.
- The repeat filter and the **Their call sign** box use the same formats, so `B2B` or `I2C` no longer counts as a call sign. Real calls that end like a unit or a time (`KD8AM`) now do.

## 0.10.6 (2026-12-26)

Call signs and Q codes in incoming text. This is a release.

- **Call signs are put back together.** Letters, phonetics, digits and sound-alike words that form a call sign are joined: `Kilo Delta Eight Papa Golf Kilo` becomes `KD8PGK`, `KB to XYZ` becomes `KB2XYZ`. Overseas forms count too (`G4ABC`, `DL1XYZ`, `2E0ABC`). A call sign always has a digit.
- **A guess never replaces the text.** It follows in parentheses: `an 8FAL (N8FAL?)`. Only what is certain is written straight in.
- **Q codes work the same way,** from the list on the Talk tab: `Q S L` becomes `QSL`; `cue are em` becomes `cue are em (QRM?)`.
- **Checked against known calls:** the node's AllStarLink list (`/var/lib/asterisk/astdb.txt`, read again only when it changes) and calls already heard since Pi-Piper started. A match counts as certain; without one, a joined sound-alike is a guess.
- A call with its first letters missing (`4ABC`) is guessed (`4ABC (G4ABC?)`) when exactly one call on the list ends that way.
- A call one sound-alike letter away from one heard twice or more shows both: `N8SAL (N8FAL?)`. The heard text is never replaced by it.
- **Words that sound like a call already heard** are marked: after `N8FAL` came through clearly once, `Net up fail` shows as `Net up fail (N8FAL?)`. Only a short phrase on its own (2 to 5 words, or what follows "this is" or "from") is compared, with the last 60 calls heard, and calls with fewer than four consonant sounds are left out. The line posts first and this guess is added after it.
- Point at a line to see what was heard before a change. The **Sound-alikes** box beside Net mode (on at first) turns all of this off; it is saved on the node.
- Ordinary words are left alone: a run made mostly of sound-alike words is never joined, nor are sizes, times and Q codes (`an 8 foot`, `5 W`, `3 AM`, `QSL`).

## 0.10.5 (2026-12-26)

Talk tab: a noise filter for incoming text, and the Phrases side bar. This is a release.

- **The help text and the Side bar size slider moved to the bottom** of the Phrases card.
- **The side bar size is saved on the node** (`piper_layout.json`, beside the phrases), so every browser and address shows the same size. Until it is first saved there, the size the browser remembers is used.
- **The phrase buttons fit without a scroll bar.** The page picks the largest text (18 down to 11 px) and one to three columns that fit the card. A scroll bar comes back only when they do not fit even at 11 px. On a phone the card shows at full height.
- **Call them** sits beside the call sign box, to make room.
- **Kerchunks are not transcribed.** The speech engine made words up from short noise. A **Shortest talk** slider (Off to 2 s, 0.6 s at first) sets how much sound a key-up under 2.5 s needs; a longer one needs 0.3 s. The rest of a long transmission is never dropped. What counts as sound follows the Noise floor slider, and is lower for a weak signal.
- **Skip repeated text** (on at first) drops, on blocks of 4 s or less: phrases the engine is known to make up from noise, "Thank you" and the like when it comes back within 10 minutes, and any text that comes three times in a row. Text with a call sign is always kept.
- **Skipped: 3 kerchunks, 1 repeat** shows beside the lag time, counted since Pi-Piper started; point at it to see the last one. Both settings are saved on the node (`piper_listen.json`).
- Next, only if noise still gets through: a check for steady hiss (tuned on real samples), then the speech engine's own confidence.

## 0.10.4 (2026-12-24)

Talk tab side bar. This is a release.

- **Q codes** dropdown: pick one and its letters are added to the message box, spaced so the voice spells them (`Q S L.`). It lists the amateur radio Q codes with a short meaning.
- **The QSO step and Start over buttons are gone.** To let their call sign fill from incoming text again, empty its box.
- **Clear message** button to the right of Stop on the Conversation card: it empties the message box and does nothing else.
- **Pause transcribing, Save text and Clear log** (was Clear) are now a row of full-size buttons under Send and Stop.
- The help text above and below the Flash and Net mode boxes is gone. A line still shows below them when something is wrong (for example the speech engine is missing).

## 0.10.3 (2026-12-24)

Incoming text can come sooner on short overs. This is a release: a new setting.

- **Faster text on short overs** (Settings, Engine and voices), off by default. The model reads at least 7.7 s of window instead of 15.4 s, which matters for overs under about 12 s. It may get more words wrong, so compare Lag Time and the text with it on and off.

## 0.10.2 (2026-12-24)

The Phrases side bar on the Talk tab can be resized.

- **One Side bar size slider**, from 40% to 100% of full size. Full is 40% of the page width, and the conversation takes the rest. The button text grows and shrinks with the bar. On a narrow screen (a phone) the columns stack and the slider is hidden.
- Above 75% the buttons are in two columns; at 75% and below, in a single stack.
- The size is remembered in the browser.
- **Pause transcribing** moved up beside the lag time, to the left of **Save text**.

## 0.10.1 (2026-12-24)

The Talk tab shows one conversation instead of an outgoing and an incoming card.

- **One field, in time order.** Incoming has a blue bar and IN, outgoing a yellow bar and OUT. An outgoing message waits at the bottom and takes its place and time when it goes on air (it was stamped when Send was pressed). Incoming text that is read late goes in at the time it was spoken, above a later reply.
- **Order below it:** Message, Send and Stop, Lag Time with Save text and Clear, the meter, the two sliders side by side, the check boxes, Pause transcribing. The Phrases side bar stays on the left, and below on a phone.
- **One Clear button** empties the conversation, except a message still waiting or on air. The Message box is not touched.
- The field follows new text only when it is at the bottom.
- The reading time of an incoming block moved to a tooltip on its time.
- Fixed: a message stopped while on air kept saying "on air" and could not be cleared. It now says "stopped".

## 0.10.0 (2026-12-24)

Installs show a progress bar and say when they stop moving. This is a release: how installs run changed.

- **Engine install:** pip's output as before, with the seconds elapsed, and after 120 s with nothing new "No data for N s. It may have stalled." (pip can be quiet while it downloads a large package). Nothing is stopped by the warning.
- **Voice download:** a percentage bar, and the stall warning after 20 s with no data.
- A timed-out install now also stops the programs it started.

## 0.9.29 (2026-12-24)

- **Download voices** card on the Run tab, under Install engine / voices: the model and settings file of every voice on the node, stored ones too.
- **Upload a voice** card: send a `.onnx` and its `.onnx.json` from your computer, with a progress bar. The file is written to the node as it arrives, not held in memory, up to 400 MB.

## 0.9.28 (2026-12-24)

- The Talk tab uses the full width of the window, in three columns: the quick buttons on the left, Outgoing in the middle and Incoming on the right.
- The quick buttons column runs the height of the page and scrolls when the phrases do not fit.
- On a narrow screen (a phone) the columns stack: Outgoing, the quick buttons, then Incoming.

## 0.9.27 (2026-12-24)

- The phrase buttons scroll inside their own small box, so the incoming text gets its room back.
- Their call sign is held once you press **Call them** or a QSO step that names them, so a new station heard cannot change it mid-contact. It follows the incoming text again after **Clear**, **Call CQ** or **Start over**.
- A message waits up to three minutes for a busy channel (it was thirty seconds). One that is not sent goes back into the message box if the box is empty.

## 0.9.26 (2026-12-24)

- Phrases are written on the Settings tab, ten of them in two columns, with your call sign, and saved on the node so every browser sees the same ones.
- On the Talk tab, buttons for your call sign, "CQ CQ CQ", "73" and "returning", then one for each phrase. A button only fills the message box.
- A **QSO** button walks through a contact, one message a press: call CQ, answer, return, thanks and 73, clear. Type their call sign on the Talk tab; your name and location are on Settings. **Start over** goes back to the first step.
- **QTH location** and **QTH grid** buttons, filled from your location and grid square on Settings.
- **Their call sign** fills from the last call sign in the incoming text, spoken as letters or phonetics; what you type stays until you empty the box or press **Start over**. **Call them** puts "*their call*, this is *your call*" in the message box.
- Starter phrases are filled in until you save your own; phrases already typed in this browser come first.

## 0.9.25 (2026-12-24)

- Transcribing keeps running on the node when you leave the Talk tab, hide the window or close the browser. It starts when the Talk tab is first opened.
- A **Pause transcribing** button under the Noise floor slider stops it and starts it again. Resume starts from now; what was said while paused is not transcribed.
- The node keeps the last 600 pieces of text.
- The save and listening messages moved to the bottom of the Incoming column.

## 0.9.24 (2026-12-24)

- The speech engine is loaded by its new name, `piper_tts`, with the old `piper` as a fallback, and installs stay below version 2.
- A voice download that grows past its listed size, or past 400 MB, is stopped.

## 0.9.23 (2026-12-24)

From an outside audit:

- A keyed transmission with no sound in it shows "(silence)" and is not given to the speech engine, which tends to invent text for it.
- An upload from someone not signed in is refused before the file is read.
- Uploaded text files are written whole or not at all.
- Removed the hidden Self-update card, which had nothing behind it.

## 0.9.22 (2026-12-24)

- **Flash on incoming signal**, on by default: when a signal starts, an amber border labelled INCOMING SIGNAL pulses three times and stays until the signal stops, and the browser tab's title shows SIGNAL. It works on the other Pi-Piper tabs once Talk has been opened.

## 0.9.21 (2026-12-24)

- **Lag Time** beside Save text: how far the incoming text is behind the audio. It counts up while a block is being read, then holds the last block's figure.

## 0.9.20 (2026-12-24)

- **Save text** beside Clear incoming puts both sides in one text file in time order, marked IN and OUT. It downloads to the computer and is saved in the Pibrary drive's `books/Talk` folder (on the node when no drive is chosen).

## 0.9.19 (2026-12-24)

- The **Run**, **Talk** and **Settings** tabs stay on screen while the page scrolls.
- The **Clear** buttons are below the scrolling text.
- Fixed: the sliders still started at 15% and 400; they now start at 3% and 750.
- The **Net mode** box sits beside its label.

## 0.9.18 (2026-12-24)

- **Preload voice at start now takes effect.** It was loaded, then the Run and Talk tabs chose the first voice in the list and swapped it out. The preload voice is now the one selected, and saving it loads it at once.
- **Net mode** check box under Incoming: Node Talker holds up to an hour of audio waiting to be read (needs Node Talker 0.17.18), each over is its own paragraph with its time in bold, and pieces of one over are joined.
- **Voice storage.** On Run, Install engine / voices, **Move other voices to storage** puts every voice except the preload voice in `voices/storage`. **Bring back** returns one.

## 0.9.17 (2026-12-24)

- The incoming-audio sliders start at **Split level 3%** and **Noise floor 750**. A browser that has moved them keeps its own positions.
- **Repeated phrases are cut.** The speech engine can loop on noise; a phrase repeated three or more times is shown once, and a block that is nothing but a loop says "(unclear audio)".

## 0.9.16 (2026-12-23)

- **Talk tab balanced.** Outgoing and Incoming text start at the same line at the top and scroll down to the same bottom line. The listening note moved below the incoming text.
- **Incoming text arrives word by word** in large type, then settles into a normal block a few seconds later.
- **Speech model choice** on Settings, Engine and voices. **base.en** is now used by default even when tiny.en is installed; tiny.en made too many mistakes.

## 0.9.15 (2026-12-23)

- **Incoming text catches up.** Each run of the speech engine costs about the same for 2 seconds of speech as for 25, so reading one small piece at a time could fall minutes behind. Everything waiting is now read in one run, up to 28 seconds.
- Each block shows how long it took to read, and how far behind it is when that is 15 seconds or more.

## 0.9.14 (2026-12-23)

- **Phrases** moved to the Outgoing column, under Send, next to the message box they fill.
- **Level bar for incoming audio**, for operators who cannot hear it: the sound now, the recent peak, the pause point, and SIGNAL or QUIET in words. It works without the speech engine.
- Automatic checks no longer keep a sign-in alive.
- **Split level and Noise floor sliders** under Incoming set what counts as a pause: move right if long transmissions do not split, left if words get chopped. Takes effect on the next check, remembered by the browser. Needs Node Talker 0.17.17; an older one ignores it.

## 0.9.13 (2026-12-23)

- **Login focus.** The cursor goes to the password box whenever the login screen shows.
- **Talk tab in two columns:** Outgoing on the left, Incoming on the right, each filling the page with the newest message at the bottom. On a narrow screen they stack.
- **Phrases.** Five saved phrases under Incoming; **Add** puts one at the end of the message box, so several can be strung together. They are kept in this browser.
- **Only Send transmits.** Enter no longer sends; the message box takes several lines.
- **Clear** on both columns. Outgoing keeps lines still waiting or on air.

## 0.9.12 (2026-12-23)

- **Settings can be saved again when run as a service.** The service file made `/etc` read-only, so **Save settings** failed with "Read-only file system". `/etc/asl_dvs` is now writable. The service file is rewritten by `--install`, so update with that (or the Install Monitor), not by copying the file.

## 0.9.11 (2026-12-23)

- **Delay after key up.** A new list on the Run tab (None to 3 s, 0.5 s to start, remembered by the browser) puts silence on the air before the voice, for Send to radio and Talk.
- **Faster incoming text.** Transcription processes an audio window sized to the clip instead of 30 s, with simpler decoding and no retries. Pi-Piper and the page check for new audio every half second (was 2 s).

## 0.9.10 (2026-12-23)

- **Play on node says when nothing played.** If Asterisk answers "No such command" (app_rpt is not loaded), Pi-Piper now reports the failure. Before, it reported success, because Asterisk exits normally for an unknown command.

## 0.9.9 (2026-12-23)

- **Settings are picked from lists.** Preload voice: None or a downloaded voice. Node to play on: Off, Node Talker's 1921 (recommended), or a node from `rpt.conf`; a saved list of several stays as a choice. Folder Asterisk plays clips from (was "Sounds directory"): the recommended `/srv/piper_dashboard/radio`, `/var/lib/asterisk/sounds/pipertts`, or Custom. The two offered folders are made when you save with a node picked.
- The settings file keeps its format.

## 0.9.8 (2026-12-23)

- **Talk tab.** **Outgoing:** type a line and press Enter; it is spoken and sent to the radio with the Run tab's voice. Lines queue, and a line waits while the channel is busy. **Incoming:** each received transmission as text, after the other station unkeys, while the tab is open.
- Incoming needs a Pi 4 with 2 GB or more (or a laptop), Node Recorder's speech engine (whisper.cpp, tiny.en used first) and Node Talker 0.17.14. Otherwise the card says what is missing.

## 0.9.7 (2026-12-23)

- **Send to radio** (Run tab): makes the whole clip, then has Node Talker transmit it on node 1921. Cancel stops it. Needs Node Talker 0.17.13 or later running on this node; an older one answers "Update Node Talker". The clip is limited to -6 dB peak.
- Uses the shared `tool_ports` from `shared/confio.py` to find Node Talker.

## 0.9.6 (2026-12-15)

A download button for the whole log and a copy button for the last 200 lines on every log. This is a release: new route and page logic.

- **Job log (Setup):**
  - **Download log** saves the last job's whole log and the `piper_dashboard.service` journal. New route `GET /api/log/download` (login required).
  - **Copy last 200** copies the job log under a header line. The bar shows with the job log.
- The whole log is built by `log_collect` from `shared/confio.py` (new): newest 20 MB at most, a header line naming the tool, version, node and time, and a file name `tool-node-YYYYMMDD-HHMM.log`.
- Tests: `ci/test_log_collect.py` covers the shared `log_collect` (rotations oldest first, gzip copies, the journal, the in-memory fallback, the 20 MB cut); `ci/test_authed.py` downloads each tool's whole log after a login and checks it is refused without one.

## 0.9.5 (2026-12-11)

Files reorganized (phase 3). This is a release: what the tool writes at start changed.

- **Ports registry.** At start the tool writes its port, scheme (http or https), version and process number to `/run/asl_dvs/tools/piper_dashboard.json` (shared `tool_announce`, `shared/confio.py`; 0644, in a folder only root can write), so the other tools can link to it after its port is changed. Nothing reads it from an older version; a missing or stale entry (its process gone) is ignored.

## 0.9.4 (2026-12-10)

Settings and state files written safely. This is a release: how files are written changed.

- **Saving settings keeps what it does not know.** The settings file is now updated in place with the shared `ini_update` (`shared/confio.py`): the tool's own keys get their new values and any missing key is added at the end of its section, while comments, other sections and keys this version does not know are left as they were. A key that a newer version wrote is no longer dropped when an older version saves. A file that cannot be read as settings at all is still written fresh. A line break in a value is folded onto one line, so a value can never add a key or a section. Each of its sections (`server`, `paths`, `engine`, `catalog`, `radio`, `pibrary`) is updated this way.

## 0.9.3 (2026-12-05)

**Cancel a run.** The Stop button (it only worked for Stream) is now **Cancel** and also shows during **Run (save WAV)**. It calls the new `POST /api/cancel`, which sets a flag the run and the stream check between sentences: the run stops after the sentence being spoken, the half-written WAV is removed, the page says "Cancelled" and the progress state reads `cancelled`. A cancel with nothing running does nothing, and the flag is cleared at the start of every run, so it cannot cancel the next one. Loading a voice cannot be interrupted; the cancel takes effect right after it. This is a release: the page script and a route changed.

## 0.9.2 (2026-12-01)

Shared login, notify and launcher code. This is a release: these functions changed.

- **One password check path.** `verify_root_password` and `_read_shadow_hash` are now one-line wrappers around the shared `verify_password` and `read_shadow_hash` (`shared/confio.py`): PAM first when the `pam` module is installed, then `/etc/shadow` through the shared `CryptCheck`. A PAM error is now logged before the `/etc/shadow` check is tried (it was silent). A `pam` module that fails to load for another reason than not being installed is now logged and skipped instead of ending the check.
- **systemd notify** (`sd_notify`) is the shared `sd_notify`: a 2-second send timeout and a True/False answer.
- **Launcher** writes go through the shared `launcher_write`, the shared atomic write, as before; `launcher_remove` is the shared removal. The launcher text is unchanged.

## 0.9.1 (2026-12-01)

One shared password check. This is a release: the login's password check changed.

- **Two logins at once can no longer mix up their password checks.** `crypt(3)` hands back its answer in one buffer shared by the whole process, and the check held no lock around it (and loaded libcrypt again for every login), so two logins checked at the same moment could read each other's result: in a narrow race a right password could be refused, or a wrong one accepted. The check now runs under a lock and copies the answer before letting go.
- **Shared `CryptCheck`** (`shared/confio.py`): finds libcrypt once (`libcrypt.so.1`, `.so.2`, `.so`, the system's own name, then `libc.so.6`), refuses a locked or empty account hash (`!` or `*`) and a password with a NUL byte without calling `crypt(3)`, and logs once per hash type when libcrypt does not know the root password's hash (for example yescrypt `$y$` on an old libxcrypt) instead of refusing every login silently. `_crypt_verify` is now a one-line wrapper around it.

## 0.9.0 (2026-11-30)

License check card. This is a release: a new route and a new card.

- **License check card.** The Install engine / voices panel has a new **License check** card with a **Check licenses** button. Nothing runs until it is pressed. It is a rough check, not legal advice.
- **Engine.** Reads the installed `piper-tts` package data and the latest release on PyPI, and shows both when they differ (older Piper releases were MIT; current ones are GPL-3.0-or-later).
- **Installed voices.** For each installed voice it reads the dataset from the voice's `.onnx.json`, fetches the voice's `MODEL_CARD` from the voice catalog URL and looks for a license line. If the card has none, a small built-in dataset table is used and marked "verify". Each row is open, copyleft, restricted (non-commercial or research-only) or unknown, with a link to the voice's model folder.
- **Offline and limits.** If an online lookup fails, the rest of the check uses local and built-in data only and says so. At most 60 voices are checked; fetches are capped at 256 KB and 10 seconds. Results are cached for an hour in memory.
- **Route.** `GET /api/license` (login required; `?refresh=1` skips the cache).
- **Tests.** Embedded tests cover the verdicts, the card parser, the route with mocked lookups, and the offline fallback.

## 0.8.1 (2026-11-21)

The file starts with the `#!/usr/bin/env python3` line and the coding line, like the other tools. This is a release: instmon refuses a Python file that has no `#!` line, so the Update button, the GitHub check and Full Update could not download 0.8.0.

- **Shebang.** Added at the top of the file. Nothing else changes.

## 0.8.0 (2026-11-21)

Progress bar, legacy installs, and a longer log. This is a release: the Run card has a progress bar, the engine card can hide, and the installer reuses an existing Piper.

- **Progress bar.** The Run card shows how many sentences of the run are done. It counts sentences, so it is an estimate, and it fills completely when the run finishes. Run and Stream both report it (`/api/progress`).
- **Existing installs.** Before installing, the engine looks in the usual places (`/root/piper/venv`, `/home/*/piper/venv`, `/opt/piper/venv` and others) for a venv that already has `piper-tts`, and uses it instead of reinstalling. The same check runs at startup. An old `piper` command-line program alone is not enough, because this dashboard needs the Python package, so the engine card stays visible in that case.
- **Engine card.** The Engine card is hidden once the engine is installed or found in an existing install.
- **Terminal output.** The install log keeps 180 lines (was 60) and its box is three times as tall.
- **Tests.** The export test's expected size follows the run's output (the engine's streaming output, not the one-second fixture).

## 0.7.0 (2026-11-21)

Settings tab, and saving output to a Pibrary drive. This is a release: the page has a second tab, and generated WAV files can go to Pibrary.

- **Settings tab.** Bind address, port, GPU, preload voice, voice catalog URL, play on node (node numbers, sounds directory, longest clip, Asterisk command). Saving validates every field on the server and writes `/etc/asl_dvs/piper_dashboard.conf` atomically. Changes take effect on the next restart (Restart service to apply).
- **Play on node.** Turning it on (node numbers set while blank) asks for confirmation on the page and again on the server (409 until confirmed). Nothing transmits from the Settings tab.
- **Save output to Pibrary.** When the Pibrary service is running, the drive list is Pibrary's own library root and extra roots (read from `/etc/pibrary/pibrary.conf`, no Pibrary change). Generated WAV files go to `<drive>/audio/TTS`. If Pibrary is stopped, the drive is missing or not writable, the file goes to the local output folder and the Run page says why.
- **Config format.** Adds a `[pibrary] root` key. Other keys are unchanged.

## 0.6.0 (2026-11-21)

Installs like the rest of the suite, and self-update is removed. This is a release: the install layout, the config file and the unit changed.

- **Install layout.** The program is `/usr/local/lib/piper_dashboard/piper_dashboard.py`, linked from `/usr/local/bin/piper_dashboard.py`. The unit starts it through the shared launcher (`/usr/local/bin/asl_dvs_launch.py`, identical in every tool), as Node Monitor does. `--install` and `--uninstall` are the suite's commands; `--purge`, `--run-as`, `--destdir` and `--apply-staged`/`--rollback` are gone.
- **Config.** `/etc/asl_dvs/piper_dashboard.conf` (was `/etc/piper_dashboard.ini`). Default bind is `0.0.0.0` (the sign-in protects every page). Data stays in `/srv/piper_dashboard`, and the engine venv is `/srv/piper_dashboard/venv`.
- **Firewall.** `--install` opens the port with the suite's firewall helper; `--uninstall` closes it. Shared code from `shared/confio.py`.
- **Self-update removed.** The service runs as root, so an uploaded update would run as root. Updates come through instmon instead.
- **Launcher.** The unit uses the shared launcher text, so the test that checks it passes and the unit runs under the suite's launcher.

## 0.5.0 (2026-11-21)

Login, security headers and the root password check. This is a release: the service now runs as root (as Pibrary does) and every page and API route needs a sign-in, except the page itself and the status line.

- **Sign-in.** The root password, checked through PAM when the `pam` module is present and otherwise against `/etc/shadow` (crypt). Shared session and lockout code from `shared/confio.py` (standard tier: 12 h idle, cookie refreshed about hourly, 5 s doubling to 300 s lockout after 5 wrong tries).
- **Sign out ends every session.** A new session is the only way back in after a sign-out.
- **Password change ends sessions.** The session is tied to the root shadow hash.
- **Requests.** Every POST needs the `X-Requested-With: XMLHttpRequest` header (403 otherwise). The update route keeps its own token.
- **Headers.** `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` and a Content-Security-Policy on every reply.
- **Status line.** Without a sign-in `/api/status` returns only the version and engine state (the watchdog probe uses it).
- **Service user.** Defaults to root. `--run-as` still accepts another user, but a non-root user cannot read the shadow file, so sign-in will not work for it.

## 0.4.0 (2026-11-21)

First version in the repo: a web dashboard for a Piper TTS install (piper-tts pip package) on a node.

- **Voices.** Pick a voice and browse the Hugging Face voice catalog (md5 and size checked, `.part` files, atomic rename).
- **Text.** Run from a file or pasted text. Save a WAV, or stream raw PCM with a prebuffer and Stop.
- **Export.** 8 kHz ulaw, sln or 8 kHz WAV from a saved WAV.
- **Play on node.** Off by default. Needs `[radio] nodes` and `sounds_dir`; checks the node list, the 8 kHz file and the clip length.
- **Self-update.** Off by default. Needs `[update] enabled` and a token. An upload is checked, not run, and staged. A root step copies it into a new version.
- **Install.** `--install`, `--uninstall [--purge]`, `--destdir`, `--apply-staged`, `--rollback`, `--selftest`.
- **Root step is a snapshot.** The unit's root `ExecStartPre` runs `/opt/piper_dashboard/root/piper_dashboard.py`, a copy made by the installer. Updates change only `lib/` and `current`, which the service user cannot write.
- **Purge is exact.** The installer records the service user and whether it created it in `/etc/piper_dashboard.user`. Purge removes that user's venv, and the user itself only if the installer created it.
- **Validation.** A non-finite length, noise or W scale falls back to the default.
- **Restart.** A failed restart in the installer prints the status line and the journal hint instead of a traceback.
