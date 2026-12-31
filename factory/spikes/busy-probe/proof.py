#!/usr/bin/env python3
"""kt19 part 3: UndaVerde's own grader with labkit 1.9.0 laid over the image, reference and spin, with and
without the busy limit; and what a machine reset does to the instruction count. Runs in a pod on
renode-lab/undaverde:uv18-l1; /work/p holds this file, kit/labkit, reference/ and spin/."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

UPLOAD = Path("/work/p")
OUT = Path("/workspace/output")
TOOLS = Path("/workspace/harness/trusted/tools")
MACHINES = ("c0", "c1", "c2", "c3")
MARKS = 10
KEEP = Path("/tmp/kept")


def graded() -> int:
    """In a process of its own: the grader as it is, its run cut by marks, its run_renode given the limit."""
    sys.path[:0] = [str(TOOLS)]
    import grade
    from labkit.resc import mark_token, paced_run
    limit = float(os.environ["BUSY_LIMIT"]) if os.environ.get("BUSY_LIMIT") else None
    write, fly = grade.gen_resc.write_from_plan, grade.run_renode

    def marked(**given):
        path = write(**given)
        rows = path.read_text().splitlines()
        at = next(i for i, row in enumerate(rows) if row.startswith("emulation RunFor "))
        h, m, s = re.fullmatch(r'emulation RunFor "(\d+):(\d+):([\d.]+)"', rows[at]).groups()
        q = float(next(hit[1] for row in rows if (hit := re.fullmatch(r'emulation SetGlobalQuantum "00:00:(\d+\.\d+)"', row))))
        rows[at:at + 1] = paced_run(int(h) * 3600 + int(m) * 60 + float(s), marks=MARKS, quantum_s=q,
                                    token=mark_token(), busy=MACHINES)
        path.write_text("\n".join(rows) + "\n")
        return path

    def limited(*args, **given):
        done = fly(*args, **given, busy_limit=limit)
        Path(os.environ["DONE"]).write_text(json.dumps(done, indent=2))
        return done

    grade.gen_resc.write_from_plan, grade.run_renode = marked, limited
    return grade.main()


def reset_count() -> dict:
    """The spin firmware for 2 s, a machine reset, 1 s more: does the count start again?"""
    from labkit import resc
    build = Path("/tmp/reset/build")
    made = subprocess.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", str(build), str(UPLOAD / "spin")],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if made.returncode:
        return {"error": made.stdout[-1500:]}
    elf = build / "zephyr/zephyr.elf"
    token = resc.mark_token()
    mark = resc.pace_mark(token, busy=("a",))
    rows = ['mach create "a"', "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
            f'macro reset "sysbus LoadELF @{elf}"', "runMacro $reset", 'emulation SetGlobalQuantum "00:00:00.000100"',
            'emulation RunFor "00:00:02.000000"', mark, "machine Reset", mark, 'emulation RunFor "00:00:01.000000"', mark, "quit"]
    path = Path("/tmp/reset/run.resc")
    path.write_text("\n".join(rows) + "\n")
    proof = Path("/tmp/reset/proof")
    subprocess.run(["renode", "--disable-xwt", "--console", "--plain", str(path)], stdin=subprocess.DEVNULL, timeout=120,
                   stdout=(OUT / "reset.log").open("w"), stderr=subprocess.STDOUT, env={**os.environ, resc.END_FILE: str(proof)})
    return {"raw": proof.read_text().splitlines() if proof.is_file() else [],
            "since start": [(at, busy) for at, busy in resc._proof_marks(proof, token)]}


def main() -> None:
    shutil.copytree(UPLOAD / "kit/labkit", "/opt/labkit/labkit", dirs_exist_ok=True)
    KEEP.mkdir(exist_ok=True)
    summary = {}
    for name, tree, limit in (("reference", "reference", ""), ("reference limit", "reference", "0.6"),
                              ("spin limit", "spin", "0.6"), ("spin", "spin", "")):
        firmware = Path("/workspace/firmware")
        for old in firmware.iterdir():
            shutil.rmtree(old) if old.is_dir() else old.unlink()
        shutil.copytree(UPLOAD / tree, firmware, dirs_exist_ok=True)
        done = KEEP / f"{name.replace(' ', '-')}.json"
        began = time.monotonic()
        ran = subprocess.run([sys.executable, "-P", __file__, "graded"], cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env={**os.environ, "BUSY_LIMIT": limit, "UV_SEED": "1", "DONE": str(done)})
        wall = round(time.monotonic() - began, 1)
        (KEEP / f"{done.stem}.txt").write_text(ran.stdout)
        results = json.loads((OUT / "results.json").read_text()) if (OUT / "results.json").is_file() else {}
        run = json.loads(done.read_text()) if done.is_file() else {}
        red = [(c["id"], str(c.get("detail"))[:400]) for c in results.get("checks", []) if c.get("passed") is False or c.get("ok") is False]
        summary[name] = {"exit": ran.returncode, "wall_s": wall, "red": red, "results": {k: results.get(k) for k in ("status", "verdict", "score")},
                         **{k: run.get(k) for k in ("exit_code", "wall_seconds", "cpu_seconds", "busy", "busy_last", "busy_exceeded")}}
        shutil.copy(OUT / "results.json", KEEP / f"{done.stem}-results.json")
        print(name, json.dumps(summary[name]), flush=True)
    sys.path.insert(0, "/opt/labkit")
    summary["reset"] = reset_count()
    print("reset", json.dumps(summary["reset"]), flush=True)
    shutil.copytree(KEEP, OUT / "kept", dirs_exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    sys.exit(graded() if sys.argv[1:] == ["graded"] else main())
