#!/bin/bash
# run.sh  v1.0 (2026-12-30)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../../../.." && pwd)"
if [ $# -lt 3 ]; then
    echo "Usage: BIN=/path/to/bin run.sh OUT_FOLDER real|night|early|pending|voice TEST..."
    exit 2
fi
mkdir -p "$1"
NIGHT_OUT="$(cd "$1" && pwd)"
export NIGHT_OUT
case "$2" in
    real) SCRIPT="$REPO/ci/test_dmrgate.py" ;;
    night | early | pending | voice) SCRIPT="$HERE/$2.py" ;;
    *) echo "No such test file: $2"; exit 2 ;;
esac
LOG="$NIGHT_OUT/$2_$3.log"
shift 2
for name in MMDVM-Host DMRGateway YSFGateway DMR2YSF NXDNGateway DMR2NXDN P25Gateway DMR2P25 M17Gateway DMR2M17 DStarGateway DMR2DSTAR; do
    key="$(echo "$name" | tr '[:lower:]' '[:upper:]' | tr -d '-')"
    export "ASL_TEST_$key=$BIN/$name"
done
cd "$REPO" || exit 1
timeout "${LIMIT:-900}" unshare -n python3 "$HERE/lo.py" python3 "$SCRIPT" "$@" > "$LOG" 2>&1
code=$?
echo "exit $code" >> "$LOG"
echo "$LOG: exit $code"
exit $code
