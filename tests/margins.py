"""Write docs/margins.json (lab.margins/1) from the rows of the reference flown through each image.

    python3 tests/margins.py RUNS TAG COMMIT     # RUNS holds proof-l1..l3 (lab batch)

RUNS is ~/lab-runs/<TAG>, TAG the images' tag (tc12 for timecage:tc12-l1..l3), COMMIT the
`revision` of their build logs. The level 3 alternatives are rows of proof-l3 (seeds 1 and 2).
A batch flown with --parallel keeps its rows under p1, p2, ...: both layouts are read.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model")]
import cage  # noqa: E402

SEEDS = (*range(1, 11), *range(50001, 50011))
QUANTITIES = {  # measure: (check, words, unit, the lowest level that has it)
    "early_us": ("release-once", "first step before the release is due", "us", 1),
    "latency_us": ("release-latency", "idle processor while a release is due", "us", 1),
    "latency0_us": ("release-latency", "idle processor while release 0 is due", "us", 1),
    "release0_idle_us": ("release-latency", "idle from the grid origin to the first step", "us", 1),
    "deadline_ratio": ("deadline", "completion over deadline", "of D", 1),
    "release0_ratio": ("deadline", "completion over deadline, release 0", "of D", 1),
    "lower_steps": ("priority", "lower priority steps while due", "steps", 1),
    "overshoot_steps": ("budget-cut", "steps after the budget before the cut", "steps", 2),
    "ovr_report_us": ("overrun-report", "overrun report after the cut", "us", 2),
    "miss_report_us": ("miss-report", "miss report after completion or deadline", "us", 2),
    "mode_lag_us": ("mode-change", "change of table after the trigger, limit the critical period", "us", 2),
    "stuck_over_steps": ("stuck-cut", "stuck release, steps past the budget at the cut (R16)", "steps", 3),
    "stuck_short_steps": ("budget-cut", "stuck release, steps short of the budget at the cut (R17)", "steps", 3),
}
LIMIT = {name: limit for name, limit, _, _ in cage.LIMITS}


def entry(check, level, quantity, unit, limit, values, drawn, limits=None):
    """values: {draw: value}; limits: {draw: limit} where the limit is drawn."""
    margins = {d: 1 - v / (limits[d] if limits else limit) for d, v in values.items()}
    worst = min(margins, key=lambda d: (margins[d], -values[d]))
    return {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max",
            "limit": limits[worst] if limits else limit, "worst": round(values[worst], 4),
            "worst_draw": f"seed {worst}", "draws": len(values), "drawn": drawn,
            "margin": round(margins[worst], 4)}


def row(runs: Path, batch: str, label: str) -> dict:
    """results.json of one row, wherever the batch put it; exactly one must exist."""
    found = [*runs.glob(f"{batch}/output/batch/{label}/results.json"),
             *runs.glob(f"{batch}/p*/output/batch/{label}/results.json")]
    assert len(found) == 1, (batch, label, found)
    return json.loads(found[0].read_text())


def main(runs: Path, tag: str, commit: str):
    out, passed = [], {}
    for level in (1, 2, 3):
        measures, cpu = {}, {}
        for seed in SEEDS:
            doc = row(runs, f"proof-l{level}", f"reference@s{seed}")
            passed[level] = passed.get(level, 0) + bool(doc["passed"])
            measures[seed] = doc["run"]["measures_run1"]
            cpu[seed] = doc["run"]["renode_cpu_seconds_run1"]
        drawn = f"{tag}-proof-l{level}, image timecage:{tag}-l{level}, seeds 1..10 and 50001..50010"
        for key, (check, words, unit, low) in QUANTITIES.items():
            if level < low:
                continue
            values = {s: m.get(key, 0) for s, m in measures.items()}
            limits = None
            if key == "mode_lag_us":
                tables = {s: cage.draw(s, level).table for s in SEEDS}
                limits = {s: t.period[t.critical] * cage.TICK_US for s, t in tables.items()}
            out.append(entry(check, level, words, unit, LIMIT[key], values, drawn, limits))
        if level >= 2:
            # the critical job's ratio is not measured apart; the largest of any job bounds it
            out.append(entry("critical-deadline", level, "completion over deadline, any job (bounds the critical one)",
                             "of D", LIMIT["deadline_ratio"], {s: m["deadline_ratio"] for s, m in measures.items()},
                             drawn))
        out.append(entry("run-completes", level, "processor seconds of a run", "s", {1: 50, 2: 50, 3: 80}[level],
                         cpu, drawn))
    for name in ("limit_at_the_budget", "switch_hook_timer_plus_one_tick", "timer_corrected_by_statistics"):
        values = {}
        for seed in (1, 2):
            doc = row(runs, "proof-l3", f"{name}@s{seed}")
            assert doc["passed"], (name, seed)
            values[seed] = doc["run"]["measures_run1"]
        drawn = f"{tag}-proof-l3, image timecage:{tag}-l3, {name}, seeds 1 and 2"
        for key in ("stuck_over_steps", "stuck_short_steps"):
            check, words, unit, _ = QUANTITIES[key]
            out.append(entry(check, 3, f"{words}, alternative {name}", unit, LIMIT[key],
                             {s: m.get(key, 0) for s, m in values.items()}, drawn))
    doc = {"schema": "lab.margins/1", "commit": commit[:8],
           "image": [f"timecage:{tag}-l{level}" for level in (1, 2, 3)], "margins": out,
           "not_numeric": ["build", "host-tests", "trusted-inputs", "analysis", "mode-return"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("reference seeds passed:", passed)
    print("| level | quantity | limit | worst | seed | margin |\n|---|---|---|---|---|---|")
    for m in out:
        print(f"| {m['level']} | {m['quantity']} | {m['limit']} | {m['worst']} | {m['worst_draw'][5:]} | "
              f"{100 * m['margin']:.1f} % |")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), sys.argv[2], sys.argv[3])
