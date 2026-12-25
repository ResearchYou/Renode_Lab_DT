"""Stands in for renode in graded.py: runs the native twin and leaves the same evidence files.

GRADED_END says how it ends: "crash" before the end of the script, "silent" without the last line
of the mock host or bench, "busy" never."""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

import twin

resc = Path(sys.argv[-1])
run_dir, output, work = resc.parent, Path(os.environ["YK_OUTPUT"]), resc.parent / "twin"
text = resc.read_text(encoding="utf-8")
level = 4 if "PowerCutBench" in text else 3 if "YK-FLASH" in text else 2
work.mkdir()
exe = twin.build(Path(os.environ["YK_FIRMWARE"]), work, arm=True,
                 host="twin_nor.c" if level == 4 else "twin.c")
seed = int(os.environ["YK_SEED"])
if level == 4:
    twin.session4(exe, twin.ts4.build(seed), work / "out")
    shutil.copy(work / "out/bench.log", run_dir)
    (output / "renode.log").touch()
else:
    evidence = twin.session(exe, (twin.ts2 if level == 2 else twin.ts).build(seed), work / "out",
                            power_ups=1 if level == 2 else 3)
    (output / "renode.log").write_text(evidence["renode_log"], encoding="ascii")
    (run_dir / "flash_cr.log").write_text(evidence["control_log"], encoding="ascii")
    print(evidence["console"])
(output / "token_uart.txt").write_text("[PASS] printed by the firmware\n", encoding="ascii")
end = os.environ.get("GRADED_END")
marker, planned_s = re.search(r'^echo "(LABKIT-END \S+ t=(\S+))"$', resc.read_text(encoding="utf-8"), re.M).groups()
if end is None:
    with (run_dir / "bench.log" if level == 4 else output / "renode.log").open("a", encoding="ascii") as log:
        log.write(twin.end_line(level, float(planned_s)))
while end == "busy":
    pass
if end != "crash":
    print(marker)
