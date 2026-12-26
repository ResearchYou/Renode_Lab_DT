#!/usr/bin/env python3
"""Level 1 answers of a gateway in the twin, seed by seed.  Not the validator: three counts only.

    python3 tests/twin_check.py --gateway accepted/poll_200 --seeds 1-200 --out DIR [--jobs 3]

Per seed: every silent, absent, bad_crc, truncated, wrong_addr and wrong_func request got one
exception 0x0B with its transaction id at its client; every other request got one response with its
transaction id and the PDU its device logged; and no device saw a request less than 1750 us after
the frame before it.  Logs of seeds that are right are deleted.  Exit code 0 when every seed is.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import check_smoke  # noqa: E402
import twin_run  # noqa: E402
from trusted.model.cg_plan import CLIENTS, draw  # noqa: E402

FAULTS = ("silent", "absent", "bad_crc", "truncated", "wrong_addr", "wrong_func")
SILENCE_US = 1750


def problems(out: Path, seed: int, level: int = 1) -> list[str]:
    plan = draw(seed, level)
    logs = {n: check_smoke.parse_log((out / f"{n}.log").read_text()) for n in (*CLIENTS, "fridge", "rack")}
    sent, silences = {}, []
    for device in ("fridge", "rack"):
        for _, kind, f in logs[device]:
            if kind == "TX":
                sent.setdefault(int(f["rule"]), []).append(f["hex"][2:-4])     # without unit and CRC
            elif kind == "REQ" and f["silence"] != "-1":
                silences.append((int(f["silence"]), int(f["rule"]), int(f["off"])))
    got = {}
    for client in CLIENTS:
        for _, kind, f in logs[client]:
            if kind == "RX":
                got.setdefault((client, int(f["n"])), []).append(f["hex"])
    out_list = []
    for client, op, adu in plan.requests():
        answers = got.get((client, adu.n), [])
        if len(answers) != 1:
            out_list.append(f"n={adu.n} {op.event}: {len(answers)} responses")
            continue
        answer = answers[0]
        head = f"{adu.tid:04x}0000{(len(answer) // 2) - 6:04x}{adu.unit:02x}"
        if answer[:14] != head:
            out_list.append(f"n={adu.n} {op.event}: header {answer[:14]} not {head}")
        if op.event in FAULTS:
            want = f"{int(adu.pdu[:2], 16) | 0x80:02x}0b"
            if answer[14:] != want:
                out_list.append(f"n={adu.n} {op.event}: PDU {answer[14:40]} not {want}")
        elif sent.get(adu.n) != [answer[14:]]:
            out_list.append(f"n={adu.n} {op.event}: PDU is not the one its device sent")
    for silence, rule, off in silences:
        if silence < SILENCE_US or off:
            out_list.append(f"n={rule}: a device saw silence={silence} off={off}")
    return out_list


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Level 1 answers of a gateway in the twin.")
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--seeds", default="1-200")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args(argv)
    first, _, last = a.seeds.partition("-")
    seeds = range(int(first), int(last or first) + 1)
    out = a.out.resolve()
    start = time.monotonic()
    binary = twin_run.build(a.gateway, out / ".twin-build")

    def one(seed: int):
        where = out / f"s{seed}"
        wrong = twin_run.run(binary, seed, 1, where)
        ended = not wrong
        wrong += problems(where, seed) if ended else []
        if not wrong:
            shutil.rmtree(where)
        return seed, ended, wrong

    with ThreadPoolExecutor(a.jobs) as pool:
        results = list(pool.map(one, seeds))
    ended = sum(e for _, e, _ in results)
    right = sum(not w for _, _, w in results)
    for seed, _, wrong in results:
        if wrong:
            print(f"seed {seed}: {len(wrong)} problems: " + "; ".join(wrong[:4]))
    print(f"{a.gateway.name}: seeds={len(results)} all_four_END={ended} every_count_right={right} "
          f"wall={time.monotonic() - start:.1f} s jobs={a.jobs}")
    return 0 if right == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
