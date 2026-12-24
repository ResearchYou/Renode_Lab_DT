#!/usr/bin/env bash
# Build and run the SkyPatch reference winter with one mutant patch applied.
#
#     bash trusted/tools/run_mutant.sh <name>
#
# Copies trusted/ and reference/ to $SP_MUT_WORK (default /tmp/sp-mutant-<name>), applies
# trusted/mutants/<name>.patch with patch -p1 (fails loudly if it does not apply), then runs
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
cd "$WORK"
if ! patch -p1 --batch --forward < "$PATCH"; then
    echo "mutant patch $NAME.patch did not apply cleanly" >&2
    exit 3
fi
echo "mutant=$NAME patch=applied"
STATION=reference bash "$WORK/trusted/tools/run_winter.sh"
