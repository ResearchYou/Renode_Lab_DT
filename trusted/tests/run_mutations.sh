#!/usr/bin/env bash
# Apply each ps-05 reference mutation patch to a copy of reference/ under /tmp, run the three
# segments with the mutated copy and validate the logs; print one table line per mutation.
#     trusted/tests/run_mutations.sh [SEED]
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SEED="${1:-1}"
MUT="${MUT_DIR:-/tmp/ps05-mut}"
OUT="/tmp/ps05-mut-results"
rm -rf "$MUT" "$OUT"; mkdir -p "$MUT" "$OUT"
status=0
ONLY="${MUT_ONLY:-}"
for spec in \
    "native_suite:native-suite" \
    "curtain_share:curtain-share" \
    "comm_detect:comm-detect" \
    "valve_monitor:valve-monitor"; do
    if [ -n "$ONLY" ] && [ "${spec%%:*}" != "$ONLY" ]; then
        continue
    fi
    name="${spec%%:*}"
    expected="${spec##*:}"
    patch="$ROOT/trusted/tests/mutations/$name.patch"
    d="$MUT/$name"
    mkdir -p "$d"
    cp -r "$ROOT/reference" "$d/reference"
    if command -v patch >/dev/null 2>&1; then
        (cd "$d" && patch -p1 <"$patch") >"$d/patch.log" 2>&1
        prc=$?
    else
        python3 "$ROOT/trusted/tests/apply_patch.py" "$patch" "$d" >"$d/patch.log" 2>&1
        prc=$?
    fi
    if [ "$prc" -ne 0 ]; then
        echo "MUTATION $name expected=$expected patch=FAIL"
        cat "$d/patch.log"
        status=1; continue
    fi
    PG_WORK="$d/pg" CH_DIR="$d/reference/firmware" bash "$ROOT/trusted/tools/run_segments.sh" \
        "$SEED" --serial >"$d/segments.log" 2>&1
    seg_rc=$?
    python3 "$ROOT/trusted/tools/validate.py" "$d/pg" -o "$OUT/$name" \
        >"$d/validate.log" 2>&1
    val_rc=$?
    failed=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(",".join(c["id"] for c in d["checks"] if not c["passed"]) or "-")' "$OUT/$name/results.json" 2>/dev/null || echo "no-results")
    echo "MUTATION $name expected=$expected failed=$failed run-segments-rc=$seg_rc validate-rc=$val_rc"
    grep '^validate: ' "$d/validate.log" | sed "s/^/  $name /"
    if [ "$failed" != "$expected" ]; then
        status=1
    fi
done
exit "$status"
