#!/usr/bin/env bash
# The steps on the participant's file that run as the participant user, in the scratch
# directory participant_build.py made. Trusted copy: that user can read it, not change it.
#
#   participant_steps.sh host FIRMWARE_DIR OUT       compile, inspect, link suite_child
#   participant_steps.sh inspect-tag FIRMWARE_DIR TAG_BUILD_DIR TOOL_PREFIX
#
# Exit code: 0 done, 10 the object was refused (the reason is printed), 20 the tag
# object could not be read, anything else a failed compilation.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=docker/scripts/inspect_object.sh
source "$HERE/inspect_object.sh"
FIRMWARE_DIR="$2"

case "$1" in
host)
    OUT="$3"
    mkdir -p "$OUT"
    gcc -std=c17 -O2 -Wall -Wextra -Werror \
        -I "$FIRMWARE_DIR/include" \
        -c "$FIRMWARE_DIR/ghost_protocol.c" \
        -o "$OUT/ghost_protocol.o" || exit 1
    # Before linking: a constructor or a local memcmp would run without being called.
    inspect_participant_object "$OUT/ghost_protocol.o" "$FIRMWARE_DIR" || exit 10
    gcc -std=gnu17 -O2 -Wall -Wextra -Werror \
        -I "$FIRMWARE_DIR/include" \
        "$OUT/ghost_protocol.o" "$HERE/suite_child.c" \
        -o "$OUT/suite_child" || exit 1
    ;;
inspect-tag)
    TAG_DIR="$3"
    OBJECT="$TAG_DIR/CMakeFiles/app.dir/ghost_protocol.c.obj"
    [ -f "$OBJECT" ] || { echo "no object $OBJECT"; exit 20; }
    python3 -I "$HERE/preprocess_tag_source.py" "$TAG_DIR/compile_commands.json" \
        "$TAG_DIR/ghost_protocol.i" || exit 20
    inspect_tag_object "$OBJECT" "$FIRMWARE_DIR" "$TAG_DIR/ghost_protocol.i" "$4" || exit 10
    ;;
*)
    echo "unknown step $1"
    exit 20
    ;;
esac
