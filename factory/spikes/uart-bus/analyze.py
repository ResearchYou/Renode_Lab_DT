#!/usr/bin/env python3
"""Answer the UART-hub questions from the node logs of every spike run.

    analyze.py /tmp/spike > /tmp/spike/summary.json

Each sub-directory whose name starts with ``q<quantum>_exp<n>_s<seconds>`` is one
run. Per run the JSON reports bytes sent and received per node, the delivery
ratio to every other node, own-byte puts, ordering errors, TX->RX latency,
measured gaps (experiment 2), TX byte spacing (experiment 1), the sequence a
listener received (experiment 4), wall time and peak memory. Runs that differ
only in their ``_k1``/``_k2`` suffix are compared line by line for determinism.
A missing or unreadable log never aborts the analysis; it becomes an error.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

from labkit.logs import read_lines

BUS_BAUD = 19200
BYTE_BITS = 11  # start + 8 data + parity + stop
BYTE_US = BYTE_BITS * 1_000_000 / BUS_BAUD
# An RX put further than this from its sent byte does not count as its delivery:
# shorter than the gap between two bursts, so the previous burst cannot claim it.
PAIR_TOLERANCE_US = 25_000
BLOCK_GAP_US = 25_000
GAP_TOLERANCE_FACTOR = 2
GAP_TOLERANCE_US = 500
COLLISION_PREVIEW = 16
# Nodes stop themselves on a virtual-time budget; stopping earlier means overruns.
EARLY_STOP_US = 2_000_000

RUN_RE = re.compile(r"^q(?P<quantum>\d+)_exp(?P<experiment>\d+)_s(?P<seconds>\d+)(?:_(?P<copy>k\d+))?$")
NODE_RE = re.compile(r"^n(?P<node>\d+)\.log$")
LINE_RE = re.compile(r"^N(?P<node>\d+) t=(?P<time>\d+) (?P<event>[A-Z]+)(?P<rest>.*)$")

FIELD_RE = re.compile(r"(?P<key>[A-Za-z_]+)=(?P<value>\S+)")
TIME_EXIT_RE = re.compile(r"Exit status: (?P<code>\d+)")
TIME_WALL_RE = re.compile(r"Elapsed \(wall clock\) time.*? (?P<h>\d+):(?P<m>\d+):(?P<s>[\d.]+)")
TIME_RSS_RE = re.compile(r"Maximum resident set size \(kbytes\): (?P<kib>\d+)")

Event = dict[str, Any]


def parse_events(lines: list[str]) -> list[Event]:
    """Timed events of one node log; ``b`` is hex-decoded. Malformed lines are dropped."""
    events = []
    for line in lines:
        match = LINE_RE.match(line)
        if match is None:
            continue
        fields = dict(FIELD_RE.findall(match.group("rest")))
        byte = None
        if "b" in fields:
            try:
                byte = int(fields.pop("b"), 16)
            except ValueError:
                continue
        events.append({"node": int(match.group("node")), "t": int(match.group("time")),
                       "event": match.group("event"), "b": byte})
    return events


def split_blocks(tx: list[Event], collision: bool) -> list[tuple[int, list[Event]]]:
    """TX events split into transmissions at long silent periods, as ``(start, events)``.

    A transmission is normally one burst by one sender. In a collision run both
    participants can send at the same instant, so a block mixes them and the
    boot lines may also cut the first one; the first block is then the warm-up.
    """
    blocks: list[tuple[int, list[Event]]] = []
    previous: Event | None = None
    for event in tx:
        if previous is None or event["t"] - previous["t"] > BLOCK_GAP_US:
            blocks.append((event["t"], []))
        blocks[-1][1].append(event)
        previous = event
    if collision and len(blocks) > 1:
        blocks.pop(0)
    return blocks


def pair_deliveries(sent: list[tuple[int, list[Event]]], rx: list[Event],
                    nodes: int) -> tuple[list[Event], list[Event], list[Event]]:
    """Match every RX put to the sent byte it most likely belongs to.

    Returns ``(pairs, order_errors, unmatched)``. Each pair carries the sender id
    and ``latency_us``. ``self_echo`` is True for a put of a byte the receiver sent
    itself at that instant. Puts with no sent byte to explain them are unmatched:
    the hub delivered a byte nobody sent.
    """
    pending_ = [{"block": block, "start": start, "offset": offset, "sent_at": event["t"], "event": event}
                for block, (start, events) in enumerate(sent) for offset, event in enumerate(events)]
    at_time: dict[tuple[int, int], list[Event]] = {}
    for item in pending_:
        at_time.setdefault((item["event"]["t"], item["event"]["b"]), []).append(item["event"])
    pairs, errors, unmatched = [], [], []
    # A send reaches every other node, so an event only leaves the pool once every
    # receiver had its chance at it.
    open_copies: dict[tuple[int, int], set[int]] = {}
    for item in pending_:
        open_copies[(item["sent_at"], item["event"]["b"])] = {put["node"] for put in rx} - {item["event"]["node"]}
    for put in sorted(rx, key=lambda e: e["t"]):
        # The same byte in time from another node explains this put; a node's own send of
# the byte is the only other explanation (an echo).
        others = [item for item in pending_
                  if item["event"]["b"] == put["b"] and item["event"]["node"] != put["node"]
                  and abs(item["sent_at"] - put["t"]) <= PAIR_TOLERANCE_US]
        own = [item for item in pending_
               if item["event"]["b"] == put["b"] and item["event"]["node"] == put["node"]
               and item["sent_at"] == put["t"]]
        candidates = others or own
        if not candidates:
            unmatched.append(put)
            continue
        best = min(candidates, key=lambda item: abs(item["sent_at"] - put["t"]))
        open_copies[(best["sent_at"], best["event"]["b"])].discard(put["node"])
        if not open_copies[(best["sent_at"], best["event"]["b"])] and best in pending_:
            pending_.remove(best)
        event = best["event"]
        # A put of a byte the receiver itself sent at this instant is its own echo.
        own = [e for e in at_time.get((event["t"], event["b"]), []) if e["node"] == put["node"]]
        pair = put | {"rx_node": put["node"], "tx_node": event["node"], "latency_us": put["t"] - best["sent_at"],
                      "self_echo": bool(own), "block": best["block"], "position": best["offset"]}
        if any(p["t"] > put["t"] for p in pairs if p["block"] == best["block"]):
            errors.append(pair)
        else:
            pairs.append(pair)
    return pairs, errors, unmatched


def latency(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "min_us": None, "median_us": None, "max_us": None}
    return {"count": len(values), "min_us": min(values), "median_us": statistics.median(values),
            "max_us": max(values)}


def delivery_ratio(received: int, sent: int) -> float | None:
    """Delivered share of one sender's bytes; ``None`` when the sender sent nothing."""
    return None if sent == 0 else round(received / sent, 4)


def read_time(run_dir: Path) -> dict[str, Any]:
    """Exit code, wall seconds and peak RSS from the run's ``/usr/bin/time -v`` output."""
    text = (run_dir / "time.txt").read_text(errors="replace") if (run_dir / "time.txt").is_file() else ""
    wall, rss, exit_code = TIME_WALL_RE.search(text), TIME_RSS_RE.search(text), TIME_EXIT_RE.search(text)
    return {
        "exit_code": int(exit_code.group("code")) if exit_code else None,
        "wall_seconds": round(int(wall.group("h")) * 3600 + int(wall.group("m")) * 60 + float(wall.group("s")), 2)
        if wall else None,
        "max_rss_kib": int(rss.group("kib")) if rss else None,
    }


def analyze_run(run_dir: Path) -> dict[str, Any]:
    """Metrics of one run."""
    logs = sorted((path for path in run_dir.glob("n*.log") if NODE_RE.match(path.name)),
                  key=lambda path: int(NODE_RE.match(path.name).group("node")))
    run: dict[str, Any] = {"nodes": [int(NODE_RE.match(p.name).group("node")) for p in logs], "errors": []}
    run |= read_time(run_dir)
    if not logs:
        return run | {"errors": ["no node logs"]}

    events = {int(NODE_RE.match(p.name).group("node")): sorted(parse_events(read_lines(p)), key=lambda e: e["t"])
              for p in logs}
    boots = sum(1 for node_events in events.values() for e in node_events if e["event"] == "BOOT")
    if boots != len(logs):
        run["errors"].append(f"boot lines {boots} of {len(logs)} nodes (likely cut by the 9600-baud boot log)")
    # Log lines are mailed out at 9600 baud, so whatever follows a node's STOP line or
    # the end of its log can be lost. Stopped nodes carry STOP (or COLLISION) lines.
    stop_events = {"STOP", "COLLISION"}
    run["stopped"] = {str(node): [e["t"] for e in node_events if e["event"] in stop_events]
                      for node, node_events in sorted(events.items())}
    tx = sorted((e for node_events in events.values() for e in node_events if e["event"] == "TX"),
                key=lambda e: (e["t"], e["node"]))
    rx = sorted((e for node_events in events.values() for e in node_events if e["event"] == "RX"),
                key=lambda e: (e["t"], e["node"]))
    counts = {event["event"] for node_events in events.values() for event in node_events}
    run["bytes_sent"] = {str(node): len([e for e in node_events if e["event"] == "TX"]) for node, node_events in
                         sorted(events.items())}
    run["bytes_received"] = {str(node): len([e for e in node_events if e["event"] == "RX"]) for node, node_events in
                             sorted(events.items())}

    first_stop = min((t for stops in run["stopped"].values() for t in stops), default=None)
    if first_stop is not None and first_stop < EARLY_STOP_US:
        run["errors"].append(f"a node stopped after only {first_stop / 1e6:.2f} s, the traffic ran out")
    collision = "COLLISION" in counts
    sent = split_blocks(tx, collision)
    if collision:
        if not all(run["stopped"].values()):
            run["errors"].append("collision run without COLLISION lines: the warm-up block was guessed")
        run["collision_sequence"] = {str(node): [e["b"] for e in node_events if e["event"] == "RX"][:COLLISION_PREVIEW]
                                     for node, node_events in sorted(events.items())}
        run["collision_tx_per_node"] = run["bytes_sent"]
        return run

    pairs, errors, unmatched = pair_deliveries(sent, rx, len(events))
    run["unmatched_puts"] = [{"t_us": e["t"], "b": e["b"], "node": e["node"]} for e in unmatched]
    run["ordering_errors"] = [{"t_us": e["t"], "b": e["b"], "node": e["node"]} for e in errors]
    own = [p for p in pairs if p["self_echo"]]
    run["own_byte_puts"] = len(own)
    run["own_byte_puts_per_node"] = {str(node): len([p for p in own if p["rx_node"] == node])
                                     for node in sorted(events)}
    senders = sorted({e["node"] for e in tx})
    run["delivery"] = {
        str(sender): {str(receiver): delivery_ratio(len([p for p in pairs if p["tx_node"] == sender
                                                         and p["rx_node"] == receiver]),
                                                    len([e for e in tx if e["node"] == sender]))
                      for receiver in sorted(events)}
        for sender in senders
    }
    run["latency_us"] = {str(node): latency(sorted(p["latency_us"] for p in pairs
                                                   if p["rx_node"] == node and not p["self_echo"]))
                         for node in sorted({p["rx_node"] for p in pairs})}
    run["latency_to_all_us"] = latency(sorted(p["latency_us"] for p in pairs))
    run["tx_spacing_us"] = latency(sorted(b["t"] - a["t"]
                                          for a, b in zip(tx, tx[1:])
                                          if a["node"] == 0 and b["node"] == 0
                                          and b["t"] - a["t"] <= BLOCK_GAP_US))
    run["tx_spacing_us"]["nominal_us"] = round(BYTE_US, 1)
    run["gaps"] = gaps(pairs, sent)
    return run


def gaps(pairs: list[Event], sent: list[tuple[int, list[Event]]]) -> dict[str, Any]:
    """Experiment 2: commanded vs measured byte gaps for every receiver.

    A sample is one receiver's put of a byte that follows another byte of the same
    transmission, measured against its previous put there. The commanded gap is
    the master's own spacing between those two bytes, so a late drain at the
    master does not skew it. A sample is within tolerance when it is at most twice
    the commanded gap (+500 us): the receiver must not see the gap collapse.
    """
    measured: list[dict[str, Any]] = []
    previous: dict[int, Event] = {}
    for pair in pairs:
        last = previous.get(pair["rx_node"])
        previous[pair["rx_node"]] = pair
        block = sent[pair["block"]][1]
        if last is None or last["block"] != pair["block"] or pair["position"] == 0:
            continue
        commanded = block[pair["position"]]["t"] - block[pair["position"] - 1]["t"]
        found = pair["t"] - last["t"]
        # Gaps between transmissions include the control path; only gaps inside one
        # transmission are commanded by k_busy_wait.
        controlled = all(sent[item["block"]][0] == sent[pair["block"]][0] for item in (last, pair))
        measured.append({"node": pair["rx_node"], "commanded_us": commanded, "measured_us": found,
                         "controlled": controlled,
                         "within_tolerance": abs(found - commanded)
                         <= commanded / GAP_TOLERANCE_FACTOR + GAP_TOLERANCE_US})
    commanded_values = [entry["commanded_us"] for entry in measured]
    return {
        "samples": measured,
        "samples_uncontrolled": [entry for entry in measured if not entry["controlled"]],
        "measured_spread_us": (max(entry["measured_us"] for entry in measured)
                               - min(entry["measured_us"] for entry in measured)) if measured else None,
        "commanded_spread_us": (max(commanded_values) - min(commanded_values)) if commanded_values else None,
        "all_within_tolerance": bool(measured) and all(entry["within_tolerance"] for entry in measured),
    }


def compare(first: Path, second: Path) -> dict[str, Any]:
    """Line-by-line log comparison of a determinism pair."""
    difference = None
    nodes = {int(NODE_RE.match(path.name).group("node")) for directory in (first, second)
             for path in directory.glob("n*.log") if NODE_RE.match(path.name)}
    for node in sorted(nodes):
        left, right = read_lines(first / f"n{node}.log"), read_lines(second / f"n{node}.log")
        for number, (a, b) in enumerate(zip(left, right)):
            if a != b:
                difference = {"node": node, "line": number + 1, "first": a, "second": b}
                break
        if difference is None and len(left) != len(right):
            longer = "first" if len(left) > len(right) else "second"
            difference = {"node": node, "line": min(len(left), len(right)) + 1, "only_in": longer}
        if difference is not None:
            break
    return {"identical": difference is None, "first_difference": difference}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", type=Path, help="directory holding the run directories")
    parser.add_argument("runs", nargs="*", type=Path, help="only these run directories (default: all)")
    args = parser.parse_args()

    candidates = args.runs or sorted(p for p in args.out_dir.iterdir() if p.is_dir() and RUN_RE.match(p.name))
    run_dirs = sorted(p for p in candidates if RUN_RE.match(p.name))
    runs = {p.name: analyze_run(p) for p in run_dirs}
    pairs: dict[str, Any] = {}
    for previous, run_dir in zip(run_dirs, run_dirs[1:]):
        base, copy = RUN_RE.match(previous.name), RUN_RE.match(run_dir.name)
        if copy["copy"] == "k2" and base["copy"] == "k1" and previous.name.removesuffix("_k1") == run_dir.name.removesuffix("_k2"):
            pairs[run_dir.name.removesuffix("_k2")] = {
                "runs": [previous.name, run_dir.name],
                "identical": compare(previous, run_dir),
                "virtual_seconds": int(base["seconds"]),
                "virtual_speed": round(int(base["seconds"]) / runs[run_dir.name]["wall_seconds"], 3)
                if runs[run_dir.name]["wall_seconds"] else None,
            }
    print(json.dumps({"out_dir": str(args.out_dir), "runs": runs, "determinism": pairs}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
