"""Write a demo class through run_record only: ``python demo_class.py OUT``."""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_record  # noqa: E402

RUNS = {"ana": [(False, False), (True, False), (True, True)], "dan": [(True, False)]}


def main(out):
    with tempfile.TemporaryDirectory() as tmp:
        for student, runs in RUNS.items():
            work = Path(tmp, student)
            for folder in ("firmware", "output"):
                (work / folder).mkdir(parents=True)
            env = {"LAB_RECORDS": out, "LAB_CLASS": "demo", "LAB_STUDENT": student,
                   "LAB_FIRMWARE": str(work / "firmware"), "LAB_OUTPUT": str(work / "output")}
            for number, passed in enumerate(runs, 1):
                (work / "firmware" / "main.c").write_text(f"/* {student} */ int step_{number} = {number};\n")
                token = run_record.start(env)
                checks = [{"id": f"c{i}", "title": f"check {i}", "passed": p} for i, p in enumerate(passed, 1)]
                (work / "output" / "results.json").write_text(json.dumps({"passed": all(passed), "checks": checks}))
                run_record.finish(token, 0 if all(passed) else 1)
    print(f"demo class written to {os.path.abspath(out)}")


if __name__ == "__main__":
    main(sys.argv[1])
