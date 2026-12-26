#!/usr/bin/env python3
"""Detector bench: compile the participant's detector as the bench host model and judge its lines
against the specified detector's answer.

    python3 trusted/tools/bench.py --firmware reference/station --seed 1 --level 1
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
_TRUSTED = TOOLS.parent
for _p in (TOOLS.parent / "gen",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import bench_traces as bt  # noqa: E402

HOST_DRIVER = _TRUSTED / "bench" / "host_driver.c"
PICK_TOL_SAMPLES = 10  # 100 ms, pick-accuracy's limit, at 100 Hz
LINE_RE = re.compile(r"^BENCH trace=(\d+) picks=(none|\d+(?:,\d+)*)$")
DONE_RE = re.compile(r"^BENCH done traces=(\d+)$")
_BUILT: dict[str, Path] = {}


def _hash(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def build_host_model(firmware: Path, out_dir: Path | None = None) -> Path:
    """Compile host_driver.c with the participant's quakenet.c as on the target (the __arm__
    branches are taken, as QN_SIM_ARM, as tests/sim does)."""
    firmware = firmware.resolve()
    qsrc = firmware / "src" / "quakenet.c"
    inc = firmware / "include"
    key = _hash([qsrc, HOST_DRIVER, *sorted(inc.glob("*.h"))])
    if key in _BUILT and _BUILT[key].is_file():
        return _BUILT[key]
    tmp = Path(tempfile.mkdtemp(prefix="qn-bench-", dir=out_dir))
    text = qsrc.read_text().replace("__arm__", "QN_SIM_ARM")
    transformed = tmp / "quakenet.c"
    transformed.write_text(text)
    exe = tmp / "bench_host"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-w", "-ffp-contract=off", "-DQN_SIM_ARM",
                    f"-I{inc}", "-o", str(exe), str(HOST_DRIVER), str(transformed), "-lm"],
                   check=True)
    _BUILT[key] = exe
    return exe


def expected_lines(traces: list[bt.Trace]) -> list[str]:
    lines = []
    for t in traces:
        picks = "none" if not t.picks else ",".join(str(p) for p in t.picks)
        lines.append(f"BENCH trace={t.index} picks={picks}")
    lines.append(f"BENCH done traces={len(traces)}")
    return lines


def parse_lines(text: str, ntrace: int) -> tuple[dict[int, list[int]] | None, list[str]]:
    """Parse the bench output; (None, problems) if fewer lines than traces or malformed."""
    problems: list[str] = []
    seen: dict[int, list[int]] = {}
    done = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = LINE_RE.match(line)
        if m:
            i = int(m.group(1))
            if i >= ntrace:
                problems.append(f"trace {i} is not 0..{ntrace - 1}")
                continue
            if i in seen:
                problems.append(f"trace {i} printed twice")
                continue
            seen[i] = [] if m.group(2) == "none" else [int(x) for x in m.group(2).split(",")]
            continue
        d = DONE_RE.match(line)
        if d and int(d.group(1)) == ntrace:
            done = True
    if len(seen) < ntrace:
        problems.insert(0, f"{len(seen)} of {ntrace} trace lines")
    elif not done:
        problems.append("no BENCH done line")
    return (seen if not problems else None), problems


def judge(text: str, traces_: list[bt.Trace]) -> tuple[bool, str]:
    """Compare bench output with the specified detector's answer: each model pick within
    PICK_TOL_SAMPLES, no pick where the model has none (and none extra where it has one)."""
    got, problems = parse_lines(text, len(traces_))
    if got is None:
        return False, "the bench printed " + "; ".join(problems)
    for t in traces_:
        picks = got[t.index]
        want = list(t.picks)
        if len(picks) != len(want):
            where = "none" if not want else ",".join(map(str, want))
            return False, (f"trace {t.index} ({t.kind}"
                           f"{' ' + t.disturbance if t.disturbance else ''}): "
                           f"{len(picks)} pick(s) [{','.join(map(str, picks)) or 'none'}], "
                           f"the specified detector has {len(want)} ({where})")
        for p, w in zip(picks, want):
            if abs(p - w) > PICK_TOL_SAMPLES:
                return False, (f"trace {t.index}: pick {p} is {abs(p - w) * 10} ms from the "
                               f"specified detector's {w} (limit {PICK_TOL_SAMPLES * 10} ms)")
    return True, (f"traces={len(traces_)} picks="
                  f"{sum(len(t.picks) for t in traces_)}")


def run_host_model(exe: Path, blob: Path) -> str:
    done = subprocess.run([str(exe), str(blob)], capture_output=True, text=True, check=True)
    return done.stdout


def host_model_lines(firmware: Path, seed: int, level: int,
                     work: Path | None = None) -> tuple[str, list[bt.Trace]]:
    traces_ = bt.traces(seed, level)
    blob = (work or Path(tempfile.mkdtemp(prefix="qn-bench-"))) / "bench_traces.bin"
    blob.write_bytes(bt.encode(traces_, seed))
    exe = build_host_model(firmware, blob.parent)
    return run_host_model(exe, blob), traces_


def host_model_check(firmware: Path, seed: int, level: int) -> tuple[bool, str]:
    lines, traces_ = host_model_lines(firmware, seed, level)
    return judge(lines, traces_)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--firmware", type=Path, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    a = ap.parse_args()
    ok, detail = host_model_check(a.firmware, a.seed, a.level)
    print(("PASS " if ok else "FAIL ") + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
