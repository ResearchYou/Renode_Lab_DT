#!/usr/bin/env bash
# Run the hc-02c mutation matrix on the cluster (inside a lab job): every entry of
# trusted/mutations/EXPECTED (or the names given on the command line) is built at level 2
# with trusted/run_bc.sh and its FAIL check ids are compared with the expectation.
#
#   run_mutations.sh [NAMES...]
#
# Each mutation is a patch against reference/firmware, applied to a copy of it; `starter_no_lock`,
# `starter_no_cal` and `persona_min` patch a copy of firmware/, `starter` builds the untouched
# firmware/ and `reference` builds reference/firmware as it is. Two builds/runs go at a time, each
# in its own scratch directory.
#
# Prints one line per entry,
#   MUTATION <name>: expected FAIL <ids> got FAIL <ids> MATCH|MISMATCH
# then `MUTATIONS <k>/<n> MATCH`. Exit 1 on any MISMATCH, 2 on a bad name or a patch that
# does not apply.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"     # trusted/
REPO="$(cd "$HERE/.." && pwd)"
EXPECTED="$HERE/mutations/EXPECTED"
PATCHES="$HERE/mutations"
WORK="${MUT_WORK:-/tmp/halo-mut}"
PAR="${MUT_PAR:-2}"
# raw_science streams raw frames, so its Renode run can exceed the 300 s wall cap once the
# reference also pays the calibration/CRC work; allow mutation runs 600 s.
export RENODE_TIMEOUT_S="${RENODE_TIMEOUT_S:-600}"

if [ ! -s "$EXPECTED" ]; then
    echo "run_mutations.sh: no $EXPECTED" >&2
    exit 2
fi

names=()
expects=()
sometimes=()
while read -r name verdict rest || [ -n "${name:-}" ]; do
    [ -n "${name:-}" ] || continue
    # One line per row: "NAME L2 FAIL: <must-fail ids> [sometimes: <some-phase ids> (why)]"
    # or "NAME L2 SURVIVES (defect): <why>". `sometimes:` checks may appear in a run's got list
    # but are not required; every must-fail id is required and nothing else may fail.
    must="${rest%%sometimes:*}"
    ids="$(printf '%s %s' "$verdict" "$must" | sed -n 's/^L[12] FAIL: *//p')"
    if [ "$ids" = "-" ] || [ "$ids" = "none" ]; then
        ids=""
    fi
    ids="$(printf '%s' "$ids" | xargs 2>/dev/null || true)"
    some=""
    case "$rest" in
        *sometimes:*)
            some="$(printf '%s' "$rest" | sed 's/.*sometimes: *//; s/(.*//')"
            some="$(printf '%s' "$some" | xargs 2>/dev/null || true)"
            ;;
    esac
    names+=("$name")
    expects+=("$ids")
    sometimes+=("$some")
done < "$EXPECTED"

if [ "$#" -gt 0 ]; then
    selected=("$@")
else
    selected=("${names[@]}")
fi

lookup() {
    local want="$1" i
    for i in "${!names[@]}"; do
        if [ "${names[$i]}" = "$want" ]; then
            printf '%s' "${expects[$i]}"
            return 0
        fi
    done
    return 1
}

lookup_some() {
    local want="$1" i
    for i in "${!names[@]}"; do
        if [ "${names[$i]}" = "$want" ]; then
            printf '%s' "${sometimes[$i]}"
            return 0
        fi
    done
    return 1
}

rm -rf "$WORK"
mkdir -p "$WORK"

# All rows of one matrix run use the same BC plan (same level and HALO_PHASE_US). Build it
# once and share the build directory; FC builds still run per row.
BC_SHARED=""
if [ -z "${MUT_NO_SHARE_BC:-}" ]; then
    BC_SHARED="$WORK/b-bc-shared"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$BC_SHARED" bc -- \
        -DHALO_SCI_N="${SCI_N:-512}" -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US="${HALO_PHASE_US:-0}" \
        > "$WORK/build-bc-shared.log" 2>&1) || {
        tail -30 "$WORK/build-bc-shared.log"
        exit 1
    }
fi
export BC_SHARED
FC_SHARED_BUILD=""
FC_SRC_SHARED=""
if [ -z "${MUT_NO_SHARE_FC:-}" ]; then
    FC_SHARED_BUILD="$WORK/b-fc-shared"
    FC_SRC_SHARED="$WORK/fc-src"
fi
export FC_SHARED_BUILD FC_SRC_SHARED

# apply_patch DIR PATCHFILE: a strict unified diff of a copy of reference/firmware (`diff -u`,
# A path `a/...`, B path `b/...`); -p1 applies it inside DIR. The image has no `patch`.
apply_patch() {
    python3 - "$1" "$2" <<'PY'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
text = Path(sys.argv[2]).read_text(encoding="utf-8", errors="replace")
hunks: dict[str, list[tuple[int, list[str], list[str]]]] = {}
old_path = None
lines = text.splitlines(keepends=True)
i = 0
while i < len(lines):
    line = lines[i]
    if line.startswith("--- "):
        old_path = line[4:].split("\t")[0].strip()
        hunks.setdefault(old_path, [])
        i += 1
        continue
    if line.startswith("+++ "):
        i += 1
        continue
    m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
    if m:
        start = int(m.group(1))
        old = []
        new = []
        i += 1
        while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "+++ ")):
            h = lines[i]
            if h.startswith("\\"):
                # "No newline at end of file": the previous line of both sides has no "\n".
                if old and old[-1].endswith("\n"):
                    old[-1] = old[-1][:-1]
                if new and new[-1].endswith("\n"):
                    new[-1] = new[-1][:-1]
                i += 1
                continue
            tag, body = h[:1], h[1:]
            if tag in (" ", "-"):
                old.append(body)
            if tag in (" ", "+"):
                new.append(body)
            i += 1
        hunks[old_path].append((start, old, new))
        continue
    i += 1

for old_path, hs in hunks.items():
    rel = old_path[2:] if old_path.startswith(("a/", "b/")) else old_path
    p = root / rel
    if not p.is_file():
        sys.exit(f"patch: no file {rel}")
    src = p.read_text(encoding="utf-8").splitlines(keepends=True)
    out: list[str] = []
    cur = 0
    for start, old, new in sorted(hs, key=lambda h: h[0]):
        pos = start - 1
        if src[pos:pos + len(old)] != old:
            sys.exit(f"patch: hunk mismatch in {rel} at line {start}")
        out.extend(src[cur:pos])
        out.extend(new)
        cur = pos + len(old)
    out.extend(src[cur:])
    p.write_text("".join(out), encoding="utf-8")
PY
}

run_one() { # name
    local name="$1" ids some dir="$WORK/fc-$name" log="$WORK/log-$name.txt"
    local rc=0
    ids="$(lookup "$name")" || { echo "run_mutations.sh: unknown name: $name" >&2; return 2; }
    some="$(lookup_some "$name" || true)"
    case "$name" in
        starter)   dir="$REPO/firmware" ;;
        reference) dir="$REPO/reference/firmware" ;;
        starter_no_lock|starter_no_cal|persona_min) base="$REPO/firmware" ;;
        *)         base="$REPO/reference/firmware" ;;
    esac
    case "$name" in
        starter|reference) ;;
        *)
            if [ ! -s "$PATCHES/$name.patch" ]; then
                echo "run_mutations.sh: no patch $PATCHES/$name.patch" >&2
                return 2
            fi
            cp -r "$base" "$dir"
            if ! apply_patch "$dir" "$PATCHES/$name.patch" > "$WORK/patch-$name.txt" 2>&1; then
                echo "run_mutations.sh: patch $name does not apply:" >&2
                cat "$WORK/patch-$name.txt" >&2
                return 2
            fi
            ;;
    esac
    LEVEL=2 FC_DIR="$dir" BC_DIR="$BC_SHARED" WORK="$WORK/work-$name" bash "$HERE/run_bc.sh" > "$log" 2>&1 || rc=$?
    local got exp
    got="$(sed -n '/^== checks/,$p' "$log" | awk -F: '$2 ~ /^ FAIL/ {gsub(/ /, "", $1); printf "%s%s", sep, $1; sep=" "}')"
    exp="$ids"
    if [ -n "$some" ]; then
        exp="${ids:+$ids }sometimes: $some"
    fi
    local ok=1 id
    for id in $ids; do
        case " ${got} " in *" $id "*) ;; *) ok=0 ;; esac
    done
    for id in $got; do
        case " ${ids} ${some} " in *" $id "*) ;; *) ok=0 ;; esac
    done
    if [ "$got" = "" ] && [ "$ids" = "" ] && [ -z "$some" ]; then
        ok=1
    fi
    if [ "$ok" = 1 ] && [ -z "$ids" ] && [ -n "$got" ]; then
        ok=1  # only sometimes checks failed: no must-fail required
    fi
    if [ "$ok" = 1 ]; then
        printf "MUTATION %s: expected FAIL %s got FAIL %s MATCH\n" "$name" "${exp:-none}" "${got:-none}" \
            > "$WORK/result-$name.txt"
    else
        printf 'MUTATION %s: expected FAIL %s got FAIL %s MISMATCH\n' "$name" "${exp:-none}" "${got:-none}" \
            > "$WORK/result-$name.txt"
    fi
    return 0
}

rc=0
pids=()
for name in "${selected[@]}"; do
    run_one "$name" &
    pids+=($!)
    if [ "${#pids[@]}" -ge "$PAR" ]; then
        for pid in "${pids[@]}"; do
            wait "$pid" || rc=$?
        done
        pids=()
    fi
done
for pid in "${pids[@]}"; do
    wait "$pid" || rc=$?
done
if [ "$rc" -ne 0 ]; then
    exit "$rc"
fi

match=0
for name in "${selected[@]}"; do
    line="$(cat "$WORK/result-$name.txt")"
    echo "$line"
    case "$line" in
        *" MATCH") match=$((match + 1)) ;;
    esac
done
echo "MUTATIONS $match/${#selected[@]} MATCH"
[ "$match" -eq "${#selected[@]}" ]