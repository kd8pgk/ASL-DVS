# Last Heard changelog

Current file: `lastheard_v0_85_0_20261229.py`. Newest entries first.

## 0.85.0 (2026-12-29)

- **Active now shows a call at once.** It used to wait 2 seconds before it showed a live call, and to hold its order for 4 seconds
  after each move. The hold is 1 second now. While you touch or scroll the list, or move the mouse over it, it still keeps still
  for 4 seconds. A key-up shorter than 2 seconds shows while it is on the air and is then taken off the list.
- **More past calls.** On connect, BrandMeister and TGIF load the last 100 key-ups (was 10), and each network keeps 50 rows (was
  10). Both count for the whole network, before your favorites are picked out, so 10 often left nothing. Nodes that still have the
  old numbers move to the new ones once; numbers you changed stay.
- **Favorites are read for 15 more minutes after you leave the page.** This is for BrandMeister and TGIF, so fewer calls are missing
  when you come back. It also covers looking at another network's page. Not with **Low bandwidth** on.
- **A filter list.** Settings has a new **Filter** card, hidden until you press Show. Each line is a talkgroup number, or part of a
  talkgroup's name, and the network it is allowed from, for example 9050 on TGIF. Up to 50 lines, which you add and remove; Save
  keeps them.
  - While the filter is on, Overview and Active now show only what is on the list and read only its networks. The same number on
    another network does not get through. The **Active now** tick boxes are not used while it is on.
  - A **Filter** button on Active now turns it on and off. It is there once the list has a line.
  - The talkgroups on the list do not have to be favorites. On AllStar and the reflectors only your favorites are read, so a node
    or a room has to be one.
  - The Favorites page and each network's own page stay as they are.
- New route `/api/filter` (needs the log-in) for the button. The settings file has two new entries, `filter` and `feeds_set`.

## 0.84.1 (2026-12-28)

- **FreeSTAR, QuadNet, AmComm and ADN calls show at the right time.** Networks added from Node Controller were given Ham United's time zone (America/Chicago). On a dashboard with another clock, such as UTC, the calls landed hours in the future and were left out. These networks now start with no time zone, so Last Heard works out the site's clock by itself. Ham United keeps its zone.
- **Networks already on the node are corrected at the first start,** when they are still as Node Controller added them. FreeDMR and networks without a feed address lose the unused zone too.
- **A network you changed yourself keeps its time zone,** because Last Heard cannot tell whether you picked it. That includes adding a favorite to it. If its calls are missing, empty **Site time zone** on its card in Settings and press **Save**.

## 0.84.0 (2026-12-26)

- **Callers for Pi-Piper.** A new local route, `/api/local/callers`, tells Pi-Piper 0.16.0 who has been talking on what this node is connected to: the tuned talkgroup, and the stations behind a linked AllStarLink favorite. It answers only on this computer and only with the suite's local key.
- **Feeds run while Pi-Piper asks,** also with no Last Heard page open, and only for what is connected. They pause again 45 seconds after it stops asking.
- **AllStarLink stats are read only for a linked favorite that keyed up in the last 10 minutes,** every 5 seconds (less often with Low bandwidth on). A quiet channel loads nothing.
- Without Pi-Piper nothing changes.

## 0.83.2 (2026-12-25)

Favorites, Active now, and every network and reflector page use a two-row layout.

Favorites (two rows instead of three):

- **The talkgroup, room or node number is at the right edge**, across both rows. Tapping it still tunes it.
- **The caller and the time follow the mode and network** on the second row, without the word "last". They are white, and green while the favorite is on air.
- **Always two rows.** A long name is cut off with "...". When the second row is too long, the network is shortened, not the caller or the time.
- Longer node numbers show in full, with their check mark.
- **In the half-width column on a phone** the number stays on the first row, without the word TG or Node, so that the name, the caller and the time have room.
- On a wide screen the Overview column shows two favorites side by side only when each has at least 350 px (was 260).

Active now:

- **Row one:** time, network, caller, and the talkgroup, room or node number at the right edge. **Row two:** the full name, now on Overview too.
- **In the half-width column on a phone** the network moves to row two, before the name, and still opens its page when tapped. The time there is hours and minutes, and the number has no TG or Node in front.
- When a row is too narrow the network is shortened, then a long reflector name, not the caller.
- **Text size** in Settings goes from normal (the size of Favorites) to twice that. It stops growing where the time, the caller and the number no longer fit on one row. Large text on a wide screen is smaller than before.

Network and reflector pages (the two rows of Active now instead of a table):

- **Row one:** time, network, caller, and the talkgroup, room, reflector or node number at the right edge.
- **Row two:** the full name, then what the other table columns had: on air or how long, the operator's name, the location or address, and via. A phone used to hide the names and via.
- A call on the air has the green bar at the left, as in Active now.
- **Text size** on a network's card (70 to 150%) still sizes its page. It stops growing where the time, the caller and the number no longer fit on one row.

**The number is easier to tap.** A tap up to 12% of the box's width or height outside it also tunes, on every list that has one. The box looks the same. A tap on the caller, the network, the time or another row never tunes, and the press and the release have to be on the same number.

## 0.83.1 (2026-12-24)

- **The Favorites column on Overview shows only the last 5 minutes** (was the last hour). A favorite on air now is always listed. The Favorites page still lists them all.
- **M17, YSF, P25, NXDN, D-STAR and FCS favorites no longer stay "on air" for good.** When a reflector's dashboard kept showing a station as transmitting, its row stayed green and its time kept counting up. After 5 minutes it now counts as heard, not on air.

## 0.83.0 (2026-12-23)

- **Follow Node Controller.** A new **Follow Node Controller** box on Settings, All networks card, off by default. When it is on, Last Heard opens the page that matches the tab Node Controller is on:
  - D-STAR, YSF, P25, NXDN, M17 and FCS open their mode page, and XLX opens D-STAR.
  - STFU opens STFU (BrandMeister). AllStar and EchoLink open AllStar Favorites. Phone opens the Favorites page.
  - On DMR it waits until a network is picked (or a talkgroup tuned) in Node Controller, then opens that network's page.
  - Overview, Settings and any other tab leave Last Heard where it is.
- A tune clicked on Overview, Active now or Favorites also opens that network's page while the box is on.
- Last Heard moves only when Node Controller's tab changes, so you can still visit other pages in between. It never leaves Last Heard's Settings tab. Node Controller is asked every 2 seconds, on the node itself, only while the box is on and a page is open.
- With the box off, Last Heard works as before.
- **The login screen puts the cursor in the password box** whenever it shows (first load, after Log out, or when a login runs out), so you can type the password at once.

## 0.82.0 (2026-12-23)

- **FDMR dashboards use a fraction of the bandwidth.** FreeSTAR (System-X), QuadNet and the other FDMR-Monitor networks were read from the dashboard's main page, which the server sends again every second or so: about 90 to 125 kbps for each network, all the time. Last Heard now asks for the dashboard's log instead, one short line when a station keys up and one when it lets go, about 3 kbps on a busy network. Live key-ups and their length are shown as before. One over that a server passes to many systems is one row, and two overs in a row from the same station are two rows.
- **More DMR networks from Node Controller's list are read:**
  - **FreeDMR** reads the FreeDMR global last-heard page (the newest 25 calls, at most every 15 seconds).
  - **ADN** reads the ADN server's own log stream, compressed.
  - **AmComm** reads its FDMR dashboard on the server named in the list.
  - QRM, DVSPh-M, DMR SE, New England DMR and AmateurWire still need a feed address: their dashboards could not be reached or read from the build session.
- **Ham United servers** from Node Controller (for example "Ham United 1 (Day)") now go to the Ham United network. They also made a second, empty Ham United card, which is removed.
- **BrandMeister servers in the DMR list** (for example "BM Canada") are DMR networks, so their talkgroups are offered as favorites. They were taken for STFU and got none.
- A dashboard table whose caller column is headed "Subscriber" is read, a duration like "8.2s" is understood, and a talkgroup cell that carries its name after the number gives the name.
- A page read as a whole table is fetched at most every 15 seconds (was 5).

## 0.81.0 (2026-12-22)

Fixes from an outside code review. This is a release: behaviour changes.

- **A damaged settings file is kept.** Last Heard started with its defaults and could then write them over the damaged file. It now moves that file aside as `....damaged-<date>` next to the settings and says so in the log.
- **"Not answering" on Active now.** A network or reflector mode that has not answered for a minute is named under the heading with the time it stopped, so old rows are not taken for current ones.
- **Editing while a save is running** no longer loses what you changed after pressing Save; the page says it is not saved yet.
- **Two saves at the same moment**, or a save during the update from Node Controller's favorites, can no longer undo each other. An update from the favorites that fails is tried again every minute (it waited for the next change).
- **The login page says when HTTPS could not start** and the password would go unencrypted. It was only in the log.
- **A tune with no answer gives up after 4 minutes** and the buttons work again.
- A timed feed whose answer has no list in it is shown as an error, not as live. A dashboard page that cannot be read to the end is noted in the log once.
- The login cookie is marked Secure behind an HTTPS proxy. Many pages closing at once start one timer, not one each.

## 0.80.0 (2026-12-22)

- **Active now holds still long enough to click.** Its rows move at most once every 4 seconds, and while you are pointing at, touching or scrolling the list they stay put until 4 seconds after you stop. That includes a list still coasting after a flick. Changes that do not move rows (a key-up ending, a tune) still show at once, except while a row is being pressed, so the click is not lost. Applies to the Active now column and its own page.

## 0.79.0 (2026-12-22)

- **Last Heard checks only what is on screen.** Each open page tells the node what it shows, and only those networks are checked: Overview every running network, Active now the networks whose modes it watches, Favorites the networks and reflectors with favorites, a network or reflector page just that one, and Settings whatever the page before it showed. With two pages open (a phone and a desktop) both are kept. With no page open, or the page hidden (phone locked, tab in the background), nothing is checked. A network pauses as soon as its page is left; a page that closes or reloads gives it 10 seconds first. A paused network says "Paused - not on screen" with a hollow dot.
- **Coming back** restarts the paused networks at once: BrandMeister and TGIF load their last key-ups again, AllStar reports the key-ups it missed, SvxLink fills in from its last-heard list and reflectors show their board. Key-ups made while paused can be missed.
- **"Pause what is not on screen"** on the All networks card, on by default. Untick it to check every running network all the time, as before. A page from an older version, which does not say what it shows, keeps everything running while it is open.
- The node notices a closed page within a few seconds (it took up to 30), and a closing page sends its last word on the way out.
- Checked against the live networks: no page open, nothing; Overview, everything; one network page, just that network; the page hidden, nothing; two pages on SvxLink and M17, just those two.

## 0.78.0 (2026-12-22)

- **Running sits in the header of every Settings card**, so it can be switched without opening the card: each network (AllStar, TGIF, Ham United, SvxLink, STFU and any added) and each reflector. A network or reflector that is not running is not checked at all: Last Heard makes no request for it until it is ticked again, and Node Controller's favorites never turn it back on.
- **Each mode's reflector group has its own Running** (YSF, D-STAR, P25, NXDN, M17, FCS): it starts or stops every reflector of that mode at once. It shows a dash when only some are running, and the group's count follows.
- Checked against the live networks: with every network and reflector unticked, Last Heard made no outside connection in a minute; with only SvxLink, YSF and M17 unticked, only those three stopped.

## 0.77.0 (2026-12-22)

- **Last Heard uses far less of the node's internet.** Measured with nine AllStar hubs and ten SvxLink talkgroups, the node downloaded about 96 kbps without a break, more than an AllStar audio link; it now downloads about 30 kbps. Every feed asks for compressed answers (AllStar's keyed list goes from 26 KB to under 5 KB, a hub record from 60 KB to about 10 KB), and SvxLink is checked every 5 seconds at most (it was every 2 or 3).
- **Low bandwidth switch** on the All networks card, for a node on a slow or metered line: AllStar and SvxLink every 15 seconds, timed feeds every 30, reflector dashboards every 60, each AllStar hub record every 3 minutes. About 11 kbps in the same test. Talkers show a little later and very short key-ups can be missed; BrandMeister and TGIF stay live. Off by default.
- **The page reaches a phone compressed**: about 50 KB instead of 114 KB when it opens, and the lists it loads at start and on every reconnect about 2 KB instead of 12 KB.

## 0.76.0 (2026-12-21)

- **Active now has no column width any more.** On Overview it takes half the width beside the favorites (all of it when no favorite column is shown); on its own page it takes the whole slot or screen.
- **Its text size is set in rows**, from everything on one line per transmission to about three lines' worth of text: the slider makes the text larger until each entry wraps onto up to that many lines (never above 40 px). A saved text size carries over (100 % and smaller is one row, 150 % is three).

## 0.75.0 (2026-12-21)

- **The Active now card is by mode, not by network.** Two groups, always in the same order: **VoIP** (AllStar Link, EchoLink, SvxLink) and **Digital Voice** (DMR, STFU, YSF, FCS, P25, NXDN, XLX, D-Star, M17). DMR is one switch for every DMR network (TGIF, Ham United, System-X, QuadNet and any added later); each reflector mode is one switch for all its reflectors. XLX is any D-STAR reflector named XLX..., D-Star the rest. EchoLink has its own switch apart from AllStar. A mode with no favorites is greyed with "(none)". A mode starts off only if every network in it was off before; the old per-network list is still written, so an older version reads the file.
- **Node Talker tunes when Node Controller is not running.** Before each tune Last Heard checks whether Node Controller is up; if it is, the tune goes there as before (its own error is shown, not passed on). If it is not and Node Talker is, the same tune goes to Node Talker (0.17.11 or later), whichever list the favorite came from; the message says so. FCS goes as a YSF tune of the room. A DMR tune uses the Node Talker DMR network with the same server address (or else the same name); with no match it says to add that network in Node Talker. The tick on the tuned favorite follows Node Talker's state while it is the one tuning. With neither running, the message says to start one.

## 0.74.0 (2026-12-21)

- **AllStar shows who is talking on your hubs.** A hub has no radio of its own, so AllStarLink almost never shows it keyed and Last Heard saw little but "key-ups between checks". It now reads AllStarLink's keyed list (every 5 seconds; the list itself refreshes about every 15 to 20 seconds): a node that is transmitting and is linked to one of your hubs shows with its callsign, its town and its node number, live until it unkeys, then with how long it talked. Each hub's own record is read once a minute for its links and its key-up count; key-ups the keyed list did not catch still show as "key-ups between checks".
- **EchoLink favorites are watched through AllStar.** Node Controller's `[ECHO]` favorites join the AllStar Favorites list (a node already set up gets them once). AllStar names an EchoLink node 3 and its six-digit number, so a talker shows on an EchoLink favorite when it is linked to that EchoLink node, or to one of your hubs the EchoLink node is linked to (ECR's EchoLink 927382 rides on hub 45192, for example). EchoLink nodes not linked to AllStar cannot be seen: EchoLink's own pages only say whether a station is on, never who is talking.
- **Clicking an EchoLink row tunes that favorite** (a Node Controller EchoLink connect). The callsign links to the talker's own AllStar page.
- **SvxLink: a talker who keys again right away no longer overlaps.** A new key-up closed the last row only when it was noticed, so it could run past the start of the next one; it now ends where the next one starts. A talker missing from the dashboard for a single check (BUFFALO on the North America reflector does this) no longer splits one transmission into two rows.
- **AllStar's stats answer is given 30 seconds** (it was 15): a hub record that is not cached can take over 20 seconds.

## 0.73.0 (2026-12-21)

- **FCS rooms are watched.** Node Controller's `[FCS]` favorites (FCS002-90 America-Link, FCS001-05 Great-Britain and so on) are read once and give one network per FCS server, shown together on an FCS page like the other reflectors. Each server's activity page (`_monitor.html`, or under `/ycs/` as on FCS004) is read every 8 seconds: who is on air now and the last heard list, for your rooms only.
- **A node already set up gets its FCS favorites too**, filled once from Node Controller without touching the other modes.
- **Clicking an FCS favorite tunes it as Node Controller does**: a YSF tune of the six-digit room (900290 for FCS002-90).

## 0.72.0 (2026-12-21)

- **P25 and NXDN: the "Modern" reflector dashboard reads** (dvswitch.org's NXDN and P25 North America pages, for example). It builds its tables in the browser, so Last Heard showed nothing; it now reads the dashboard's own `api.php` answer: who is talking now, and the last heard list (UTC).
- **P25 and NXDN: URF and XLX dashboards read with their times** (urf097, for example). They were read as a YSF table, which did not understand their dates, so no call showed.
- **The new JSON host files are read.** P25Gateway and NXDNGateway now keep `P25Hosts.json` / `NXDNHosts.json`; Last Heard reads them next to the old `.txt` files, and a dashboard address in them is used for a favorite without a link.
- **A dashboard link that fails over https is also tried over http** (every reflector mode), for sites with a broken certificate or https.
- **YSF: XLX and URF dashboards read** (k2hzexlx's XLX749 and ysf.toads.site's XLX546, for example). YSF favorites now use the same reader as P25 and NXDN, so these pages show their calls instead of nothing.
- **System-X (FreeSTAR) and QuadNet DMR read live.** A tab made from Node Controller's servers for these networks was a generic feed with no address, so it showed nothing. Both run FreeDMR servers with an FDMR-Monitor dashboard: System-X reads `dmr.freestar.network/dashboard`, QuadNet the dashboard on its own server (`quadnet2.ddns.net/dashboard/` for QuadNet Ohio). A tab already made this way is set up once; a tab you gave an address yourself is left alone.

## 0.71.0 (2026-12-21)

- **D-STAR REF reflectors read.** The dstargateway.org REF dashboards (DPLUS) list their last heard as Callsign, User Message, Last TX on and Time, which Last Heard did not recognise ("no last heard table on the dashboard"). That table is now read: the call, the module it was heard on and its time (UTC).
- **A REF link that fails falls back.** When the favorite's https address does not answer (REF001 resets the connection, REF030's certificate has expired) the plain http dashboard is tried, then the reflector's page on D-StarUsers.org.
- **Repeater favorites (K8WGR B) read from D-StarUsers.org.** A favorite whose link is a D-StarUsers repeater page lost the link, because Last Heard dropped any field with an `=` in it. Links keep it now, and the page's "Stations heard" list is read (call, module, time in UTC). `www.dstarusers.org` and `dstarusers.org` are taken as the same site, and the site is read at most every 2 minutes per favorite, also after a failure.
- An XLX reflector with no link in its favorite still needs its dashboard address added on its card.

## 0.70.0 (2026-12-21)

- **TGIF and Ham United start with favorites.** Tables show favorites only, so a node with no Node Controller favorites for them showed two empty tables. Once, after the fill from Node Controller, a TGIF with no favorites gets **31665 TGIF The Mothership** and a Ham United with none gets **1 HU-DMR Main**, **3100 USA** and **91 Worldwide** (the networks' own names for them), tuned on Node Controller's server for that network when it has one. Your favorites always come first; favorites you remove do not come back. Reset to defaults gives them again.
- **TGIF: no "Unknown" names.** An operator with no name showed the word Unknown; the name is now left blank, as on Ham United.

## 0.69.0 (2026-12-21)

- **Ham United: a short key-up no longer shows as an hours-long call.** When a TX and its RX fall in the same second, the site lists the RX first, and Last Heard paired that RX with the same station's previous TX (an hour or more earlier), showing calls of 3599 s and more while the real key-up waited unpaired. A TX now comes before an RX of the same second, so each key-up pairs with its own end.

## 0.68.0 (2026-12-21)

- **One page per reflector mode.** The Networks menu lists YSF, D-STAR, P25, NXDN and M17 once each under **Reflectors** (with how many reflectors), with no submenus. Each opens one page that shows the calls of every reflector of that mode, with the Reflector column naming which one. The single-reflector pages are gone (an old link to one opens its mode's page). Active now and the Favorites page are unchanged. In Settings each reflector keeps its own card, grouped by mode.
- **Tables show favorites only.** A network's table shows only its own favorite talkgroups, nodes or reflectors. With no favorites its table stays empty and says to add some on its card. The Talkgroups line on a card now only shows what the network watches (its favorites); the **All** box is gone.
- **New "All networks" card.** **Check every (seconds)**, 3 by default, sets how often every feed that runs on a timer is checked (Ham United, SvxLink, AllStar, JSON and web page feeds, reflector dashboards). The longer gaps some feeds need are kept: Ham United and web page tables 5 s, reflector dashboards 10 s, AllStar 3 s per node. **Past key-ups loaded on connect** (BrandMeister and TGIF) and **Rows kept** moved to this card too. BrandMeister, TGIF and FDMR are live and do not use the timer.
- **Removed from the network cards:** View (show the network's web page), the web page address, **Part of the page**, the page reload time, **Only these callsigns**, and each card's own check time, past key-ups and rows kept. Reflector cards lose **More reflectors to watch**. Old values for these are dropped when the settings are read; favorites are kept. The page no longer allows any framed web page (`frame-src 'none'`).

## 0.67.0 (2026-12-21)

- **A tap tunes the favorite it shows.** The page now sends the favorite itself (network, mode, number, DMR network, module) with its place in the list. If the list changed since the page was drawn (favorites edited and saved in another tab), the favorite is found by what it is, or the tap answers "That favorite is gone" instead of tuning whichever favorite now holds that place. Older pages that send only the place still work.
- **Settings opens faster with many reflector favorites.** The dashboard Last Heard finds for a favorite with no link (shown greyed in its link field) was worked out by reading and parsing the host file again for every favorite, each time Settings opened. Each host file is now read once per opening and the answers are kept for 10 minutes.
- **The Overview Favorites column shows only favorites heard in the last hour,** on the air first, with a count (shown / all) and a link to the rest on the Favorites page. With none heard it says so. The Favorites page still lists every favorite.

## 0.66.0 (2026-12-21)

- **No row of favorite boxes on network pages.** The row under the table is removed; a network page shows only its table (or its web page). Favorites are tuned from the Favorites column on Overview, the Favorites page, or a number in the table.

## 0.65.0 (2026-12-21)

- **The waterfall is gone; the scrolling list of favorites stays.** A network's page keeps its row of favorite boxes under the table, which scrolls sideways when there are many. A box glows while that favorite is on the air, is outlined while it is tuned, and tunes it when tapped. The waterfall picture, its Settings card (on/off, speed, direction, mode colours) and the Preview button are removed; the saved `wf` setting is dropped. With no waterfall, the Favorites column on Overview and the cards on the Favorites page show again (the column can still be hidden in Settings).
- **Reflectors are grouped by mode in Settings.** Each reflector keeps its own card, and the cards of one mode sit together in one group (YSF, D-STAR, P25, NXDN and M17 reflectors, in the same order as the Networks menu), with how many there are and how many are running, and a Show/Hide button for the whole group.

## 0.64.0 (2026-12-21)

- **Each network and reflector keeps its own favorites.** The Node Talker side of favorites is gone: no Node Controller / Node Talker buttons on the Favorites page, no Node Talker list in Settings, and every tune goes through Node Controller. Each network card in Settings has a Favorites list: rename a favorite, remove it (✕), add one with the **Add** row (number, module for M17, name, and for a reflector its last heard link or links), or **Import from Node Controller…** to tick favorites from Node Controller's list (those already there are greyed). Up to 200 per network. A favorite that tunes on the general Node Controller DMR list is marked as such and is only added if ticked. A reflector favorite with no link of its own still uses the dashboard found in the host files or the built-in list, which is shown greyed in its link field.
- **Filled once from Node Controller.** On the first start of this version the lists are filled from Node Controller's favorites by themselves (DMR by server, STFU, AllStar, SvxLink). Old **Last heard from** addresses are carried over as links. After that Last Heard never refills them; the Import button adds more.
- **Every reflector is its own network.** Each YSF, D-STAR, P25, NXDN and M17 reflector in Node Controller's favorites gets its own entry, page and favorites (its modules), named after the reflector. The shared YSF, D-STAR and M17 entries are removed when they had no favorites or typed reflectors of their own; any built-in reflector entry can now be removed. FCS reflectors are not imported, as Node Controller cannot tune them.
- **The Networks menu is grouped by mode.** Under **Reflectors**, YSF, D-STAR, P25, NXDN and M17 open into their reflectors (the one in use opens by itself).
- **TGIF, Ham United and M17 waterfalls.** A network's feed and waterfall follow its own favorites, and a favorite talkgroup always passes a network's talkgroup filter, so these columns now light on traffic like SvxLink and STFU.
- An Overview slot whose shared reflector entry was removed shows the first reflector of the same mode.
- Note on host files: `M17Hosts.json`, `YSFHosts` and the P25/NXDN host lists only hold reflector names, addresses and sometimes a dashboard address; they carry no last heard. Last Heard uses them only to find a reflector's dashboard.

## 0.63.0 (2026-12-21)

- **Long favorites lists are read in full.** Last Heard stopped reading a favorites file after 60 favorites, so on a long Node Controller list everything late in the file was dropped: the M17 section, and the per-network DMR sections. M17 then had nothing to watch with Node Controller selected, while a short Node Talker list worked. The limit is now 200 (also the highest tune number accepted).

## 0.62.0 (2026-12-21)

- **A favorite can have several dashboard addresses.** A YSF, D-STAR, P25, NXDN or M17 favorite may list more than one address (separated by spaces, commas or semicolons, or in the extra fields of its line). They are kept in order and tried one after another until a dashboard answers; the one that worked is tried first on the next check. An M17 line's host name is added after its dashboard addresses, and the node's host list and the built-in M17 list come last. Before, only the first address was used, so one dead address left the reflector with no calls.

## 0.61.0 (2026-12-21)

- **M17 favorites from Node Talker get their dashboards.** Node Talker's M17 lines carry no dashboard address, so the M17 page had a row per favorite but no calls ("No dashboard address"). A reflector with no address now falls back to a built-in list of known dashboards (M17-M17, M17-DMR, M17-LIM, M17-KCW, M17-NET, M17-DHN, M17-PNW, M17-177), and a host name in the line's address field is used as the dashboard. `M17Hosts.json` and a favorite's own address still come first. Checked live against the Kansas City Wide and OpenQuad dashboards.

## 0.60.0 (2026-12-21)

- **A network page with no favorites says so.** When the waterfall is on and the favorites list in use (Node Controller or Node Talker) has none for that network, the page shows a note under the table naming the list, instead of nothing. The note points to the other list on the Favorites page.

## 0.59.0 (2026-12-21)

- **Ham United shows who is on the air.** Ham United's feed now lists a call as a TX line and an RX line. They are joined into one row with its length, and a TX with no RX yet (up to 90 s old) shows as live. Before, every Ham United row was marked finished, so a favorite there could never light its waterfall column or the green bar, and each call showed twice.
- **Waterfall preview.** The Waterfall card in Settings has a **Preview for 10 s** button that fakes a key-up on every column, so the waterfall can be checked without traffic. Nothing is saved or sent.
- Note: a network's table only lists the talkgroups it is set to show (its Talkgroups list or favorites), so Ham United and TGIF can show only the table headers while none of the listed talkgroups is active. The waterfall likewise only moves while a favorite is on the air, and tapers away for 45 s afterwards.

## 0.58.0 (2026-12-21)

- **Text size slider on every network card in Settings.** Each network card has a Text size slider (70 to 150%, 100% by default) under its name. It sizes the text of that network's page (the calls table). Saved with the network and checked on the server (`fs`, 70 to 150).

## 0.57.0 (2026-12-20)

- **The waterfall always moves.** It no longer follows the system's "reduce motion" setting, which held the wave and the live trace still on machines that have it on (0.54.0 to 0.56.0). The wave and the scroll run whatever that setting says.
- **Narrower sidebands.** The sidebands are narrowed so that, at the widest point of the wave, they take about 65% of the column (the rest of the column stays empty on both sides).

## 0.56.0 (2026-12-20)

- **Mirrored sine-wave sidebands, no red carrier.** The two sidebands of each column now swell and pinch together as mirror images of one sine wave around a straight centre, in place of the whole trace swaying. The tapering over the countdown is kept. The red carrier is gone: the carrier is a lighter shade of the mode colour, still going out at 45 s. The Waterfall card text says so.

## 0.55.0 (2026-12-20)

- **The waterfall flows along a sine wave.** Each column's signal, sidebands and red carrier sway side to side along a travelling sine wave. It is at full swing while a favorite is live, and the swing tapers as the time since the last transmission counts down, reaching a straight carrier at 45 s when the carrier is killed. With "reduce motion" on the wave is held still.

## 0.54.0 (2026-12-20)

- **The favorites row sits just above the waterfall on network pages.** The row of `TG` boxes moved from under the title bar to the top of the waterfall, under the calls table. The boxes still tune, outline and scroll sideways with the waterfall.
- **The sidebands show when the system asks for less motion.** With "reduce motion" on, the waterfall drew only a faint tint and the carrier, so a live key-up looked like the carrier alone. It now draws the same picture, sidebands and all, filled in at once and held still instead of scrolling (and still tapering over 30 seconds after the key-up).

## 0.53.0 (2026-12-20)

- **Network pages have the waterfall.** On a network's page (not one that shows the network's web page) the page's own favorites, those whose network is that one, are listed in order in a row of `TG` boxes at the top, under the title bar; the calls table keeps its place under them, and the waterfall fills the rest of the page with one column per listed favorite only. The boxes and columns tune as on the Favorites page, the tuned favorite's box is outlined (and its waterfall column enclosed), and a network with no favorites shows no waterfall. With the waterfall off the page is as before. Other pages keep the 120 px strip with every favorite.
- **A long list scrolls sideways.** Each waterfall column is at least as wide as the widest `TG` box (the largest number), so a long favorites list, such as Node Controller's full one, no longer squeezes the columns thin: the waterfall and its markers scroll sideways, and on a network page the row of boxes at the top scrolls with it. A short list still fills the width in equal columns.
- Tests: the golden page record has the network page's favorites row and the sideways-scrolling strip.

## 0.52.0 (2026-12-20)

- **Favorites has a Node Controller / Node Talker switch.** On the Favorites page (Networks menu) two buttons, **Node Controller** and **Node Talker**, show that tool's favorites and send tunes to it. The choice is saved (`favs.source`). A tool whose favorites are not on the node is greyed; with no login the buttons only show the current choice. This replaces the **Favorites from** pull-down in Settings, which now only says where to change it. An old saved `auto` still resolves the way it did (Node Controller, else Node Talker) until a button is pressed. The favorites snapshot gains `files` (`nc`, `nt`).
- **Waterfall.** A decorative 120 px strip along the bottom of every page, drawn like the waterfall under a radio's panadapter: one equal-width column per favorite, in the chosen list's own order, marked along the bottom with its `TG 31665` / `Node 2560` / reflector box (the same label as on the Favorites page). Columns and boxes never move. While a favorite is on the air (the same signal as its green bar) a signal trace scrolls through its column: a red carrier line (red in every mode) with ragged voice sidebands in the mode's colour and a little background noise. When the key-up ends the sidebands taper in towards the carrier and fade over 30 seconds until only the red carrier is left, and the carrier goes out at 45 seconds; a new key-up at any point brings the carrier back and flares the sidebands. The sidebands take the colour of the mode's tab in Node Controller (AllStar, DMR, STFU, YSF, P25, NXDN, D-STAR, M17, EchoLink; SvxLink and Zello have no tab there and use grey-blue). Reduced-motion shows the same picture held still. It is not drawn while the page is hidden.
- **The carrier is a little fuzzy.** Its edges blend into the sidebands (the nearest few bins mix red into the sideband colour) and the red line outside the picture has a soft glow, so it no longer looks like a hard stripe.
- **The tuned favorite is outlined.** The column of the favorite the tool is tuned to is enclosed, box and all, in an outline in its mode colour (a glowing 2 px border), replacing the lit box.
- **The carrier blends further into the sidebands.** The red now mixes into the sideband colour over about six bins either side (a smooth falloff, not three), and its glow outside the picture is wider and softer.
- **The Favorites page is the waterfall.** With the waterfall on, the Favorite cards are gone from the Favorites page (its title bar with Node Controller, Node Talker and Pause stays) and the waterfall fills the page from under the title bar down to the `TG` boxes, so the favorites are tuned from the boxes and columns. On every other page the strip is still 120 px. With the waterfall off, or no favorites, the cards show as before.
- **No Favorites cards while the waterfall is on.** The Overview's Favorites column is hidden as well as the Favorites page cards. With the waterfall off both come back, and the Favorites page lists its cards in one column the full width of the slot.
- **The sidebands taper as they fade.** Right after a key-up the sidebands start to narrow towards the carrier, and over the following 30 seconds they both fade and pull in until only the carrier is left (it goes out at 45 seconds, as before). The carrier keeps its fuzz the whole time.
- The tune message sits above the waterfall strip.
- **The waterfall tunes.** Each `TG` box, and its column of the waterfall, is a button that tunes that favorite (the same tune as on the Favorites page, with the same checks); a tuned favorite's box is lit. Without a login the boxes are plain labels.
- **Waterfall settings** (`wf`: `on`, `speed` 1 to 10, `dir` `down`/`up`, `colors` per mode as `#rrggbb`): a **Waterfall** card in Settings with an on/off switch, a speed slider, the direction and a colour for each mode (the Node Controller tab colour until changed).
- Tests: `WaterfallSettings`; the golden settings and page records have `wf` and the new Settings card.

## 0.51.0 (2026-12-20)

- **One Pause on every page.** The Pause button that was only on Active now is now in the title bar of the Overview's Active now, the Active now page, the Favorites page and every network page. They and the header's Pause share one state: pause anywhere and every list holds still, with "paused" or "N new" beside each button; Resume anywhere applies everything that came in at once. Before, the header's Pause held only the network tables (Active now and the reflector boards kept moving), and Active now's own Pause held only Active now.
- **Pause answers every press.** Active now rebuilt its title bar, button included, on every new key-up, so a press that landed during a rebuild was lost (7 of 20 presses with a key-up every quarter second). The buttons are now built once and only their label changes (0 of 20 missed).
- **Nothing moves while paused.** New rows, row changes, Active now entries, on-air entries and reflector boards are all held (`HOLD`); status dots still update. A busy feed changed the paused Active now list 0 times in 3 s (24 before). After 3,000 held updates (`PAUSE_MAX`) it resumes by itself.
- **Lighter redraws.** Active now redraws at most once per screen frame, and a list is only rewritten when its content changed.
- Tests: `test_one_pause_on_every_page`; the golden page check presses Pause on the Active now page and Resume in the header and records every button.

## 0.50.0 (2026-12-19)

- **SvxLink is quicker to show a key-up.** The SvxLink feed checked the dashboard's live status every 5 s (the dashboard's own page checks every half second), so a key-up could take up to 7 s to reach Active now with the 2 s on-air delay. It now checks every 2 s by default (1 to 600 can be set); a saved setting still on the old default of 5 moves to 2 once (`poll2`), and a value chosen later is kept. A new key-up now shows in Active now about 2 to 4 s after it starts.
- **The dashboard's history is read every 30 s**, and about 5 s after a key-up ends, instead of on every check (`SvxFeed.HIST_SEC`). Live key-ups come from the status, which is read every time.
- **Old key-ups are no longer added again and again.** The SvxLink history lists 20 key-ups and a network keeps 10, so every check added back the 10 just dropped, sending about 10 updates to the page every 5 s. A row older than every row kept is now skipped when the list is full. This holds for every network.
- Tests: `test_status_every_poll_history_every_30s`, `test_old_default_poll_moves_to_2_once`, `RowsKeptFull`; the golden settings record has SvxLink's new default.

## 0.49.0 (2026-12-19)

- **The YSF, D-STAR, P25 and NXDN settings cards match the M17 card.** Each now has **More reflectors to watch** under the page settings, like M17: reflectors typed there are watched besides the favorites, show on that network's page and in Active now (on the Overview and the Active now page). YSF takes a number, a name or an address and port (`55295, 40557`); D-STAR a reflector with or without a module (`REF001/C`, `REF001 C`, `DCS001A`, `XLX020`); P25 and NXDN a talkgroup number. A typed reflector already in the favorites is not added twice, and the list stops at 24 reflectors as before. Each card's empty message now also says reflectors can be typed in Settings. Nothing else on the cards differed apart from what each network needs (its own dashboard lookup).
- **Typed reflectors reach Active now.** Up to 0.48.0 a key-up on a reflector typed into M17's list showed only on the M17 page (`ActiveFeed.put` dropped rows marked `extra`). It now goes into Active now like a favorite's key-up, with the same 2 s kerchunk filter and on-air delay. The Favorites list still shows only favorites.
- One parser per network (`m17_extra`, `ysf_extra`, `dstar_extra`, `tg_extra`) feeds the shared `board_more`; `BoardFeed.watched` passes the typed list for every board.
- Tests: `MoreReflectors`; the golden page record has the four new fields.

## 0.48.0 (2026-12-18)

- **"Last heard from" shows only an address it can use.** In Settings, a reflector favorite's automatic "Last heard from" took the favorite's own dashboard address as it was, while the boards use it only when it is a plain http or https address (`m17_good_url`) and otherwise look it up. A favorite with a broken address (no scheme, a space, another scheme) showed that address, but the board read the looked-up one. `fav_auto_from` now uses the same check, so it shows what the board reads.
- Tests: `test_dashboard_found_by_number_address_or_name`.

## 0.47.0 (2026-12-18)

- **Reflector boards check at the interval set, and say so.** A check cycle read each dashboard with a 2 s gap after every one, the last included, and then waited the whole interval, so "every 30s" with three reflectors was really about 51 s (and far more with 24). A cycle now starts at most once per interval, counted from the start of the last one, the 2 s gap is only between dashboards, and when reading them takes longer than the interval the status gives the real cycle time.
- Tests: `BoardCycle`.

## 0.46.0 (2026-12-18)

- **A long key-up stays live while the network still reports it.** A live entry was marked over `LIVE_SWEEP_SEC` (300 s) after its key-up *started*, so a reflector or Brandmeister transmission longer than five minutes dropped out of live, and a reflector board, which reports it again every check, put it back live on the next check (Active now flapped). The hub now keeps the time of each live entry's last report (`Hub.seen`, from `ingest` and `set_board`) and sweeps 300 s after that. Feeds that send only a start and a stop are unchanged.
- Tests: `test_long_key_up_stays_live_while_reported`; the sweep tests now sweep after 300 s without a report.

## 0.45.0 (2026-12-18)

- **Favorites files are read the way their own tool reads them.** Node Controller's `asl_dvs.conf` skips only `#` lines and takes any `[...]` line as a section; Node Talker's favorites file also skips `;` lines and does not take a `[...]` line holding `|` as a section. Last Heard's two readers each used one of these rules for both files, so a line like `; Ohio|3139` in Node Talker's file still set a network's talkgroups while staying out of Favorites, and the same line in Node Controller's file set the talkgroups but was missing from Favorites (Node Controller lists it). `fav_lines` now picks the rule by the file it reads, for the talkgroup lists and the favorites alike.
- Tests: `FavFileRules`.

## 0.44.0 (2026-12-18)

- **Page script with short lines** (refactor step 7, no change in behaviour). The page's JavaScript is broken at statement, block, object and operator boundaries, so lines over 160 characters went from 93 to 12 (the rest are long text strings); the script parses to exactly the same program as before (checked with a JavaScript parser while making the change). `isM17` reuses `isM17T`. Functions keep their order: moving them would only make the change harder to check.
- Tests: `page_fn` takes a whole page function, on one line or many, for the two tests that run page functions in Node.

## 0.43.0 (2026-12-18)

- **Settings checks and routes as tables** (refactor step 6, no change in behaviour).
  - Each kind of network setting is checked by its own small function (`FIELD_KINDS`: text, on/off, feed type, address, path, number, list, Node Controller lists, time zone), chosen through `FIELD_SPEC`; `check_network` is a short loop. The unused "host" kind is gone.
  - The server's routes are two tables, `GET_ROUTES` and `POST_ROUTES`, each naming its handler and its guard: open, view (logged in, or **View without login** on), or logged in. `_guard` applies the guard in one place. Status codes, replies and headers are the same, and an unknown path still answers 401 before login and 404 after.
  - The page's per-type labels for a setting (nodes to watch, more reflectors, how often to check) are one table (`TYPE_LABEL`).
- Tests: the golden page check now also records the Settings form (every field and its label and hint), recorded from 0.42.0 before this change.

## 0.42.0 (2026-12-18)

- **One favorites path** (refactor step 5, no change in behaviour). Node Controller's and Node Talker's favorites files are read by one line reader (`fav_lines`) for both the talkgroup lists (`read_nc_favorites`) and the favorite items (`fav_items`); `fav_nc(settings)` reads the lists of the chosen source in the nine places that did it by hand. A favorite's dashboard address for **Last heard from** (`fav_auto_from`) now asks the reflector feed classes (`BOARD_FEEDS`: their own `watch_list`, `guess_url` and `hosts`), the same path the boards use, instead of a copy of each guess. Which networks a favorite counts on (`fav_nets`) uses a table of modes and feed types (`FAV_NET_TYPES`). The golden outputs are unchanged.

## 0.41.0 (2026-12-18)

- **The Active now list is its own store** (refactor step 4, no change in behaviour). `ActiveFeed` holds the Active now entries and the entries a kerchunk replaced (`items`, `prev`) with `put`, `drop`, `list` and `sweep`; `Hub` keeps the lock, the network rows, the on-air rows, the boards and the broadcasts, and calls it (`HUB.active`). The events the page gets are the same (`add`, `upd`, `air`, `fd`, `bd`, `st`). The network rows and on-air rows stay in `Hub`: they are bound up with its filters, so moving them would only move code. The golden outputs are unchanged.

## 0.40.0 (2026-12-18)

- **Reflector boards folded into their feeds** (refactor step 3, no change in behaviour). Each board feed class now holds its own watch list and board row (`watch_list`, `board_row` on `M17Feed`, `YsfFeed`, `P25Feed`, `NxdnFeed`, `DstarFeed`), built from shared `board_watch`, `board_base` and `module_row`; the eight `*_watch_list` and `*_board_row` functions are gone. A feed only says how to guess a dashboard address (`guess_url`); the shared `base_url` keeps a favorite's own address first. The three HTML table readers share one `parse_html`, and `_M17Tables` is `_DashTables`, since YSF and D-STAR use it too. They stay three readers: they differ on nested tables, the transmit icon and FreeDMR's page text, and merging them could change what live dashboards give. The golden outputs are unchanged.

## 0.39.0 (2026-12-18)

- **Code moved into sections, nothing else changed** (refactor step 2). The settings checks (`FIELD_SPEC`, `check_network`, `check_settings`, `apply_settings`, `settings_info`) now sit with the settings defaults and loading; `http_get_text` and `http_get_json` open the feeds section; `housekeeping_loop` sits with `start_feeds`; `page_origin` and `frame_origins` sit with the server. The golden outputs (`ci/test_lastheard_golden.py`) are unchanged.

## 0.38.0 (2026-12-18)

- **One login with Node Talker.** Last Heard now keeps its logins in the node's shared login file (`/run/asl_dvs/auth_session.json`) with the shared `asl_dvs_session` cookie, as Node Talker, Node Controller, SysMon and Node Monitor do (the `auth_*` functions, `sess_tokens_from` and `sess_cookies_set` from `shared/confio.py`). Logging in on Node Talker logs you in on Last Heard and the other way round, also in Node Talker Mobile's Last Heard pane, whose WebView shares the app's cookies; this works with every other tool off, since the tool that logs in creates the file. As everywhere, a logout on any of them ends every session. Failed logins count together with the other tools. The old `lastheard_session` cookie is no longer read, so you log in once more after the update.

## 0.37.0 (2026-12-18)

- **Reflectors send only your favorites to Active now.** The reflector networks (M17, YSF, D-STAR, P25, NXDN) see only the reflectors they are told to watch. The extra M17 reflectors typed into Settings, "More reflectors to watch", still show on the M17 page but no longer go to Active now (`extra` on their board rows; `_feed_put` skips them). The box's hint says so.

## 0.36.0 (2026-12-18)

- **Kerchunks are filtered out of Active now and Favorites.** A key-up that ended in under 2 seconds (`KERCHUNK_SEC`) does not count. It never enters the Active now feed. If it repeats a call and talkgroup already in the list, the earlier real key-up stays (or comes back, when the short one had replaced it while on air: the server keeps the replaced entry in `feed_prev` and sends it back as an `fd` event, or an `fd` with no row to remove the entry). A key-up still on air shows in Active now only once it has lasted 2 seconds. Favorites skip short key-ups when they look for the last one heard. The network pages still list every key-up. Key-ups with no known length are shown as before.

## 0.35.0 (2026-12-18)

- **Pause for Active now.** A **Pause** button sits to the right of the Active now title, on Overview and on the Active now page (Networks menu), and stops the list moving: what is on screen stays put while new key-ups keep arriving behind it. The button turns to **Resume** with the number of new entries waiting ("3 new"); **Resume** shows the list as it is now. Both buttons share one state. It pauses only Active now; the header's **Pause** still pauses everything.
- **Full names on the Active now page.** The single page adds the full name after the number: a reflector's name (M17, YSF, D-STAR, P25, NXDN, as in your favorites), an AllStar node's location, or the talkgroup's name from the network (else your favorite's label for that talkgroup). Under 560 px wide the name goes on a second line. The Overview column stays without names.
- Tests: `test_page_has_pause_and_full_names`.

## 0.34.0 (2026-12-18)

- **Overview is Active now and Favorites only.** The network columns are gone from Overview, with their column menus and the + button; each network and reflector still opens as its own page from the **Networks** menu, as before. Active now and Favorites share the screen evenly (half each, on a phone too); Favorites fills its half with as many columns of favorites as fit (two on a 1280 px screen). Hiding one gives the other the whole width; a **Column width** set in Settings still fixes that column's width and the other takes the rest.
- **Settings: the crop sliders are gone.** The network and reflector cards no longer have the page width and crop x, y and width sliders; the only sliders left are **Column width** and **Text size** on the Active now and Favorites cards. **Pick…** stays, to choose the part of a network's web page its page shows by dragging a box. Saved crop values keep working.
- **Settings in Node Controller's tab order:** AllStar (ASL), the DMR networks (TGIF, Ham United, SvxLink and the DMR networks from Node Controller), STFU, YSF, P25, NXDN, D-STAR, M17, then any you added. The Active now card's network list follows the same order. The **Networks** menu is unchanged.
- **Active now shows every network and reflector:**
  - A network set to show its web page still runs its feed, so its key-ups reach Active now (its page still shows the web page); only a network with no feed type left just shows its page. Its Active now box is no longer greyed out.
  - Each network keeps at least its newest **5** entries in the 200, so a busy network (for example TGIF with All traffic) can no longer push a quiet one such as STFU out of the list. STFU entries appear once someone keys up on one of its talkgroups (or any talkgroup, with **All traffic** ticked).
- Removed with the columns: the per-column rows and the fixed Node Talker list of 0.32.0 (the server still keeps the last key-up per favorite), the column look of network rows, and the column menus.
- Tests: `test_web_view_still_feeds_active_now` (was `test_web_view_runs_no_feed`), `test_each_network_keeps_its_newest`, `test_page_orders_settings_like_node_controller`.

## 0.33.0 (2026-12-18)

- **Active now is a last-heard list again.** One list across every network, newest on top, up to **200** entries; a new key-up comes in at the top and pushes the rest down, the oldest drops off the bottom. No idle entries: the per-network cards, "quiet, last …", "not heard", "no answer" and "checking" are gone. Each entry is one line: the time, the network (tap it to open that network's tab), the callsign (linked as in the columns) and the talkgroup, reflector or node as the same tune button the network columns use (DMR, STFU and SvxLink talkgroups, AllStar nodes, and favorite M17, YSF, D-STAR, P25 and NXDN reflectors; anything else is plain text). An entry on the air is green.
- **Back to the top.** There is one entry per network, call and talkgroup (and module): when that call keys up there again, its entry moves back to the top with the new time instead of adding a second line.
- Last Heard keeps the list itself, in memory only (`FEED_MAX` 200), because each network keeps only its **Rows kept**: every row that passes a network's filter, the networks' other traffic while **All traffic** is ticked, and each reflector favorite whose call or time changes. `/api/snapshot` adds `feed` and the page gets each new or changed entry as an `fd` event. Networks switched off in Settings, Active now are left out; a network that is removed or pointed elsewhere leaves the list. After a restart the list fills again from what each network reads at start.
- The Active now page (`#page-act`) shows the same list full width. In a narrow column (240 px or less, a phone) each entry takes two lines.
- **Fit fixes:** talkgroup buttons no longer break onto two lines (in Active now and the network columns); a long one is cut with "…" in a narrow column, which also uses less padding. An old entry shows its time only (the date is in its tooltip). Active now and Favorites take at most 22% and 20% of the window while their **Column width** is at Auto, so the network columns keep their room on a 900 px screen.
- Tests: `FeedCase`; `test_update_broadcasts_a_copy` now expects the `fd` events.

## 0.32.0 (2026-12-18)

- **Columns sized from averages, no big gaps.** Network rows were time, a name that took all the spare width, and the talkgroup pushed to the right edge, so a wide column left a wide gap between the call and the talkgroup; Favorites did the same between the name and the number. Now the talkgroup (or number) sits right after the name, and the name column is as wide as the column's **average** callsign plus two characters (Favorites: the average name plus one). Spare width goes to the end of the row. A long call or name is still cut with "…" (the full text is in the row's tooltip); a long favorite name still wraps to two lines.
- **Font follows the column.** Each column (network columns, Favorites, Active now, and the Active now and Favorites pages) works out its text size from its own width and the average length of its rows: column width ÷ (average row length × 0.58), kept between 13 and 18 px. About 220 px wide gives about 15 px; 280 px or more gives 18 px. Averages come from the rows on screen (at least 3, else a default per network type: callsign 6, talkgroup 8, M17 and D-STAR 9, YSF and AllStar 10; favorite name 13, number 6; Active now about 16 a line), in whole characters, so rows do not jitter.
- **Favorites and Active now widths from averages** while their **Column width** slider is at Auto: Favorites about (name + number + 3) characters, 170 to 300 px; Active now about 16 characters, 170 to 280 px (it was 15% of the window). A Column width you set still fixes the width, and **Text size** still scales the automatic size. Phones keep full-width columns.
- **Node Talker's favorites are a fixed list; Node Controller's scroll.** Which one applies follows where the favorites come from (Settings, Favorites, source: Node Talker, Node Controller, or Auto).
  - **From Node Talker** (its 15 favorites): the Overview **Favorites** column and page stay in Node Talker's order and never move. A network column with its **All** box off shows one row per favorite talkgroup (or node on AllStar Favorites), in order, each with the last call heard on it, its time and the talkgroup button; a favorite not heard yet reads "not heard". A new key-up updates its own row in place instead of pushing the list down. Last Heard keeps the last key-up of each favorite even after it drops out of **Rows kept** (`/api/snapshot` adds `last` per network). The list scrolls only if the window is too short to hold it.
  - **From Node Controller** (the favorites of every mode on the node): the Favorites column and page scroll like a feed: on the air first, then the most recently heard, then the rest in their own order. Favorites-only network columns stay the scrolling feed, as before.
  - With **All** on, a network column is the scrolling feed either way. Reflector columns (M17, YSF, D-STAR, P25, NXDN) are always one row per favorite in order. The single network page keeps its feed.
- Tests: `FixedListCase`, `test_fit_from_averages`.

## 0.31.0 (2026-12-18)

- **Active now and Favorites as single pages.** The **Networks** menu starts with a **Pages** group: **Active now** and **Favorites**. Each opens full width as its own page, like a network tab: Active now's networks as cards (on the air first), Favorites as the same list as the column, in as many columns as the screen holds. Tap a network to open it, a number to tune it, as in the columns. The page has its own address (`#page-act`, `#page-favs`), is kept on reload, and works even with that column hidden on Overview. The tab reads "Networks: Active now" or "Networks: Favorites" while one is open.

## 0.30.0 (2026-12-18)

- **Fix: Save refused with "at most 24 networks".** Last Heard adds a tab for each DMR network in Node Controller's favorites, up to the network cap (24). A node that had filled up to 24 before 0.23.0 and 0.24.0 added the D-STAR, P25 and NXDN tabs held 27 networks once those were added. Save then failed even though nothing new had been added, while a node that got its DMR tabs later stopped at 24 and saved. The cap is now **40**: the 10 built-in tabs, every DMR network a Node Controller lists (17 on a full list), and room for your own. A node already over 40 when Last Heard starts drops its newest auto-added DMR tabs down to 40 (never a built-in tab or one you added) and says so in the log; Node Controller's favorites add them back while there is room.
- The error now says how many networks were sent (`at most 40 networks (41 given)`), and **Add a network** uses the same cap (it still said 12). `/api/settings-info` adds `max_networks`.
- Tests: `NetworkCapCase`.

## 0.29.0.1 (2026-12-18)

- Cosmetic: the page keeps a margin on the left and right (at least 12 px, more where a phone's notch or rounded corners need it: `viewport-fit=cover` with the safe-area insets), so nothing runs off the side of the screen. The header, the tab bar and every tab get the same margin. Same file name.

## 0.29.0 (2026-12-17)

- **YSF dashboards from the node's YSF hosts file.** A YSF favorite with no dashboard of its own (and no **Last heard from** typed in Settings) now takes the dashboard link from `YSFHosts.txt` (found the way Node Controller finds it: the file named by `Hosts=` in the network section of `/opt/YSFGateway/YSFGateway.ini`, else that name in `/opt/YSFGateway/`, else `/var/lib/mmdvm/YSFHosts.txt`, `/opt/YSFGateway/` or `/usr/local/etc/`; read again when it changes). It is matched by the favorite's number (`US TOADS|55295`), its address and port (`98.30.116.247:42002`), or the five-digit number at the start of its name (`40557 US-Ohio-Link`). Only an `http://` or `https://` link in the file is used. With no match, Last Heard still guesses from the reflector's address as before. The greyed value in Settings shows the link found.
- **P25 and NXDN hosts files are found the same way.** `HostsFile1` (or `Hosts`) and `HostsFile2` in `/opt/P25Gateway/P25Gateway.ini` and `/opt/NXDNGateway/NXDNGateway.ini` are read first, the private `HostsFile2` ahead of the main list, then the fixed places used before.
- Tests: `YsfHostsCase` (the hosts file, the gateway .ini files and the order the files are tried).

## 0.28.0 (2026-12-17)

- **Settings cards start hidden.** Every card's **Show / Hide** button starts on Hide; a card you open stays open on that browser (kept in `lh-open`; the old `lh-fold` list of hidden cards is no longer read).
- **Active now and Favorites cards** get a Hide button, a **Hide the column on Overview** box (off by default; for Favorites it replaces "Show the Favorites column", same setting), and two sliders: **Column width** (Auto, or 140 to 480 px) and **Text size** (70 to 150 %). Saved in `active` (`hide`, `w`, `fs`) and `favs` (`w`, `fs`). The width holds whatever the text size; on a phone-width screen the columns keep their phone layout.
- **Web page crop numbers are sliders.** Page width, Crop left, Crop top and Crop width are sliders with their value beside them ("No crop", "To the right edge").
- Tests: `test_column_look`; the Active now and Favorites setting tests follow the new keys.

## 0.27.0 (2026-12-17)

- **Last heard from, per favorite, in Settings.** The Favorites card lists Node Talker's favorites (up to 15), and each reflector card (M17, YSF, D-STAR, P25, NXDN) lists Node Controller's favorites of that mode (up to 10; Node Talker's when the node has no Node Controller). Each entry has a **Last heard from** field:
  - a reflector's is the dashboard its last heard is read from. Empty uses the one Last Heard finds by itself (the favorite's own dashboard, the hosts file or a guess from the reflector's address), shown greyed in the field. A typed address is used instead; `http://` may be left off.
  - a talkgroup's or node's is the network tab (or tabs, comma between) its last heard comes from, by tab name. Empty uses the tabs Last Heard picks by itself, shown greyed.
- The values are kept in Last Heard's own settings (`lh_from`, keyed by mode, number and module, at most 120), never written to Node Controller's or Node Talker's files, and kept by **Reset to defaults**. They apply to the reflector tabs, the Favorites column and Active now; tuning still sends the favorite's own entry. An address that is not a dashboard is refused on Save with a message.
- `/api/settings-info` adds `lists` (both favorites files, each entry with its key, the value found by itself and the one typed).
- Tests: `LhFromCase`.

## 0.26.0 (2026-12-17)

- **Tune from the reflector tabs.** On the M17, YSF, D-STAR, P25 and NXDN tabs, and their columns on Overview, a favorite reflector's number is now a button, as a talkgroup is on the network tabs: tap it to tune the node there (its tooltip says "Tune NAME (MODE, NUMBER)"; a tick shows what the node is on now). It sends that favorite's own tune, the same as tapping it in the Favorites column, to Node Controller or Node Talker. Active now's reflector lines get the same button, for the station on the air or the last one heard. A reflector typed in **More reflectors to watch** (not a favorite) stays plain text.
- **Every favorite shows at once on the reflector tabs.** The M17, YSF, D-STAR, P25 and NXDN tabs list each favorite reflector as soon as the feed starts, like the Favorites column, marked "checking" until its dashboard answers, and the light turns amber ("Checking N reflectors"). Before, nothing showed and the light stayed gray until every dashboard had been tried, which with ten YSF favorites at up to 15 seconds each could take minutes. While the first pass runs, each row fills in as its dashboard answers.
- **A dashboard written without `http://`** in an M17, YSF, D-STAR, P25 or NXDN favorite (each favorite's own dashboard field) (for example `YSF Parrot|nlparrot204z.ddns.net:42002|ysf.kr1p.org`) is now read as `http://ysf.kr1p.org`. Before, only a full `http://` or `https://` address was used and the reflector's own address was guessed instead.
- Tests: `BoardEarlyCase` (the rows before any dashboard answers, the bare dashboard host); the M17 and YSF board tests wait for the finished pass.

## 0.25.0 (2026-12-17)

- **Past key-ups loaded on connect now defaults to 10** on STFU (BrandMeister) and TGIF (it was 200), to match Rows kept: the extra 190 were fetched and then dropped. A saved network still on the old default of 200 moves to 10 once; a value you chose is kept.
- Tests: `RowsKeptCase` adds the past key-ups default and its move.

## 0.24.0 (2026-12-17)

- **P25 and NXDN reflectors.** New **P25** and **NXDN** tabs work like the YSF one: each P25 or NXDN favorite once, with the last callsign heard on that reflector, its time, its gateway and **on air** while the dashboard shows a key-up in progress. The dashboard address is the favorite's third field (`name|tg|url`, as Node Controller writes it); with none, the reflector's address from the gateway's hosts file (`P25Hosts.txt` / `NXDNHosts.txt` in `/opt/P25Gateway`, `/opt/NXDNGateway` or `/var/lib/mmdvm`) is tried over http. DG9VH's P25Reflector- and NXDNReflector-Dashboard are read with the YSF reader (they share its layout, with a `Target` column).
- **Rows kept now defaults to 10** on every network (it was 200), and can be set from 5 (it was 20) to 1000. A saved network still on the old default of 200 moves to 10 once; a value you chose is kept.
- Tests: `ci/test_lastheard.py` adds `TgBoardCase` (the hosts file, favorites, dashboard rows) and `RowsKeptCase`.

## 0.23.0 (2026-12-17)

- **D-STAR reflectors.** A new **D-STAR** tab works like the M17 and YSF ones: each D-STAR favorite once (reflector and module, from Node Controller's tune text such as `REF001 BL`), with the last callsign heard on that module, its time, and **on air** while the reflector shows a key-up. The dashboard address is the favorite's third field (`name|tune|url`); with none, a REF reflector is tried at `http://refNNN.dstargateway.org` and a DCS one at `https://dcsNNN.xreflector.net`.
- Two dashboard kinds are read: the xlxd/URFD style (as the M17 tab reads it) and the DCS dashboard's user list (`_user.html`: `MyCall`, `MyRef` for the module, `Last Heard`). The DCS page's own clock gives the offset; its newest key-up counts as on air within 15 s of that clock.
- **Talkgroups follow your favorites.** The **Only these talkgroups** field and the Node Controller list check boxes are gone from each network in Settings. A network now shows only its favorites' talkgroups (from Node Controller's lists for it: STFU, the network's DMR servers, SvxLink, AllStar), and an **All** check box shows every talkgroup, as a blank field did. A network with no favorites shows everything. Saved settings move over: a network whose field was blank with no list ticked gets **All**; one with typed talkgroups follows its favorites.
- **Settings: the Slots card is gone.** The Overview columns default to AllStar Favorites, STFU, TGIF and YSF, and are changed on Overview (kept per browser, as before); saved slots are no longer read.
- **AllStar Keyed is gone** (the web-page tab of AllStarLink's keyed list). A saved AllStar Keyed tab is dropped at start, with a line in the log.
- **The ASL3 feed type is gone** ("This node, through Asterisk", with its AMI settings). It was no longer a default tab; a network of that type is dropped at start, with a line in the log. AllStar Favorites covers AllStar.
- Active now leaves out a reflector tab with nothing to show.
- Tests: `ci/test_lastheard.py` adds `DstarCase` (tune text, guessed dashboards, the DCS user list, the favorites and their board rows) and covers the dropped tabs, slots and talkgroup move; the ASL3 feed tests are removed with the feed.

## 0.22.0 (2026-12-17)

- **YSF reflectors.** A new **YSF** tab works like the M17 one: each YSF favorite once, in the order of the favorites file, with the last callsign heard on that reflector, its time, and **on air** (green) while its dashboard shows a key-up in progress. It is read from the dashboard address in the favorite's third field (`name|address:port|url`, as Node Controller writes it), else `http://` and the favorite's address. The dashboards are read every 30 s, 2 s apart, 24 at most.
- Two dashboards are read, from their published source:
  - **DG9VH's YSFReflector-Dashboard:** the Last Heard table (`Time (zone)`, `Callsign`, `Gateway`, `Dur (s)`); on air when `Dur` says "transmitting". The empty "Currently TXing" table and the gateways table are skipped, and the `Ø` the dashboard shows for a zero is read as `0`.
  - **pYSF3:** its QSO table (`Status`, `Call`, `Gateway`, `UTC_Time(QSO)`); on air when the status is `TX`.
- **Times:** the zone comes from the time column's header (`Time (America/New_York)`, `UTC_Time`). With no zone named, the offset is learned like an xlxd dashboard's, and the reflector's clock text is shown until then.
- **Fix: YSF favorites were dropped.** A favorite whose number is an `address:port` (as Node Controller saves YSF favorites) was left out of the Favorites column. It is now listed, with the reflector's number from the start of its name (`40557 US-Ohio-Link` shows 40557), and lit from the YSF tab. Tunes still send the address, as before.
- The M17 and YSF tabs share one board loop (`BoardFeed`); M17 behaves as in 0.21.0.
- Tests: `ci/test_lastheard.py` adds `YsfCase` (both dashboards, zones and offset learning, the favorites and their addresses, a feed run against a local dashboard); the favorites test now expects YSF favorites to light from the YSF tab.

## 0.21.0 (2026-12-17)

- **M17 reflectors.** A new **M17** tab (feed type "M17 reflector dashboards") lists each M17 favorite once, in the order of the favorites file: the last callsign heard on that reflector and module, its time, and **on air** (green) while the reflector's dashboard shows a key-up in progress. It is not a list of every connected link. A module of `@ALL` takes the newest key-up on any module; a favorite never heard on its module says "not heard", one whose dashboard did not answer says "no answer" (the reason is in the row's tooltip).
- Each reflector's dashboard is read every 30 s (Settings: **Check the dashboards every**, 10 s at least), 2 s apart, 24 favorites at most. The address comes from the favorite's fifth field (`name|base|module|ip|url`, as Node Controller writes it), else from `/var/lib/mmdvm/M17Hosts.json` by designator. **More reflectors to watch** adds reflectors that are not favorites (`M17-M17/C, M17-020`).
- Three dashboard kinds are read: mrefd's (`Source`, `Last heard` with "N minutes ago"), the xlxd/URFD style (`Callsign`, `Last heard` as `d.m.Y H:i`, module in the last column, tables inside tables) and PA7LIM's (`/api/lastheard.json` and `/api/active.json`, in UTC). On air is the dashboard's own `tx.gif` on its newest row (shown for 60 s after the last packet), or PA7LIM's active list.
- Dashboard clocks are local. mrefd's "ago" text gives the offset (to 15 minutes); an xlxd/URFD dashboard's is learned the first time it shows a key-up on air or a new key-up between two checks. Until then the row shows the reflector's own clock text, marked "reflector clock" in its tooltip, and the Favorites column shows that text instead of a guessed "ago".
- The Favorites column lights an M17 favorite (reflector and module) from this tab, and Active now shows it on air.
- The page gets the whole list as one `bd` event when it changes; the snapshot carries it as the tab's rows.
- Tests: `ci/test_lastheard.py` adds `M17Case` (the three dashboard kinds, offset learning, modules, the watch list and M17Hosts.json, a feed run against a local dashboard). `wait_for` in the tests now uses the real clock, so a test that fakes `time.time` cannot cut it short.

## 0.20.0 (2026-12-17)

For a node run by Node Talker and Last Heard alone, with no Node Controller.

- **Favorites column.** The first column on Overview: one list of your favorites from every network and reflector, by name, in the order of the favorites file (STFU, DMR on each network, AllStar, EchoLink, SvxLink, YSF, P25, NXDN, D-STAR, M17 and Zello; blanks and talkgroup 4000 left out, 60 at most). Each row shows the name, the mode and network, and the talkgroup, node or reflector number. The number lights up green when someone is on the air on it in a column Last Heard watches (STFU on BrandMeister, a DMR network's tab, AllStar, SvxLink), with the callsign and time; otherwise "last CALL 5m ago" when it was heard. A tick marks what the node is on now. On a phone it is a page of its own to swipe, like the other columns.
- **Tap a number to tune it.** The request goes to the tool whose favorites are used: Node Talker (its new local entry point, Node Talker 0.17.11 or later) or Node Controller (the same local API as the column tunes; Zello tunes only from Node Controller's own page there, and a DMR favorite from the general list stays on the network Node Controller is on). Same guards as the other tunes: login, one at a time, 2 s apart, favorites only (the server reads the favorite by its place in the file; nothing else is taken from the page).
- **Favorites card in Settings.** **Favorites from**: Auto (Node Controller when its `asl_dvs.conf` is on the node, else Node Talker's `nodetalker_favorites.conf`), Node Controller or Node Talker; and **Show the Favorites column**. Saved in `lastheard.json` as `favs`. The DMR network tabs and the "Only these" talkgroup lists follow the same favorites file, so a Node Talker-only node gets its DMR tabs from Node Talker's networks.
- **Tunes go to Node Talker** when it is the source: the column, Active now and network-tab number buttons all send `fav-tune` to Node Talker on 127.0.0.1 (its port and https setting read from `nodetalker.conf`; its self-signed certificate on the loopback address is accepted). What Node Talker is on (`tune-status`) marks the buttons, and the messages name Node Talker. An older Node Talker is reported as too old.
- The page reloads the list when the favorites file changes (checked each minute).
- Tests: `ci/test_lastheard.py` adds `FavoritesCase` (source choice, the mixed list, networks per favorite, tunes and status through a fake Node Talker, an old or missing Node Talker, the Node Controller mapping) and the `fav` guards on `/api/tune`.

## 0.19.0 (2026-12-17)

- **New feed type: FDMR-Monitor dashboard, live.** Reads the dashboard many FreeDMR-type servers run (OA4DOA / CS8ABG FDMR-Monitor), as AmComm's region dashboards, System-X FreeSTAR and CQ-UK do. Give it the dashboard's address (or leave the feed address blank to use the web page address). It opens the dashboard's own websocket (`wss://host/wss/` or `host:9000` on https; `host:9000` first on http; an address with its own port uses that port), asks for the main page (`conf,main`) and reads the Last Heard table and the RX chips from every update. It reads the three layouts seen: the published one, CQ-UK's (Active QSO's line, System column) and FreeSTAR 1.6.6's (rows and activity sent apart; its ~30 activity updates a second are read with a plain tag strip and repeats skipped).
- Calls on air show at once in Active now (and in the column), close when they end, and pick up the caller's name and talkgroup name when the dashboard's table lists the call, with no second row. Data calls are left out.
- The dashboard shows its own local time. **Site time zone** sets it; left blank, the feed learns the offset from the newest call (to 15 minutes) and corrects it as new calls arrive.
- A network of this type that comes from Node Controller tunes like the other DMR tabs (untick "Show the network's web page" to use the feed).
- **Active now card in Settings.** A tick box per network for the Active now column (web-page networks and stopped ones are greyed out), and **All traffic on these networks**: Active now then also shows calls the network's own "Only these" lists leave out (your favorites), kept apart in a small store (30 per network, never in the columns), cleared when All is turned off or that network's feed or lists change. Saved in `lastheard.json` as `active`.

## 0.18.0 (2026-12-17)

- **No tune confirmation.** A tap on a talkgroup or node button (columns, Active now chips, the +N list) now tunes at once; the confirm box is gone (the owner's choice: tuning works and the guard is not needed). The button dims while Node Controller works, and a small note at the foot of the window says "Tuning DMR to TG 9990 on TGIF...", then Node Controller's answer (5 s, or 9 s for a failure). It takes no clicks and stays 8 px inside the window.
- **One address, one tab.** Node Controller DMR servers at the same address are one network even when the address is a plain IP and the names differ (Ham United and Ham United 2 at 104.251.223.142 made two extra tabs). Ham United servers now belong to the built-in Ham United tab, which tunes on both, instead of a second "Ham United" tab; the old extra tabs are removed on the next sync and their columns cleared.
- Tapping what Node Controller is already on only says so. A second tap while a tune runs is refused with a note. The server's own guards stay (login, one tune at a time, 2 s apart, favorites only).

## 0.17.0 (2026-12-17)

- **SvxLink tunes too.** SvxLink talkgroups in the columns, on the Active now card and in the +N list are buttons when they are in Node Controller's SvxLink favorites (the `[SVX]` section of `asl_dvs.conf`); others stay plain. The box asks **Tune SvxLink to TG 240?** and Node Controller picks it on the node's SvxReflector, the way its SVX tab does (`svx-tune`, Node Controller 9.3.129, full build). A Node Controller without it is reported as too old.
- **Tuned here** marks the SvxLink talkgroup while Node Controller's SVX tab has one picked.
- Node Controller's SvxLink favorites are read with the others (talkgroup 4000 is kept for SvxLink, as for AllStar).

## 0.16.0 (2026-12-17)

- **Tune from Active now.** A card for a network Node Controller can tune gets a talkgroup chip under its name: the one on air now (**TG 31665**), or on a quiet card the last one heard (**last TG 91**). A tap opens the same confirm box as the columns; a tap on the rest of the card still opens the network. A network Node Controller has no server for keeps a plain card, as before.
- **+N on air.** When more than one talkgroup is live on a network, **+2 ▾** opens a list of them (talkgroup, name, callsign), each one tunable. The list stays 8 px inside the window.
- **Tuned here.** While you are logged in, Last Heard asks Node Controller every 20 s (and right after a tune) what it is tuned to: the matching chip and column button turn green with a ✓, and tapping it says **Node Controller is already on TG 31665.** with only Close. STFU and DMR only; Node Controller's local API does not report AllStar links. The same check refreshes which networks can tune, so a server added in Node Controller shows its chips without a reload. The answer is shared by every browser for 10 s.
- **AllStar favorites only.** AllStar nodes can be connected only when they are in Node Controller's AllStar favorites, in the columns and on the cards; the server refuses any other node.
- New route `GET /api/tune-status` (login only).

## 0.15.0 (2026-12-17)

- **Tap a talkgroup or node to tune.** When you are logged in, the TG and node numbers in the Overview columns and in a network's own view are buttons. A tap opens a box (**Tune STFU to TG 91?**, **Tune DMR to TG 31665 on TGIF?**, **Connect to AllStar node 2560?**) with Tune and Cancel; it shows "Tuning..." and then Node Controller's answer. Esc, Cancel or a click outside closes it. The box stays 8 px inside the window and scrolls when it has to.
- **Node Controller does the tuning.** Last Heard does not tune anything itself: it sends the request to Node Controller's local API on the node (`/api/local/action` on 127.0.0.1, the port from `asl_dvs.conf`, the key in `/etc/asl_dvs/local_api.key`, made if missing, the same way Node Talker does). A recording that blocks the tune, an old Node Controller or one that is not running is shown as it is.
- **What each column tunes.** STFU (BrandMeister) tunes STFU. TGIF and each DMR network tab tune DMR on that network's servers from Node Controller; Ham United does when Node Controller has a Ham United server. AllStar Favorites (and any AllStar nodes network) connects to the node. SvxLink, web page views and networks Node Controller has no server for stay plain text.
- **Stays on the current server.** For DMR, Last Heard first asks Node Controller which server it is on; if that server belongs to the column's network it stays on it, otherwise it uses that network's first server. Passwords are never read or sent: Node Controller uses its own.
- **Login only.** Only a logged-in browser gets the buttons and `POST /api/tune` (JSON, the X-Requested-With guard, digits only); one tune at a time, at least 2 s apart. A read-only view (open view) shows plain numbers.

## 0.14.0 (2026-12-17)

- **Active now is a column.** The strip across the top is now a column on the left of the Overview (15% of the width, 180 to 280 px), one card per running network: its name, how many more are on air (+N), and the newest key-up on up to two lines, or "quiet, last 3m ago". Live networks first; a click opens that network.
- **Three tabs: Overview, Networks ▾, Settings.** **Networks** opens a menu of every network, grouped AllStar, SvxLink and DMR, each with its status dot; the one picked shows on its own and the button reads **Networks: TGIF**. Links to a network's own view (`#net-tgif`) still work.
- **Change a column from its title.** Each Overview column title (**TGIF ▾**) opens the same menu: pick a network to show it there (one already shown elsewhere swaps places), **Close this column**, or **Use the node's columns**. A **+** on the last column adds one, up to 4. The choice is kept in this browser only (`localStorage`), needs no login and changes no one else's view; the Settings **Slots** are the node's starting columns.
- **Phone.** Active now and one network column side by side; swipe for the other columns.
- **Menus stay on screen.** Every menu is measured and kept 8 px inside the window, opens upward or to the left near an edge, and scrolls when still too tall (checked down to 320 by 480). Esc, Tab or a click outside closes it; arrow keys, Home and End move through it.

## 0.13.0 (2026-12-16)

- **AllStar Favorites.** A new built-in tab watches the AllStar nodes in Node Controller's AllStar favorites (`[ASL]`), kept in step like the talkgroup lists (tick **AllStar favorites**, or type node numbers; 20 at most). A new feed type, **AllStar nodes, through AllStarLink stats**, reads each node's record from `stats.allstarlink.org/api/stats/<node>` one at a time, at most one request every 3 seconds (AllStarLink allows 30 a minute), and backs off for 2 minutes when asked to slow down. A node seen keyed is a live row (callsign, node, location, how many nodes it links) closed with its length when it unkeys; key-ups that happened between two checks are one row ("3 key-ups between checks"). It shows which node is keyed, not who is talking. It feeds **Active now**.
- **AllStar Keyed.** A new built-in tab shows AllStarLink's Keyed Nodes page (every AllStar node keyed right now) as a web page. It is read only by your browser: its robots.txt asks programs not to fetch it, so Last Heard never does.
- **Reload the page every (seconds).** A web page view can reload itself while it is on screen (0 = never, at least 30). AllStar Keyed starts at 60.
- **The ASL3 tab is gone.** AllStar Favorites and AllStar Keyed take its place; a saved ASL3 tab is dropped at start, and an Overview slot that held it shows AllStar Favorites. The **This node, through Asterisk** feed type is still there under **Add a network**.
- **Tab order.** Overview, then the AllStar tabs (AllStar Favorites, AllStar Keyed), SvxLink, the DMR tabs, and Settings. The network cards in Settings follow the same order. A network you add with an AllStar feed type joins the AllStar group.
- Node numbers read "Node 59436" on AllStar tabs and in Active now, and their callsigns link to the node's AllStarLink stats page.

## 0.12.0 (2026-12-16)

- **Active now.** A line across the top of the Overview lists every running network: green with the newest live key-up (callsign, talkgroup and its name, seconds on air, and how many more are on air) when someone is talking, otherwise "quiet" with how long ago the last key-up was. Live networks come first. It counts only what each tab's own filters let in, so a tab kept to your favorites shows activity on your talkgroups only. Click a network to open its tab. On a phone the line scrolls sideways. A network shown as a web page is left out (it runs no feed here).
- **SvxLink.** A new feed type, **SvxLink reflector dashboard**, reads a reflector dashboard's `/api/status` (who is talking now) and `/lastheard_data` (past key-ups, times in UTC) every 5 seconds. A built-in **SvxLink NA** network reads `north.america.svxlink.net`; a key-up seen live is closed with its length when it ends, and the dashboard's own row for it is not added again. It is a tab of its own, not on the Overview until you pick it in **Slots**.
- RadioID's Last Heard was looked at and is not added: it answers only a real browser (a bot check), and its page cannot be shown in a frame.

## 0.11.0 (2026-12-16)

- **A tab for each DMR network.** Last Heard reads the DMR servers in Node Controller's `[DMR_SERVERS]` and gives each DMR network its own tab. Servers on the same network share one tab: a known network in the name or address (TGIF, BrandMeister, FreeDMR, DMR+, AmComm, QRM, FreeSTAR/System X, QuadNet), otherwise the same domain. Node Controller's stand-in servers (addresses on `example.com` and the like) are skipped until they get a real address. DMR+ (an IP address) is a tab of its own. TGIF servers fill the existing TGIF tab.
- **STFU and BrandMeister.** The tab fed by STFU's favorites is now named **STFU** (a saved name still "BrandMeister" is renamed; one you changed is kept). A BrandMeister DMR server in Node Controller gets its own **BrandMeister** tab: the same live BrandMeister feed, with talkgroups following that server's favorites.
- **What a new tab shows.** Each tab's **Only these talkgroups** follows its servers' favorites (**Every <network> server**). A network without a live feed here opens in web page view at the dashboard Node Controller holds for it (or a known one), ready for **Pick…**.
- **Every network has a tab; the Overview shows 4.** The tab bar lists every network, and the **Slots** card picks the 4 Overview columns. Every network's feed runs, so its tab is ready to open.
- **Kept in step.** A server added in Node Controller adds a tab; one removed takes its tab away (its Overview slot is left empty), unless you changed that tab's settings. **Remove** hides a DMR tab for good; **Hidden DMR networks → Show again** brings them back. A Save from a page opened before a tab appeared never removes it.
- **Fewer than 4 on the Overview.** Each slot can be **(none)** (at least one is needed). One network fills the whole Overview; two share it. On a phone two columns show side by side and the others are a swipe away (was one at a time); a single column fills the screen.
- Up to 24 networks (was 12).
- This is a release: new tabs and behaviour.

## 0.10.0 (2026-12-16)

- **Talkgroups from Node Controller's favorites.** Under **Only these talkgroups**, each network (not ASL3) lists Node Controller's favorite lists from `/etc/asl_dvs/asl_dvs.conf`: **STFU (BrandMeister)**, **DMR (general list)**, **Every TGIF server** (each DMR server whose name or address has "tgif" in it, so more than one is covered) and each DMR server by name, with the numbers in each. Ticking one or more keeps the field in step: Last Heard fills it with their talkgroups (duplicates removed, blank rows and talkgroup 4000 left out), re-reads the file when it changes (checked each minute) and on every Save, and the field is read-only while a list is ticked. Untick them all to type your own again.
- **Defaults:** BrandMeister follows STFU; TGIF follows every TGIF server and the general DMR list; Ham United follows nothing. A node whose saved settings already have typed talkgroups keeps them (no list ticked). BrandMeister with talkgroups set joins only those talkgroups, as before.
- Only the talkgroup numbers and server names are read; DMR server passwords are not kept or shown. Without Node Controller the lists say they were not found and nothing changes.
- This is a release: new settings and behaviour.

## 0.9.0 (2026-12-16)

- **Web page view.** Each network (not ASL3) has a new **View** box on its Settings card: **Show the network's web page instead of the feed**. When it is on, that slot's Overview column and its tab show the network's own page (the **Web page address**) in a frame and no feed runs for it. Defaults: BrandMeister `https://brandmeister.network/?page=lh`, TGIF `https://prime.tgif.network/lastheard-v3.php` (TGIF Live Watch), Ham United `https://hamunited.com/`. The view starts off.
- **Part of the page.** **Pick…** opens the page in a box (kept inside the window); scroll to the part you want and drag a box around it. Last Heard lays the page out at the **Page width** you choose, cuts out that part and scales it to fit the column or tab. The four numbers (page width, crop left, top and width) can also be typed; **Whole page** clears them. Ham United starts picked on its Last Heard table (page 1300 px wide, x 56, y 1162, 1188 wide).
- **Kept safe.** The frame is sandboxed (scripts, forms and pop-ups for that site, no way to steer this page), sends no referrer, and the page's security policy lets frames come only from the web page addresses in Settings (`frame-src`; `'none'` when there are none). A changed address reloads the page so the new policy applies. A site that refuses to be framed shows its own refusal in the frame.
- A web-view slot shows "web page" instead of a row count.
- This is a release: new page behaviour and settings.

## 0.8.0 (2026-12-16)

- **TGIF works again.** TGIF's old `lastheard.php` page no longer has a table to read (its Live Watch page builds the table in the browser), so the TGIF slot showed nothing. A new feed type, **TGIF Live Watch** (`tgif`), reads TGIF's own live feed at `prime.tgif.network`: socket.io on the older Engine.IO 3 protocol (Last Heard sends the pings itself), the same empty-token handshake the site's page sends, then each key-up. A key-up shows live while on air and gets its duration when it ends; TGIF reuses a stream number for later key-ups, so each start after an end is a new row, and a new speaker on the same stream ends the last one. Callsign, name, talkgroup and talkgroup name come from the feed and the repeater's callsign goes in Via. **Past key-ups loaded on connect** asks TGIF for its backlog (TGIF may send none).
- **Ham United has a feed.** Ham United (`hamunited.com`, its own DMR network, HU-DMR) gets a feed type of its own, **Ham United dashboard** (`hu`): the dashboard's live-data address is checked every 10 s and its last 25 key-ups are read by column. The site gives local times with no zone, so the new **Site time zone** setting (default `America/Chicago`, daylight saving included) turns them into real times; if the node has no time zone data, the node's own time is used and the status says so. The site gives no durations. The default name is now "Ham United", as the site spells it.
- **Old settings move only if untouched.** A saved TGIF entry still on the old default (`html` with `lastheard.php`) moves to the new feed, and a Hams United entry still on the old empty JSON default moves to the Ham United feed (and its name, if it was still "Hams United"). Anything you changed is kept as it is. ASL3 is unchanged.
- This is a release: new feed types and settings.

## 0.7.1 (2026-12-16)

- **Hide / Show on the network cards.** Each network card on the Settings tab has a Hide button in its header that folds the card down to its name and status; Show opens it again. Only the fields are hidden: they are still saved, and Save, Undo and Remove work as before. The browser remembers which cards are folded (its own storage, nothing on the node). This is a release: new page behaviour.

## 0.7.0 (2026-12-16)

- **Now part of the suite.** The file follows the repo's rules (no comments, versioned file name) and installs like the other tools: `sudo python3 lastheard_v0_7_0_20261216.py --install` puts it in `/usr/local/lib/asl_dvs/lastheard`, links `/usr/local/bin/lastheard.py`, starts `lastheard.service` through the shared launcher and opens port 8992 in ufw or firewalld; `--uninstall` takes it away and keeps the settings. instmon can install and update it (instmon 2.127.0).
- **Settings moved** to `/etc/asl_dvs/lastheard.json` (0600) and the caches to `/run/asl_dvs/lastheard`. A 0.6.0 file in `/etc/lastheard/lastheard.json` is read once and the next Save writes the new place.
- **HTTPS** with the node's shared certificate (`/etc/asl_dvs/tls/node`, made once if the node has none), like Node Talker and Node Recorder. Plain HTTP is still answered from the Pi itself; from the network it is sent to the https address. The `--cert` and `--key` switches are gone. `"server": {"https": false}` in the settings file turns HTTPS off.
- **Login follows the suite's common model** (standard tier): 12 hours idle, the cookie renewed about hourly while in use, tokens kept only as hashes, a root password change ends every session, and **Log out ends every session** and every open live stream. Wrong passwords wait 5 s, doubling to 300 s, after 5 mistakes (was a flat 5 minutes). The checking of the password is the suite's shared one (PAM, else `/etc/shadow`).
- **Not open to the internet** by default: a request from outside the LAN or through a proxy is refused unless `"server": {"allow_wan": true}`.
- **Errors carry a `message`** like every other tool. Actions need the `X-Requested-With` header (was `X-LH`).
- **Fixed: a feed being restarted could still write.** After Save, an old feed that was waiting on the network could add rows or a status to the new one; a stopped feed now adds nothing, and its connection is closed at once so it ends quickly.
- **Fixed: a logged-out page kept its live stream.** The stream now checks its session every 15 seconds and ends when the session does (unless View without login is on).
- **Fixed: a table cell without `</td>`** (common on last-heard pages) was lost and moved every column after it one to the left.
- **Fixed: ASL3 rows of a long transmission** were marked as ended after 5 minutes while the station still talked; the ASL3 feed now ends its own rows, also when it stops.
- **Fixed: a blank number field** (poll, history, rows kept) refused the Save; it now keeps the saved value.
- **Fixed: "clear" for the AMI secret** only worked when the secret field was sent too.
- **Fixed: talkgroup names** were cached by network, so a changed names address kept the old names for a day; the cache now follows the address.
- **ASL3 AMI port** left at 0 (the new default) takes the port from `manager.conf`; before, 5038 was always used.
- Checks of the AMI user: a saved user without a secret takes the secret from `manager.conf` when the names match.
- **The shared Node Control look**: the suite's colours, Readex Pro, font sizes, amber title bar, upper-case tabs and buttons, cards and the shared login screen (`ci/check_repo.py` now checks it). The header says "Last Heard".
- Tests: `ci/test_lastheard.py` (parsers, settings, a fake Asterisk, a fake socket.io feed, login, logout and the live stream); Last Heard is in the server, security, install, page and logout tests.

## 0.6.0 (2026-12-16)

- Login with the root password, its own session cookie, optional HTTPS (`--cert`, `--key`), "View without login".

## 0.5.0 (2026-12-16)

- Settings tab: four slots, per-network feed settings, extra networks.

## 0.4.0 (2026-12-16)

- Hams United column and the "html" feed type (a last-heard page's table).

## 0.3.0 (2026-12-16)

- ASL3 column: this node's own key-ups through Asterisk's manager interface.

## 0.2.0 (2026-12-16)

- TGIF column and the "json" and "socketio" feed types.

## 0.1.0 (2026-12-16)

- First version: the server, the tabs and the live BrandMeister feed.
