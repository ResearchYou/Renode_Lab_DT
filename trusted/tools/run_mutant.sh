#!/usr/bin/env bash
# Build and run the SkyPatch reference winter with one mutant patch applied.
#
#     bash trusted/tools/run_mutant.sh <name>
#
# Copies trusted/ and reference/ to $SP_MUT_WORK (default /tmp/sp-mutant-<name>), applies
# trusted/mutants/<name>.patch with a small Python unified-diff applier (the image has no
# patch(1); git is also absent), fails loudly if it does not apply, then runs
# STATION=reference tools/run_winter.sh with $SP_WORK (default /tmp/sp-winter).
set -euo pipefail

NAME="${1:-}"
if [ -z "$NAME" ] || [ ! -f "$(dirname "${BASH_SOURCE[0]}")/../mutants/$NAME.patch" ]; then
    echo "usage: $0 <mutant-name> (see trusted/mutants/EXPECTED.md)" >&2
    exit 2
fi
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
ROOT="$(dirname "$TRUSTED")"
PATCH="$TRUSTED/mutants/$NAME.patch"
WORK="${SP_MUT_WORK:-/tmp/sp-mutant-$NAME}"
export SP_WORK="${SP_WORK:-/tmp/sp-winter}"

rm -rf "$WORK"
mkdir -p "$WORK"
cp -r "$ROOT/trusted" "$WORK/trusted"
cp -r "$ROOT/reference" "$WORK/reference"
if ! python3 - "$WORK" "$PATCH" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
lines = Path(sys.argv[2]).read_text().splitlines()
i = 0
while i < len(lines):
    if not lines[i].startswith('--- '):
        i += 1
        continue
    old_name = lines[i][4:].split('\t')[0]
    new_name = lines[i + 1][4:].split('\t')[0]
    rel = new_name[2:] if new_name.startswith('b/') else new_name
    i += 2
    hunks = []
    while i < len(lines) and not lines[i].startswith('--- '):
        if lines[i].startswith('@@'):
            i += 1
            old_block, new_block = [], []
            while i < len(lines) and not lines[i].startswith('@@') \
                    and not lines[i].startswith('--- '):
                ln = lines[i]
                if ln.startswith(' '):
                    old_block.append(ln[1:])
                    new_block.append(ln[1:])
                elif ln.startswith('-'):
                    old_block.append(ln[1:])
                elif ln.startswith('+'):
                    new_block.append(ln[1:])
                elif ln.startswith('\\'):
                    pass
                i += 1
            hunks.append((old_block, new_block))
        else:
            i += 1
    path = root / rel
    cur = path.read_text().splitlines()
    pos = 0
    for old_block, new_block in hunks:
        found = -1
        for start in range(pos, len(cur) - len(old_block) + 1):
            if cur[start:start + len(old_block)] == old_block:
                found = start
                break
        if found < 0:
            raise SystemExit(f"hunk not found in {rel}")
        cur[found:found + len(old_block)] = new_block
        pos = found + len(new_block)
    path.write_text('\n'.join(cur) + '\n')
PY
then
    echo "mutant patch $NAME.patch did not apply cleanly" >&2
    exit 3
fi
echo "mutant=$NAME patch=applied"
STATION=reference bash "$WORK/trusted/tools/run_winter.sh"
