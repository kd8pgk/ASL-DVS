#!/bin/bash
# build.sh  v1.0 (2026-12-29)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-$HERE/work}"
OUT="${2:-$HERE/bin}"
JOBS="${JOBS:-$(nproc)}"
G4KLX="https://github.com/g4klx"
CM="https://github.com/juribeparada/MMDVM_CM.git"
CM_AT="7328c9e9532d29cf4d9d7d24541d57f825207be4"
STD17="-O2 -Wall -std=c++17 -Wno-psabi -MMD -MD -pthread"
STD11="-O2 -Wall -std=c++0x -pthread"

mkdir -p "$WORK" "$OUT"

fetch() {
    local dir="$WORK/$1"
    rm -rf "$dir"
    git init -q "$dir"
    git -C "$dir" remote add origin "$2"
    git -C "$dir" fetch -q --depth 1 origin "$3"
    git -C "$dir" checkout -q FETCH_HEAD
    [ "$(git -C "$dir" rev-parse HEAD)" = "$3" ]
}

build() {
    local name="$1" repo="$2" folder="$3" patch="$4" flags="$5"
    echo "== $name"
    git -C "$WORK/$repo" checkout -q -- .
    if [ -n "$patch" ]; then
        git -C "$WORK/$repo" apply "$HERE/patches/$patch"
    fi
    make -C "$WORK/$repo/$folder" --no-print-directory -j"$JOBS" "CFLAGS=$flags" "LDFLAGS=" > "$WORK/$name.log" 2>&1 || {
        tail -30 "$WORK/$name.log"
        exit 1
    }
    install -m 755 "$WORK/$repo/$folder/$name" "$OUT/$name"
}

fetch MMDVM-Host "$G4KLX/MMDVM-Host.git" c0fde1d4252dfd75b849b92e86dd7d6a7e265b13
fetch DMRGateway "$G4KLX/DMRGateway.git" 45135141068e2f3581806c5c1600237841daa93e
fetch YSFClients "$G4KLX/YSFClients.git" 2aaaa24188781aa687d10332ba63bcdd918c06e2
fetch NXDNClients "$G4KLX/NXDNClients.git" 89230860a19ebe2228179703314af538695f79b1
fetch P25Clients "$G4KLX/P25Clients.git" 0e549af0ff32ce2ca5c3f8ab499e75ee1f853241
fetch M17Gateway "$G4KLX/M17Gateway.git" c72b989248b14005215469aa24eccc120b46efaa
fetch MMDVM_CM "$CM" "$CM_AT"
fetch op25 https://github.com/boatbod/op25.git 3fbe8120ed38f4261cfd7c9b62d25d6e5a03d787

build MMDVM-Host MMDVM-Host . "" "-O2 -Wall -std=c++17 -Wno-psabi -pthread -MMD -MD"
build DMRGateway DMRGateway . 01-DMRGateway.patch "-O2 -Wall -std=c++0x -MMD -MD -pthread"
build YSFGateway YSFClients YSFGateway 02-YSFGateway.patch "$STD17"
build DMR2YSF MMDVM_CM DMR2YSF 03-DMR2YSF.patch "$STD11"
build NXDNGateway NXDNClients NXDNGateway 04-NXDNGateway.patch "$STD17"
build DMR2NXDN MMDVM_CM DMR2NXDN 05-DMR2NXDN.patch "$STD11"
build P25Gateway P25Clients P25Gateway 06-P25Gateway.patch "$STD17"
build DMR2P25 MMDVM_CM DMR2P25 07-DMR2P25.patch "$STD11"
build M17Gateway M17Gateway . 08-M17Gateway.patch "-O2 -Wall -std=c++17 -Wno-psabi -DHAVE_LOG_H -pthread"
build DMR2M17 MMDVM_CM DMR2M17 09-DMR2M17.patch "$STD11"

echo "Built in $OUT:"
ls -l "$OUT"
