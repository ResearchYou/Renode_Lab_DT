#!/usr/bin/env python3
"""docs/margins.json from passed reference runs: how far the reference stays from every numeric limit.

    margins.py --image TAG [--image TAG ...] --commit SHA LEVEL=RUN [LEVEL=RUN ...] > docs/margins.json

RUN is a folder with results.json and logs/. Limits come from check_gw.py; where a limit is a band around
a nominal value the distance is measured from the nominal value and the band is the scale.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "common")]

import check_gw  # noqa: E402

CPU_BUDGET_S = 300  # harness/grade.py
JUDGED_BY_VALUE = ["build", "native-tests", "trusted-inputs", "signal-packing", "e2e-drop", "firewall",
                   "uds-session", "uds-security"]
WHY = {
    "uds-session": "judges a state: which service answers in which session. S3 is asked for at two silences, 4.9 and 5.1 s, 100 ms "
                   "to either side of the rule's 5 s; each answer is right or wrong, and no run shows when S3 ran out",
    "uds-security": "judges a sequence: seed, key, unlock, lockout. The lockout is asked for at 1.8 and 2.15 s after the third wrong "
                    "key, 200 and 150 ms from the rule's 2 s; each answer is right or wrong, and no run shows when the lockout ended",
}


def too_early(exchange: dict) -> list[int]:
    """Microseconds that each consecutive frame came before STmin was over; negative when it came later."""
    early, sent, frames = [], 0, exchange["cf_times"]
    for _, block, stmin_us, status in exchange["fcs"]:
        if status != 0:
            continue
        chunk = frames[sent:sent + (block or len(frames))]
        early += [stmin_us - (b - a) for a, b in zip(chunk, chunk[1:])]
        sent += len(chunk)
    return early


def off_the_rule(logs: dict) -> int:
    """Largest distance, in microseconds, between a 0x300 and the moment at which the 30 ms rule and the rule of two good frames
    give the SpeedValid that it carries; 0 when every frame carries the value of its own moment."""
    truth = check_gw.Timeline(logs, max(event[0] for node in (0, 1, 3, 4) for event in logs[node]))
    spans = list(zip(truth.times, [*truth.times[1:], float("inf")], (state["speed_valid"] for state in truth.states)))
    worst = 0
    for t, _, data, _ in check_gw.rx_frames(logs[3], 0x300):
        if t >= check_gw.CLUSTER_START_US:
            shown = check_gw.vg_ref.unpack(0x300, data)["speed_valid"]
            worst = max(worst, min(max(start - t, t - end, 0) for start, end, valid in spans if valid == shown))
    return worst


def measured(run: Path, level: int) -> list[tuple[str, str, str, float, float]]:
    """(check, quantity, unit, limit, value) of one run; every limit is a maximum."""
    results = json.loads((run / "results.json").read_text())
    if not results["passed"]:
        raise SystemExit(f"{run} did not pass: margins come from reference runs only")
    logs = check_gw.load_logs(run / "logs")
    detail = {item["name"]: item["detail"] for item in check_gw.check(run / "logs", level)["items"]}
    period, doors, counts = detail["cluster-period"], detail["door-routing"], detail["no-flood"]
    seconds = check_gw.run_end_us(logs) / 1e6
    exchanges = check_gw.build_uds_transcript(check_gw.parse_uds_frames(logs))
    short = [early for ex in exchanges for early in too_early(ex)]
    rows = [
        ("run-completes", "processor time of the simulation", "s", CPU_BUDGET_S, results["run"]["renode_cpu_s"]),
        ("cluster-period", "0x300 later than 50 ms after the last", "ms", 5, period["max_interval_us"] / 1e3 - 50),
        ("cluster-period", "0x300 earlier than 50 ms after the last", "ms", 5, 50 - period["min_interval_us"] / 1e3),
        ("door-routing", "door change to 0x210", "ms", 20, doors["delay_max_us"] / 1e3),
        ("door-routing", "gap between two 0x210", "ms", check_gw.DOOR_210_MAX_GAP_US / 1e3, doors["longest_gap_us"] / 1e3),
        ("no-flood", "0x300 frames over 20 per second", "frames", 20, counts["0x300"] - int(seconds * 20)),
        ("no-flood", "0x210 frames over 10 per second and one per change", "frames", 10,
         counts["0x210"] - int(seconds * 10) - doors["changes"]),
        ("timeout", "SpeedValid off the moment that the 30 ms rule gives", "ms", check_gw.BAND_US / 1e3, off_the_rule(logs) / 1e3),
        ("uds-timing", "request to first response", "ms", 50, detail["uds-timing"]["max_latency_us"] / 1e3)]
    if short:
        rows.append(("uds-read", "consecutive frame earlier than STmin", "ms", check_gw.STMIN_SLACK_US / 1e3, max(short) / 1e3))
    return rows


def margins(runs: list[tuple[int, Path]]) -> list[dict]:
    worst: dict[tuple, tuple[float, str, int]] = {}
    for level, run in runs:
        seed = json.loads((run / "results.json").read_text())["run"]["seed"]
        for check, quantity, unit, limit, value in measured(run, level):
            key = (check, level, quantity, unit, limit)
            before = worst.get(key, (float("-inf"), "", 0))
            worst[key] = (*max(before[:2], (round(value, 3), f"seed {seed}")), before[2] + 1)
    return [{"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max", "limit": limit,
             "worst": value, "worst_draw": draw, "draws": draws, "drawn": "whole shifts on Renode",
             "margin": round((limit - value) / limit, 3)}
            for (check, level, quantity, unit, limit), (value, draw, draws) in sorted(worst.items())]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, action="append", help="once per image the runs were made on")
    parser.add_argument("--commit", required=True)
    parser.add_argument("runs", nargs="+", metavar="LEVEL=RUN")
    args = parser.parse_args()
    runs = [(int(level), Path(run)) for level, run in (text.split("=", 1) for text in args.runs)]
    print(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image[0] if len(args.image) == 1 else args.image, "margins": margins(runs),
                      "not_numeric": JUDGED_BY_VALUE, "not_numeric_because": WHY}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
