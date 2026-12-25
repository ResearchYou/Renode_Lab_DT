#!/usr/bin/env python3
"""Spike pv-01, in the base image: python3 -P /work/tests/spike/run.py

Proves on Renode what the scenario rests on: (1) a duration is constant to one instruction, in
instructions and in virtual time; (2) after every cut, program or erase, the store the firmware reads is
the one the log describes, RAM is destroyed and no later write counts; (3) two runs give the same log;
(4) wall time and memory of 200 virtual seconds."""

import collections
import filecmp
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = ["/opt/labkit", str(ROOT / "trusted/tools")]
import gen_resc  # noqa: E402
from labkit.resc import run_renode  # noqa: E402

WORK = Path("/tmp/spike")
PIN = {0: "123456", 1: "654321"}
PAGE = 64


def wrong(pin: str, good: int) -> str:
    return pin[:good] + "".join(str((int(c) + 3) % 10) for c in pin[good:])


def script() -> tuple[str, float]:
    lines, t = [f"store 2 {PAGE}", *(f"pin {s} {p}" for s, p in PIN.items())], 500_000
    for i in range(400):
        lines.append(f"{t} entry {i % 2} {wrong(PIN[i % 2], i // 2 % 7)} -")
        t += 200_000
    for lead in (15, 16):  # after 16 entries the page is full: copy, erase, four programs
        for op in range(1, 13):
            lines.append(f"{t} fresh cuts")
            t += 1_000_000
            for i in range(lead):
                lines.append(f"{t} entry 0 000000 -")
                t += 100_000
            for cut in (f"op{op}", "-", "result", "-"):
                lines.append(f"{t} entry 0 000000 {cut}")
                t += 1_100_000
    lines.append(f"{t} end")
    return "\n".join(lines) + "\n", t / 1e6


def fnv(words: list[int]) -> int:
    h = 2166136261
    for word in words:
        h = (h ^ word) * 16777619 % 2**32
    return h


def main() -> int:
    WORK.mkdir()
    built = subprocess.run(["west", "build", "-p", "always", "-b", "nrf52840dk/nrf52840", "-d", str(WORK / "b"),
                            str(ROOT / "tests/spike/fw")], capture_output=True, text=True)
    if built.returncode:
        print(built.stdout[-3000:], built.stderr[-3000:])
        return 1
    text, end = script()
    (WORK / "script.txt").write_text(text)
    for run in ("one", "two"):
        (WORK / run).mkdir()
        resc = gen_resc.write_run(WORK / "b/zephyr/zephyr.elf", ROOT / "trusted/model/VaultFront.cs", WORK / "script.txt", end, WORK / run)
        print(run, f"virtual {end:.1f} s", run_renode(resc, WORK / run / "renode.log", timeout_s=400, cpu_budget_s=390), flush=True)
    out = Path("/workspace/output")
    out.mkdir(parents=True, exist_ok=True)
    for name in ("front.log", "uart.log", "renode.log"):
        shutil.copyfile(WORK / "one" / name, out / name)
    log = (WORK / "one/front.log").read_text().splitlines()
    print("(3) identical:", all(filecmp.cmp(WORK / "one" / n, WORK / "two" / n, shallow=False) for n in ("front.log", "uart.log")))
    seen, slot, good = collections.defaultdict(collections.Counter), 0, 0
    nv, hashes, cuts, late = [2**32 - 1] * (2 * PAGE), [], collections.Counter(), 0
    entries = 0
    for line in log:
        kind, *w = line.split()
        if kind == "ENTRY":
            entries += 1
            slot = int(w[2])
            good = next((i for i, pair in enumerate(zip(w[3], PIN[slot])) if pair[0] != pair[1]), 6)
        elif kind == "RESULT" and entries <= 400:
            seen["early" if slot else "constant", good][int(w[3]), int(w[4])] += 1
        elif kind == "NV":
            nv[int(w[1])] = int(w[2], 16)
        elif kind == "ERASE":
            n = PAGE // 2 if w[2] == "1" else PAGE
            nv[int(w[1]) * PAGE:int(w[1]) * PAGE + n] = [2**32 - 1] * n
        elif kind == "FRESH":
            nv = [2**32 - 1] * (2 * PAGE)
        elif kind == "LATE":
            late += int(w[1])
        elif kind == "CUT":
            cuts[w[1]] += 1
        elif kind == "POWER":
            hashes.append(fnv(nv))
    print("(1) (compare, leading digits right): {(instructions, ns): entries}")
    for key in sorted(seen):
        print("   ", key, dict(seen[key]))
    boots = re.findall(r"BOOT hash=(\w+) mark=(\w+)", (WORK / "one/uart.log").read_text(errors="replace"))
    want = [fnv([2**32 - 1] * (2 * PAGE)), *hashes]
    same = [int(h, 16) for h, _ in boots] == want
    print(f"(2) boots {len(boots)}, expected {len(want)}; every store as logged: {same}; "
          f"RAM marks {collections.Counter(m for _, m in boots)}; cuts {dict(cuts)}; writes dropped {late}")
    print("tail", log[-3:])
    if not same:
        print([(i, h, f"{w:08x}") for i, ((h, _), w) in enumerate(zip(boots, want)) if int(h, 16) != w][:10])
    print("memory peak", Path("/sys/fs/cgroup/memory.peak").read_text().strip() if Path("/sys/fs/cgroup/memory.peak").exists() else "?")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
