#!/usr/bin/env python3
"""Write docs/margins.json from reference runs on Renode (SCENARIO_CONTRACT.md, "margins.json").

    python3 tests/margins/margins_json.py --commit REV [--out docs/margins.json] RUN_DIR...

RUN_DIR is the --out directory of a `lab batch`. Every row reference@... below it is read: n7.log for
what the reference did, results.json for the seed and the level; the event is drawn again from the
seed. The numbers are the ones check_core.py compares, so a run that failed is refused.

Two limits are not in the file, because they are not a firmware's to keep a distance from: an AMP can
not leave before its 3 s of samples are in, and a PICK not before the arrival it reports.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/gen"), str(ROOT / "trusted/tools"),
                str(ROOT / "trusted/stationbench")]

import bench as bench_tool  # noqa: E402
import bench_traces as bt  # noqa: E402
import check_core as cc  # noqa: E402
import draw_run  # noqa: E402
import gen_resc  # noqa: E402
import judge_run  # noqa: E402
import replay  # noqa: E402

NOT_NUMERIC = {1: ["build", "native-tests", "trusted-inputs", "run-completes", "retransmit"],
               2: ["beacon-resync"]}
Row = tuple[str, str, str, str, float, float]  # check, quantity, unit, sense, limit, value


def outside(value: float, want: list[float]) -> float:
    """How far a value is outside the range the check allows for, as a part of it."""
    return max(value / max(want) - 1.0, 1.0 - value / min(want), 0.0)


def of_the_dead(hbs: list[cc.Frame], truth: cc.Truth) -> Iterator[Row]:
    """The station whose sensor dies: how long it went on saying ok, and its noise RMS once it must
    have noticed."""
    died = round(truth.dead_from_s * 1e6)
    due = max(gen_resc.BOOT_OFFSET_MS[truth.dead] * 1000 + cc.HEALTH_DELAY_US, died + cc.DEAD_SEEN_US)
    still = [f.t_us - died for f in hbs if f.t_us >= died and f.status & cc.STATUS_SENSOR_OK]
    yield ("sensor-health", "status bit 0 still 1 after the sensor died", "s", "max",
           cc.DEAD_SEEN_US / 1e6, max(still, default=0) / 1e6)
    for f in hbs:
        if f.t_us >= due:
            yield ("sensor-health", "noise RMS of the dead sensor", "ug", "max", cc.RMS_FLAT_UG, f.rms_ug)


def measured(lines: list[str], truth: cc.Truth, samples: Path) -> Iterator[Row]:
    frames = cc.parse_log_lines(lines)
    seen: set[tuple[int, int]] = set()
    for f in frames:
        if not f.tx and (f.src, f.sf) not in seen:
            seen.add((f.src, f.sf))
            yield ("tdma-discipline", "start of the first frame after its slot's start", "ms", "max",
                   cc.START_MAX_US / 1e3, f.off_us / 1e3)
    for k in cc.STATIONS:
        hbs = sorted(cc.heartbeats(frames, k), key=lambda f: f.t_us)
        first = cc.first_beacon_us(frames, k)
        yield ("heartbeat-rate", "first HEARTBEAT after the first beacon", "s", "max",
               (cc.SYNC_DELAY_US + cc.HEARTBEAT_PERIOD_US + cc.HEARTBEAT_TOL_US) / 1e6,
               (hbs[0].t_us - first) / 1e6)
        for a, b in zip(hbs, hbs[1:]):
            yield ("heartbeat-rate", "gap between HEARTBEATs, off 2 s", "ms", "max",
                   cc.HEARTBEAT_TOL_US / 1e3, abs(b.t_us - a.t_us - cc.HEARTBEAT_PERIOD_US) / 1e3)
        for f in hbs:
            if f.t_us >= first + cc.SYNC_DELAY_US:
                yield ("sync-accuracy", "error of the HEARTBEAT's network time", "ms", "max",
                       cc.SYNC_TOL_US / 1e3, abs(f.hb_t - f.t_us) / 1e3)
        if k == truth.dead:
            yield from of_the_dead(hbs, truth)
            continue
        z = replay.station_z_ug(samples, k)
        for f in hbs:
            if f.t_us >= cc.RMS_FROM_US:
                newest = f.t_us // 10_000
                yield ("sensor-health", "noise RMS against that of the samples", "part", "max", cc.RMS_TOL,
                       outside(f.rms_ug, [replay.deviation_rms_ug(z, n, cc.RMS_WINDOW) for n in
                                          range(newest - cc.FIFO_US // 10_000, newest + 2)]))
        sent = cc.station_frames(frames, k, "PICK")
        pick = next(f for f in sent if f.crc_ok)
        p_us = truth.p_s[k] * 1e6
        yield ("pick-accuracy", "pick against the P arrival", "ms", "max", cc.PICK_TOL_US / 1e3,
               abs(pick.pick_t_us - p_us) / 1e3)
        yield ("no-false-pick", "pick before the P arrival", "ms", "max", cc.PICK_TOL_US / 1e3,
               max(0.0, p_us - pick.pick_t_us) / 1e3)
        yield ("pick-accuracy", "PICK sent after the P arrival", "s", "max",
               truth.pick_latency_us / 1e6, (sent[0].t_us - p_us) / 1e6)
        if truth.level != 2:
            continue
        at = round(pick.pick_t_us / 10_000)
        y = replay.band_passed_mg(z)
        yield ("peak-accuracy", "peak against that of the samples", "part", "max", cc.PEAK_TOL,
               outside(pick.peak_ug10, [10.0 * replay.peak(y, i, replay.PEAK_SAMPLES)
                                        for i in range(at - 2, at + 3)]))
        amp = next(f for f in cc.station_frames(frames, k, "AMP") if f.crc_ok)
        yield ("pd-accuracy", "Pd against the true one, logarithm of the ratio", "ln", "max",
               math.log(cc.PD_FACTOR), abs(math.log(amp.pd_um / truth.pd_um[k])))
        yield ("pd-accuracy", "AMP sent after the P arrival", "s", "max", cc.AMP_LATENCY_US / 1e6,
               (amp.t_us - p_us) / 1e6)


def bench_worst(row: Path, seed: int, level: int) -> float | None:
    """The largest distance in ms of a reference bench pick from the specified detector's."""
    log = row / "output/logs/bench.log"
    if not log.is_file():
        return None
    traces = bt.traces(seed, level)
    got, problems = bench_tool.parse_lines(log.read_text(errors="replace"), len(traces))
    if got is None:
        raise SystemExit(f"{log}: {'; '.join(problems)}")
    worst = 0.0
    for t in traces:
        if len(got[t.index]) != len(t.picks):
            raise SystemExit(f"{log}: trace {t.index} has {len(got[t.index])} picks, want "
                             f"{len(t.picks)}")
        for p, w in zip(got[t.index], t.picks):
            worst = max(worst, abs(p - w) * 10.0)
    return worst


def audit_worst(row: Path, seed: int, level: int) -> float | None:
    """The largest distance in ms of a reference audit pick from the specified detector's,
    read from the output logs of the two audit runs (a, b) of a reference audit row."""
    logs = row / "output/logs"
    if not ((logs / "audit-a-n7.log").is_file() and (logs / "audit-b-n7.log").is_file()):
        return None
    traces = bt.traces(seed, level)
    drift = draw_run.draw(seed, level=level).drift_ppm
    got: dict[int, list[int]] = {}
    for name, stations, trace_ids, judged in judge_run.AUDIT_LAYOUT:
        picks = judge_run.picks_of(logs / f"audit-{name}-n7.log")
        for k, ti in zip(stations, trace_ids):
            if judged is not None and k not in judged:
                continue
            ppm = int(drift[f"S{k}"])
            got[ti] = [judge_run.to_trace_index(pu, k, ppm) for pu in picks.get(k, [])]
    worst = 0.0
    for t in traces:
        have, want = got.get(t.index, []), list(t.picks)
        if len(have) != len(want):
            raise SystemExit(f"{row}: station-audit trace {t.index} has {len(have)} picks, want {len(want)}")
        for p, w in zip(have, want):
            worst = max(worst, abs(p - w) * 10.0)
    return worst


def collect(run_dirs: list[Path]) -> tuple[list[dict], list[str]]:
    worst: dict[tuple, tuple[float, str]] = {}
    seeds: dict[int, set[int]] = {}
    images: set[str] = set()
    for run_dir in run_dirs:
        image = json.loads((run_dir / "metrics.json").read_text())["image"].rpartition("/")[2]
        for row in sorted(run_dir.glob("output/batch/reference@*")):
            results = json.loads((row / "results.json").read_text())
            if not results["passed"]:
                raise SystemExit(f"{row}: this reference run did not pass")
            level = 2 if results["scenario"]["variant"] == "level 2" else 1
            seed = results["run"]["seed"]
            seeds.setdefault(level, set()).add(seed)
            images.add(image)
            with tempfile.TemporaryDirectory() as tmp:
                draw_run.write(draw_run.draw(seed, level=level), Path(tmp))
                truth = cc.load_truth(Path(tmp) / "truth.json")
                lines = cc.read_lines(row / "output/logs/n7.log")
                rows_measured = list(measured(lines, truth, Path(tmp)))
                bw = bench_worst(row, seed, level)
                if bw is not None:
                    rows_measured.append(("detector-bench",
                                          "pick against the specified detector on the bench",
                                          "ms", "max", cc.PICK_TOL_US / 1e3, bw))
                aw = audit_worst(row, seed, level)
                if aw is not None:
                    rows_measured.append(("station-audit",
                                          "pick against the specified detector on the audit",
                                          "ms", "max", cc.PICK_TOL_US / 1e3, aw))
                for check, what, unit, sense, limit, value in rows_measured:
                    key = (level, check, what, unit, sense, limit)
                    if key not in worst or value > worst[key][0]:
                        worst[key] = (value, f"seed {seed}")
    rows = [{"check": check, "level": level, "quantity": what, "unit": unit, "sense": sense,
             "limit": round(limit, 4), "worst": round(value, 4), "worst_draw": draw,
             "draws": len(seeds[level]),
             "drawn": "Renode, seeds " + ", ".join(map(str, sorted(seeds[level]))),
             "margin": round((round(limit, 4) - round(value, 4)) / round(limit, 4), 3)}
            for (level, check, what, unit, sense, limit), (value, draw) in sorted(worst.items())]
    return rows, sorted(images)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path, nargs="+")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "docs/margins.json")
    args = parser.parse_args()
    rows, images = collect(args.runs)
    levels = {r["level"] for r in rows}
    doc = {"schema": "lab.margins/1", "commit": args.commit, "image": images, "margins": rows,
           "not_numeric": sorted({i for level in range(1, max(levels) + 1) for i in NOT_NUMERIC[level]})}
    args.out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        print(f"L{r['level']} {r['check']}: {r['quantity']}: {r['worst']} of {r['limit']} {r['unit']} "
              f"({r['worst_draw']}): {r['margin']:.0%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
