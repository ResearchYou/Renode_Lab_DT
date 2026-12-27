#!/usr/bin/env python3
"""Every scenario's processor budget against what its reference really uses.

    budget_audit.py [--sources FILE] [--lab-runs DIR] [--cache FILE] [--out FILE]

Writes ``factory/results/BUDGET-AUDIT.md`` from ``registry-sources.yaml`` and the runs on disk,
found through ``lab_runs``. A value the runs do not hold is "not on disk"; nothing is estimated.
``SPECS`` below says where each tree sets its budget and how its runs record processor seconds:
both were read from the trees, so a tree that changes either needs its entry changed.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
import pickle
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_runs  # noqa: E402

NOT_ON_DISK = "not on disk"
EVALUATION_WALL_S = 300.0  # SCENARIO_CONTRACT.md: "under 5 minutes wall time on a worker"
FACTORY = Path(__file__).resolve().parents[1]


@dataclass
class Part:
    """One budgeted Renode run of an evaluation.

    Processor and wall seconds come from ``keys`` (``results.json`` run facts), ``json_file``
    (a ``run_renode`` record the row saved) or ``log`` (a pattern in ``log.txt``; either one
    group holding the record, or the groups ``cpu``, ``wall_ms`` and ``budget``).
    """

    name: str = ""
    file: str = ""                     # tree file that sets the budget
    line: str = ""                     # pattern of that line
    budget: dict[str, float] | float | Callable[[float], float] | None = None
    wall: dict[str, float] | float | Callable[[float], float] | None = None
    keys: tuple[str, str] | None = None
    json_file: str = ""
    log: str = ""
    judged: bool = True                # whether the grader hands this run to labkit.completion


@dataclass
class Spec:
    parts: list[Part]
    judge: bool | None                 # whether labkit.completion gets a time at a budget stop; None: not asked
    why: str                           # the trusted logs, as the grader hands them to judge
    logs: list[tuple[str, str, float]] = field(default_factory=list)  # (file, stamp pattern, unit) of end-only logs
    stamp: str = ""                    # whether a stamp pattern would give judge a time, from reading the tree
    own_rule: str = ""                 # the grader's own pace rule, if it has one


def record(line_word: str) -> str:
    return line_word + r":? (\{.*\})\s*$"


SEGMENT = r"segment %s: wall=(?P<wall_ms>\d+) ms cpu=(?P<cpu>[\d.]+) s of (?P<budget>\d+) s"

SPECS: dict[str, Spec] = {
    "aqualine": Spec([Part("", "trusted/tools/run_plc.sh", r"^CPU_BUDGET_S=", 900, 1200, json_file="renode.json")],
                     True, "stamp: STATE of the field nodes (trusted/tools/lab_results.py)"),
    "voltchain": Spec([Part("", "trusted/tools/run_bms.sh", r"^CPU_BUDGET_S=", 1200, 1500, json_file="renode.json")],
                      True, "stamp: TRUTH/PHYS tick (trusted/tools/lab_results.py)"),
    "ghosttag": Spec([Part("", "docker/scripts/run_test.sh", r"^CPU_BUDGET=", None, None, json_file="renode-run.json")],
                     True, "stamp: GHOST_CLOCK of the gateways (docker/scripts/validate_swarm.py)"),
    "halo@hc12": Spec([Part("", "trusted/harness/run_eval.sh", r"^RENODE_TIMEOUT_S=", None, 300)],
                      None, "no processor budget: the run has a wall limit only"),
    "halo": Spec([Part("", "trusted/harness/run_eval.sh", r"^CPU_BUDGET_S=", 600, 1200,
                       keys=("renode_cpu_s", "renode_wall_s"))],
                 False, "end only: bus controller (trusted/tools/run_end.py)",
                 [("bc_evidence.log", r"HALO_EV t=(\d+) ", 1e-6)],
                      stamp="yes: `HALO_EV t=(\\d+) (cmd|sci-sent) ` of bc_evidence.log are the bus controller's "
                            "own lines, unit 1e-6"),
    "pressguard": Spec([
        *[Part(seg, "trusted/tools/run_segments.sh", r"declare -A CPU_BUDGET=", budget, 2 * budget,
               log=SEGMENT % seg) for seg, budget in (("P", 600), ("N", 750), ("E", 330))],
        Part("board", "trusted/native/board.py", r"^CPU_BUDGET_S, WALL_S", 300, 600,
             log=r"board: Renode (?P<wall>[\d.]+) s wall, (?P<cpu>[\d.]+) s of (?P<budget>\d+) s", judged=False)],
        True, "stamp: plant n2, injector n3, panel n4 (trusted/tools/validate.py); the board run is not judged by it"),
    "underdeck": Spec([Part(f"flight {k}", "trusted/tools/evaluate.py", r"^RENODE_CPU_S", 300, 1500,
                            keys=(f"cpu_seconds_{k}", f"wall_seconds_{k}")) for k in (1, 2)],
                      True, "stamp: plant.csv (trusted/tools/validate.py)"),
    "quakenet": Spec([Part("network", "trusted/tools/grade.py", r"^CPU_BUDGET_S", 820, 1300, log=record(r"== renode")),
                      Part("bench", "trusted/tools/grade.py", r"^BENCH_CPU_BUDGET_S", 120, 180,
                           log=record(r"bench renode"), judged=False)],
                     True, "stamp: beacons of n7 (trusted/tools/grade.py); the bench run is not judged by it"),
    "skypatch": Spec([Part("", "trusted/harness/grade.py", r"^CPU_BUDGET_S", 1000, 1600,
                           keys=("renode_cpu_s", "renode_wall_s"))],
                     True, "stamp: gateway and attacker (trusted/harness/grade.py)"),
    "vangate": Spec([Part("", "trusted/harness/grade.py", r"^CPU_BUDGET_S", 300, 900,
                          keys=("renode_cpu_s", "renode_wall_s"))],
                    True, "stamp: the trusted nodes (trusted/harness/grade.py)"),
    "yubikey": Spec([Part("", "harness/run_lab.py", r"^def cpu_budget_s", lambda planned: round(2 * (5 + 70 * planned)),
                          800, keys=("cpu_seconds", "wall_seconds"),
                          log=r"renode exit code \S+, (?P<wall>[\d.]+) s, (?P<cpu>[\d.]+) s of processor time")],
                    False, "the stamp is the END line, written at the planned end only (harness/lab_results.py)",
                    stamp="no: level 2 and 3 trust the mock host's lines in renode.log, level 4 bench.log, and "
                          "only their END line carries a time; the host model would have to log one "
                          "periodically"),
    "gridsync": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", {"1": 250, "2": 500}, {"1": 600, "2": 1000},
                           keys=("renode_cpu_seconds", "renode_wall_seconds"))],
                     False, "end only: truth and event logs (trusted/tools/grade.py)",
                     [("pmu1/truth.csv", r"(\d+),", 1e-9)],
                      stamp="yes: the rows of truth.csv are the GridClock's own, `(\\d+),` unit 1e-9"),
    "pinvault": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", 300, 700,
                           keys=("renode_cpu_seconds", "renode_wall_seconds"))],
                     False, "end only: vault front (trusted/tools/grade.py)",
                     [("front.log", r"(?:NV|BOLT|END|START) (\d+)", 1e-9)],
                      stamp="no: the lines of front.log follow what the firmware does; "
                           "the model would need a periodic line"),
    "garavoce": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", 160, 500,
                           keys=("renode_cpu_seconds", "renode_wall_seconds"))],
                     False, "end only: codec (trusted/tools/grade.py)",
                     [("events.log", r"(?:DONE \d+|END) (\d+)", 1e-3)],
                      stamp="partly: `DONE \\d+ (\\d+) ` of events.log, unit 1e-3, is the codec's clock, but the "
                            "lines start only when the firmware starts the codec"),
    "carpatsat": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", {"1": 210, "2": 450}, {"1": 320, "2": 700},
                            keys=("renode_cpu_seconds", "renode_wall_seconds"))],
                      False, "end only: bus and radio (trusted/tools/grade.py)",
                      [("bus.log", r"(\d+) ", 1e-3), ("radio.log", r"(\d+) ", 1e-3)],
                      stamp="yes: `(\\d+) EPS ` of bus.log is a trusted node's own telemetry, unit 1e-3"),
    "tidemark": Spec([Part(f"run {r}", "trusted/tools/grade.py", r"^LIMITS = ", budget, wall,
                           log=record(rf"renode run {r}"))
                      for r, budget, wall in (("a", {"1": 60, "2": 140}, {"1": 400, "2": 600}),
                                              ("b", {"1": 20, "2": 20}, {"1": 300, "2": 300}))],
                     False, "end only: chip log (trusted/tools/grade.py)",
                     [("tm24-a.log", r"(\d+) ", 1e-6)],
                      stamp="partly: `(\\d+) ` of tm24-a.log, unit 1e-6, but every line except END follows the "
                            "driver's SPI frames; a periodic line of the chip model would not"),
    "coldgate": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", {"1": 240, "2": 480}, {"1": 400, "2": 720},
                           keys=("renode_cpu_seconds", "renode_wall_seconds"),
                           log=record(r"renode"))],
                     False, "end only: scada, panel, fridge, rack (trusted/tools/grade.py)",
                     [("scada.log", r"(\d+) ", 1e-6), ("fridge.log", r"(\d+) ", 1e-6)],
                      stamp="yes: `(\\d+) TX ` of scada.log follows the client's own schedule, unit 1e-6"),
    "undaverde": Spec([Part("", "trusted/tools/grade.py", r"^CPU_BUDGET_S", {"1": 200, "2": 200, "3": 250},
                            {"1": 260, "2": 260, "3": 290}, log=record(r"renode run1 seed \d+"))],
                      False, "end only for the kit (trusted/tools/grade.py has its own pace rule, reached_s)",
                      [("run1/lamps0.log", r"(\d+) ", 1e-6), ("run1/io0.log", r"(\d+) ", 1e-6)],
                      stamp="no kit change needed: the grader takes the last stamp of its trusted logs itself",
                      own_rule="its grader voids a stop at half of the planned time or later (stopped_at_budget)"),
    "timecage": Spec([Part(f"run {k}", "trusted/tools/grade.py", r"^CPU_BUDGET_S", {"1": 50, "2": 50, "3": 80},
                           {"1": 110, "2": 110, "3": 140}, log=record(rf"renode run{k} seed \d+"))
                      for k in (1, 2)],
                     False, "end only: oven log (trusted/tools/grade.py)",
                     [("oven.log", r"(\d+) ", 1e-6)],
                      stamp="yes: `(\\d+) S ` of oven.log is the bench's own sample, unit 1e-6"),
}


@dataclass
class Use:
    """One reference run of one part."""

    run: str
    pod: str
    cpu: float
    wall: float | None
    budget: float | None
    planned: float | None
    key: str          # tree, settings and seed: equal keys are the same experiment


def number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def per_level(value: Any, level: str, planned: float | None) -> float | None:
    if isinstance(value, dict):
        return value.get(level)
    if callable(value):
        return None if planned is None else value(planned)
    return value


def read_record(text: str) -> dict[str, Any]:
    for reader in (json.loads, ast.literal_eval):
        try:
            found = reader(text)
        except (ValueError, SyntaxError):
            continue
        if isinstance(found, dict):
            return found
    # a record cut or decorated: take the figures that are there
    return {key: float(value) for key, value in re.findall(r"['\"](\w+)['\"]: (-?[\d.]+)", text)}


def saved_files(row: Path, name: str) -> list[Path]:
    return sorted(path for path in row.glob(f"output/**/{name}") if path.is_file())


def measure(part: Part, row: Path, results: dict[str, Any] | None) -> dict[str, Any]:
    """{cpu, wall, budget, planned, exceeded} of a part in a row; a figure the row lacks is absent."""
    facts = (results or {}).get("run") or {}
    out: dict[str, Any] = {"planned": number(facts.get("planned_s"))}
    found: dict[str, Any] = {}
    if part.json_file:
        for path in saved_files(row, part.json_file)[:1]:
            found = lab_runs.read_json(path) or {}
    if part.log:
        try:
            text = (row / "log.txt").read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for match in re.finditer(part.log, text, re.MULTILINE):
            named = match.groupdict()
            found = ({"cpu_seconds": float(named["cpu"]),
                      "wall_seconds": float(named["wall_ms"]) / 1000 if "wall_ms" in named else float(named["wall"]),
                      "cpu_budget_seconds": float(named["budget"]) if "budget" in named else None}
                     if named else read_record(match[1]))
    if part.keys and number(facts.get(part.keys[0])) is not None:
        found = {**found, "cpu_seconds": facts[part.keys[0]], "wall_seconds": facts.get(part.keys[1]) or
                 found.get("wall_seconds")}
    for name, key in (("cpu", "cpu_seconds"), ("wall", "wall_seconds"), ("budget", "cpu_budget_seconds")):
        out[name] = number(found.get(key))
    out["planned"] = number(found.get("planned_seconds")) or out["planned"]
    out["exceeded"] = found.get("cpu_exceeded") is True
    return out


def environments(pod: Path) -> dict[str, str]:
    """{batch row label: its environment, sorted}, from the ROWS.tsv of the pod's batch."""
    home = next((home for home in (pod, pod.parent) if (home / "ROWS.tsv").is_file()), None)
    lines = (home / "ROWS.tsv").read_text(encoding="utf-8").splitlines() if home else []
    cells = [line.split("\t") for line in lines if line.strip() and not line.startswith("#")]
    return {c[0]: " ".join(sorted(c[2].split())) if len(c) > 2 else "" for c in cells}


def row_runs(runs_root: Path, mine: list[tuple[Path, dict[str, Any]]], image: str, level: str,
             digest: str) -> tuple[list[tuple[lab_runs.Run, str, str]], list[tuple[lab_runs.Run, str, str]]]:
    """(reference rows, all rows) of a build at a level, each with its pod and its experiment key."""
    every, reference = [], []
    for pod, doc in mine:
        if doc.get("status") != "completed" or lab_runs.digest_of(doc.get("image_id")) != digest:
            continue
        envs, names = environments(pod), lab_runs.reference_rows(pod)
        for run in lab_runs.find_runs(runs_root, image, [(pod, doc)]):
            if not lab_runs.at_level(run.level, level):
                continue
            label = run.path.name if run.path != pod else ""
            role = run.role or ("reference" if label.partition("@")[0] in names else "")
            env = envs.get(label, str(doc.get("cmd") or "").partition("/workspace/")[0].strip())
            item = (run, pod.relative_to(runs_root).as_posix(),
                    experiment(role, label.partition("@")[2], env, lab_runs.drawn(run.results or {})))
            every.append(item)
            if role == "reference" and run.exit_code in (0, 1) and not run.void:
                reference.append(item)
    return reference, every


def experiment(role: str, setting: str, env: str, drawn: str) -> str:
    """Equal keys: the same tree at the same seed and settings."""
    if "seed" not in drawn:
        return f"{role}|{setting}|{env}|{drawn}"
    env = " ".join(word for word in env.split() if not re.match(r"(?:[A-Z0-9]+_)?SEED=", word))
    return f"{role}||{env}|{drawn}"


def widest_spread(uses: list[Use]) -> tuple[float, Use, Use] | None:
    """The largest most/least of one experiment over different pods."""
    groups: dict[str, list[Use]] = {}
    for use in uses:
        groups.setdefault(use.key, []).append(use)
    best = None
    for group in groups.values():
        low, high = min(group, key=lambda u: u.cpu), max(group, key=lambda u: u.cpu)
        if len({u.pod for u in group}) < 2 or low.pod == high.pod or not low.cpu:
            continue
        if best is None or high.cpu / low.cpu > best[0]:
            best = (high.cpu / low.cpu, low, high)
    return best


def reached_of(results: dict[str, Any] | None, planned: float | None) -> float | None:
    """Fraction of the planned time a stopped run had reached, if its records say."""
    doc = results or {}
    facts = doc.get("run") or {}
    at, plan = number(facts.get("last_trusted_event_s")), number(facts.get("planned_s")) or planned
    if at is None:
        for check in doc.get("checks") or []:
            text = str(check.get("detail") or "")
            found = re.search(r"(?:at about|had reached) ([\d.]+)(?: s)? of ([\d.]+)", text)
            if found:
                at, plan = float(found[1]), float(found[2])
                break
    return at / plan if at is not None and plan else None


def stopped_rows(part: Part, level: str, rows: list[tuple[lab_runs.Run, str, str]]) -> list[tuple[str, float | None]]:
    out = []
    for run, pod, key in rows:
        if key.startswith("reference|"):
            continue
        got = measure(part, run.path, run.results)
        budget = got["budget"] or per_level(part.budget, level, got["planned"])
        if got["exceeded"] or (got["cpu"] is not None and budget and got["cpu"] >= budget):
            name = f"{pod} {run.path.name}" if run.path.name not in pod else pod
            out.append((name, reached_of(run.results, got["planned"])))
    return out


def stamped(row: Path, name: str, pattern: str, unit: float, planned: float | None) -> str:
    """What an end-only log carries: how many lines with a time, the longest stretch without one."""
    files = saved_files(row, name)
    if not files:
        return f"`{name}`: {NOT_ON_DISK}"
    times, example = [0.0], ""
    with files[0].open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            found = re.match(pattern, line)
            if found:
                times.append(float(found[1]) * unit)
                if not example or (len(times) > 2 and times[-1] - times[-2] > 0):
                    example = line.strip()[:90]
    if len(times) == 1:
        return f"`{name}`: no line with a time"
    times.sort()
    end = max(planned or times[-1], times[-1])
    gap = max(b - a for a, b in zip(times, [*times[1:], end]))
    return f"`{name}`: {len(times) - 1} timed lines, longest gap {gap:.3g} s of {end:.4g} s, e.g. `{example}`"


def tree_of(worktrees: Path, tree: dict[str, Any]) -> tuple[Path, str]:
    path = Path(tree["worktree"]).expanduser()
    return (path if path.is_absolute() else worktrees / path), str(tree.get("ref") or "HEAD")


def locate(worktrees: Path, tree: dict[str, Any], part: Part) -> str:
    """``file:line`` of the budget in the tree's commit (the file as it is where there is no repository)."""
    path, ref = tree_of(worktrees, tree)
    done = subprocess.run(["git", "-C", str(path), "show", f"{ref}:{part.file}"], capture_output=True, text=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    text = done.stdout if done.returncode == 0 else ""
    if done.returncode and (path / part.file).is_file():
        text = (path / part.file).read_text(encoding="utf-8")
    number_ = next((n for n, line in enumerate(text.splitlines(), 1) if re.search(part.line, line)), None)
    return f"{part.file}:{number_}" if number_ else f"{part.file}: line not found"


def trees_of(entry: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The tree of record, and a candidate with images; a record without images gives way to it."""
    found = [(basis, entry[basis]) for basis in ("record", "candidate") if (entry.get(basis) or {}).get("images")]
    return [("candidate, not of record" if len(found) > 1 and basis == "candidate" else basis, tree)
            for basis, tree in found]


@dataclass
class Row:
    scenario: str
    level: str
    part: str
    tag: str
    basis: str
    where: str
    budget: str
    planned: str
    uses: list[Use]
    ratio: float | None
    spread: tuple[float, Use, Use] | None
    stopped: str
    judge: bool | None
    wall: str = ""
    stamps: list[str] = field(default_factory=list)
    stopped_fraction: float | None = None   # the furthest a stopped row had come
    own_rule: str = ""
    stamp: str = ""

    @property
    def of_record(self) -> bool:
        return not self.basis.endswith("not of record")


def span(values: list[float], digits: int = 0) -> str:
    low, high = min(values), max(values)
    return f"{low:.{digits}f}" if round(low, digits) == round(high, digits) else f"{low:.{digits}f}-{high:.{digits}f}"


def wall_text(uses: list[Use], budget: float | None, limit: float | None, results_outside: list[float]) -> str:
    ratios = [u.wall / u.cpu for u in uses if u.wall and u.cpu]
    if budget is None:
        return "no budget"
    if not ratios or limit is None:
        return NOT_ON_DISK
    full = budget * max(ratios)
    text = f"{budget:.0f} x {max(ratios):.2f} = {full:.0f} s, run limit {limit:.0f}: {'yes' if full < limit else 'NO'}"
    if not results_outside:
        return text + f"; outside the run {NOT_ON_DISK}"
    total = full + max(results_outside)
    return text + (f"; with {max(results_outside):.0f} s outside {total:.0f} of {EVALUATION_WALL_S:.0f}: "
                   f"{'yes' if total < EVALUATION_WALL_S else 'NO'}")


def outside_runs(results: dict[str, Any] | None) -> float | None:
    """Seconds of an evaluation that are not the emulated runs, where the grader recorded them."""
    wall = ((results or {}).get("run") or {}).get("wall_seconds")
    if not isinstance(wall, dict) or "total" not in wall:
        return None
    return wall["total"] - sum(v for k, v in wall.items() if re.fullmatch(r"run(?:\d+|_[ab])", k))


def audit(sources: dict[str, Any], runs_root: Path, specs: dict[str, Spec],
          metrics: list[tuple[Path, dict[str, Any]]] | None = None) -> list[Row]:
    metrics = lab_runs.load_metrics(runs_root) if metrics is None else metrics
    builds = lab_runs.load_builds(runs_root)
    worktrees = Path(sources.get("worktrees", ".")).expanduser()
    rows: list[Row] = []
    for name, entry in sources["scenarios"].items():
        for basis, tree in trees_of(entry):
            for level, tag in tree["images"].items():
                level = str(level)
                if tag is None:
                    continue
                prefix = str(tag).partition("-")[0]
                spec = specs.get(f"{name}@{prefix}") or specs[name]
                image = f"renode-lab/{entry['image']}:{tag}"
                digest, _ = lab_runs.newest_build(
                    lab_runs.split_image(image), builds,
                    lab_runs.find_runs(runs_root, image, lab_runs.of_image(metrics, image)))
                mine = lab_runs.of_build(metrics, image, digest)
                reference, every = row_runs(runs_root, mine, image, level, digest) if digest else ([], [])
                for part in spec.parts:
                    uses, outside, sample = [], [], None
                    for run, pod, key in reference:
                        got = measure(part, run.path, run.results)
                        if got["cpu"] is None:
                            continue
                        budget = got["budget"] or per_level(part.budget, level, got["planned"])
                        uses.append(Use(f"{pod}" + ("" if run.path.name in pod else f" {run.path.name}"), pod,
                                        got["cpu"], got["wall"], budget, got["planned"], key))
                        if sample is None and any(saved_files(run.path, f) for f, _, _ in spec.logs):
                            sample = run.path
                        if outside_runs(run.results) is not None:
                            outside.append(outside_runs(run.results))
                    if part.name in ("board", "bench") and not uses:
                        continue
                    planned = [u.planned for u in uses if u.planned]
                    if not planned:
                        facts = [(run.results or {}).get("run") or {} for run, _, _ in reference]
                        planned = [t for t in (number(f.get("virtual_seconds")) for f in facts) if t]
                    constant = per_level(part.budget, level, planned[0] if planned else None)
                    budgets = [u.budget for u in uses if u.budget] or ([constant] if constant else [])
                    has_budget = part.budget is not None or bool(budgets)
                    ratio = min((u.budget / u.cpu for u in uses if u.budget and u.cpu), default=None)
                    stopped = stopped_rows(part, level, every) if has_budget else []
                    if not has_budget:
                        stop_text = "no budget"
                    elif not stopped:
                        stop_text = "no row stopped at its budget"
                    else:
                        known = [f for _, f in stopped if f is not None]
                        stop_text = (f"{len(stopped)} stopped: " +
                                     (f"reached {span(known, 2)} of the plan" if known else "no time in its logs") +
                                     f" (e.g. {stopped[0][0]})")
                    limit = per_level(part.wall, level, planned[0] if planned else None)
                    if name == "ghosttag" and budgets:
                        limit = max(budgets) + 600
                    stamps = [stamped(sample, f, p, unit, planned[0] if planned else None) if sample
                              else f"`{f}`: {NOT_ON_DISK}" for f, p, unit in spec.logs]
                    furthest = max((f for _, f in stopped if f is not None), default=None) if has_budget else None
                    wall = "no budget"
                    if has_budget:
                        wall = wall_text(uses, max(budgets) if budgets else None, limit, outside)
                    rows.append(Row(
                        name, level, part.name, str(tag), basis, locate(worktrees, tree, part),
                        span(budgets) if budgets else ("none" if not has_budget else NOT_ON_DISK),
                        span(planned, 1) if planned else NOT_ON_DISK, uses, ratio, widest_spread(uses), stop_text,
                        spec.judge if part.judged else None, wall=wall, stamps=stamps, stopped_fraction=furthest,
                        own_rule=spec.own_rule, stamp=spec.stamp))
    return rows


def level_ratios(rows: list[Row]) -> dict[tuple[str, str, str], tuple[float, Row]]:
    """{(scenario, level, tag): the lowest budget over most of its parts}."""
    found: dict[tuple[str, str, str], tuple[float, Row]] = {}
    for row in rows:
        key = (row.scenario, row.level, row.tag)
        if row.ratio is not None and (key not in found or row.ratio < found[key][0]):
            found[key] = (row.ratio, row)
    return found


def change_for(row: Row, pace: float = 0.5) -> str:
    """One line: what would have to change in the scenario of this row."""
    if row.own_rule:
        return f"nothing: {row.own_rule}"
    most = max(u.cpu for u in row.uses)
    want = math.ceil(3 * most / 10) * 10
    budget = max(u.budget for u in row.uses if u.budget)
    number_ = f"budget {row.budget} -> {want} s (3 x {most:.0f}) at {row.where}, its wall limit above that"
    if row.judge:
        text = f"nothing in the tree beyond an image with the kit's pace rule; for a margin of 3, {number_}"
    else:
        text = f"{number_}, or a time for judge ({row.stamp})"
    if row.judge and row.stopped_fraction is not None:
        then = row.stopped_fraction * want / budget
        if then >= pace:
            text += (f"; NOT the number alone: a stopped row reached {row.stopped_fraction:.2f}, at {want} s about "
                     f"{then:.2f}, which the pace rule would void")
    return text


def markdown(rows: list[Row], specs: dict[str, Spec]) -> str:
    head = ["scenario L (part)", "image", "budget s", "set at", "planned s", "runs", "least", "median", "most",
            "budget/most", "same-seed spread", "stopped rows", "D1", "whole budget inside the wall limit"]
    out = ["# Processor budgets against the reference's use", "",
           "Written by `factory/bin/budget_audit.py` from `registry-sources.yaml` and the runs under ~/lab-runs; "
           "do not edit. Reference runs: judged (pass or fail) rows of the image's newest build that ran the "
           "reference's tree. `budget/most` is the least budget/use over those runs. D1: whether "
           "`labkit.completion` gets a virtual time when the run is stopped at its budget (n/a: there is no budget, or "
           "the grader does not hand that run to it). The wall column multiplies the budget by the worst wall seconds "
           "per processor second of the reference runs; for a run of a few seconds the start-up of Renode makes "
           "that ratio too high. The environment of "
           "a `lab run --env` is recorded nowhere, so a same-seed pair may differ in it unseen.", "",
           "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for row in rows:
        cpu = sorted(u.cpu for u in row.uses)
        spread = NOT_ON_DISK
        if row.spread:
            factor, low, high = row.spread
            spread = f"{factor:.2f}: {low.cpu:.1f} ({low.run}) / {high.cpu:.1f} ({high.run})"
        middle = None if not cpu else (cpu[(len(cpu) - 1) // 2] + cpu[len(cpu) // 2]) / 2
        cells = [f"{row.scenario} {row.level}" + (f" ({row.part})" if row.part else ""),
                 row.tag + ("" if row.basis == "record" else f" [{row.basis}]"), row.budget, row.where, row.planned,
                 str(len(cpu)), *([f"{cpu[0]:.1f}", f"{middle:.1f}", f"{cpu[-1]:.1f}"] if cpu else [NOT_ON_DISK] * 3),
                 f"{row.ratio:.2f}" if row.ratio else ("no budget" if row.budget == "none" else NOT_ON_DISK),
                 spread, row.stopped, {True: "applies", False: "cannot", None: "n/a"}[row.judge], row.wall]
        out.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")

    ratios = level_ratios(rows)
    record_levels = {(r.scenario, r.level, r.tag) for r in rows if r.of_record}
    for title, low, high in (("under 1.5", 0.0, 1.5), ("from 1.5 to under 3.0", 1.5, 3.0)):
        group = sorted((v for k, v in ratios.items() if low <= v[0] < high and k in record_levels), key=lambda v: v[0])
        out += ["", f"## Budget over most {title}: {len(group)} levels of record", ""]
        out += [f"- {row.scenario} {row.level}{f' ({row.part})' if row.part else ''}: {ratio:.2f}. Change: "
                f"{change_for(row)}." for ratio, row in group] or ["- none"]
        extra = [v for k, v in ratios.items() if low <= v[0] < high and k not in record_levels]
        out += [f"- not of record: {row.scenario} {row.level} {row.tag}: {ratio:.2f}." for ratio, row in extra]
    unmeasured = sorted({f"{r.scenario} {r.level}" for r in rows if r.of_record and r.budget != "none"}
                        - {f"{k[0]} {k[1]}" for k in ratios if k in record_levels})
    out += ["", f"Levels of record with a budget and no ratio on disk: {', '.join(unmeasured) or 'none'}."]

    cannot = {(r.scenario, r.level) for r in rows if r.of_record and r.judge is False}
    names = list(dict.fromkeys(r.scenario for r in rows if r.judge is False))
    out += ["", f"## D1 cannot apply: {len(cannot)} levels of record", ""]
    for name in names:
        mine = [r for r in rows if r.scenario == name and r.judge is False]
        spec = next(s for k, s in specs.items() if k.partition("@")[0] == name and s.judge is False)
        out.append(f"- **{name}** (levels {', '.join(dict.fromkeys(r.level for r in mine))}): {spec.why}. "
                   f"A stamp pattern: {spec.stamp}."
                   + (" Timed lines in its saved logs (first level):" if spec.logs else ""))
        out += [f"  - {text}" for text in mine[0].stamps]
    none = list(dict.fromkeys(f"{r.scenario} {r.level} ({r.tag})" for r in rows if r.judge is None))
    out += ["", f"No processor budget at all: {', '.join(none) or 'none'}.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sources", type=Path, default=FACTORY / "results/registry-sources.yaml")
    parser.add_argument("--lab-runs", type=Path, default=lab_runs.RUNS_ROOT)
    parser.add_argument("--cache", type=Path, help="keep the walk of the runs here and take it from here next time")
    parser.add_argument("--out", type=Path, default=FACTORY / "results/BUDGET-AUDIT.md")
    args = parser.parse_args(argv)
    import yaml

    sources = yaml.safe_load(args.sources.read_text(encoding="utf-8"))
    if args.cache and args.cache.is_file():
        metrics = pickle.loads(args.cache.read_bytes())
    else:
        metrics = lab_runs.load_metrics(args.lab_runs)
        if args.cache:
            args.cache.write_bytes(pickle.dumps(metrics))
    rows = audit(sources, args.lab_runs, SPECS, metrics)
    args.out.write_text(markdown(rows, SPECS), encoding="utf-8")
    print(f"budget_audit: {len(rows)} rows written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
