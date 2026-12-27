"""Write docs/margins.json (lab.margins/1) from the rows of the reference flown through each image.

    python3 tests/margins.py RUNS        # RUNS holds c-proof-l1..l3 (lab batch) and the tc08 p4 run

RUNS is ~/lab-runs/tc10; the level 3 alternatives are read from ~/lab-runs/tc08/p4 (flown by tc08).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools")]
import cage  # noqa: E402
import validate  # noqa: E402

SEEDS = (*range(1, 11), *range(50001, 50011))
IMAGE_COMMIT = "43d6f11d557e0b758b9d9af4170b926f7cb2f129"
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


def main(runs: Path):
    out, passed = [], {}
    for level in (1, 2, 3):
        measures, cpu = {}, {}
        for seed in SEEDS:
            doc = json.loads((runs / f"c-proof-l{level}/output/batch/reference@s{seed}/results.json").read_text())
            passed[level] = passed.get(level, 0) + bool(doc["passed"])
            measures[seed] = doc["run"]["measures_run1"]
            cpu[seed] = doc["run"]["renode_cpu_seconds_run1"]
        drawn = f"tc10-c-proof-l{level}, image timecage:tc10c-l{level}, seeds 1..10 and 50001..50010"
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
    base = Path.home() / "lab-runs/tc08/p4/output/output"
    for alt, name in (("b0", "limit_at_the_budget"), ("c1", "switch_hook_timer_plus_one_tick"),
                      ("c2", "timer_corrected_by_statistics")):
        values = {}
        for folder in sorted(base.glob(f"*{alt}*-s*")):
            if not folder.is_dir():
                continue
            seed = int(folder.name.rsplit("-s", 1)[1])
            log, plan = folder / "oven.log", folder / "plan.txt"
            got = validate.judge(log, validate.read_plan(plan))
            assert set(got["checks"].values()) == {"pass"}, (folder.name, got["checks"])
            values[seed] = got["measures"]
        assert values, alt
        drawn = f"tc08-p4 (tc08's build, not an image of tc10), {name}, seeds {min(values)}..{max(values)}"
        for key in ("stuck_over_steps", "stuck_short_steps"):
            check, words, unit, _ = QUANTITIES[key]
            out.append(entry(check, 3, f"{words}, alternative {name}", unit, LIMIT[key],
                             {s: m.get(key, 0) for s, m in values.items()}, drawn))
    doc = {"schema": "lab.margins/1", "commit": IMAGE_COMMIT[:8],
           "image": [f"timecage:tc10c-l{level}" for level in (1, 2, 3)], "margins": out,
           "not_numeric": ["build", "host-tests", "trusted-inputs", "analysis", "mode-return"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("reference seeds passed:", passed)
    print("| level | quantity | limit | worst | seed | margin |\n|---|---|---|---|---|---|")
    for m in out:
        print(f"| {m['level']} | {m['quantity']} | {m['limit']} | {m['worst']} | {m['worst_draw'][5:]} | "
              f"{100 * m['margin']:.1f} % |")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
