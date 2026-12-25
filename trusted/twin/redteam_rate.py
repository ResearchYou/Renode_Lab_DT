#!/usr/bin/env python3
"""How many drawn shifts a firmware passes in the host twin: every shift is flown and judged by check_gw.py.

    PYTHONPATH=<labkit> redteam_rate.py NAME LEVEL [--shifts 1000] [--first 1] [--jobs 4] [--first-check CHECK]

NAME is a mutant, a red-team folder or "reference". Prints one row for docs/INSTRUCTOR.md: shifts, passes, the
95 % upper limit of the pass rate, how often each check failed, and the seeds that passed. With --first-check
signal-packing or uds-read a shift that fails this check is not judged by the others: faster, the passes are the same.
"""
from __future__ import annotations

import argparse
import functools
import json
import math
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_matrix  # noqa: E402  (sets the path of the two below)
import check_gw  # noqa: E402
import host_twin  # noqa: E402
import vg_ref  # noqa: E402


for _slow in ("crc8_j1850", "pack_101", "pack_110", "pack_130", "pack_1a0"):  # most of the time of a shift
    setattr(vg_ref, _slow, functools.lru_cache(100_000)(getattr(vg_ref, _slow)))
_rx_frames = check_gw.rx_frames
_decoded: dict[int, tuple[list, list]] = {}


def rx_frames_once(events: list, msg_id: int | None = None, start_us: int | None = None,
                   end_us: int | None = None) -> list:
    """check_gw.rx_frames, but every log is decoded once per shift instead of once per question."""
    if id(events) not in _decoded:
        _decoded[id(events)] = (events, _rx_frames(events))  # the list is kept: its id stays its own
    return [frame for frame in _decoded[id(events)][1]
            if (msg_id is None or frame[1] == msg_id) and (start_us is None or frame[0] >= start_us)
            and (end_us is None or frame[0] < end_us)]


check_gw.rx_frames = rx_frames_once


def first_items(logs_dir: Path, level: int, check: str) -> list[dict]:
    logs = check_gw.load_logs(logs_dir)
    if check == "signal-packing":
        end = max(event[0] for n in (0, 1, 3, 4) for event in logs[n])
        return [check_gw.check_signal_packing(logs, check_gw.Timeline(logs, end))]
    exchanges = check_gw.build_uds_transcript(check_gw.parse_uds_frames(logs))
    seed = json.loads((logs_dir / "meta.json").read_text())["gateway_seed"]
    return [item for item in check_gw.uds_items(logs, exchanges, seed, level) if item["name"] == check]


def fly(tree: Path, built: Path, level: int, first_check: str | None, seed: int) -> tuple[int, tuple[str, ...]]:
    _decoded.clear()
    with tempfile.TemporaryDirectory(prefix="vg-rate-") as folder:
        logs = host_twin.simulate(tree, Path(folder) / "logs", seed, level, built)
        items = first_items(logs, level, first_check) if first_check else []
        if all(item["ok"] for item in items):
            _decoded.clear()
            items = check_gw.check(logs, level)["items"]
        return seed, tuple(item["name"] for item in items if not item["ok"])


def upper_limit(passes: int, shifts: int) -> float:
    """Wilson's 95 % upper limit of a rate."""
    rate, z = passes / shifts, 1.96
    middle, half = rate + z * z / (2 * shifts), z * math.sqrt(rate * (1 - rate) / shifts + z * z / (4 * shifts * shifts))
    return (middle + half) / (1 + z * z / shifts)


def flown(name: str, level: int, seeds: range, jobs: int,
          first_check: str | None = None) -> dict[int, tuple[str, ...]]:
    """Failed checks by seed."""
    with tempfile.TemporaryDirectory(prefix="vg-rate-tree-") as folder:
        tree = Path(folder) / "tree"
        source = None if name == "reference" else host_matrix.sources()[name]
        if not host_matrix.mutate(level, source, tree):
            raise SystemExit(f"{name} does not apply at level {level}")
        built = host_twin.compile_tree(tree, Path(folder))
        with ProcessPoolExecutor(jobs) as pool:
            return dict(pool.map(functools.partial(fly, tree, built, level, first_check), seeds, chunksize=10))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("level", type=int, choices=host_matrix.TREES)
    parser.add_argument("--shifts", type=int, default=1000)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--first-check", choices=("signal-packing", "uds-read"))
    args = parser.parse_args()
    results = flown(args.name, args.level, range(args.first, args.first + args.shifts), args.jobs,
                    args.first_check)
    passed = [seed for seed, failed in results.items() if not failed]
    counts = Counter(check for failed in results.values() for check in failed)
    print(f"| `{args.name}` | {args.level} | {len(results)} | {len(passed)} | {len(passed) / len(results):.2%} | "
          f"{upper_limit(len(passed), len(results)):.2%} | {', '.join(f'`{c}` {n}' for c, n in counts.most_common()) or '-'} |")
    if len(passed) <= 60:
        print("passed at seeds:", *passed, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
