#!/usr/bin/env python3
"""docs/margins.json from passed reference runs of an image.

    write_margins.py --image TAG [--image TAG] --commit SHA LEVEL=RUN [LEVEL=RUN ...] > docs/margins.json

RUN is a row's output folder of `lab batch --full-output`. trusted/tools/margins.py has the limits and the
measuring; its own --image form asks renode.json for `cpu_s`, and the file says `cpu_seconds`. That file is
in the image bms14, so it is repaired with the next image and this script goes then.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "trusted/tools"))
import margins  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--image", action="append", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("runs", nargs="+", metavar="LEVEL=RUN")
    args = parser.parse_args()
    measured = []
    for level, run in ((level, Path(path)) for level, path in (text.split("=", 1) for text in args.runs)):
        results = json.loads((run / "results.json").read_text())
        if not results["passed"]:
            raise SystemExit(f"{run} did not pass: margins come from reference runs only")
        cpu = json.loads((run / "renode.json").read_text())["cpu_seconds"]
        measured.append((int(level), f"seed {results['run']['seed']}", margins.rows(run / "logs", cpu)))
    print(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image,
                      "margins": margins.worst_of(measured, "seeds of whole runs on Renode"),
                      "not_numeric": margins.NOT_NUMERIC}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
