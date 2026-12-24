"""Level 4 on the native twin: cut the power at one flash operation, then go on.

    sweep.py FIRMWARE_DIR [--all]

One session sends 58 new AUTHs (one sector holds 53 records) and then replays the last
eight. The power fails at the n-th flash operation (a word or an erase); the host sends the
unanswered request again. For the "boot" cuts it fails in the middle of the session and once
more at the n-th operation after that, which is where a token compacts its sector. A token
survives a cut when every AUTH is counted exactly once and every replay is refused.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "harness"), str(ROOT / "tests" / "native")]
import judge  # noqa: E402
import token_script as ts  # noqa: E402
import twin  # noqa: E402

AUTHS = 58
WORDS = 77
MIDDLE = 2000
FIRST_FULL = 1 + 53 * WORDS     # the erase of the first boot, then 53 records


def script() -> list[ts.Request]:
    rng = random.Random(4)
    new = [ts.Request(f"A{i}", i, ts.CMD_AUTH, 0x500 + i, rng.randbytes(32), True, "OK", "", False)
           for i in range(1, AUTHS + 1)]
    return new + [ts.Request(f"R{r.seq}", 100 + r.seq, r.command, r.nonce, r.challenge, True,
                             "ERR_REPLAY", "", False) for r in new[-8:]]


def fault(exe: Path, requests: list[ts.Request], cuts: tuple[int, ...], out: Path) -> str:
    """Why the token does not survive a cut at this operation, or an empty string."""
    out.mkdir()
    (out / "script.txt").write_text(ts.script_text(requests))
    (out / "flash").write_bytes(bytes(0x8000))
    command = [str(exe), *(str(out / n) for n in ("script.txt", "state", "flash")), str(out)]
    for value in (*cuts, 0):
        subprocess.run(command, env=dict(os.environ, TWIN_CUT=str(value)), timeout=20, check=False)
    answers = [(int(f["row"]), bytes.fromhex(f["frame"]))
               for e, f in judge.host_events((out / "renode.log").read_text()) if e == "IN"]
    counter = 0
    for row, frame in answers:
        request, status = requests[row - 1], frame[4]
        got = struct.unpack_from("<I", frame, 6)[0]
        if request.expected == "OK":
            counter += 1
            # A request cut off after its record was complete is a replay when it comes again.
            if got != counter or status not in (0, 4):
                return f"{request.label}: status {status} counter {got}, expected counter {counter}"
        elif status != 4 or got != counter:
            return f"{request.label}: replay answered with status {status}, counter {got}"
    return "" if len(answers) == len(requests) else f"only {len(answers)} answers"


def points(everything: bool) -> list[tuple[int, ...]]:
    if everything:
        return ([(n,) for n in range(1, FIRST_FULL + 4 * WORDS)]
                + [(MIDDLE, n) for n in range(1, 3 * WORDS)])
    near = range(FIRST_FULL - 2, FIRST_FULL + 4)
    words = [FIRST_FULL + 1 + n for n in (10, 40, 76, 77, 78, 79, 120)]
    single = sorted({1, 2, 3, 40, 78, 79, 80, 200, MIDDLE, *near, *words})
    return [(n,) for n in single] + [(MIDDLE, n) for n in (1, 2, 40, 78, 79, 160)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory(prefix="yk-l4-") as tmp:
        exe = twin.build(args.firmware, Path(tmp), arm=True)
        cuts = points(args.all)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            faults = list(pool.map(
                lambda cut: fault(exe, script(), cut, Path(tmp) / "-".join(map(str, cut))), cuts))
        for cut, why in zip(cuts, faults):
            if why:
                bad += 1
                if bad <= 20:
                    print(f"cut at operation {' then '.join(map(str, cut))}: {why}")
    print(f"{len(cuts) - bad} of {len(cuts)} cuts survived")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
