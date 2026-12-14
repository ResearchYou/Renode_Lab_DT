#!/usr/bin/env python3
"""Answer the PressGuard spike questions from the node logs of every run.

    analyze.py /tmp/p/results > /tmp/p/results/summary.json

Each sub-directory named ``<experiment>_<quantum>us_s<seconds>[_<tag>]`` is one run
(``base``, ``halt``, ``pause``, ``reset``, ``inject``; the tag ``k1``/``k2`` is one copy of a
determinism pair). Per run the JSON reports the booted role per machine, the end of each
node's virtual time, scan and step jitter, hub latency, the PARTNER_LOST latency after a halt
and the plant's OUTPUT frames after it, the plant load, network hop latency, injection timing
and the CPU model's MIPS. ``questions`` collects the answers.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

RUN_RE = re.compile(
    r"^(?P<experiment>base|halt|pause|reset|inject)_(?P<quantum>\d+)us_s(?P<seconds>\d+)"
    r"(?:_(?P<tag>[\w.]+))?$")
LINE_RE = re.compile(r"^t_us=(?P<t>\d+) (?P<event>[A-Z_]+)(?P<rest>.*?)(?: (?P<tag>\S+))?\r?$")
FIELD_RE = re.compile(r"(?P<key>[A-Za-z_]+)=(?P<value>\S+)")
BOOT_RE = re.compile(r"^\*\*\* Booting (?:Zephyr OS build )?(?P<revision>\S+)(?: \(.*\))? \*\*\*\r?$")
MIPS_RE = re.compile(r"PerformanceInMips has value (?P<mips>\d+)")
TIME_RE = re.compile(r"Elapsed \(wall clock\).*? (?P<h>\d+):(?P<m>\d+):(?P<s>[\d.]+)")
RSS_RE = re.compile(r"Maximum resident set size \(kbytes\): (?P<kib>\d+)")
STOP_RE = re.compile(r"Renode\b.*stopped")

ROLE_WORDS = {"0a": "A", "0b": "B", "02": "plant", "03": "net", "04": "hmi"}
CHANNELS = ("A", "B")
PARTNER_LOST_BOUND_US = 20_000
BOOT_SETTLE_US = 5_000  # the k_timer period is only reached after the first steps
BOOT_TAGS = {"n0": "A", "n1": "B", "n2": "plant", "n3": "net", "n4": "hmi"}
MS = 1000.0
SCAN_US = 2000
STEP_US = 1000
STEP_LATE_US = 200
# Old Q3 and Q6 ask for 30 and 100 virtual s; the short runs are development runs.
STANDARD_SECONDS = (30, 100)
QUESTIONS = {
    "Q1": "identity: role word per machine, reload of the role word when one is written again, "
          "whether a machine reset keeps it",
    "Q2": "halting n1: other machines keep running, B sends nothing, A's PARTNER_LOST latency, "
          "B's OUTPUT frames at the plant",
    "Q3": "scan and step jitter, plant INPUT -> channel RX and channel OUTPUT -> plant RX latency",
    "Q4": "plant load per second, STEP_LATE count, CPU MIPS",
    "Q5": "network hop latency, injection kinds seen on the receiving side",
    "Q6": "wall time, CPU model speed, determinism of repeat runs, latency at quantum 1000 us",
}

Event = dict[str, Any]


def parse_log(path: Path) -> tuple[list[Event], str | None]:
    """Timed events of one log, in file order; malformed lines are dropped."""
    events = []
    revision = None
    for line in path.read_text(errors="replace").splitlines():
        boot = BOOT_RE.match(line)
        if boot is not None:
            revision = boot["revision"]
            continue
        match = LINE_RE.match(line)
        if match is None:
            continue
        events.append({"tag": match["tag"], "t": int(match["t"]), "event": match["event"],
                       "fields": dict(FIELD_RE.findall(match["rest"]))})
    return events, revision


def read_renode(run_dir: Path) -> dict[str, Any]:
    """CPU MIPS, the controller's last lines and its stop from Renode's own output."""
    path = next((p for p in (run_dir / "renode.out", run_dir / "log.txt") if p.is_file()), None)
    text = path.read_text(errors="replace") if path else ""
    mips = [int(m["mips"]) for m in MIPS_RE.finditer(text)]
    lines = [line for line in text.splitlines() if line.startswith("@")]
    return {"cpu_mips": mips[-1] if mips else None, "controller_lines": lines[-5:],
            "stopped": bool(STOP_RE.search(text))}


def read_time(run_dir: Path) -> dict[str, Any]:
    """Exit code, wall seconds and peak RSS from the run's ``/usr/bin/time -v``."""
    path = run_dir / "time.txt"
    text = path.read_text(errors="replace") if path.is_file() else ""
    wall, rss = TIME_RE.search(text), RSS_RE.search(text)
    return {"renode_wall_seconds": round(int(wall["h"]) * 3600 + int(wall["m"]) * 60 + float(wall["s"]), 2)
            if wall else None, "renode_max_rss_kib": int(rss["kib"]) if rss else None}


def percentiles(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "p50": None, "p99": None, "max": None}
    ordered = sorted(values)
    return {"count": len(ordered), "p50": ordered[(len(ordered) - 1) // 2],
            "p99": ordered[min(len(ordered) - 1, int(0.99 * len(ordered)))], "max": ordered[-1]}


def jitter(times: list[int], period_us: int) -> dict[str, Any]:
    """Deviation of each event from its slot, slots counted from the first one."""
    if not times:
        return percentiles([])
    origin = times[0] - period_us
    return percentiles([abs(t - origin - (index + 1) * period_us) / MS for index, t in enumerate(times)])


def start_offset(logs: dict[str, list[Event]]) -> int | None:
    """Median of every plant START minus every channel START, in us."""
    channels = sorted(e["t"] for tag in CHANNELS for e in logs.get(tag, []) if e["event"] == "START")
    plant = sorted(e["t"] for e in logs.get("plant", []) if e["event"] == "START")
    if channels and plant:
        return int(statistics.median(b - a for a in channels for b in plant))
    return None


def eventual(events: list[Event], name: str) -> list[Event]:
    return [e for e in events if e["event"] == name]


def run_seconds(name: str) -> int:
    match = RUN_RE.match(name)
    return int(match["seconds"]) if match else 0


def partner_lost(logs: dict[str, list[Event]], halt_us: int | None) -> dict[str, Any]:
    """Watchdog latency: the first PARTNER_LOST after the halt minus the last XSTATE before it."""
    result: dict[str, Any] = {}
    for tag in CHANNELS:
        events = logs.get(tag, [])
        lost = [e["t"] for e in eventual(events, "PARTNER_LOST") if halt_us is None or e["t"] >= halt_us]
        xstate = [e["t"] for e in eventual(events, "RX") if e["fields"].get("type") == "10"]
        last = xstate[-1] if xstate else None
        result[tag] = {"lines": len(lost), "first_us": lost[0] if lost else None, "last_xstate_us": last,
                       "latency_ms": round((lost[0] - last) / MS, 3) if lost and last is not None else None}
    return result


def halted_channel(logs: dict[str, list[Event]], halt_us: int | None) -> dict[str, Any]:
    """Last scan per channel and, without a halt time, when the channel went quiet.

    A halted channel keeps its residual pins, so Renode writes a few hundred
    zero bytes into its USART2; the log then stops at the halt.
    """
    result = {}
    for tag in CHANNELS:
        scans = eventual(logs.get(tag, []), "SCAN")
        last = scans[-1] if scans else None
        result[tag] = {"last_scan_at_us": last["t"] if last else None,
                       "last_scan_n": int(last["fields"]["n"]) if last and "n" in last["fields"] else None,
                       "quiet_from_us": None if halt_us is not None or not last else last["t"]}
    return result


def tx_latency(sender: list[Event], receiver: list[Event], conn: str) -> list[float]:
    """Sender TX -> receiver RX end of the same seq on ``conn``, in ms."""
    out = []
    for event in sender:
        if event["fields"].get("conn") != conn:
            continue
        seq, sent = event["fields"].get("seq"), event["t"]
        frame = next((e for e in receiver if e["t"] >= sent and e["fields"].get("seq") == seq
                      and e["fields"].get("conn") == conn), None)
        if frame is not None:
            out.append((frame["t"] - sent) / MS)
    return out


def bad_pdu(logs: dict[str, list[Event]]) -> dict[str, int]:
    return {tag: sum(1 for e in logs.get(tag, []) if e["event"] == "RX" and e["fields"].get("ok") == "0")
            for tag in CHANNELS}


def analyze_inject(logs: dict[str, list[Event]]) -> dict[str, Any]:
    """Each planned injection exactly once; every injected frame arrives as planned."""
    planned = [e for e in logs.get("net", []) if e["event"] == "INJECT" and e["fields"].get("kind") != "release"]
    kinds = [e["fields"].get("kind", "?") for e in planned]
    result: dict[str, Any] = {
        "kinds": kinds,
        "per_kind": {kind: sum(1 for k in kinds if k.startswith(kind))
                     for kind in ("corrupt", "duplicate", "swap", "drop", "hold")},
        "checks": {"corrupt_arrives_bad": 0, "duplicate_exactly_twice": 0, "swap_reordered": 0,
                   "drop_missing": 0, "hold_delayed_and_arrives": 0},
        "failures": [],
    }
    for event in planned:
        conn = event["fields"].get("conn", "")
        tag = "A" if conn.endswith("1") and int(conn, 16) < 0x51A00010 else "B"
        seq = event["fields"].get("seq")
        hits = [e for e in logs.get(tag, []) if e["event"] == "RX" and e["fields"].get("seq") == seq
                and e["fields"].get("conn") == conn_hex(conn)]
        kind = kinds[planned.index(event)]
        if kind == "corrupt":
            ok = bool(hits) and hits[0]["fields"].get("ok") == "0"
            result["checks"]["corrupt_arrives_bad"] += int(ok)
            result["failures"] += [] if ok else [f"corrupt {conn} seq {seq}: {hits}"]
        elif kind == "duplicate":
            ok = len(hits) == 2
            result["checks"]["duplicate_exactly_twice"] += int(ok)
            result["failures"] += [] if ok else [f"duplicate {conn} seq {seq}: {len(hits)} frames"]
        elif kind == "drop":
            ok = not hits
            result["checks"]["drop_missing"] += int(ok)
            result["failures"] += [] if ok else [f"drop {conn} seq {seq}: still arrived"]
        elif kind == "hold":
            release = next((e for e in logs.get("net", []) if e["event"] == "INJECT"
                            and e["fields"].get("kind") == "release" and e["t"] > event["t"]), None)
            ok = bool(hits) and release is not None and int(event["t"]) <= hits[0]["t"]
            result["checks"]["hold_delayed_and_arrives"] += int(ok)
            result["failures"] += [] if ok else [f"hold {conn} seq {seq}: release {release}"]
        elif kind == "swap":
            window = [e for e in logs.get(tag, []) if e["event"] == "RX" and event["t"] <= e["t"] <= event["t"] + 50_000]
            ok = len(window) >= 2 and int(window[0]["fields"].get("seq", "-1")) != int(seq)
            result["checks"]["swap_reordered"] += int(ok)
            result["failures"] += [] if ok else [f"swap {conn} seq {seq}: {window[:2]}"]
    return result


def conn_hex(conn: str) -> str:
    return f"51a000{conn}" if conn.isdigit() else conn


def analyze_run(run_dir: Path, stop_us: int | None = None) -> tuple[dict[str, Any], dict[str, list[Event]]]:
    logs: dict[str, list[Event]] = {}
    revisions = set()
    for path in sorted(run_dir.glob("[A-Za-z]*.log")):
        if ".usart" in path.name:
            continue
        events, revision = parse_log(path)
        logs[path.stem] = events
        revisions.add(revision)
    run: dict[str, Any] = {"errors": []} | read_time(run_dir) | read_renode(run_dir)
    if not logs:
        return run | {"errors": ["no node logs"]}, logs
    if len(logs) < 5:
        run["errors"].append(f"{len(logs)} logs, expected 5")
    if len(revisions) > 1:
        run["errors"].append(f"logs come from {len(revisions)} builds")

    # Every node ends itself at its stop; one cut off earlier (halted, paused)
    # is the experiment and has no end line. The run lasts until the last end.
    starts = [e["t"] for events in logs.values() for e in eventual(events, "START") if e["fields"].get("begin")]
    settle = max(starts) if starts else 0
    ends = [e["t"] for events in logs.values() for e in eventual(events, "END")]
    run["stop_due_us"] = settle + stop_us if stop_us else None
    run["end_us"] = {tag: (eventual(events, "END") or [{"t": None}])[-1]["t"] for tag, events in logs.items()}
    run["run_end_us"] = max(ends) if ends else None

    run["boots"] = {}
    for tag, events in logs.items():
        boots = eventual(events, "BOOT")
        run["boots"][tag] = len(boots)
        role = ROLE_WORDS.get(boots[0]["fields"].get("role", "") if boots else "")
        if role != BOOT_TAGS.get(tag):
            run["errors"].append(f"{tag} boots as {role!r}")
    run["virtual_offset_us"] = start_offset(logs)

    halt_us = None
    for tag in CHANNELS:
        events = logs.get(tag, [])
        run[f"scan_jitter_{tag}"] = jitter([e["t"] for e in eventual(events, "SCAN")], SCAN_US)
    run["halted"] = halted_channel(logs, None)
    if run["halted"]["B"]["quiet_from_us"] is not None and run["halted"]["A"]["quiet_from_us"] is not None:
        halt_us = run["halted"]["B"]["quiet_from_us"]
        run["halted"] = halted_channel(logs, halt_us)
    run["halt_at_us"] = halt_us
    run["partner_lost"] = partner_lost(logs, halt_us)
    run["rx_bad_pdu"] = bad_pdu(logs)

    plant = logs.get("plant", [])
    steps = [e["t"] for e in eventual(plant, "STEP_LATE")]
    load = [int(e["fields"]["busy_us"]) for e in eventual(plant, "LOAD")]
    run["plant"] = {
        "load_busy_us": load,
        "load_busy_us_max": max(load) if load else None,
        "step_late": len(steps),
        "step_late_after_settle_us": [t for t in steps if t > settle + BOOT_SETTLE_US],
        "rxout_last_us": {tag: (eventual(logs.get(tag, []), "RXOUT") or [{"t": None}])[-1]["t"] for tag in CHANNELS},
    }
    run["step_jitter"] = jitter([e["t"] for e in eventual(plant, "PLANT")], STEP_US * 10)
    # A hop is the network node's own turn: it heard the last byte, then sent the first.
    hops = [int(e["t"]) - int(e["fields"]["rx_last_byte_us"]) for e in eventual(logs.get("net", []), "FWD")
            if "rx_last_byte_us" in e["fields"]]
    run["hop_ms"] = percentiles([hop / MS for hop in hops])
    run["forwarded"] = len(eventual(logs.get("net", []), "FWD"))
    run["input_to_channel_ms"] = {
        tag: percentiles(tx_latency(eventual(plant, "TX"), logs.get(tag, []), f"51a0000{index + 1}"))
        for index, tag in enumerate(CHANNELS)}
    run["output_to_plant_ms"] = percentiles(
        tx_latency(eventual(logs.get("A", []), "TX"), eventual(plant, "RXOUT"), "51a00011") +
        tx_latency(eventual(logs.get("B", []), "TX"), eventual(plant, "RXOUT"), "51a00012"))
    run["inject"] = analyze_inject(logs)
    return run, logs


def compare(first: Path, second: Path) -> dict[str, Any]:
    """First difference between the logs of two runs, per file."""
    other = {path.name for path in second.glob("*.log")}
    for path in sorted(first.glob("*.log")):
        if path.name not in other:
            return {"identical": False, "first_difference": {"file": path.name, "missing_in": "second"}}
        left = path.read_text(errors="replace").splitlines()
        right = (second / path.name).read_text(errors="replace").splitlines()
        for number, (a, b) in enumerate(zip(left, right)):
            if a != b:
                return {"identical": False, "first_difference": {"file": path.name, "line": number + 1,
                                                                 "first": a, "second": b}}
        if len(left) != len(right):
            return {"identical": False, "first_difference": {"file": path.name, "line": min(len(left), len(right)),
                                                             "lengths": [len(left), len(right)]}}
    return {"identical": True, "first_difference": None}


def questions(runs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The answers, gathered from the finished standard runs only."""
    standard = {name: run for name, run in runs.items() if run_seconds(name) in STANDARD_SECONDS}

    def pick(experiment: str, quantum: str = "100") -> dict[str, Any] | None:
        return next((run for name, run in standard.items()
                     if name.startswith(f"{experiment}_{quantum}us_")), None)

    def clean(run: dict[str, Any] | None, *keys: str) -> dict[str, Any] | None:
        return None if run is None else {key: run[key] for key in keys}

    p1, p2 = pick("base"), pick("reset")
    halt, pause = pick("halt"), pick("pause")
    q100, q1000 = pick("base"), pick("base", "1000")
    inject = pick("inject")
    names = sorted(runs)
    pairs = {name[:-3]: {"compare": runs[name]["determinism"], "runs": [name, name[:-1] + "2"]}
             for name in names if name.endswith("_k1") and name[:-1] + "2" in runs}
    return {
        "Q1": {
            "base": clean(p1, "boots", "errors"),
            "reset": clean(p2, "boots", "errors", "end_us"),
        },
        "Q2": {
            "halt": clean(halt, "halt_at_us", "partner_lost", "plant", "end_us", "controller_lines", "errors"),
            "pause": clean(pause, "halt_at_us", "partner_lost", "plant", "end_us", "controller_lines", "errors"),
        },
        "Q3": {
            "quantum_100us": clean(q100, "scan_jitter_A", "scan_jitter_B", "step_jitter",
                                   "input_to_channel_ms", "output_to_plant_ms"),
            "quantum_1000us": clean(q1000, "scan_jitter_A", "scan_jitter_B", "step_jitter",
                                    "input_to_channel_ms", "output_to_plant_ms"),
        },
        "Q4": clean(q100, "plant", "cpu_mips"),
        "Q5": {"hop_ms": q100["hop_ms"] if q100 else None, "inject": inject["inject"] if inject else None,
               "rx_bad_pdu": inject["rx_bad_pdu"] if inject else None},
        "Q6": {
            "determinism": pairs,
            "speed": {name: {"wall_seconds": run["renode_wall_seconds"], "virtual_seconds": run_seconds(name),
                             "cpu_mips": run["cpu_mips"], "virtual_per_wall_second":
                             round(run_seconds(name) / run["renode_wall_seconds"], 3)
                             if run["renode_wall_seconds"] else None}
                      for name, run in standard.items()},
            "latency_1000us_gain_ms": lat_gain(standard),
        },
    }


def lat_gain(standard: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """p50 difference of the Q3 latencies, 1000 us minus 100 us."""
    def series(run: dict[str, Any]) -> list[float]:
        return ([run["input_to_channel_ms"][tag]["p50"] or 0 for tag in CHANNELS] +
                [run["output_to_plant_ms"]["p50"] or 0])

    slow = next((r for n, r in standard.items() if n.startswith("base_1000us_")), None)
    fast = next((r for n, r in standard.items() if n.startswith("base_100us_")), None)
    if slow is None or fast is None:
        return {"available": False}
    return {"available": True, "p50_ms": [round(s - f, 3) for s, f in zip(series(slow), series(fast))]}


def summarize(out_dir: Path, stop_us: int | None, runs: list[Path]) -> str:
    candidates = runs or sorted(path for path in out_dir.iterdir() if path.is_dir())
    dirs = {path.name: path for path in candidates if RUN_RE.match(path.name)}
    report = {}
    for name, path in dirs.items():
        analysis, _ = analyze_run(path, stop_us)
        twin = name[:-3] + "2" if name.endswith("_k1") else name[:-3] + "1" if name.endswith("_k2") else None
        analysis["determinism"] = compare(path, dirs[twin]) if twin in dirs else None
        report[name] = analysis | {"node_logs": log_counts(path)}
    return json.dumps({"out_dir": str(out_dir), "questions": questions(report), "runs": report}, indent=2)


def log_counts(run_dir: Path) -> dict[str, int]:
    return {path.stem: len(path.read_text(errors="replace").splitlines())
            for path in sorted(run_dir.glob("[A-Za-z]*.log")) if ".usart" not in path.name}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("runs", nargs="*", type=Path)
    parser.add_argument("--stop-us", type=int)
    args = parser.parse_args()

    print(summarize(args.out_dir, args.stop_us, args.runs))
    return 0


if __name__ == "__main__":
    sys.exit(main())