#!/usr/bin/env python3
"""Each variant's flown row beside the model's row of the same seeds (docs/MEASUREMENTS.md).

    rows.py OUTPUT_DIR...        runs named <variant>_s<seed>

The variant names the model's policy (with or without its l1_/l2_ prefix, see MODEL); the level is
the run's plan's. Printed a variant: failed checks twin and model (with the seeds they differ on)
and, where a job hung, the worst time from its start to the pump's off.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import judge
from judge import gen_plan, watch

MODEL = {"sup100": "supervision_100ms", "sup100_record_first": "supervision_100ms_record_first",
         "sup110": "supervision_110ms", "sup40": "supervision_40ms", "sup30": "supervision_30ms",
         "record_in_ram": "record_in_noinit", "hook200_in_the_begin_hook": "reference",
         "supervisor_thread_beside": "reference", "sup40_two_word_mark": "two_words_a_mark",
         "sup100_two_word_mark": "two_words_a_mark"}
POLICIES = {c.name: c for c in (watch.Ref,) + watch.L1_MUTANTS + watch.L2_ONLY + watch.ALT_2}


def hang_off(lines):
    """Times from each hung job's start (level 2: its body's, else INJECT) to the next PUMP 0."""
    out, start = [], None
    for t, kind, pos, kv in watch.parse(lines):
        if kind == "INJECT":
            start = t if kv["kind"] == "hang" else None
        elif kind == "BODY" and start is not None:
            start = t
        elif kind == "BOOT":
            start = None
        elif kind == "PUMP" and pos[0] == "0" and start is not None:
            out.append(t - start)
            start = None
    return out


def failed(verdicts):
    return tuple(c for c, r in verdicts.items() if r != "pass")


def main(argv=None) -> int:
    rows = {}
    for out in (argv or sys.argv[1:]):
        for run in Path(out).iterdir():
            m = re.fullmatch(r"(.+)_s(\d+)", run.name)
            if not m or not run.is_dir():
                continue
            variant, seed = re.sub(r"^l[12]_", "", m.group(1)), int(m.group(2))
            level = gen_plan.plan_from_text((run / "plan.txt").read_text())["level"]
            model = watch.judge(seed, level, POLICIES[MODEL.get(variant, variant)])
            worst = hang_off((run / "bench.log").read_text().splitlines())
            rows.setdefault((level, variant), {})[seed] = (failed(judge.judge(run)), failed(model), worst)
    for (level, variant), seeds in sorted(rows.items()):
        print(f"== level {level} {variant}, seeds {sorted(seeds)}")
        for who, i in (("twin ", 0), ("model", 1)):
            sets = {}
            for seed, row in sorted(seeds.items()):
                sets.setdefault(row[i], []).append(seed)
            for checks, at in sets.items():
                print(f"  {who} seeds {at}: fails {', '.join(checks) or 'nothing'}")
        times = [t for row in seeds.values() for t in row[2]]
        if times:
            print(f"  twin hung job's start to PUMP 0, us: {min(times)}..{max(times)} (n={len(times)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
