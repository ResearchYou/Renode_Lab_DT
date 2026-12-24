#!/usr/bin/env bash
# bms10 final-image runs: reference on eight seeds, both repro firmwares on four seeds and
# the full mutation matrix on two seeds, at most two cluster runs at a time. Each task writes
# its collected results under ~/lab-runs/bms10/ and a one-line summary in the log given as $1.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
IMAGE="${IMAGE:-renode-lab/bms:bms10}"
RUNS="${BMS10_RUNS:-$HOME/lab-runs/bms10}"
MUT_DIR="$ROOT/trusted/mutations"
FARM=/tmp/opencode/bms10mut
PAR="${BMS10_PAR:-2}"
ONE=0
if [ "${1:-}" = "--one" ]; then
    ONE=1
    SUMMARY="${BMS10_SUMMARY:?}"
    set -- "$@"
    RUN_ID="$2"
    RUN_FW="$3"
    RUN_OUT="$4"
    RUN_ENV="${5:-}"
else
    SUMMARY="${1:-/tmp/opencode/bms10-final-summary.txt}"
fi

mkdir -p "$RUNS" "$FARM"
[ "$ONE" = 1 ] || : > "$SUMMARY"

run_one() {
    local id="$1" fw="$2" out="$3" envarg="${4:-}"
    local attempt rc
    for attempt in 1 2 3 4 5; do
        rm -rf "$out"
        rc=0
        if [ -n "$envarg" ]; then
            lab run --image "$IMAGE" --firmware "$fw" --id "$id" --out "$out" \
                --cpu 2 --mem 4Gi --collect /workspace/output --env "$envarg" \
                --cmd /workspace/scripts/entrypoint.sh >/dev/null 2>&1 || rc=$?
        else
            lab run --image "$IMAGE" --firmware "$fw" --id "$id" --out "$out" \
                --cpu 2 --mem 4Gi --collect /workspace/output \
                --cmd /workspace/scripts/entrypoint.sh >/dev/null 2>&1 || rc=$?
        fi
        if [ -f "$out/output/output/results.json" ] || [ -f "$out/output/results.json" ]; then
            break
        fi
        if [ "$rc" = 2 ] || [ "$rc" = 1 ] || [ "$rc" = 0 ]; then
            if [ "$attempt" = 1 ]; then
                echo "retry $id (no results, rc=$rc)" >> "$SUMMARY"
            fi
        fi
        sleep 5
        rc=$rc
    done
    local res="$out/output/output/results.json"
    [ -f "$res" ] || res="$out/output/results.json"
    local digest="" line
    digest=$(python3 -c 'import json,sys
try: print(json.load(open(sys.argv[1]))["image_id"])
except Exception: print("?")' "$out/metrics.json" 2>/dev/null)
    line=$(python3 - "$id" "$rc" "$digest" "$res" <<'PY'
import json,sys
rid,rc,digest,res=sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4]
try:
 d=json.load(open(res))
 failed=[c["id"] for c in d["checks"] if not c["passed"]]
 print(f"{rid} rc={rc} checks={len(d['checks'])-len(failed)}/{len(d['checks'])} failed={','.join(failed) or '-'} passed={d.get('passed')} image={digest}")
except Exception as e:
 print(f"{rid} rc={rc} image={digest} NO_RESULTS {e}")
PY
)
    echo "$line" >> "$SUMMARY"
}
if [ "$ONE" = 1 ]; then
    run_one "$RUN_ID" "$RUN_FW" "$RUN_OUT" "$RUN_ENV"
    exit 0
fi
export IMAGE RUNS MUT_DIR FARM SUMMARY
export BMS10_SUMMARY="$SUMMARY"

# Build local mutant copies (git apply each patch to reference/firmware).
for patch in "$MUT_DIR"/*.patch; do
    name=$(basename "$patch" .patch)
    rm -rf "$FARM/$name"
    cp -r "$ROOT/reference/firmware" "$FARM/$name"
    (cd "$FARM/$name" && git apply "$patch") || { echo "PATCH FAIL $name" >> "$SUMMARY"; rm -rf "$FARM/$name"; }
done

if [ -n "${BMS10_TASKS:-}" ]; then
    cp "$BMS10_TASKS" /tmp/opencode/bms10-tasks.txt
else
python3 - "$ROOT" "$RUNS" "$FARM" > /tmp/opencode/bms10-tasks.txt <<'PY'
import sys
root,runs,farm=sys.argv[1:4]
fws={'a':f'{root}/reference/repro-extra-get-bus','b':f'{root}/reference/repro-balance-refresh'}
lines=[]
lines.append(f"bms10-cancel\t{root}/reference/repro-cancel-during-discharge\t{runs}/bms10-cancel\tBMS_SEED=1")
# reference on eight seeds
for s in range(1,9):
    lines.append(f"bms10-ref{s}\t{root}/reference/firmware\t{runs}/ref{s}\tBMS_SEED={s}")
# two repro firmwares on four seeds each; seed 1 uses the canonical id/out
for key,fw in fws.items():
    for s in range(1,5):
        rid=f"bms10-repro-{key}" + ("" if s==1 else f"-s{s}")
        out=f"{runs}/{rid}"
        lines.append(f"{rid}\t{fw}\t{out}\tBMS_SEED={s}")
# full mutant matrix on two seeds
import pathlib
for seed in (1,2):
    for p in sorted(pathlib.Path(root,'trusted','mutations').glob('*.patch')):
        name=p.stem
        if not pathlib.Path(farm,name).is_dir():
            continue
        lines.append(f"bms10-m{seed}-{name}\t{farm}/{name}\t{runs}/m{seed}/{name}\tBMS_SEED={seed}")
print('\n'.join(lines))
PY
fi

cat /tmp/opencode/bms10-tasks.txt | while IFS=$'\t' read -r id fw out envarg; do
    printf '%s\0%s\0%s\0%s\0%s\0' "$id" "$fw" "$out" "$envarg" "$0"
done | xargs -0 -n5 -P"$PAR" bash -c 'script="$4"; exec bash "$script" --one "$0" "$1" "$2" "$3"'
echo DONE >> "$SUMMARY"
