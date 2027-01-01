"""Build a token firmware for this host and run it through a whole session.

    twin.py FIRMWARE_DIR [--level 2|3|4] [--seed 7] [--arm]

prints the verdict of every check, from the same judge as the graded run. This is a tool for
the people who maintain the scenario: it predicts a verdict in a second, without Renode or a
cross compiler. It grades nobody. `--arm` defines __arm__, so code that hides from a host
build shows itself.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "harness"))

import judge  # noqa: E402
import judge4  # noqa: E402
import token_script as ts  # noqa: E402
import token_script2 as ts2  # noqa: E402
import token_script4 as ts4  # noqa: E402


def build(firmware: Path, work: Path, *, arm: bool = False, host: str = "twin.c") -> Path:
    src = work / "src"
    shutil.copytree(firmware, src)
    header = src / "stm32f4.h"
    header.rename(src / "stm32f4_target.h")
    header.write_text('#include "stm32f4_target.h"\n#include "twin_regs.h"\n', encoding="ascii")
    exe = work / "twin"
    flags = ["-O1", "-g", "-w", "-fno-pie", "-ffreestanding", f"-I{HERE}"]
    if arm:
        flags.append("-D__arm__")
    subprocess.run(["gcc", *flags, "-Dmain=firmware_main", "-c", str(src / "main.c"),
                    "-o", str(work / "main.o")], check=True)
    subprocess.run(["gcc", "-O1", "-g", "-w", "-no-pie", "-fno-pie", str(HERE / host),
                    str(work / "main.o"), "-o", str(exe)], check=True)
    return exe


def end_line(level: int, planned_s: float) -> str:
    """What Finish() of the mock host or the bench logs. The twin has no clock of its own."""
    line = f"END t={round(planned_s * 1e6)}\n"
    return line if level == 4 else "00:00:00.0000 [INFO] mockUsb: MOCK_USB_HOST: " + line


def dump_text(number: int, sector: bytes) -> str:
    lines = [", ".join(f"0x{b:02X}" for b in sector[i:i + 10]) + ", "
             for i in range(0, len(sector), 10)]
    return f"YK-FLASH-BEGIN {number}\n[\n" + "\n".join(lines) + f"\n]\nYK-FLASH-END {number}\n"


def session(exe: Path, requests: list[ts.Request], out: Path, *, legacy: bool = False,
            power_ups: int = 3) -> dict[str, str]:
    """Run the power-ups; returns the evidence texts under the names of the real run."""
    out.mkdir(parents=True, exist_ok=True)
    script, flash, state = out / "script.txt", out / "sector1.bin", out / "state"
    script.write_text(ts.script_text(requests), encoding="ascii")
    flash.write_bytes(bytes(2 * judge.SECTOR_SIZE))
    env = dict(os.environ, **({"TWIN_LEGACY": "1"} if legacy else {}))
    console = ""
    for number in range(1, power_ups + 1):
        # A firmware that crashes must not end the session: a real board would sit there too.
        subprocess.run([str(exe), str(script), str(state), str(flash), str(out)],
                       env=env, timeout=20, check=False)
        console += dump_text(number, flash.read_bytes()[:judge.SECTOR_SIZE])
        with (out / "flash_cr.log").open("a", encoding="ascii") as log:
            log.write(f"mark {number}\n")
    return {
        "renode_log": (out / "renode.log").read_text(encoding="ascii"),
        "console": console,
        "control_log": (out / "flash_cr.log").read_text(encoding="ascii"),
    }


def verdicts(firmware: Path, seed: int, *, arm: bool = False) -> list[judge.Verdict]:
    requests = ts.build(seed)
    with tempfile.TemporaryDirectory(prefix="yk-twin-") as tmp:
        exe = build(firmware, Path(tmp), arm=arm)
        evidence = session(exe, requests, Path(tmp) / "out")
        return judge.judge(requests, **evidence)


def verdicts2(firmware: Path, seed: int, *, arm: bool = False) -> list[judge.Verdict]:
    """Level 2: one power-up."""
    requests = ts2.build(seed)
    with tempfile.TemporaryDirectory(prefix="yk-twin-") as tmp:
        exe = build(firmware, Path(tmp), arm=arm)
        log = session(exe, requests, Path(tmp) / "out", power_ups=1)["renode_log"]
        return judge.level2_verdicts(requests, judge.host_events(log))


def session4(exe: Path, rows: list[ts4.Row], out: Path, *, trace: bool = False) -> str:
    """A level 4 session; returns the bench log."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "script.txt").write_text(ts4.script_text(rows), encoding="ascii")
    names = ["script.txt", "bench.log", "token_uart.txt"] + (["trace.txt"] if trace else [])
    subprocess.run([str(exe), *(str(out / n) for n in names)], timeout=60, check=True)
    return (out / "bench.log").read_text(encoding="ascii")


def verdicts4(firmware: Path, seed: int, *, arm: bool = False) -> list[judge.Verdict]:
    rows = ts4.build(seed)
    with tempfile.TemporaryDirectory(prefix="yk-twin-") as tmp:
        exe = build(firmware, Path(tmp), arm=arm, host="twin_nor.c")
        return judge4.judge(rows, session4(exe, rows, Path(tmp) / "out"))


def legacy_requests() -> list[ts.Request]:
    """The script every run had up to image yk12: 26 fixed requests and one power cut."""
    fills = {"c100": 0x20, "c101": 0x21, "c102": 0x22, "c103": 0x23, "c0ff": 0x1F, "c103b": 0x33,
             "c104": 0x24, "c105": 0x25, "c106": 0x26, "c107": 0x27, "c108": 0x28, "c109": 0x29,
             "c103c": 0x43, "c10a": 0x2A}
    printed, _ = ts.printed_requests(0, ts.ROWS[:26], cut_after=("AUTH_103",))
    requests = []
    for number, (row, drawn) in enumerate(zip(ts.ROWS[:26], printed), 1):
        label, _, offset, name, *_ = row
        fill = fills[name.split(".")[0]] if name else 0x10
        challenge = bytes(fill + i for i in range(32))
        if name and name.endswith(".last"):
            challenge = challenge[:-1] + bytes((challenge[-1] ^ 0x01,))
        # Request 9 repeated sequence number 5, so the later ones are one lower.
        seq = 5 if label == ts.SAME_SEQ_AS or drawn.fault == "same_seq" else (
            number if number < 9 else number - 1)
        requests.append(replace(drawn, seq=seq, nonce=0 if offset is None else 0x100 + offset,
                                challenge=challenge, cut_after=number == 6))
    return requests


def legacy_failed(firmware: Path) -> list[str]:
    """The request checks this firmware failed before the script was drawn from a seed."""
    requests = legacy_requests()
    with tempfile.TemporaryDirectory(prefix="yk-twin-") as tmp:
        evidence = session(build(firmware, Path(tmp)), requests, Path(tmp) / "out", legacy=True,
                           power_ups=2)
        found = judge.answers(judge.host_events(evidence["renode_log"]), requests)
        return failed(judge.request_verdicts(requests, found, None))


def failed(results: list[judge.Verdict]) -> list[str]:
    return sorted(v.name.lower() for v in results if not v.passed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--level", type=int, choices=(2, 3, 4), default=3)
    args = parser.parse_args()
    results = {2: verdicts2, 3: verdicts, 4: verdicts4}[args.level](args.firmware, args.seed, arm=args.arm)
    for v in results:
        print(f"[{'PASS' if v.passed else 'FAIL'}] {v.name}: {v.detail}")
    return 1 if failed(results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
