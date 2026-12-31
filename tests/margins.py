#!/usr/bin/env python3
"""Write docs/margins.json (lab.margins/1) from the reference rows flown through each image.

    python3 -B tests/margins.py --commit C --tag TAG ~/lab-runs/TAGmx    # what fly-matrix wrote: l<N>-first, l<N>-rest

Every value is read from the run's results.json or counted again from its peer.log and plan.txt.
"""
import argparse
import json
import os
import statistics
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model"),
                str(Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit")))]
import grade  # noqa: E402
import judge as run_judge  # noqa: E402
import meter  # noqa: E402

SEEDS = (*range(1, 11), *range(50001, 50011))
SOLUTIONS = ["answer_in_the_interrupt", "one_thread_k_event_abs_sleep", "poll_thread_on_semaphores_k_poll",
             "thread_per_source", "workqueue_and_msgq"]  # flown at seeds 1 and 2 on the images, all pass
SOLUTIONS_L2 = ["answer_in_the_interrupt", "defer_one_tick_pad", "defer_relative_work",
                "one_thread_k_event_abs_sleep", "workqueue_and_msgq"]  # flown at seeds 1 and 2 on qt07d-l2


def counts(folder: Path, level: int) -> dict:
    """The shares and the exact counts of one run."""
    plan = run_judge.plan_from_text((folder / "plan.txt").read_text(encoding="ascii"))
    lines = (folder / "peer.log").read_text(encoding="ascii").splitlines()
    reasons: dict = {}
    verdicts, _ = meter.evaluate(lines, plan, reasons)
    assert {v for v, _ in verdicts.values()} == {"pass"}, (folder, verdicts)
    log = meter.parse_log(lines)
    start = log["start"] + meter.ORIGIN_AFTER_US
    cmd = plan.command
    last = log["reqs"][plan.reqs.index(cmd)][-1][0] if cmd else None
    points = [g for part in meter.expected_points(plan, last, start) for g in part
              if g <= meter.RUN_US - meter.GRID_LATE_US - 1000]
    out = {"answered": len(log["ans"]) / len(plan.reqs), "read": len(log["temprd"]) / len(points),
           "answers": len(reasons["answers"]), "pulse-count": len(reasons["pulse-count"]),
           "temp-value": len(reasons["temp-value"])}
    if level == 2:
        times = [t for t, _ in log["prd"]]
        out["taken"] = min(sum(n for _, n in log["prd"][bisect_left(times, w["open"][0]):bisect_right(times, w["close"][0])])
                           / w["edges"] for w in log["bwin"].values())
    return out


def row(check, level, quantity, unit, limit, values, drawn, sense="max"):
    sign = 1 if sense == "max" else -1
    worst = max(values, key=lambda s: sign * values[s])
    return {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense, "limit": limit,
            "worst": round(values[worst], 4), "worst_draw": f"seed {worst}", "draws": len(values), "drawn": drawn,
            "margin": round(sign * (limit - values[worst]) / limit, 4)}


def flown(runs: Path, level: int, seed: int) -> Path:
    """The run directory of the reference at one seed, in whichever part of the level's flight it is."""
    found = sorted(runs.glob(f"l{level}-*/**/reference@s{seed}/results.json"))
    assert len(found) == 1, (level, seed, found)
    return found[0].parent


def main(runs: Path, commit: str, tag: str):
    margins, counted, cpus = [], [], {}
    for level in (1, 2):
        m, c, cpu = {}, {}, {}
        for seed in SEEDS:
            folder = flown(runs, level, seed)
            doc = json.loads((folder / "results.json").read_text())
            assert doc["passed"] and doc["run"]["seed"] == seed, folder
            m[seed], cpu[seed] = doc["run"]["measures"], doc["run"]["renode_cpu_seconds"]
            c[seed] = counts(folder / "output", level)
        cpus[level] = (min(cpu.values()), statistics.median(cpu.values()), max(cpu.values()))
        drawn = f"{runs.name}, image quiettick:{tag}-l{level}, seeds 1..10 and 50001..50010"

        def of(key, source=m):
            return {s: v[key] for s, v in source.items()}

        margins += [
            row("answer-deadline", level, "answer latency", "us", meter.ANSWER_DEADLINE_US, of("answer_lat"), drawn),
            row("temp-grid", level, "read after its grid point", "us", meter.GRID_LATE_US, of("grid_late"), drawn),
            row("temp-grid", level, "read before its grid point", "us", meter.GRID_EARLY_US, of("grid_early"), drawn),
            row("idle-cost", level, "instructions a second over the quiet windows", "instr/s",
                meter.IDLE_L1_INSTR_S if level == 1 else meter.IDLE_L2_INSTR_S, of("idle"), drawn),
            row("idle-cost", level, "instructions in the busiest 100 ms", "instr", meter.CAP_INSTR, of("busiest"), drawn),
            row("idle-cost", level, "share of the grid reads made", "share", meter.POSITIVE_READS, of("read", c), drawn, "min"),
            row("run-completes", level, "processor seconds of a run", "s", grade.CPU_BUDGET_S[level], cpu, drawn)]
        if level == 2:
            margins += [
                row("period-change", 2, "read after its grid point, either grid", "us", meter.GRID_LATE_US, of("grid_late"), drawn),
                row("period-change", 2, "read before its grid point, either grid", "us", meter.GRID_EARLY_US, of("grid_early"), drawn),
                row("pulse-cost", 2, "instructions a pulse in a burst", "instr", meter.EDGE_LIMIT_INSTR, of("edge_cost"), drawn),
                row("deferred-deadline", 2, "deferred answer after t", "us", meter.DEFER_WINDOW_US, of("defer_max"), drawn)]

        def count(check, quantity, unit, limit, values, reason, sense="max", solutions=SOLUTIONS):
            entry = row(check, level, quantity, unit, limit or 1, values, drawn, sense)
            del entry["margin"]
            counted.append({**entry, "limit": limit, "reason": reason, "solutions": solutions})

        count("answers", "wrong, missing or extra answers", "answers", 0, of("answers", c),
              "Every request is answered exactly once, with its nonce and command and a right check value.")
        count("pulse-count", "answers whose count misses the pulses of the log", "answers", 0, of("pulse-count", c),
              "The count is every pulse up to the request and at most every pulse up to your answer.")
        count("temp-value", "answers with another temperature than the last read", "answers", 0, of("temp-value", c),
              "The answer carries the last temperature you read.")
        count("idle-cost", "share of the requests answered", "share", meter.POSITIVE, of("answered", c),
              "While you answer at least 90 % of the requests: a share of whole requests; the statement asks every one.", "min")
        if level == 2:
            count("pulse-cost", "least share of a burst's pulses read during it", "share", meter.POSITIVE, of("taken", c),
                  "Nine tenths of a burst's pulses are read during it: whole pulses of one burst.", "min")
            count("deferred-deadline", "deferred answer before t", "us", 0, of("defer_early"),
                  "Its answer must not be sent before t has passed since the request's last byte.",
                  solutions=SOLUTIONS_L2)
    images = [f"quiettick:{tag}-l{level}" for level in (1, 2)]
    doc = {"schema": "lab.margins/1", "commit": commit, "image": images, "margins": margins, "counted": counted,
           "not_numeric": ["build", "host-tests", "trusted-inputs"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("processor seconds (least, median, most):", cpus)
    print("| level | check | quantity | limit | worst | seed | margin |\n|---|---|---|---:|---:|---|---:|")
    for x in margins:
        print(f"| {x['level']} | {x['check']} | {x['quantity']} | {x['limit']} | {x['worst']} | {x['worst_draw'][5:]} | "
              f"{100 * x['margin']:.1f} % |")
    for x in counted:
        print(f"| {x['level']} | {x['check']} (counted) | {x['quantity']} | {x['limit']} | {x['worst']} | {x['worst_draw'][5:]} | |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--commit", required=True, help="the commit the images were built from")
    ap.add_argument("--tag", required=True)
    ap.add_argument("runs", type=Path)
    given = ap.parse_args()
    main(given.runs.expanduser().resolve(), given.commit, given.tag)
