#!/usr/bin/env python3
"""Seeds whose draw changes when an event whose dying station picks before it dies is refused.

    python3 tests/margins/changed_draws.py --level 2 --first 10001 --last 11000 --jobs 2 --out FILE

Runs the new draw with the fast numpy/C shortcuts (tests/half_solutions/fast.py) and records every
seed with a deadpick refusal before the accepted candidate: its old event is that first refused
candidate. Output: one JSON object per seed that changed, appended to --out.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests/half_solutions"), str(ROOT / "tests/sim"),
                str(ROOT / "trusted/gen"), str(ROOT / "trusted/tools")]


def one(args: tuple[int, int]) -> dict | None:
    level, seed = args
    import fast  # noqa: PLC0415
    import run_sim as sim  # noqa: PLC0415

    dr = sim.draw_run
    fast.install()
    fast.forget()
    if not hasattr(dr, "_changed_orig_je"):
        dr._changed_orig_je = dr.judge_event
        dr._changed_orig_je2 = dr.judge_event_l2
    fn = dr._changed_orig_je2 if level == 2 else dr._changed_orig_je
    state = {"seen": 0, "old_event_seed": None, "candidates": None}

    def wrapped(event_seed: int, *a: object, **k: object) -> tuple:
        state["seen"] += 1
        r = fn(event_seed, *a, **k)
        if r[0] == "deadpick" and state["old_event_seed"] is None:
            state["old_event_seed"] = event_seed
            state["candidates"] = state["seen"]
        return r

    if level == 2:
        dr.judge_event_l2 = wrapped
    else:
        dr.judge_event = wrapped
    t = time.time()
    d = dr.draw(seed, level=level)
    if state["old_event_seed"] is not None and state["old_event_seed"] != d.event_seed:
        return {"level": level, "seed": seed, "old_event_seed": state["old_event_seed"],
                "old_candidates": state["candidates"], "new_event_seed": d.event_seed,
                "new_candidates": d.candidates, "seconds": round(time.time() - t, 2)}
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--first", type=int, default=10001)
    ap.add_argument("--last", type=int, default=11000)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if a.out.is_file():
        done = {json.loads(x)["seed"] for x in a.out.read_text().splitlines() if x.strip()}
    todo = [(a.level, s) for s in range(a.first, a.last + 1) if s not in done]
    with ProcessPoolExecutor(a.jobs) as pool, a.out.open("a") as log:
        for r in pool.map(one, todo, chunksize=2):
            if r is not None:
                log.write(json.dumps(r) + "\n")
                log.flush()
                print(json.dumps(r), flush=True)
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
