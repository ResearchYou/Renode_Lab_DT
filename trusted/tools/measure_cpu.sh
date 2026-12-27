#!/bin/bash
# One pod, no image: build the references (and mutants of trusted/mutations) on the trapped kernel
# and fly them through the grader's own run (labkit.resc.run_renode), for the processor budgets.
#   measure_cpu.sh LEVEL[:PATCH]:SEED,SEED,... ...      (from the unpacked tree)
# TC_TRACE=40 writes the plan's trace line as run_cluster.sh did; each oven.log is kept as
# output/<name>-s<seed>.log, to compare with another run.
set -u
root=$(cd "$(dirname "$0")/../.." && pwd)
out=/workspace/output
mkdir -p $out /tmp/m
git -C "$ZEPHYR_BASE" apply "$root/trusted/kernel/usage_isr_trap.patch" \
    "$root/trusted/kernel/thread_create_isr_trap.patch" || exit 1
for spec in "$@"; do
  IFS=: read -r level patch seeds <<< "$spec"
  [ -z "$seeds" ] && { seeds=$patch; patch=""; }
  name=l$level${patch:+-$patch}
  rm -rf /tmp/m/$name
  cp -r "$root/reference/firmware-l$level" /tmp/m/$name
  [ -n "$patch" ] && { git -C /tmp/m/$name apply "$root/trusted/mutations/l$level/$patch.patch" || continue; }
  west build -p always -b stm32f4_disco -d /tmp/m/$name/build /tmp/m/$name -- -DCAGE_STEP_ITERS=1000 \
      > $out/build_$name.log 2>&1 || { echo "BUILD_FAIL $name"; continue; }
  python3 - "$root" $name $level "$seeds" <<'PY'
import sys
from pathlib import Path
root, name, level, seeds = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
sys.path[:0] = [str(root / "trusted/tools"), str(root / "trusted/model"), "/opt/labkit"]
import os, shutil
import cage, gen_plan, gen_resc, validate
from labkit.resc import end_marker, run_renode
for seed in map(int, seeds.split(",")):
    folder = Path("/tmp/m") / name / f"s{seed}"
    folder.mkdir()
    plan = folder / "plan.txt"
    plan.write_text("\n".join(gen_plan.plan_lines(cage.draw(seed, level), iters=1000, end_us=cage.RUN_US,
                                                  step_us=cage.STEP_US,
                                                  trace=int(os.environ.get("TC_TRACE", "0")))) + "\n")
    script = gen_resc.script(elf=folder.parent / "build/zephyr/zephyr.elf", plan=plan, out=folder)
    resc = folder / "run.resc"
    resc.write_text(script[:-5] + "\n".join(end_marker(gen_resc.seconds_of(plan))) + "\nquit\n")
    done = run_renode(resc, folder / "renode.log", timeout_s=300, cpu_budget_s=200, outputs=[folder / "oven.log"])
    shutil.copy(folder / "oven.log", f"/workspace/output/{name}-s{seed}.log")
    verdicts, _ = cage.evaluate((folder / "oven.log").read_text().splitlines(), validate.read_plan(plan))
    failed = ",".join(k for k, v in verdicts.items() if v != "pass") or "-"
    print(f"CPU {name} seed={seed} cpu_s={done['cpu_seconds']} wall_s={done['wall_seconds']} "
          f"rc={done['exit_code']} end={done['end_reached']} fail={failed}", flush=True)
PY
done
echo END_POD
