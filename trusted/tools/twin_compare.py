#!/usr/bin/env python3
"""How far the twin's times are from the board's, for runs of the same seed and gateway.

    twin_compare.py BOARD_DIR TWIN_DIR [BOARD_DIR TWIN_DIR ...]

Events are matched by the plan's request number.  For each quantity and event kind: how many events
matched, and the median and the largest |twin - board| in us:

    tx_rx    time from a client's (last) TX of a request to its RX
    silence  silence= a device saw before a request (ALL<10ms: those the gateway itself made short)
    pause    pauses inside cut replies: at the gateway where gw.log has the smoke gateway's SMOKE
             lines, else gap= of the sending device
    connect  took= of a CONNECTED line, by order

Then what must be equal and is printed only when it is not: requests answered on one side alone,
answers whose bytes differ, the order in which the devices saw the requests.
"""
from __future__ import annotations

import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from check_smoke import CLIENTS, DEVICES, parse_log  # noqa: E402

QUANTITIES = ("tx_rx", "silence", "pause", "connect")
SHORT_US = 10000  # a silence below this on the board is the gateway's own doing (R5 judges it)


def measure(out: Path) -> dict:
    """{quantity: {key: (event kind, value)}}, the answers by request and the order on the bus."""
    logs = {}
    for name in (*CLIENTS, *DEVICES, "gw"):
        path = out / f"{name}.log"
        logs[name] = parse_log(path.read_text(errors="replace")) if path.is_file() else []
    m: dict = {q: {} for q in QUANTITIES}
    event, sent, answers, bus = {}, {}, {}, []
    for c in CLIENTS:
        connects = 0
        for t, kind, f in logs[c]:
            if kind == "TX" and "adus" in f:
                for n in range(int(f["n"]), int(f["n"]) + int(f["adus"])):
                    sent[n] = t
                    event[n] = f["ev"]
            elif kind == "RX":
                n = int(f["n"])
                answers[n] = f["hex"]
                if n in sent:
                    m["tx_rx"][n] = (f["ev"], t - sent[n])
            elif kind == "CONNECTED":
                connects += 1
                m["connect"][c, connects] = ("first" if connects == 1 else "reconnect", int(f["took"]))
    replies = []
    for d in DEVICES:
        for t, kind, f in logs[d]:
            if kind == "REQ":
                n = int(f["rule"])
                bus.append((t, n))
                if f["silence"] != "-1":
                    m["silence"][n] = (event.get(n, "?"), int(f["silence"]))
            elif kind == "TX":
                replies.append((t, f))
    smoke = [(t, f) for t, k, f in logs["gw"] if k == "SMOKE" and "maxgap" in f]
    for t, f in replies:
        if int(f["parts"]) == 1:
            continue
        n = int(f["rule"])
        heard = next((g for th, g in smoke if t <= th <= t + 30000 and g["n"] == f["n"]), None)
        gaps = [int(x) for x in heard.get("gaps", "").split(",") if x] if heard else []
        values = gaps or [int(f["gap"])]
        for i, gap in enumerate(values):
            m["pause"][n, i] = (event.get(n, "?"), gap)
    m["answers"] = answers
    m["bus"] = [n for _, n in sorted(bus)]
    return m


def compare(pairs: list[tuple[Path, Path]]) -> list[str]:
    diffs: dict = {q: {} for q in QUANTITIES}
    notes, short = [], []
    for board_dir, twin_dir in pairs:
        board, twin = measure(board_dir), measure(twin_dir)
        for q in QUANTITIES:
            for key in board[q].keys() & twin[q].keys():
                kind, value = board[q][key]
                diffs[q].setdefault(kind, []).append(abs(twin[q][key][1] - value))
                if q == "silence" and value < SHORT_US:
                    short.append(diffs[q][kind][-1])
            only = len(board[q].keys() ^ twin[q].keys())
            if only:
                notes.append(f"{twin_dir.name} {q}: {only} values on one side only")
        a, b = board["answers"], twin["answers"]
        if a.keys() ^ b.keys():
            notes.append(f"{twin_dir.name} answered on one side only: n={sorted(a.keys() ^ b.keys())[:10]}")
        differ = sorted(n for n in a.keys() & b.keys() if a[n] != b[n])
        if differ:
            notes.append(f"{twin_dir.name} answers with other bytes: n={differ[:10]} ({len(differ)})")
        if board["bus"] != twin["bus"]:
            notes.append(f"{twin_dir.name} the devices saw the requests in another order")
        notes.append(f"{twin_dir.name} compared: answers={len(a.keys() & b.keys())} "
                     f"same_bytes={len(a.keys() & b.keys()) - len(differ)} bus_requests={len(board['bus'])}")
    lines = ["quantity event n median_us largest_us"]
    for q in QUANTITIES:
        for kind, v in sorted(diffs[q].items()):
            lines.append(f"{q:8} {kind:12} {len(v):4} {median(v):7.0f} {max(v):7}")
        every = [x for v in diffs[q].values() for x in v]
        if every:
            lines.append(f"{q:8} {'ALL':12} {len(every):4} {median(every):7.0f} {max(every):7}")
        if q == "silence" and short:
            lines.append(f"{q:8} {'ALL<10ms':12} {len(short):4} {median(short):7.0f} {max(short):7}")
    return lines + notes


def main(argv: list[str] | None = None) -> int:
    args = [Path(a) for a in (sys.argv[1:] if argv is None else argv)]
    if not args or len(args) % 2:
        print(__doc__, file=sys.stderr)
        return 2
    print("\n".join(compare(list(zip(args[::2], args[1::2])))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
