#!/usr/bin/env python3
"""How far the reference stays from every numeric limit: writes docs/margins.json and the
Margins table of docs/INSTRUCTOR.md.

    python3 -B tests/margins.py [--seeds 2001 2200] [--runs OUTPUT_DIR ...] [--image NAME:TAG ...]

The model runs the reference over the seeds (default 2001 to 2200, other than the design
seeds 1 to 300) at both levels; --runs are lab batch directories holding reference rows
under output/batch/<label>/ with reader.log, plan.txt and results.json. One row is written
per numeric limit of link.evaluate and level; the accepted band of R13 gives two rows.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
import link  # noqa: E402

NOT_NUMERIC = ["build", "host-tests", "trusted-inputs", "run-completes", "framing", "sequence",
               "ignores", "frame-size", "window-limit", "once"]
CHECK_ORDER = ["build", "host-tests", "trusted-inputs", "run-completes", "framing", "connect",
               "reads", "split", "sequence", "ignores", "long", "frame-size", "window-limit",
               "window-used", "not-ready", "retransmit", "once", "idle-end"]
# check, quantity, measure name from link.evaluate, sense, limit, lowest level
ROWS = (
    ("connect", "first byte of an owed answer", "answer", "max", link.V_ANSWER, 1),
    ("reads", "first byte of an owed answer", "answer", "max", link.V_ANSWER, 1),
    ("split", "first byte of an owed answer", "answer", "max", link.V_ANSWER, 1),
    ("long", "first byte of an owed answer", "answer", "max", link.V_ANSWER, 2),
    ("window-used", "window filled", "burst", "max", link.V_BURST, 2),
    ("not-ready", "first frame after ready", "resume", "max", link.V_RESUME, 2),
    ("retransmit", "sent again, least", "t1", "min", link.V_T1[0], 2),
    ("retransmit", "sent again, most", "t1", "max", link.V_T1[1], 2),
    ("retransmit", "a repetition, first frame to last", "again", "max", link.V_AGAIN, 2),
    ("idle-end", "last frame into a silence", "silent", "max", link.V_SILENT, 2),
)


def measures(level, seed):
    plan = link.draw(level, seed)
    result, meas, verdict = link.evaluate(link.fly(plan, "reference"), plan)
    if verdict != "pass":
        raise SystemExit(f"reference failed at level {level} seed {seed}: "
                         f"{ {k: v for k, v in result.items() if v} }")
    return meas


def renode_measures(folder: Path):
    """Reference rows of one lab batch directory: (level, seed, measures)."""
    out = []
    for label in sorted((folder / "output" / "batch").glob("reference@s*")):
        if label.name.endswith("-again"):
            continue
        doc = json.loads((label / "results.json").read_text())
        if doc.get("verdict") != "pass" or not doc.get("passed"):
            raise SystemExit(f"{label}: reference row did not pass")
        level = int(doc["scenario"]["variant"].rsplit("-", 1)[1])
        seed = int(doc["run"]["seed"])
        base = label / "output"
        reader = (base / "reader.log") if (base / "reader.log").is_file() else (label / "reader.log")
        plan = link.draw(level, seed)
        result, meas, verdict = link.evaluate(reader.read_text(encoding="ascii").splitlines(), plan)
        if verdict != "pass":
            raise SystemExit(f"{label}: reader.log failed: { {k: v for k, v in result.items() if v} }")
        out.append((level, seed, meas))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    ap.add_argument("--runs", nargs="*", type=Path, default=[])
    ap.add_argument("--image", action="append", default=[])
    args = ap.parse_args(argv)
    first, last = args.seeds
    if not args.runs:
        raise SystemExit("--runs is required: the Renode reference runs give the image evidence")
    values = {}   # (level, measure) -> {(source, seed): [least, most]}
    for level in (1, 2):
        for seed in range(first, last + 1):
            for name, vals in measures(level, seed).items():
                bucket = values.setdefault((level, name), {})
                for v in vals:
                    key = ("model", seed)
                    if key not in bucket:
                        bucket[key] = [v, v]
                    else:
                        bucket[key] = [min(bucket[key][0], v), max(bucket[key][1], v)]
    for folder in args.runs:
        for level, seed, meas in renode_measures(folder):
            for name, vals in meas.items():
                bucket = values.setdefault((level, name), {})
                key = ("renode", seed)
                if key not in bucket:
                    bucket[key] = [min(vals), max(vals)]
                else:
                    bucket[key] = [min(bucket[key][0], min(vals)), max(bucket[key][1], max(vals))]
    rows = []
    for check, quantity, measure, sense, limit, lowest in ROWS:
        for level in (1, 2):
            if level < lowest:
                continue
            bucket = values.get((level, measure), {})
            candidates = []
            for (source, seed), (lo, hi) in bucket.items():
                value = hi if sense == "max" else lo
                candidates.append((value, source, seed))
            assert candidates, (check, level, measure)
            worst, source, seed = (max(candidates) if sense == "max" else min(candidates))
            margin = (limit - worst) / abs(limit) if sense == "max" else (worst - limit) / abs(limit)
            rows.append({
                "check": check, "level": level, "quantity": quantity, "unit": "us", "sense": sense,
                "limit": limit, "worst": worst,
                "worst_draw": f"seed {seed}" if source == "model" else f"Renode seed {seed}",
                "draws": len(candidates),
                "drawn": f"model seeds {first} to {last} and Renode reference rows of {', '.join(str(p) for p in args.runs)}",
                "margin": round(margin, 4),
            })
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    doc = {"schema": "lab.margins/1", "commit": commit,
           "image": args.image if len(args.image) != 1 else args.image[0],
           "margins": rows, "not_numeric": NOT_NUMERIC}
    (ROOT / "docs" / "margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii")
    def num(x):
        return str(int(x)) if float(x).is_integer() else f"{x:g}"

    lines = ["| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [f"| {r['level']} | `{r['check']}` | {r['quantity']} | "
              f"{'at most' if r['sense'] == 'max' else 'at least'} {num(r['limit'])} us | "
              f"{num(r['worst'])} us | {r['worst_draw']} | {r['draws']} | {100 * r['margin']:.1f} % |"
              for r in rows]
    page = ROOT / "docs" / "INSTRUCTOR.md"
    if page.is_file():
        head, _, rest = page.read_text(encoding="ascii").partition("<!-- margins -->\n")
        page.write_text(f"{head}<!-- margins -->\n" + "\n".join(lines) +
                        "\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2],
                        encoding="ascii")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())