#!/usr/bin/env python3
"""o14 tail probe: the 25-26 s steady mean error of one reference over native sets.

    o14_tail.py COUNT FIRST [FIRST...]

Draws the seed pairs exactly as margins.py native does (random.Random(FIRST), COUNT pairs of
seed and seed_pair.second_seed).  Flies only to 32 s with trusted/hostfly's own plant,
firmware and noise stream; the barometer fault cannot start before 30.5 s, so mean_25_26 is
identical to the full flight (checked against margins.measure on a sample).  Prints the worst
evaluations per set prefix and their draws.  Analysis helper for the o14 report, not the judge.
"""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(HERE))

import seed_pair  # noqa: E402

C_SRC = r'''
#define main hostfly_main
#include "hostfly.c"
#undef main
int main(void)
{
    int32_t seed;
    while (scanf("%d", &seed) == 1) {
        fflush(stdout);
        pid_t pid = fork();
        if (pid == 0) {
            double m[6] = {0};
            fly(seed, m);
            printf("%d %d", seed, fault_missing);
            for (int i = 0; i < 6; i++) printf(" %.9f", m[i] * 1000.0);
            puts("");
            fflush(stdout);
            _exit(0);
        }
        int status;
        waitpid(pid, &status, 0);
        if (status) { fprintf(stderr, "seed %d: status %d\n", seed, status); return 1; }
    }
    return 0;
}
'''


def build(tmp: Path) -> Path:
    src = tmp / "tail_fly.c"
    src.write_text(C_SRC)
    common = ["-std=gnu11", "-O2", "-ffp-contract=off", "-w"]
    inc = ["-I", str(ROOT / "trusted/hostfly/shim"), "-I", str(ROOT / "trusted/hostfly"),
           "-I", str(ROOT / "reference/firmware/include"), "-I", str(ROOT / "reference/firmware/src")]
    objs = []
    for tree in (ROOT / "reference/firmware/src",):
        for cfile in sorted(tree.glob("*.c")):
            obj = tmp / (cfile.stem + ".o")
            subprocess.run(["gcc", *common, *inc, "-Dmain=fc_main", "-c", str(cfile), "-o", str(obj)], check=True)
            objs.append(str(obj))
    exe = tmp / "tail_fly"
    subprocess.run(["gcc", *common, "-Wall", "-I", str(ROOT / "trusted/hostfly"), "-I",
                    str(ROOT / "trusted/hostfly/shim"), str(src), *objs, "-o", str(exe), "-lm"], check=True)
    return exe


def fly_seeds(exe: Path, seeds: list[int]) -> dict[int, list[float]]:
    done = subprocess.run([str(exe)], input="\n".join(map(str, seeds)) + "\n", capture_output=True, text=True,
                          check=True)
    out = {}
    for line in done.stdout.splitlines():
        parts = line.split()
        out[int(parts[0])] = [float(x) / 1000.0 for x in parts[2:]]
    if len(out) != len(seeds):
        raise SystemExit(f"tail_fly returned {len(out)} of {len(seeds)} seeds")
    return out


def draws(seed: int) -> dict:
    rng = seed_pair.DotNetRandom(seed)
    v = [rng.next_double() for _ in range(10)]
    bias = -0.30 + 0.60 * v[0]
    p0 = 99000 + 4000.0 * v[1]
    gust = 0.8 + 0.4 * v[2]
    drop_mass = (1.15 + 0.03 * (2.0 * v[3] - 1.0)) * (1.0 + 0.08 * (2.0 * v[5] - 1.0))
    battery = 14.4 + 0.4 * v[4]
    mass_scale = 1.0 + 0.08 * (2.0 * v[5] - 1.0)
    missing = v[6] < 0.5
    sign = -1.0 if v[7] < 0.5 else 1.0
    stuck_offset = sign * (1.5 + 1.5 * v[8])
    drift = -0.4 * v[9]
    extra = seed_pair.DotNetRandom(seed ^ 0x2D5A17)
    e = [extra.next_double() for _ in range(4)]
    fault_s = (32.0 + 20.0 * e[1]) if missing else (30.5 + 21.5 * e[0])
    return {"bias_ms2": bias, "p0_pa": p0, "gust_factor": gust, "drop_mass_kg": drop_mass,
            "battery_start_v": battery, "mass_scale": mass_scale, "mass_kg": 1.40 * mass_scale,
            "fault_kind": "missing" if missing else "stuck", "fault_s": fault_s,
            "stuck_offset_m": stuck_offset, "drift_m": drift}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    count, firsts = int(argv[0]), [int(x) for x in argv[1:]]
    sets = []
    for first in firsts:
        rng = random.Random(first)
        first_seeds = [rng.randrange(1, 2_000_000_000) for _ in range(count)]
        sets.append((first, [(s, seed_pair.second_seed(s)) for s in first_seeds]))
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(Path(tmp))
        values = fly_seeds(exe, [seed for _, pairs in sets for pair in pairs for seed in pair])
    evals = []
    for first, pairs in sets:
        for s1, s2 in pairs:
            m1, m2 = values[s1][4], values[s2][4]
            # worst of the pair by distance from zero (the check is +-0.2 m)
            worst_seed, worst = (s1, m1) if abs(m1) >= abs(m2) else (s2, m2)
            evals.append({"first": first, "seeds": [s1, s2], "means": [m1, m2],
                          "worst_seed": worst_seed, "worst_m": worst})
    print(json.dumps({"count": count, "firsts": firsts, "evals": evals, "draws": {str(s): draws(s)
                                                                                   for s, _ in ((s, None) for first, pairs in sets for pair in pairs for s in pair)}}))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))