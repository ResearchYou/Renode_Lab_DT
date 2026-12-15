#!/usr/bin/env python3
"""Reduce the spike's UART logs to numbers.

    python3 analyze.py results > results/summary.json

`results/` holds one directory per run (`<name>/run<no>/`) with `uart-*.log`,
`wall_s` and `renode.out`. The node logs `N<node> t=<us> <EVENT> key=value ...`
(see gen_resc.py for the experiments). Everything here is pure: the loaders read
files, the `parse_*` functions work on log text, the `summarise` functions turn
parsed events into the summary dict. Missing runs give null, not an error.
"""

from __future__ import annotations

import collections
import re
import json
import sys
from pathlib import Path
from typing import Any

KIB = 1024
LATENCY_P95 = 0.95
ID_100, ID_200, ID_300, ID_4FF = 0x100, 0x200, 0x300, 0x4FF
E3_FORWARDED_ID = ID_4FF  # the gateway adds 0x1FF to the source id 0x300
E3_SINK = 2  # the node on bus B
ID_123 = 0x123
ANOMALY_SAMPLE = 5

# One record per line: the firmware writes every line with a single printk
# (`CONFIG_PRINTK_SYNC`), so a line that does not parse is a fault, not a rate problem.
HEAD = re.compile(r"^N(\d+) t=(\d+) (\w+)$")
HEX6 = re.compile(r"[0-9a-fA-F]+")  # ids, unpadded hex
DECIMAL = re.compile(r"-?\d+")
COUNTER_KEY = re.compile(r"0x[0-9a-fA-F]+")
NAME = re.compile(r"[A-Za-z_]\w*")  # values are names (what), not ids: `can1`
GLUED_NAME = re.compile(r"[A-Za-z_]\w*(?:N\d+|0x)")  # `error_activeN0`
BANNER = "Booting Zephyr"  # one per run, not a fault
# the gateway registers its filter well after power-up; a source frame sent before that is
# no gateway loss either (only the first one, though, hence the small margin over START)
GATEWAY_ON_US = 20000



def parse_line(line: str) -> dict[str, Any] | None:
    """`N<node> t=<us> <EVENT> key=value ...`, None for anything else (banner, partial line)."""
    parts = line.rstrip("\r").split()
    if len(parts) < 3:
        return None
    head = HEAD.match(" ".join(parts[:3]))
    if head is None:
        return None
    event: dict[str, Any] = {"node": int(head.group(1)), "t": int(head.group(2)), "what": head.group(3)}
    glued = False
    for part in parts[3:]:
        key, sep, value = part.partition("=")
        if not sep:
            return None
        if key == "id":
            if not HEX6.fullmatch(value):
                return None
            event[key] = int(value, 16)
        elif key == "data":
            event[key] = value
        elif DECIMAL.fullmatch(value):
            event[key] = int(value)
        elif COUNTER_KEY.fullmatch(value):
            event[key] = value
        elif GLUED_NAME.fullmatch(value):
            event[key] = value
            glued = True
        elif NAME.fullmatch(value):
            event[key] = value
        else:
            return None
    return None if glued else event


def load_run(run_dir: Path) -> tuple[list[dict[str, Any]], int]:
    """All events of a run and the number of lines that did not parse."""
    events: list[dict[str, Any]] = []
    bad = 0
    for log in sorted(run_dir.glob("uart-*.log")):
        for line in log.read_text(errors="replace").splitlines():
            event = parse_line(line)
            if event is None:
                if BANNER not in line:
                    bad += 1
            else:
                events.append(event)
    return events, bad


def load_events(run_dir: Path) -> list[dict[str, Any]]:
    return load_run(run_dir)[0]


def run_dirs(results: Path, name: str) -> list[Path]:
    return sorted((results / name).glob("run*"))


def first_run(results: Path, name: str) -> Path | None:
    dirs = run_dirs(results, name)
    return dirs[0] if dirs else None


def read_wall(run_dir: Path) -> int:
    return int((run_dir / "wall_s").read_text().strip())


def read_optional(path: Path) -> str:
    """File text, or "" when the run never wrote it."""
    return path.read_text(errors="replace") if path.is_file() else ""


def peak_kib(run_dir: Path) -> int | None:
    """Peak resident size of the Renode process, from `/usr/bin/time -v`."""
    for line in read_optional(run_dir / "time.txt").splitlines():
        if "Maximum resident set size" in line:
            return int(line.rsplit(":", 1)[1].strip())
    return None


def renode_errors(run_dir: Path) -> int:
    text = read_optional(run_dir / "renode.out")
    return text.count("error executing") + text.count("Exception")


def after_cutoff(event: dict[str, Any], off: dict[int, int], cutoff_us: int | None) -> bool:
    """Is the line drawn at least `cutoff_us` after its node's first line?

    The waits are absolute virtual microseconds and each node's clock starts at its own boot;
    a filter that is only built after power-up misses that node's first frames. Without a
    cutoff every line counts.
    """
    start = off.get(event["node"])
    return cutoff_us is None or start is None or (event["t"] - start) >= cutoff_us


def percentile(values: list[int], fraction: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(fraction * len(ordered)))]


def stats(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "median": None, "p95": None, "max": None}
    return {
        "n": len(values),
        "median": percentile(values, 0.5),
        "p95": percentile(values, LATENCY_P95),
        "max": max(values),
    }


def raw_payload(event: dict[str, Any]) -> bytes:
    """Payload bytes as logged."""
    return bytes.fromhex(event["data"])


def u32_at(event: dict[str, Any], offset: int) -> int:
    """Little-endian 32-bit payload word."""
    return int.from_bytes(raw_payload(event)[offset:offset + 4], "little")


def u64_at(event: dict[str, Any], offset: int) -> int:
    """Little-endian 64-bit payload word; nodes store the virtual microsecond clock that way."""
    return int.from_bytes(raw_payload(event)[offset:offset + 8], "little")


def seq_of(event: dict[str, Any]) -> int:
    """Sequence of the frame a line describes.

    TX lines carry it as `seq=`; an RX line has none and keeps it in the payload
    (32-bit word at offset 4), so reading `seq=` made every RX frame -1 and a duplicate.
    """
    return int(event["seq"]) if "seq" in event else u32_at(event, 4)


def u32_of(event: dict[str, Any], key: str) -> int:
    """A decimal field (seq, ret, sec...), -1 when the line has none."""
    return int(event.get(key, -1))


def tx_ok_of(events: list[dict[str, Any]]) -> int:
    """`TXDONE` lines with `ret=0`, whatever happens after `ret=`.

    A whole line is one printk, but a frame delivered back into the sender's own RX
    callback (loopback) still cuts the line in two at that callback: the rest of the
    line is lost, so `ret=0` is often the last bytes on it.
    """
    return sum(1 for e in events if e["what"] == "TXDONE" and e.get("ret") == 0)


def boot_offsets(run_dir: Path, events: list[dict[str, Any]]) -> dict[int, int]:
    """First line time per node: the virtual offsets teardown removed, but arrival needs them.

    Every node with a log file gets an offset, even one without a single line.
    """
    offsets = {int(path.stem.removeprefix("uart-n")): 0 for path in run_dir.glob("uart-*.log")}
    for event in events:
        offsets[event["node"]] = min(offsets.get(event["node"], event["t"]), event["t"])
    return offsets


def parse_e1(run_dir: Path, events: list[dict[str, Any]], cutoff_us: int | None = None) -> dict[str, Any]:
    """Send events carry the send time in the payload, RX events the virtual arrival time.

    Events of all nodes are merged, so one frame is logged by the sender's hub loopback and by
    the receiver; duplicates are counted per receiving node, never across nodes. The arrival of
    a frame is the first receive of any node other than its sender, the sender's own loopback
    comes a quantum earlier and is no arrival.
    """
    off = boot_offsets(run_dir, events)
    sent_by = {seq_of(e): e["node"] for e in events if e["what"] == "TX"}
    delays: dict[int, int] = {}
    seen: set[tuple[int, int]] = set()
    duplicates = 0
    for event in events:
        if event["what"] != "RX":
            continue
        node, seq = event["node"], u32_at(event, 4)
        duplicates += (node, seq) in seen
        seen.add((node, seq))
        first = seq not in delays and node != sent_by.get(seq)
        # data = the 8-byte virtual send time, then the 4-byte sequence; both times count
        # from their node's boot, so the gap between two boots is no part of the arrival
        sent_at = u32_at(event, 0)
        if first and after_cutoff(event, off, cutoff_us):
            delays[seq] = (event["t"] - off[node]) - (sent_at - off[sent_by[seq]])
    arrivals = list(delays.values())
    backwards = sum(1 for a, b in zip(arrivals, arrivals[1:]) if b < a - 1000)
    return {
        "sent": len(sent_by),
        "tx_ok": tx_ok_of(events),
        "arrival_us": arrivals,
        "backwards": backwards,
        "duplicates": duplicates,
    }


def summarise_e1(results: Path, name: str) -> dict[str, Any]:
    run_dir = first_run(results, name)
    if run_dir is None:
        return {"run": None}
    events = load_events(run_dir)
    off = boot_offsets(run_dir, events)
    parsed = parse_e1(run_dir, events)
    return {
        "run": str(run_dir),
        "sent": parsed["sent"],
        "tx_ok": parsed["tx_ok"],
        "received": len(parsed["arrival_us"]),
        "lost": parsed["sent"] - len(parsed["arrival_us"]),
        "DBGwhat": [(e["node"], e["what"], e["t"]) for e in load_events(run_dir)],
        "arrival_us": stats(parsed["arrival_us"]),
        "backwards": parsed["backwards"],
        "duplicates": parsed["duplicates"],
        "bad_lines": load_run(run_dir)[1],
        "renode_errors": renode_errors(run_dir),
    }


def summarise_e2(results: Path) -> dict[str, Any]:
    run_dir = first_run(results, "e2")
    if run_dir is None:
        return {"run": None}
    events, bad = load_run(run_dir)
    sends: dict[int, dict[int, int]] = collections.defaultdict(dict)
    for event in events:
        if event["what"] == "TX":
            sends[event["node"]][u32_of(event, "round")] = event["t"]
    rounds: dict[int, dict[str, Any]] = collections.defaultdict(dict)
    for event in events:
        if event["what"] != "RX":
            continue
        round_no = u32_at(event, 4)
        rounds[round_no].setdefault("order", []).append(event)
        rounds[round_no][event.get("id")] = event["t"] - u32_at(event, 0)
    both = [r for r in rounds.values() if len(r) == 3]  # "order" plus one delay per id
    # the order list keeps the ids in arrival order; same slot or not is separate
    firsts = collections.Counter(r["order"][0]["id"] for r in both)
    same_slot = sum(1 for r in sends[0] if sends[0].get(r) == sends[1].get(r))
    return {
        "run": str(run_dir),
        "rounds": len(sends[0]),
        "tx_identical_slot": same_slot,
        "lower_id_first": firsts[ID_100],
        "higher_id_first": firsts[ID_200],
        "both": len(both),
        "one_of_two": len(rounds) - len(both),
        "delay_us": {f"0x{key:03x}": stats([round_[key] for round_ in both]) for key in (ID_100, ID_200)},
        "bad_lines": bad,
        "renode_errors": renode_errors(run_dir),
    }


E3_GATEWAY = 1


def sounds_the_gateway(run_dir: Path) -> bool | None:
    """The sink's frames carry the gateway's stamp, and the gateway's own bus stays quiet."""
    sink = run_dir / f"uart-n{E3_SINK}.log"
    if not sink.is_file():
        return None
    forwarded = [e for e in (parse_line(line) for line in sink.read_text(errors="replace").splitlines())
                 if e is not None and e["what"] == "RX"]
    if not forwarded:
        return None
    gateway_rx = sum(1 for e in load_events(run_dir) if e["what"] == "ECHO")
    return all(u32_at(e, 0) >= u32_at(e, 4) for e in forwarded if e.get("data")) and gateway_rx == 0


def gateway_on_us(events: list[dict[str, Any]], off: dict[int, int]) -> int:
    """When the gateway's 0x300 filter exists, relative to node 0's clock.

    Falls back to GATEWAY_ON_US when the log has no FILTER line (synthetic logs).
    """
    for event in events:
        if event["what"] == "FILTER" and event["node"] == E3_GATEWAY and event.get("id") == ID_300:
            return event["t"] - off.get(E3_GATEWAY, 0)
    return GATEWAY_ON_US


def summarise_e3(results: Path) -> dict[str, Any]:
    run_dir = first_run(results, "e3")
    if run_dir is None:
        return {"run": None}
    events, bad = load_run(run_dir)
    off = boot_offsets(run_dir, events)
    on_us = gateway_on_us(events, off)
    sent_by = {seq_of(e): e["node"] for e in events if e["what"] == "TX"}
    sent = set(sent_by)
    # the source's send time, from the payload the gateway still carried before overwriting it
    sent_at = {seq_of(e): u32_at(e, 0) for e in events if e["what"] == "RX" and e.get("id") == ID_300}
    sent_line = {seq_of(e): e["t"] for e in events if e["what"] == "TX"}
    # the sender's own loopback on bus A is no gateway receive, only n1's RX line is
    arrived_on_a = {seq_of(e) for e in events
                    if e["what"] == "RX" and e.get("id") == ID_300 and e["node"] != sent_by.get(seq_of(e))}
    sink = {}
    first = min(sent_by) if sent_by else -1
    for event in events:
        if event["what"] != "RX" or event["id"] != E3_FORWARDED_ID:
            continue
        # n0's first frame leaves before n1 has registered its filter: it is no hop loss, but
        # it may still show up here, so it is dropped and no timing is taken from it either
        if sent_line.get(u32_at(event, 4), 0) - off[0] < on_us:
            continue
        sink[u32_at(event, 4)] = event["t"]
    forwarded = sorted(sink.values())
    # both ends count from their own boot. The gateway's stamp is the time it received and
    # relayed, so a frame arriving false on the sink before the gateway's filter existed still
    # gets a hop
    hop = [(e["t"] - off[E3_SINK]) - (u32_at(e, 0) - off[e["node"]])
           for e in events if e["what"] == "RX" and e["id"] == E3_FORWARDED_ID
           and e["node"] == E3_SINK and u32_at(e, 4) in sent_line
           and sent_line.get(u32_at(e, 4), 0) - off[0] >= on_us]
    # the prepended frame stays out of the end-to-end time, it never passed the gateway
    # both hosts' boot offsets taken off: the gap of a node powering up later is not a hop
    end_to_end = [(t - off[E3_SINK]) - (sent_at.get(seq, sent_line[seq]) - off[0])
                  for seq, t in sink.items()]
    # the gateway never logs a TX line: its receives are the RX lines on n1 for the source id,
    # and node 2's received is the count of its RX lines for the forwarded id
    gateway_lines = sum(1 for e in events
                        if e["what"] == "RX" and e["node"] == E3_GATEWAY and e.get("id") == ID_300)
    received = sum(1 for e in events
                   if e["what"] == "RX" and e["node"] == E3_SINK and e.get("id") == E3_FORWARDED_ID)
    return {
        "run": str(run_dir),
        "id_level": sounds_the_gateway(run_dir),
        "sent": len(sent),
        "gateway_lines": gateway_lines,
        "arrived_on_a": len(arrived_on_a),
        "forwarded": len(sink),
        "received": received,
        "lost": len(sent - set(sink)),
        "lost_without_first": len((sent - {first}) - set(sink)),
        "tx_errors": {"can1": sum((e["what"] == "TXERR") for e in events),
                      "can2": sum((e["what"] == "FWDERR") for e in events),
                      "sink": sum((e["what"] == "STARTERR") for e in events)},
        "hop_us": stats(hop),
        "end_to_end_us": stats(end_to_end),
        "backwards": sum(1 for a, b in zip(forwarded, forwarded[1:]) if b < a),
        "bad_lines": bad,
        "renode_errors": renode_errors(run_dir),
    }


def summarise_e4(results: Path) -> dict[str, Any]:
    run_dir = first_run(results, "e4")
    if run_dir is None:
        return {"run": None}
    events = load_events(run_dir)
    rows = []
    for event in events:
        if event["what"] in ("SEND", "AFTER"):
            rows.append({k: event.get(k) for k in ("what", "seq", "ret", "state", "tec", "rec", "get")})
    return {
        "run": str(run_dir),
        "rows": rows,
        "send_ret": dict(collections.Counter(str(e.get("ret")) for e in events if e["what"] == "SEND")),
        "states_after": dict(collections.Counter(e.get("state") for e in events if e["what"] == "AFTER")),
        "max_tec": max((e["tec"] for e in events if e["what"] == "AFTER" and "tec" in e), default=0),
        "max_rec": max((e["rec"] for e in events if e["what"] == "AFTER" and "rec" in e), default=0),
        "bad_lines": load_run(run_dir)[1],
        "renode_errors": renode_errors(run_dir),
    }


def parse_counts(events: list[dict[str, Any]]) -> dict[int, dict[int, int]]:
    """second -> received id -> count, from the counter node's COUNT lines."""
    return {
        event["sec"]: {int(key, 16): int(value) for key, value in event.items()
                       if key.startswith("0x")}
        for event in events
        if event["what"] == "COUNT"
    }


def summarise_e5(results: Path, name: str) -> dict[str, Any]:
    run_dir = first_run(results, name)
    if run_dir is None:
        return {"run": None}
    events, bad = load_run(run_dir)
    seconds = max((u32_of(e, "sec") for e in events if e["what"] == "COUNT"), default=0)
    counts = parse_counts(events)
    sent = collections.Counter(e["id"] for e in events if e["what"] == "TX")
    raw = collections.Counter()
    for per_id in counts.values():
        raw.update(per_id)
    # every frame is relayed by the other three senders on hub B, so the counter sees each
    # frame three times; derive the copies per frame from the log (1 for logs without relays)
    copies = max(1, round(sum(raw.values()) / sum(sent.values()))) if sum(sent.values()) else 1
    received = collections.Counter({key: value // copies for key, value in raw.items()})
    wall = read_wall(run_dir)
    peak = peak_kib(run_dir)
    return {
        "run": str(run_dir),
        "seconds": seconds,
        "sent": {f"0x{k:03x}": v for k, v in sorted(sent.items())},
        "received_raw": {f"0x{k:03x}": v for k, v in sorted(raw.items())},
        "copies_per_frame": copies,
        "received": {f"0x{k:03x}": v for k, v in sorted(received.items())},
        "sent_total": sum(sent.values()),
        "received_total": sum(received.values()),
        "per_second_min": min((v for per_id in counts.values() for v in per_id.values()), default=None),
        "per_second_max": max((v for per_id in counts.values() for v in per_id.values()), default=None),
        "lost": sum(sent.values()) - sum(received.values()),
        "wall_s": wall,
        "wall_s_per_virtual_s": round(wall / max(1, seconds), 2),
        "peak_mib": None if peak is None else round(peak / KIB, 1),
        "tx_errors": sum((e["what"] == "TXERR") for e in events),
        "bad_lines": bad,
        "renode_errors": renode_errors(run_dir),
    }


def identical_logs(results: Path) -> bool | None:
    a, b = first_run(results, "e5-a"), first_run(results, "e5-b")
    if a is None or b is None:
        return None
    names = sorted(p.name for p in a.glob("uart-*.log"))
    if names != sorted(p.name for p in b.glob("uart-*.log")):
        return False
    return all((a / n).read_bytes() == (b / n).read_bytes() for n in names)


def build_summary(results: Path) -> dict[str, Any]:
    return {
        "e1_quantum_100us": summarise_e1(results, "e1-q100"),
        "e1_quantum_10us": summarise_e1(results, "e1-q10"),
        "e2": summarise_e2(results),
        "e3": summarise_e3(results),
        "e4": summarise_e4(results),
        "e5_run_a": summarise_e5(results, "e5-a"),
        "e5_run_b": summarise_e5(results, "e5-b"),
        "e5_logs_identical": identical_logs(results),
    }


def main() -> int:
    results = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
    if not results.is_dir():
        print(f"no results in {results}", file=sys.stderr)
        return 1
    print(json.dumps(build_summary(results), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())