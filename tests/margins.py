#!/usr/bin/env python3
"""How far the reference stays from every numeric limit: writes docs/margins.json and the
Margins table of docs/INSTRUCTOR.md.

    python3 -B tests/margins.py --runs OUTPUT_DIR ... --image NAME:TAG ... [--seeds 2001 2200]

The host model flies the reference over the seeds (default 2001 to 2200; the design used 1 to 1000 and
50001 to 51000 for its mutants, never these for a limit) at both levels; --runs are lab batch directories
with reference rows, whose panel.log is judged by the same function. One row per limit and level.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_panel() -> types.ModuleType:
    """trusted/model/panel.py with one more measure: the buzzer's distance from its half-period.

    panel.py judges that window and keeps no number of it. The file is in the image, so the measure
    waits for the next image; until then it is added here, at the one line that judges it."""
    path = ROOT / "trusted" / "model" / "panel.py"
    text = path.read_text(encoding="utf-8")
    line = "                    if not (half * 0.75 <= y - x <= half * 1.25):\n"
    if text.count(line) != 1:
        raise SystemExit("panel.py judges the buzzer's half-period elsewhere now: correct tests/margins.py")
    text = text.replace(line, '                    meas["buzzer"] = max(meas.get("buzzer", 0), abs(y - x - half) / half * 100)\n' + line)
    module = types.ModuleType("panel_measured")
    module.__file__ = str(path)
    sys.modules["panel_measured"] = module
    exec(compile(text, str(path), "exec"), module.__dict__)  # noqa: S102  our own file
    return module


panel = load_panel()
MS500, MS400 = panel.REACT, panel.ALARM_LIMIT
# check, quantity, measure of panel.evaluate, sense, limit, unit, levels
ROWS = (
    ("encoder", "turn shown after its last edge", "turn", "max", MS500, "us", (1, 2)),
    ("step", "step shown after the press", "step", "max", MS500, "us", (1, 2)),
    ("status", "measured flow shown after a change", "status", "max", MS500, "us", (1, 2)),
    ("alarm", "alarm shown after the crossing", "alarm", "max", MS400, "us", (1,)),
    ("onset", "alarm shown after the crossing", "alarm", "max", MS400, "us", (2,)),
    ("onset", "buzzer on after the crossing", "buzzer_on", "max", MS400, "us", (2,)),
    ("ack", "display right after the acknowledge", "ack", "max", MS500, "us", (2,)),
    ("silence", "buzzer mute after the silence press", "silence_on", "max", MS500, "us", (2,)),
    ("silence", "buzzer stays mute after the press", "resound", "min", panel.SILENCE_MIN, "us", (2,)),
    ("resound", "buzzer returns after the press", "resound", "max", panel.SILENCE_MAX, "us", (2,)),
    ("buzzer", "distance from the half-period", "buzzer", "max", 25, "%", (2,)),
)
# States read at an instant that another row's delay decides (row 1, buzzer and lamp are written in one pass),
# or exact comparisons.
NOT_NUMERIC = ["build", "host-tests", "trusted-inputs", "run-completes", "priority", "hysteresis", "spike", "latch", "lamp"]


def judged(level: int, seed: int, lines: list[str] | None, what: str) -> dict[str, float]:
    plan = panel.draw(level, seed)
    result, meas, verdict = panel.evaluate(panel.fly(plan, "reference") if lines is None else lines, plan)
    if verdict != "pass":
        raise SystemExit(f"{what}: the reference failed {[c for c, why in result.items() if why]}")
    return meas


def renode_rows(folder: Path) -> list[tuple[int, int, dict[str, float]]]:
    out = []
    for row in sorted((folder / "output" / "batch").glob("reference@s*")):
        if row.name.endswith("-again"):
            continue
        doc = json.loads((row / "results.json").read_text(encoding="utf-8"))
        if doc.get("verdict") != "pass":
            raise SystemExit(f"{row}: the reference did not pass")
        level, seed = int(doc["scenario"]["variant"].rsplit("-", 1)[1]), int(doc["run"]["seed"])
        lines = (row / "output" / "panel.log").read_text(encoding="ascii").splitlines()
        out.append((level, seed, judged(level, seed, lines, str(row))))
    return out


def number(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.3g}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    ap.add_argument("--runs", nargs="+", type=Path, required=True)
    ap.add_argument("--image", action="append", required=True)
    args = ap.parse_args(argv)
    first, last = args.seeds
    draws = [(level, f"seed {seed}", judged(level, seed, None, f"model, level {level}, seed {seed}"))
             for level in (1, 2) for seed in range(first, last + 1)]
    draws += [(level, f"Renode seed {seed}", meas) for folder in args.runs for level, seed, meas in renode_rows(folder)]
    rows = []
    for check, quantity, measure, sense, limit, unit, levels in ROWS:
        for level in levels:
            found = [(meas[measure], name) for at, name, meas in draws if at == level and measure in meas]
            worst, name = max(found) if sense == "max" else min(found)
            distance = limit - worst if sense == "max" else worst - limit
            rows.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
                         "limit": limit, "worst": round(worst, 3), "worst_draw": name, "draws": len(found),
                         "drawn": f"model seeds {first} to {last} and the reference rows of "
                                  + ", ".join(f"~/lab-runs/{p.parent.name}/{p.name}" for p in args.runs),
                         "margin": round(distance / limit, 4)})
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, check=True).stdout.strip()
    doc = {"schema": "lab.margins/1", "commit": commit, "image": args.image, "margins": rows, "not_numeric": NOT_NUMERIC}
    (ROOT / "docs" / "margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii")
    table = ["| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |", "|---|---|---|---|---|---|---|---|"]
    table += [f"| {r['level']} | `{r['check']}` | {r['quantity']} | {'at most' if r['sense'] == 'max' else 'at least'} "
              f"{number(r['limit'])} {r['unit']} | {number(r['worst'])} {r['unit']} | {r['worst_draw']} | {r['draws']} | "
              f"{100 * r['margin']:.1f} % |" for r in rows]
    page = ROOT / "docs" / "INSTRUCTOR.md"
    before, rest = page.read_text(encoding="utf-8").split("<!-- margins -->\n")
    after = rest.split("<!-- /margins -->")[1]
    page.write_text(before + "<!-- margins -->\n" + "\n".join(table) + "\n<!-- /margins -->" + after, encoding="utf-8")
    print("\n".join(table))
    return 0


if __name__ == "__main__":
    sys.exit(main())
