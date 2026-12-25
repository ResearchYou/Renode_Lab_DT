#!/usr/bin/env bash
# Select one level's starter and statement at image build time.
#
#     select_level.sh WORKSPACE LEVEL
#
# WORKSPACE holds firmware_l1 .. firmware_l4 (one starter per level) and problem_seed with one
# statement per level (problem-l1.md .. problem-l4.md). Afterwards WORKSPACE/firmware and
# WORKSPACE/firmware_seed are the level's starter, problem_seed/problem.md is its statement,
# problem_seed/LEVEL.md names the level, and no other level's starter or statement is left: a
# higher level's starter contains the finished modules of the lower ones.
set -euo pipefail

if [ "$#" -ne 2 ]; then
    echo "usage: $0 WORKSPACE LEVEL" >&2
    exit 2
fi
WS="$1"
LEVEL="$2"
case "$LEVEL" in
    1) ASKED='twohand.c, valvemon.c and crossmon.c' ;;
    2) ASKED='supervision.c and the open functions of pg_codec.c' ;;
    3) ASKED='inputs.c and pg_scan() in scan.c' ;;
    4) ASKED='pg_stroke_step() in stroke.c' ;;
    *) echo "PG_LEVEL must be 1, 2, 3 or 4: $LEVEL" >&2; exit 1 ;;
esac

test -f "$WS/firmware_l$LEVEL/src/main.c"
test -f "$WS/problem_seed/problem-l$LEVEL.md"
rm -rf "$WS/firmware" "$WS/firmware_seed"
cp -r "$WS/firmware_l$LEVEL" "$WS/firmware"
cp -r "$WS/firmware_l$LEVEL" "$WS/firmware_seed"
rm -rf "$WS/firmware_l1" "$WS/firmware_l2" "$WS/firmware_l3" "$WS/firmware_l4"
cp "$WS/problem_seed/problem-l$LEVEL.md" "$WS/problem_seed/problem.md.new"
rm -f "$WS/problem_seed/problem.md" "$WS/problem_seed"/problem-l[1-4].md
mv "$WS/problem_seed/problem.md.new" "$WS/problem_seed/problem.md"
printf 'This session runs level %s of 4. You write %s. Everything else in firmware/ is given complete. All 16 checks are graded.\n' \
    "$LEVEL" "$ASKED" > "$WS/problem_seed/LEVEL.md"
