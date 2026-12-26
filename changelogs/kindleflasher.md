# KindleFlasher changelog

Current file: `kindleflasher_v0_2_0_20261226.py`. Newest entries first.

## 0.2.0 (2026-12-26)

An SSH tab: the steps that get ssh running, and a terminal to the Kindle. This is a release: new routes and page logic.

- **SSH tab:** Jailbreak, Install USB network and Connect over USB, the same step cards as on the Steps tab, so both always agree. Above them it lists the steps that come first, with their state, and says what is next.
- **Kindle terminal:** a root shell on the Kindle over ssh, with the login key this tool made. It opens once Connect over USB has passed. **Fill the window** makes it as large as the browser window, **Copy** takes the selection or the last 200 lines, and a reloaded page picks up the open terminal again.
- The page says when there is no system backup yet, and that nothing should be changed before it passes.
- ssh's own `~` escape is off, so Kindle commands that start with `~` arrive as typed.
- One terminal at a time. It closes when you log out, disconnect, start over or stop the tool, after 2 hours without typing, and after 10 minutes with no page showing it. Waiting for output does not extend the login. What is typed and shown is not written to the log.
- An open terminal holds off the 6 hour limit on the temporary address.
- Uses xterm.js 5.3.0 and its fit add-on, the same embedded copies as Terminal Monitor.
- **Start over** is refused until this PC's network is back, as in RouterFlasher 0.2.11.
- **Windows** gets the terminal without live resizing; not tested.

## 0.1.1 (2026-12-26)

Fixes from an outside review of 0.1.0. This is a release: behaviour changed.

- **Network:** the change is noted on disk before the port is touched, and nothing is changed if it cannot be noted. A Connect over USB that fails puts the port back at once, NetworkManager included (0.1.0 could leave the port unmanaged). A port NetworkManager did not manage before is left that way. Restoring checks the result instead of guessing.
- **The 6 hour limit** on the temporary address waits while a job runs, so it cannot cut a long backup.
- **Copies on the PC** are in a folder that ends in `.incomplete` until every check passes. The backup's manifest also lists the partition sizes, what was left out, what differed, and that putting it back has not been tested. The step is now called System backup.
- **USBNetwork files:** the login keys and the config are replaced in one move and read back; the first config is kept as `config.orig`. Addresses in it that cannot be used are replaced.
- **Saved progress** that is damaged is set aside as `state.json.damaged` (0.1.0 could fail to start).
- **Downloads:** a redirect is checked before it is followed.
- **Requests** with a negative or unreadable length are refused, and `Origin` must match the page's own address and port.
- A typed serial number is a warning, not a pass. A job that returns no result fails. The report starts with what was skipped, warned about or only confirmed by you.

## 0.1.0 (2026-12-25)

First version. A checklist of tests that opens an Amazon Kindle Keyboard (3rd generation, Wi-Fi only, D00901, serial B008), which Amazon no longer supports. Built from RouterFlasher's page, login, job runner and logs. Runs on a PC, port 5556, 127.0.0.1 only.

- **Steps:** check this PC, find the Kindle, copy your files, update to 3.4.3, jailbreak, install USB network, connect over USB, look inside, full backup, disconnect, report. A step stays locked until the ones before it pass.
- **Updates in order.** Amazon's files are downloaded in your own browser and added by path. Each is checked for the Kindle 3 mark, the B008 device code, its built-in checksum and the builds it accepts; only the next one can be copied. No hash published by Amazon is known, so the page says so and asks for a tick.
- **Jailbreak 0.13.N and USBNetwork 0.57.N** come from MobileRead with pinned SHA-256 values for the archive and the file inside.
- **USB network:** a login key for this PC, another address when 192.168.2.x is in use, SSH over Wi-Fi left off, and the Kindle's own host keys instead of the ones every copy of USBNetwork shares (the old ones are kept as `.orig`).
- **Full backup:** the start-up area and the system partitions, read over SSH and compared by hash. Kept on the PC, readable only by its owner.
- The full serial number is never shown and is shortened in the logs.
- **Tests:** `ci/test_kindleflasher.py`, and `kindlelab/run.py`, which clicks through every step in Chromium against a test Kindle (network namespace, dropbear).
- **Not yet done:** a run on a real Kindle, and any run on Windows.
