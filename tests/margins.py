#!/usr/bin/env python3
"""How far the reference stays from every limit: writes docs/margins.json and the table in docs/INSTRUCTOR.md.

    python tests/margins.py [--seeds 2001 2200] [--runs OUTPUT_DIR ...] [--image NAME:TAG ...]

Host twin over the seeds (the reference was designed on seeds 1 to 300, the default ones are others), and
runs of the reference on Renode: directories with front.log and results.json. How long an answer takes and
what a leak costs in instructions comes from Renode when runs are given: the twin counts basic blocks.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "host_twin"))
import host_twin as twin  # noqa: E402
from host_twin import checks  # noqa: E402
from vault_plan import Plan  # noqa: E402

NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes"]
ON_RENODE = {"slowest answer", "largest difference"}


def lockout_ms(library: Path) -> int:
    """How long the reference's policy stays locked after the fifth wrong entry, in ms."""

    class Policy(ctypes.Structure):
        _fields_ = [("wrong", ctypes.c_uint32), ("locked_until", ctypes.c_int64)]

    lib = ctypes.CDLL(str(library))
    lib.policy_locked.restype = ctypes.c_bool
    policy, start = Policy(), 10_000
    lib.policy_boot(ctypes.byref(policy), 4, ctypes.c_int64(5))
    lib.policy_wrong(ctypes.byref(policy), ctypes.c_int64(start))
    return next(ms for ms in range(60_000) if not lib.policy_locked(ctypes.byref(policy), ctypes.c_int64(start + ms)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    parser.add_argument("--runs", nargs="*", type=Path, default=[])
    parser.add_argument("--image", action="append", default=[], help="once per image the runs were made on")
    args = parser.parse_args()
    first, last = args.seeds
    rows: dict[tuple[int, str, str], dict] = {}
    bad = 0

    def take(findings: list[checks.Finding], seed: int, source: str, level: int) -> None:
        nonlocal bad
        for f in findings:
            bad += not f.ok
            for m in f.margins:
                if (source == "twin") == (m.quantity in ON_RENODE and level in measured):
                    continue
                room = (m.limit - m.worst if m.sense == "max" else m.worst - m.limit) / (m.scale or abs(m.limit))
                row = rows.setdefault((level, f.id, m.quantity), {
                    "check": f.id, "level": level, "quantity": m.quantity, "unit": m.unit, "sense": m.sense, "limit": round(m.limit, 6),
                    "worst": 0, "worst_draw": "", "draws": 0, "drawn": "", "margin": 9.0, **({"scale": m.scale} if m.scale else {})})
                row["draws"] += 1
                row["drawn"] = (f"host twin, seeds {first} to {last}" if source == "twin" else "runs of the reference on Renode")
                if room < row["margin"]:
                    row.update(worst=round(m.worst, 4), worst_draw=f"seed {seed}", margin=round(room, 4))

    runs = [(folder, json.loads((folder / "results.json").read_text())) for folder in args.runs]
    measured = {int(doc["scenario"]["variant"][-1]) for _, doc in runs}
    for level in (1, 2):
        with tempfile.TemporaryDirectory() as tmp:
            library = twin.build(ROOT / f"reference/firmware-l{level}", Path(tmp), level)
            length = lockout_ms(library) / 1000
            for seed in range(first, last + 1):
                take(twin.judge(library, seed, level), seed, "twin", level)
    for folder, doc in runs:
        seed, level = doc["run"]["seed"], int(doc["scenario"]["variant"][-1])
        take(checks.judge(checks.read(Plan(seed, level), (folder / "front.log").read_text().splitlines())), seed, "renode", level)
    for check, limits in (("lockout", (29.7, 30.5)), ("battery-pull", (29.7, 31.0))):
        for sense, limit in zip(("min", "max"), limits):
            scale = round(abs(limit - 30.0), 3)
            rows[1, check, f"length of the lock-out, {sense}"] = {
                "check": check, "level": 1, "quantity": "length of the lock-out", "unit": "s", "sense": sense, "limit": limit, "worst": length,
                "worst_draw": "the policy has no draw", "draws": 1, "drawn": "policy.c of the reference, every ms", "scale": scale,
                "margin": round(abs(limit - length) / scale, 4)}
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    order = sorted(rows.values(), key=lambda r: (r["level"], list(checks.TABLE).index(r["check"])))
    (ROOT / "docs/margins.json").write_text(json.dumps(
        {"schema": "lab.margins/1", "commit": commit, "image": (args.image[0] if len(args.image) == 1 else args.image) or "none: host twin only", "margins": order, "not_numeric": NOT_NUMERIC}, indent=1) + "\n")
    lines = ["| Level | Check | Quantity | Limit | Worst | Draws | Margin |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r['level']} | `{r['check']}` | {r['quantity']} | {'at most' if r['sense'] == 'max' else 'at least'} {r['limit']:g} {r['unit']} | {r['worst']:g} | "
              f"{r['draws']}, {r['drawn'].split(',')[0]} | {r['margin']:.0%} |" for r in order]
    page = ROOT / "docs/INSTRUCTOR.md"
    if page.is_file():
        head, _, rest = page.read_text().partition("<!-- margins -->\n")
        page.write_text(f"{head}<!-- margins -->\n" + "\n".join(lines) + "\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    print("\n".join(lines), f"\nfailed checks: {bad}")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
