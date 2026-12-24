#!/usr/bin/env bash
# Build what is not built, generate the .resc and run one VanGate shift headless under Renode.
#
#     run_shift.sh GW_DIR SEED SECONDS OUT_DIR [CMAKE_OPT ...]
#
# Leaves OUT_DIR/n0.log ... n4.log, vangate.resc, meta.json, metrics.json, renode.time.
# Env: VG_LEAKY=1 builds smoke_gw with LEAKY=1; VG_WORK (default /tmp/vg-work) is the build dir.
# Extra CMAKE_OPT arguments are passed to west as -- -D<option>.
set -euo pipefail

if [ "$#" -lt 4 ]; then
    echo "usage: run_shift.sh GW_DIR SEED SECONDS OUT_DIR [CMAKE_OPT ...]" >&2
    exit 2
fi

GW_DIR="$(cd "$1" && pwd)"
SEED="$2"
SECONDS_RUN="$3"
OUT_DIR="$4"
shift 4
CMAKE_OPTS=("$@")
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"
WORK="${VG_WORK:-/tmp/vg-work}"
LEAKY="${VG_LEAKY:-0}"
TOTAL_START="$(date +%s.%N)"
BUILD_START="$TOTAL_START"
GW_NAME="$(basename "$GW_DIR")"
GW_OPT_TAG="$(printf '%s' "${CMAKE_OPTS[*]:-}" | cksum | awk '{print $1}')"

mkdir -p "$WORK"

build_fail() {
    local log="$1"
    echo "build failed ($log):" >&2
    grep -m 20 -E "error:|undefined reference" "$log" >&2 || tail -n 30 "$log" >&2
    exit 1
}

NODE_BUILD="$WORK/build/node"
NODE_ELF="$NODE_BUILD/zephyr/zephyr.elf"
if [ ! -f "$NODE_ELF" ]; then
    "$WEST" build -p always -b stm32f4_disco -d "$NODE_BUILD" "$TRUSTED/node" \
        -- -DUSER_CACHE_DIR="$WORK/zcache" >"$WORK/node.build.log" 2>&1 || build_fail "$WORK/node.build.log"
fi

GW_SUFFIX=""
[ "$LEAKY" = "1" ] && GW_SUFFIX="-leaky"
GW_BUILD="$WORK/build/gw-$GW_NAME$GW_SUFFIX-$GW_OPT_TAG"
GW_ELF="$GW_BUILD/zephyr/zephyr.elf"
if [ ! -f "$GW_ELF" ]; then
    EXTRA=()
    if [ "$GW_NAME" = "smoke_gw" ]; then
        EXTRA+=("-DLEAKY=$LEAKY")
    fi
    for opt in "${CMAKE_OPTS[@]:-}"; do
        [ -n "$opt" ] && EXTRA+=("-D$opt")
    done
    "$WEST" build -p always -b stm32f4_disco -d "$GW_BUILD" "$GW_DIR" \
        -- -DUSER_CACHE_DIR="$WORK/zcache" "${EXTRA[@]}" \
        >"$WORK/$GW_NAME$GW_SUFFIX-$GW_OPT_TAG.build.log" 2>&1 \
        || build_fail "$WORK/$GW_NAME$GW_SUFFIX-$GW_OPT_TAG.build.log"
fi
BUILD_END="$(date +%s.%N)"

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"
VG_NODE_ELF="$NODE_ELF" python3 "$TOOLS/gen_resc.py" "$SEED" "$SECONDS_RUN" "$GW_ELF" "$OUT_DIR" \
    >"$OUT_DIR/gen_resc.out"

RENODE_START="$(date +%s.%N)"
set +e
/usr/bin/time -v -o "$OUT_DIR/renode.time" timeout 1500 renode --disable-xwt --console --plain \
    "$OUT_DIR/vangate.resc" >"$OUT_DIR/renode.log" 2>&1 < /dev/null
RENODE_RC=$?
set -e
RENODE_END="$(date +%s.%N)"

python3 - "$OUT_DIR" "$SEED" "$SECONDS_RUN" "$GW_NAME" "$LEAKY" "$RENODE_RC" \
    "$TOTAL_START" "$BUILD_END" "$RENODE_START" "$RENODE_END" "${CMAKE_OPTS[*]:-}" <<'PY'
import json
import re
import sys
from pathlib import Path

out_dir = Path(sys.argv[1])
seed = int(sys.argv[2])
seconds = float(sys.argv[3])
gw_name = sys.argv[4]
leaky = sys.argv[5] == "1"
rc = int(sys.argv[6])
total_start, build_end, renode_start, renode_end = map(float, sys.argv[7:11])
cmake_opts = sys.argv[11] if len(sys.argv) > 11 else ""

elapsed_s = None
peak_kb = None
time_file = out_dir / "renode.time"
if time_file.is_file():
    text = time_file.read_text(errors="replace")
    m = re.search(r"Elapsed \(wall clock\) time.*?:\s*([0-9:.]+)", text)
    if m:
        parts = m.group(1).split(":")
        if len(parts) == 2:
            elapsed_s = int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            elapsed_s = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        else:
            elapsed_s = float(parts[0])
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    if m:
        peak_kb = int(m.group(1))
if elapsed_s is None:
    elapsed_s = renode_end - renode_start
if gw_name == "quiet_gw":
    mode = "quiet"
elif gw_name == "smoke_gw":
    mode = "leaky" if leaky else "smoke"
else:
    mode = gw_name
metrics = {
    "seed": seed,
    "virtual_seconds": seconds,
    "gateway": mode,
    "cmake_opts": cmake_opts,
    "renode_rc": rc,
    "build_wall_s": round(build_end - total_start, 3),
    "renode_wall_s": round(elapsed_s, 3),
    "renode_wall_script_s": round(renode_end - renode_start, 3),
    "total_wall_s": round(renode_end - total_start, 3),
    "peak_rss_kb": peak_kb,
    "peak_rss_mb": round(peak_kb / 1024.0, 1) if peak_kb else None,
    "virtual_to_wall": round(seconds / elapsed_s, 3) if elapsed_s > 0 else None,
    "virtual_to_total_wall": round(seconds / (renode_end - total_start), 3)
    if renode_end > total_start else None,
}
(out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
meta_file = out_dir / "meta.json"
meta = json.loads(meta_file.read_text()) if meta_file.is_file() else {}
meta.update({"seed": seed, "seconds": seconds, "gateway": mode, "renode_rc": rc,
              "cmake_opts": cmake_opts})
meta_file.write_text(json.dumps(meta, indent=2) + "\n")
print("METRICS " + json.dumps(metrics))
PY

missing=0
for n in 0 1 2 3 4; do
    if [ ! -f "$OUT_DIR/n$n.log" ]; then
        echo "missing $OUT_DIR/n$n.log" >&2
        missing=1
    fi
done
if [ "$RENODE_RC" -ne 0 ]; then
    echo "renode exited with $RENODE_RC; last lines:" >&2
    tail -n 20 "$OUT_DIR/renode.log" >&2
fi
[ "$RENODE_RC" -eq 0 ] && [ "$missing" -eq 0 ]