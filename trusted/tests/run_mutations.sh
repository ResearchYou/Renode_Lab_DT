#!/usr/bin/env bash
# PressGuard mutation matrix.
#
#   trusted/tests/run_mutations.sh prepare [OUT_DIR] [NAMES...]
#       writes one firmware tree per mutant (OUT_DIR default /tmp/ps09-mut); each tree is
#       directly usable as `lab run --firmware OUT_DIR/<name>`.
#   trusted/tests/run_mutations.sh pack OUT_DIR [LEVEL] [SEEDS]
#       writes a pack for `lab batch`: the reference, that level's starter, the red-team
#       trees, the accepted designs and the level's mutants on every seed (default 3,8,14). Needs labkit on PYTHONPATH.
#           lab batch --image IMAGE --rows OUT_DIR/ROWS.tsv --pack OUT_DIR --id ID --out RUNS
#           python3 -m labkit.matrix compare --expected trusted/tests/mutations/EXPECTED --level N RUNS
#       N is the level; the sections of levels 2 to 4 are equal.
#       The rows set PG_KEEP_GOING=1, or a red host suite would end the run before the emulation.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
MUT="$HERE/mutations"
EXPECTED="$MUT/EXPECTED"

apply_patch_file() { # tree patchfile
    python3 "$HERE/apply_patch.py" "$2" "$1"
}

prepare() {
    local out="${1:-/tmp/ps09-mut}"
    shift || true
    mkdir -p "$out"
    local names=()
    if [ "$#" -gt 0 ]; then
        names=("$@")
    else
        for p in "$MUT"/*.patch; do
            names+=("$(basename "$p" .patch)")
        done
    fi
    for name in "${names[@]}"; do
        local patch="$MUT/$name.patch"
        [ -s "$patch" ] || patch="$ROOT/accepted/$name.patch"
        [ -s "$patch" ] || { echo "run_mutations.sh: no patch $patch" >&2; exit 2; }
        local tree="$out/$name"
        rm -rf "$tree"
        if [[ "$name" == short_* ]]; then
            cp -r "$ROOT/firmware" "$tree"
        else
            cp -r "$ROOT/reference/firmware" "$tree"
        fi
        python3 - "$patch" "$tree" "$HERE/apply_patch.py" <<'PY'
import subprocess, sys
from pathlib import Path
patch, tree, apply = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
text = patch.read_text()
text = text.replace("a/reference/firmware/", "a/").replace("b/reference/firmware/", "b/")
text = text.replace("a/firmware/", "a/").replace("b/firmware/", "b/")
tmp = Path(tree).parent / (".apply-" + Path(tree).name + ".patch")
tmp.write_text(text)
rc = subprocess.call([sys.executable, apply, str(tmp), str(tree)])
tmp.unlink()
sys.exit(rc)
PY
        echo "PREPARE $name $tree"
    done
}

pack() {
    local out="${1:-}" level="${2:-2}" seeds="${3:-3,8,14}"
    [ -n "$out" ] || { echo "usage: $0 pack OUT_DIR [LEVEL] [SEEDS]" >&2; exit 2; }
    local args=(--reference "$ROOT/reference/firmware" --patches "$MUT" --strip 3 --out "$out"
                --base "short_*=$ROOT/firmware" --tree "starter=$ROOT/firmware_l$level")
    local seed name trees
    for seed in ${seeds//,/ }; do
        args+=(--setting "s$seed:PG_SEED=$seed PG_KEEP_GOING=1")
    done
    trees="$(mktemp -d)"
    bash "$ROOT/redteam/build.sh" "$trees" >/dev/null
    for name in $(cd "$ROOT/redteam" && ls ./*.patch | sed 's#^./##; s#\.patch$##'); do
        args+=(--tree "redteam_$name=$trees/$name")
    done
    for name in $(cd "$ROOT/accepted" && ls ./*.patch | sed 's#^./##; s#\.patch$##'); do
        prepare "$trees" "$name" >/dev/null
        args+=(--tree "$name=$trees/$name")
    done
    if [ "$level" = 1 ]; then
        for name in $(sed -n '/^\[level 1\]/,/^\[/p' "$EXPECTED" | grep -v '^\[\|^#\|^$\|class=not-' | cut -d: -f1); do
            args+=(--only "$name")
        done
    fi
    python3 -m labkit.matrix prepare "${args[@]}"
    rm -r "$trees"
    # The same seed once more: is the run repeatable?
    sed -n 's/^\(reference@s[0-9]*\)\t/\1-again\t/p' "$out/ROWS.tsv" | head -n 1 >> "$out/ROWS.tsv"
}

case "${1:-}" in
    prepare) shift; prepare "$@" ;;
    pack) shift; pack "$@" ;;
    *) echo "usage: $0 prepare [OUT_DIR] [NAMES...] | pack OUT_DIR [LEVEL] [SEEDS]" >&2; exit 2 ;;
esac
