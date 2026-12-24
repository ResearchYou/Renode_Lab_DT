#!/usr/bin/env python3
"""Write labkit results.json + report.html for a firmware that did not compile.

    build_failure_report.py OUTPUT_DIR BUILD_LOG

Records build.ok=false with the compiler's error lines, every required check failed, and
exits 1 (labkit's Results.write return value) so the entrypoint fails without Renode.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
for _p in ("/opt/labkit",):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from labkit import Results  # noqa: E402

import validate  # noqa: E402


def main(argv: list[str]) -> int:
    out = Path(argv[1] if len(argv) > 1 else "/workspace/output")
    log = Path(argv[2] if len(argv) > 2 else out / "build.log")
    errors: list[str] = []
    if log.is_file():
        errors = [line.strip() for line in log.read_text(errors="replace").splitlines()
                  if "error:" in line.lower()]
    detail = "firmware build failed"
    if errors:
        detail = f"firmware build failed: {errors[0][:300]}"
    level_text = os.environ.get("PG_LEVEL", "2").strip()
    level = int(level_text) if level_text in ("1", "2") else 2
    results = Results(validate.SCENARIO_ID, validate.SCENARIO_TITLE, variant=f"level{level}")
    if hasattr(results, "baseline"):
        results.baseline(validate.LEVEL_BASELINE.get(level, validate.STARTER_BASELINE))
    seed_text = os.environ.get("PG_SEED", "").strip()
    seed = int(seed_text) if seed_text.isdigit() else None
    results.run_info(level=level)
    if seed is not None:
        results.run_info(seed=seed)
    results.build(False, log_path=log if log.is_file() else None)
    for check_id in validate.CHECK_ORDER:
        group, weight, title, _spec_group = validate.CHECKS[check_id]
        results.check(check_id, title, False, group=group, weight=weight, required=True,
                      detail=detail)
    results.log("build", log)
    return validate.write_results(results, out, seed)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
