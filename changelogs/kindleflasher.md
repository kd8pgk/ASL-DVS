# KindleFlasher changelog

Current file: `kindleflasher_v0_1_0_20261225.py`. Newest entries first.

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
