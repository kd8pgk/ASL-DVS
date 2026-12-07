# SysMon: removed tabs

Code taken out of SysMon on 2026-12-07, kept here as it was so a tab can be
brought back or reused. Nothing in this folder is installed or run.

| Folder | Taken from | Removed in |
| --- | --- | --- |
| `full/dvsm/` | `sysmon_v6_13_111_20261207.py` | `sysmon_v6_13_112_20261207.py` |
| `full/security/` | `sysmon_v6_13_111_20261207.py` | `sysmon_v6_13_112_20261207.py` |
| `full/console/` | `sysmon_v6_13_111_20261207.py` and `sysmon_v6_13_112_20261207.py` | `sysmon_v6_13_112_20261207.py` and `sysmon_v6_13_113_20261207.py` |
| `pi02w/dvsm/` | `sysmon_pi02w_v6_13_98_20261201.py` | `sysmon_pi02w_v6_13_99_20261207.py` (merged together with 6.13.100-pi02w) |

Each folder holds the parts of the tool that were removed, in the order they
stood in the file:

- `panel.html`: the tab button, the tab's panel and its Edit-tab checkbox.
- `style.css`: page styles nothing else used.
- `page.js`: the tab's page script, and helpers nothing else used.
- `server.py.txt`: the routes, their table lines and the Python only they
  used. It is plain text so the repository checks do not treat it as a tool.

Helpers that other tabs still use stayed in SysMon and are not copied here:
for example the DVSM card helpers (`_dvsmRenderAccount`, `_dvsmRenderCompat`,
`dvsmReveal`) and the `_dvsm_read_*` readers in the full build. The Pi Zero 2 W
copy has them, because nothing else in that build used them.

The console's terminal files (`xterm.js`, `xterm.css`, `addon-fit.js`, from
the xterm.js project) are in `full/console/server.py.txt`, encoded, in
`_CON_ASSETS_B64`.
The whole files are also in the git history under the names above.
