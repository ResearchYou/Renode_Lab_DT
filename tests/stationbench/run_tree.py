#!/usr/bin/env python3
"""In-pod runner for one station-bench measurement (scratch path; the graded path is unchanged).

    python3 /work/tests/stationbench/run_tree.py --firmware /work/firmware --seed 1 --level 1 \
        --out /workspace/output/stationbench/TREE/seed1 --tree reference

Builds the tree as the grader builds a participant's station (west build -p always -b stm32f4_disco
with the image's Zephyr cache), writes the eight trace RESD files and the two gen_resc.py command
lines of trusted/stationbench/make_run.py for the seed, runs both station-bench Renode runs for
62 virtual s, and runs trusted/stationbench/judge_run.py over their n7 logs. Every log and metric
is kept under --out.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (Path("/opt/labkit"), Path.home() / "Renode_Lab_DT-factory/factory/kit"):
    if (_p / "labkit/resc.py").is_file() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def setup_paths() -> tuple[Path, Path]:
    """The harness tools and n7.elf of the scenario image (or this worktree outside it)."""
    if Path("/workspace/harness/tools/gen_resc.py").is_file():
        harness = Path("/workspace/harness")
    else:
        harness = HERE.parents[1] / "trusted"
    return harness, Path("/workspace/harness/zcache")


def stationbench_dir(harness: Path) -> Path:
    """trusted/stationbench: the modules the grader imports and this measuring tool runs."""
    if (harness / "stationbench/make_run.py").is_file():
        return harness / "stationbench"
    return HERE.parents[1] / "trusted/stationbench"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--firmware", type=Path, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tree", default="")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    harness, cache = setup_paths()
    n7 = harness / "n7.elf"
    gen_resc = harness / "tools/gen_resc.py"
    if not n7.is_file():
        n7 = harness / "n7.elf"  # required in the image

    summary: dict = {"tree": args.tree, "seed": args.seed, "level": args.level}

    # 1. Build the station ELF as grade.build_station() does (west, the image's zcache).
    build_dir = Path(os.environ.get("QN_STB_BUILD_DIR", "/workspace/build-stationbench"))
    shutil.rmtree(build_dir, ignore_errors=True)
    west = shutil.which("west") or "west"
    cmd = [west, "build", "-p", "always", "-b", "stm32f4_disco", "-d", str(build_dir),
           str(args.firmware), "--", f"-DUSER_CACHE_DIR={cache}"]
    build_log = args.out / "build.log"
    started = time.monotonic()
    with build_log.open("wb") as log:
        done = subprocess.run(cmd, cwd="/workspace", stdout=log, stderr=subprocess.STDOUT,
                              check=False)
    build_s = round(time.monotonic() - started, 1)
    summary["build"] = {"ok": done.returncode == 0, "seconds": build_s, "cmd": cmd}
    print(f"BUILD {json.dumps(summary['build'])}", flush=True)
    if done.returncode != 0:
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        return 1
    elf = build_dir / "zephyr/zephyr.elf"
    if not elf.is_file():
        print(f"no ELF at {elf}", flush=True)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        return 1

    # 2. The eight RESD files and two gen_resc commands of this seed.
    sb = stationbench_dir(harness)
    mk_cmd = [sys.executable, str(sb / "make_run.py"), "--seed", str(args.seed),
              "--level", str(args.level), "--out", str(args.out),
              "--n7", str(n7), "--station-elf", str(elf), "--gen-resc", str(gen_resc)]
    mk = subprocess.run(mk_cmd, capture_output=True, text=True, check=False)
    (args.out / "make_run.txt").write_text(mk.stdout + mk.stderr, encoding="utf-8")
    print(mk.stdout, end="", flush=True)
    if mk.returncode != 0:
        print(mk.stderr, flush=True)
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        return 1
    commands = json.loads((args.out / "commands.json").read_text(encoding="utf-8"))
    summary["resd_bytes"] = commands["resd_bytes"]
    summary["drift_ppm"] = commands["drift_ppm"]

    # 3. Run both station-bench Renode runs and keep wall/processor seconds from run_renode.
    from labkit.resc import RENODE_ARGS, run_renode

    summary["runs"] = []
    for run in commands["runs"]:
        run_dir = Path(run["dir"])
        done_gen = subprocess.run(run["command"], cwd="/workspace", capture_output=True, text=True,
                                  check=False)
        (run_dir / "gen_resc.txt").write_text(done_gen.stdout + done_gen.stderr, encoding="utf-8")
        print("GEN_RESC", run["name"], done_gen.returncode, done_gen.stdout.strip(), flush=True)
        if done_gen.returncode != 0:
            summary["runs"].append({"name": run["name"], "gen_resc_exit": done_gen.returncode})
            continue
        resc = run_dir / "quakenet.resc"
        console = run_dir / "console.log"
        info = run_renode(resc, console, timeout_s=1500.0, cpu_budget_s=1100.0,
                          args=(*RENODE_ARGS, "--plain"), hold_stdin=True)
        (run_dir / "renode_metrics.json").write_text(json.dumps(info, indent=2) + "\n")
        print(f"RENODE {run['name']} {json.dumps(info)}", flush=True)
        summary["runs"].append({"name": run["name"], "gen_resc_exit": 0, **info})

    # Also keep the station and n7 evidence logs in the collected run directory (they already are
    # in each run_dir, which lies under --out); write the station-bench judgement.
    judge_cmd = [sys.executable, str(sb / "judge_run.py"), "--seed", str(args.seed),
                 "--level", str(args.level), str(args.out)]
    if args.tree:
        judge_cmd += ["--label", args.tree]
    judged = subprocess.run(judge_cmd, capture_output=True, text=True, check=False)
    (args.out / "judge.txt").write_text(judged.stdout + judged.stderr, encoding="utf-8")
    print(judged.stdout, end="", flush=True)
    summary["judge"] = {"exit": judged.returncode, "text": judged.stdout.strip()}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                           encoding="utf-8")
    return 0 if all(run.get("gen_resc_exit") == 0 and run.get("end_reached", True)
                    for run in summary["runs"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())