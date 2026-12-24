#!/usr/bin/env python3
"""Where the wall time of a twin run goes, from the run directories the lab client collected.

    python3 factory/results/feedback/run_time.py ~/lab-runs            # writes RUN-TIME.md
    python3 factory/results/feedback/run_time.py ~/lab-runs --sessions ~/lab-sessions

For every scenario it takes the newest image that has at least ``MIN_RUNS`` passing runs of
the unchanged entrypoint and gives medians. Phases, all inside the container's own time:

- before: container start to the first stamp of the Renode log (host tests, firmware builds);
- twin: that stamp to ``generated_at`` of results.json (Renode and 1 to 3 s of validation).
  Runs that kept no stamped log use the scenario's own record of the Renode wall time.

The stamps are preferred to the records because VanGate's record is wrong: its harness strips
``1:20.80`` to ``20.80`` and loses the minutes (``run_eval.sh``, the ``sed`` with ``time.*: *``).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ENTRY = "/workspace/scripts/entrypoint.sh"
MIN_RUNS = 3
STAMP_RE = re.compile(r"^(?:\x1b\[[0-9;]*m)*(\d\d):(\d\d):(\d\d\.\d+) \[", re.MULTILINE)
ELAPSED_RE = re.compile(r"Elapsed \(wall clock\)[^\n]*?((?:\d+:)?\d+:\d+(?:\.\d+)?)\s*$", re.MULTILINE)
WALL_RE = re.compile(r"\bwall_s=([\d.]+)")
# Virtual seconds of the graded run where results.json does not say (each entrypoint's own constant).
VIRTUAL = {"aqualine": 30.0, "ghosttag": 8.0, "quakenet": 45.0, "yubikey": 17.0}


def clock(text: str) -> float:
    """``h:mm:ss`` or ``m:ss.ff`` in seconds."""
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def first_stamp(texts: list[str]) -> float | None:
    """Seconds of the day (UTC) of the earliest Renode log stamp."""
    found = [int(h) * 3600 + int(m) * 60 + float(s) for t in texts for h, m, s in STAMP_RE.findall(t)]
    return min(found, default=None)


def recorded_renode(run: Path) -> float | None:
    """The scenario's own Renode wall time: ``wall_s=`` or ``/usr/bin/time``, summed over Renodes."""
    log = _read(run / "log.txt")
    segments = "\n".join(_read(p) for p in sorted(run.glob("output/pg/*/renode.err")))
    for text, pattern, convert in ((log, WALL_RE, float), (log, ELAPSED_RE, clock), (segments, ELAPSED_RE, clock)):
        found = pattern.findall(text)
        if found:
            return sum(convert(value) for value in found)
    return None


def phases(run: Path, metrics: dict[str, Any], results: dict[str, Any]) -> tuple[float | None, float | None]:
    """``(before, twin)`` in seconds, or ``None`` where the run directory cannot tell."""
    total = float(metrics["cmd_seconds"])
    stamp = first_stamp([_read(run / "log.txt"), *(_read(p) for name in ("renode.log", "renode.out", "console.log")
                                                   for p in run.glob(f"output/**/{name}"))])
    started, written = metrics.get("container_started"), results.get("generated_at")
    if stamp is not None and started and written:
        before = (stamp - float(started) % 86400) % 86400
        end = datetime.strptime(written, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
        twin = end - float(started) - before
        if 0 <= before <= total and 0 < twin <= total + 2:
            return before, twin
    renode = recorded_renode(run)
    return (None, None) if renode is None else (max(0.0, total - renode), renode)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _results(run: Path) -> dict[str, Any]:
    for path in sorted(run.glob("output/**/results.json")):
        try:
            doc = json.loads(_read(path))
        except ValueError:
            continue
        if isinstance(doc, dict) and "checks" in doc:
            return doc
    return {}


def collect(root: Path) -> dict[str, list[dict[str, Any]]]:
    """Passing entrypoint runs per image tag (``aqualine:aql15``)."""
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in sorted(root.rglob("metrics.json")):
        try:
            m = json.loads(_read(path))
        except ValueError:
            continue
        if not isinstance(m, dict) or m.get("cmd") != ENTRY or m.get("exit_code") != 0:
            continue
        if not m.get("cmd_seconds") or not m.get("wall_seconds"):
            continue
        results = _results(path.parent)
        image = str(m["image"]).rsplit("/", 1)[-1]
        waited = float(m.get("queue_seconds") or 0)  # the wait for quota is before wall_seconds starts
        before, twin = phases(path.parent, m, results)
        info = results.get("run") or {}
        virtual = info.get("virtual_seconds") or VIRTUAL.get(image.split(":")[0])
        if virtual and isinstance(info.get("flights"), int):
            virtual *= info["flights"]  # UnderDeck: one Renode per flight, one after the other
        out[image].append({
            "started": float(m.get("container_started") or 0), "cmd": m["cmd_seconds"],
            "pod": max(0.0, m["wall_seconds"] - waited - m["cmd_seconds"]), "limit": m.get("cpu"),
            "before": before, "twin": twin, "virtual": virtual, "cpu": m.get("cpu_usec", 0) / 1e6,
            "throttled": m.get("cpu_throttled_usec", 0) / 1e6,
            "memory": m.get("memory_peak_bytes", 0) / 2**30,
            "pull": sum((m.get("image_pull_seconds") or {}).values()),
        })
    return out


def _med(rows: list[dict[str, Any]], key: str) -> float | None:
    values = [r[key] for r in rows if r[key] is not None]
    return statistics.median(values) if values else None


def _f(value: float | None, digits: int = 0) -> str:
    return "not recorded" if value is None else f"{value:.{digits}f}"


def newest_images(runs: dict[str, list[dict[str, Any]]]) -> list[str]:
    """Per scenario (and level) the image with the latest run, among those with enough runs."""
    best: dict[str, tuple[float, str]] = {}
    for image, rows in runs.items():
        level = re.search(r"-l\d$", image)
        name = image.split(":")[0] + (level.group(0) if level else "")
        if len(rows) >= MIN_RUNS:
            best[name] = max(best.get(name, (0.0, "")), (max(r["started"] for r in rows), image))
    return sorted(image for _, image in best.values())


HOST_IDS = re.compile(r"build|native|host|protocol_persistence")


def host_would_have_told(sessions: Path) -> dict[str, dict[str, float]]:
    """Failed persona twin runs in which a build or host-suite check was already red."""
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for path in sorted(sessions.glob("*/private/runs/r*/metrics.json")):
        try:
            m = json.loads(_read(path))
        except ValueError:
            continue
        results = _results(path.parent)
        if m.get("exit_code") != 1 or not results:
            continue
        row = out[path.parents[3].name.split("--")[0]]
        failed = [c for c in results["checks"] if c.get("passed") is False]
        host = (results.get("build") or {}).get("ok") is False or any(
            HOST_IDS.search(str(c.get("id", ""))) for c in failed)
        row["failed"] += 1
        row["host"] += host
        row["host_seconds"] += float(m.get("cmd_seconds") or 0) if host else 0
    return out


def render(runs: dict[str, list[dict[str, Any]]], sessions: dict[str, dict[str, float]] | None) -> str:
    head = ["Image", "CPU limit", "Runs", "Command", "Before Renode", "Renode and validation", "Before, share",
            "Virtual s", "Wall s per virtual s", "Pod overhead", "Image pull", "CPU s", "Throttled thread-s",
            "Peak GiB"]

    def row(image: str, limit: str) -> str:
        rows = [r for r in runs[image] if r["limit"] == limit]
        cmd, before, twin = (_med(rows, k) for k in ("cmd", "before", "twin"))
        virtual = _med(rows, "virtual")
        return "| " + " | ".join([
            f"`{image}`", str(limit), str(len(rows)), _f(cmd), _f(before), _f(twin),
            f"{100 * before / cmd:.0f} %" if before is not None and cmd else "-", _f(virtual),
            f"{twin / virtual:.1f}" if twin and virtual else "-", _f(_med(rows, "pod"), 1),
            _f(_med(rows, "pull"), 2), _f(_med(rows, "cpu")), _f(_med(rows, "throttled")),
            _f(_med(rows, "memory"), 1)]) + " |"

    def limits(image: str, least: int) -> list[str]:
        found = {r["limit"] for r in runs[image]}
        return sorted((x for x in found if sum(r["limit"] == x for r in runs[image]) >= least), key=str)

    lines = [
        "# Where the time of a twin run goes", "",
        "Generated by `run_time.py`; do not edit. Medians over the passing runs of the newest image of "
        "each scenario with at least three; reference and equivalent-mutant firmware. Seconds of wall "
        "time unless stated. \"Before Renode\" is host tests and firmware builds. Cluster load and the "
        "nodes' `powersave` governor move these figures by up to three times (LEDGER, 24 December), so "
        "compare columns within a row before rows with each other. \"Not recorded\": the run directory "
        "does not hold it.", "",
        "| " + " | ".join(head) + " |", "|" + "---|" * len(head),
    ]
    for image in newest_images(runs):
        lines += [row(image, limit) for limit in limits(image, 2)]
    lines += ["", "## The same image under different CPU limits", "",
              "Images with at least two passing runs at two limits. The runs were not made as an "
              "experiment: node load differs between them.", "",
              "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for image in sorted(runs):
        if len(limits(image, 2)) > 1:
            lines += [row(image, limit) for limit in limits(image, 2)]
    if sessions:
        lines += ["", "## Failed persona runs a host check already explained", "",
                  "Twin runs of persona sessions that ended in a fail with a `results.json`; \"host red\" means "
                  "the build or a trusted host-suite check was among the failures, so a check on the host "
                  "could have said so without a twin.", "",
                  "| Image | Failed runs | Host red | Command seconds spent in those |", "|---|---|---|---|"]
        for name, row in sorted(sessions.items()):
            lines.append(f"| `{name}` | {row['failed']:.0f} | {row['host']:.0f} | {row['host_seconds']:.0f} |")
        total = {k: sum(r[k] for r in sessions.values()) for k in ("failed", "host", "host_seconds")}
        lines.append(f"| all | {total['failed']:.0f} | {total['host']:.0f} | {total['host_seconds']:.0f} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("--sessions", type=Path)
    parser.add_argument("--output", type=Path, default=HERE / "RUN-TIME.md")
    args = parser.parse_args(argv)
    sessions = host_would_have_told(args.sessions) if args.sessions else None
    args.output.write_text(render(collect(args.runs), sessions), encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
