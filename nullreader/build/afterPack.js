const fs = require('node:fs');
const path = require('node:path');
const { flipFuses, FuseV1Options, FuseVersion } = require('@electron/fuses');

const WRAPPER = `#!/bin/sh
DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
BIN="$DIR/nullreader-bin"
if [ -n "$NULLREADER_PRELAUNCH_DIR" ]; then
  exec "$BIN" "$@"
fi
UID_N=$(id -u)
if [ -d /dev/shm ] && [ -w /dev/shm ]; then
  BASE=/dev/shm
else
  BASE=\${TMPDIR:-/tmp}
fi
if [ -z "$NULLREADER_REAL_HOME" ]; then
  NULLREADER_REAL_HOME="$HOME"
fi
export NULLREADER_REAL_HOME
if [ -z "$NULLREADER_REAL_CONFIG" ]; then
  NULLREADER_REAL_CONFIG="\${XDG_CONFIG_HOME:-$NULLREADER_REAL_HOME/.config}"
fi
export NULLREADER_REAL_CONFIG
NR_DIR=$(mktemp -d "$BASE/null-reader-$UID_N-$$-XXXXXX" 2>/dev/null) || exec "$BIN" "$@"
chmod 700 "$NR_DIR"
for s in home config cache data state chromium session temp; do
  mkdir -m 700 "$NR_DIR/$s"
done
echo $$ > "$NR_DIR/pid"
chmod 600 "$NR_DIR/pid"
export HOME="$NR_DIR/home"
export XDG_CONFIG_HOME="$NR_DIR/config"
export XDG_CACHE_HOME="$NR_DIR/cache"
export XDG_DATA_HOME="$NR_DIR/data"
export XDG_STATE_HOME="$NR_DIR/state"
export TMPDIR="$NR_DIR/temp"
export NULLREADER_PRELAUNCH_DIR="$NR_DIR"
exec "$BIN" "$@"
`;

const FUSES = {
  version: FuseVersion.V1,
  [FuseV1Options.RunAsNode]: false,
  [FuseV1Options.EnableCookieEncryption]: true,
  [FuseV1Options.EnableNodeOptionsEnvironmentVariable]: false,
  [FuseV1Options.EnableNodeCliInspectArguments]: false,
  [FuseV1Options.EnableEmbeddedAsarIntegrityValidation]: true,
  [FuseV1Options.OnlyLoadAppFromAsar]: true,
  [FuseV1Options.GrantFileProtocolExtraPrivileges]: true,
};

module.exports = async function afterPack(context) {
  if (context.electronPlatformName === 'win32') {
    await flipFuses(path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.exe`), FUSES);
    return;
  }
  if (context.electronPlatformName !== 'linux') return;
  const name = context.packager.executableName;
  const bin = path.join(context.appOutDir, name);
  await flipFuses(bin, FUSES);
  const real = path.join(context.appOutDir, `${name}-bin`);
  fs.renameSync(bin, real);
  fs.writeFileSync(bin, WRAPPER, { mode: 0o755 });
};
