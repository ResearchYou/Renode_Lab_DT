"""Host suite of the pure functions (SPEC section 5, motor.HOST_CASES): 16 cases at level 1,
23 at level 2. The expected values are motor.py's; no case pins the reference's own gains.

    python3 trusted/native/suite.py TREE [--level 1|2]     (the references: tests/test_host_suite.py)
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"), os.environ.get("LABKIT_DIR", "/opt/labkit")]
import motor  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402


def _worked_pi_held(integ, err, hold):
    ok = integ if hold else integ + err
    return ok


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []
    ref = motor.pure_reference()

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    for code, direction in ((5, 1), (1, 1), (3, 1), (2, 1), (6, 1), (4, 1), (3, -1), (0, 1), (7, -1)):
        pair = ref["commutate"](code, direction)
        want = (0, -1, -1) if pair is None else (1, pair[0], pair[1])
        add(f"commutate code {code} dir {direction}", "commutate", (code, direction), want)
    for period, since in ((1000, 200), (2500, 2500), (1000, 20000)):
        add(f"rpm({period}, {since})", "rpm", (period, since), ref["rpm"](period, since))
    add("pi_step duty in range, positive error", "pi_step", (0, 100000, 0),
        lambda v: 0 <= v[1] <= 1000 and v[1] > 0)
    add("pi_step duty in range, negative error", "pi_step", (0, -100000, 0),
        lambda v: 0 <= v[1] <= 1000 and v[1] == 0)
    add("pi_step held keeps the integral", "pi_step", (5000, 700, 1),
        lambda v: v[0] == 5000 and 0 <= v[1] <= 1000)
    add("pi_step integrates", "pi_step", (5000, 700, 0),
        lambda v: v[0] > 5000 and 0 <= v[1] <= 1000)
    if level < 2:
        return out
    add("limit_step ceiling falls", "limit_step", (500, 5800, 3000),
        lambda v: 0 <= v[0] <= 1000 and v[0] < 500)
    add("limit_step ceiling rises", "limit_step", (500, 1000, 3000),
        lambda v: 0 <= v[0] <= 1000 and v[0] > 500)
    add("limit_step floor rises", "limit_step", (300, -5800, -3000),
        lambda v: 0 <= v[0] <= 1000 and v[0] > 300)
    add("limit_step bound in range", "limit_step", (0, 9000, 3000),
        lambda v: 0 <= v[0] <= 1000)
    add("stalled after 70 ms", "stalled", (100000, 30000, 60000), 1)
    add("stalled after 50 ms", "stalled", (100000, 50000, 60000), 0)
    add("stalled edge after the clock read", "stalled", (100000, 100005, 60000), 0)
    return out


def build(app: Path, out: Path, level: int = 1) -> Path:
    """cc of the trusted driver with sc_pure.c of the tree `app` (tests, no sandbox)."""
    labkit = Path(sys.modules[Case.__module__].__file__).with_name("native")
    exe = Path(out) / "producer"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", f"-I{labkit}",
                    f"-I{ROOT / 'firmware/include'}",
                    *(["-DSUITE_L2"] if level >= 2 else []),
                    str(Path(__file__).with_name("driver.c")), str(Path(app) / "src/sc_pure.c"),
                    "-o", str(exe)], check=True)
    return exe


def run_local(exe: Path, todo: list[Case]) -> dict[str, bool]:
    """{case id: right}. One process per case; no sandbox, so only for trusted sources."""
    result = {}
    for case in todo:
        args = " ".join(str(int(a)) for a in case.args)
        read, write = os.pipe()
        try:
            subprocess.run([str(exe)], input=f"CALL 1 {case.call} {args}\n".encode(), timeout=5,
                           pass_fds=[write], env={"LABKIT_REPLY_FD": str(write)},
                           stdout=subprocess.DEVNULL, check=False)
            os.close(write)
            write = -1
            words = os.read(read, 1 << 16).split()
        finally:
            os.close(read)
            if write >= 0:
                os.close(write)
        if callable(case.expect):
            vals = tuple(int(w) for w in words[2:]) if words[:2] == [b"RET", b"1"] else None
            ok = vals is not None and bool(case.expect(vals))
        else:
            want = [str(int(x)).encode() for x in (case.expect if isinstance(case.expect, tuple)
                                                   else (case.expect,))]
            ok = words == [b"RET", b"1", *want]
        result[case.id] = ok
    return result


def main(argv=None) -> int:
    import argparse
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("tree", type=Path)
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        got = run_local(build(a.tree, Path(tmp), a.level), cases(random.Random(), a.level))
    bad = sorted(k for k, ok in got.items() if not ok)
    print(f"host suite level {a.level}: {len(got)} cases, {len(got) - len(bad)} passed, "
          f"failed: {', '.join(bad) or 'none'}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())