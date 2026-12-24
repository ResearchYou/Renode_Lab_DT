"""Stands in for renode in graded.py: runs the native twin and leaves the same evidence files.

GRADED_CRASH=1 leaves out the line that ends the script."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import twin

resc = Path(sys.argv[-1])
run_dir, output, work = resc.parent, Path(os.environ["YK_OUTPUT"]), resc.parent / "twin"
level = 4 if "PowerCutBench" in resc.read_text(encoding="utf-8") else 3
work.mkdir()
exe = twin.build(Path(os.environ["YK_FIRMWARE"]), work, arm=True,
                 host="twin_nor.c" if level == 4 else "twin.c")
seed = int(os.environ["YK_SEED"])
if level == 4:
    twin.session4(exe, twin.ts4.build(seed), work / "out")
    shutil.copy(work / "out/bench.log", run_dir)
    (output / "renode.log").touch()
else:
    evidence = twin.session(exe, twin.ts.build(seed), work / "out")
    (output / "renode.log").write_text(evidence["renode_log"], encoding="ascii")
    (run_dir / "flash_cr.log").write_text(evidence["control_log"], encoding="ascii")
    print(evidence["console"])
(output / "token_uart.txt").write_text("[PASS] printed by the firmware\n", encoding="ascii")
if "GRADED_CRASH" not in os.environ:
    print("Scenario complete")
