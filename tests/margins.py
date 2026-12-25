#!/usr/bin/env python3
"""How far the reference, and other people's solutions, stay from the limits.

    python3 tests/margins.py solutions TREE...           table of the counted limits
    python3 tests/margins.py write --image TAG --commit SHA --runs LEVEL=DIR... --trees TREE...

A TREE is a firmware directory. A run of Renode is the directory of one row of `lab batch`;
the epochs are counted where the gateway logs were kept (`--full-output`). `write` makes
docs/margins.json; the numbers in it are never typed by hand.

Counted limits (energy units, journal writes, erases, epochs heard) are the same in the
host twin and in Renode: they follow from the journal rules and the 2 s epoch. Processor
time and the packets a gateway refuses are measured, and come from Renode only.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import host_twin

sys.path.insert(0, str(host_twin.SCRIPTS))
import validate_swarm as rules  # noqa: E402

ROOT = host_twin.ROOT
MARGINS = ROOT / "docs/margins.json"
TAGS = 6
SECONDS = 8
FULL_EPOCHS = SECONDS // rules.EPOCH_SECONDS
RESET_EPOCHS = 2 + (SECONDS - rules.POWER_CUT_SECOND) // rules.EPOCH_SECONDS
UNITS = re.compile(r"trusted units=(\d+)/(\d+)")
SUITE_CHECK = "protocol_persistence_and_endurance_suite"
ROTATION = "every_stable_identity_rotates_on_air"
ENERGY = "flash_and_advertising_energy_stays_within_budget"
CLONE = "unregistered_clone_traffic_is_rejected"
REPLAY = "captured_authorized_traffic_is_rejected_as_replay"
NOT_NUMERIC = [
    "all_observer_gateways_boot",
    "entire_authorized_fleet_is_discoverable",
    "power_cut_recovery_never_reuses_a_ratchet_epoch",
    "clean_reboot_and_fresh_tag_store_the_right_lease",
    "no_firmware_fatal_errors",
]


def endurance_counts(firmware: Path, work: Path) -> dict[str, int]:
    """Writes and erases of the suite's 2000 epochs, printed by a copy of the suite."""
    copy = work / "suite"
    shutil.copytree(host_twin.SUITE, copy)
    source = copy / "test_protocol_contract.c"
    text = source.read_text()
    anchor = '    check(status == 0 && flash.writes <= 252u,\n'
    assert text.count(anchor) == 1, "the endurance test of the suite has changed"
    source.write_text(text.replace(
        anchor, '    printf("COUNTED writes=%u erases=%u\\n", (unsigned)flash.writes,'
                ' (unsigned)flash.erases);\n' + anchor))
    original, host_twin.SUITE = host_twin.SUITE, copy
    try:
        done = host_twin.run_suite(
            firmware / "ghost_protocol.c", firmware / "include", work / "suite-build")
    finally:
        host_twin.SUITE = original
    found = re.search(r"COUNTED writes=(\d+) erases=(\d+)", done.stdout)
    if not found:
        raise SystemExit(f"{firmware}: the endurance test did not run (exit {done.returncode})")
    return {"writes": int(found[1]), "erases": int(found[2]), "suite": done.returncode}


def heard(output: Path, sector: int, tags: int = TAGS) -> dict[str, int]:
    """What the gateways logged: epochs per tag, refused clone and attacker packets."""
    base = sector * tags
    epochs: dict[int, set[int]] = {tag: set() for tag in range(base + 1, base + tags + 1)}
    rogues = replays = 0
    for log in sorted(output.glob("gateway-*.log")):
        last, refused = None, set()
        for line in log.read_text(errors="replace").splitlines():
            if (match := rules.SIGHT.search(line)) and int(match["tag"]) in epochs:
                epochs[int(match["tag"])].add(int(match["epoch"]))
            if match := rules.REPLAY.search(line):
                refused.add((int(match["tag"]), int(match["epoch"])))
            last = rules.SUMMARY.search(line) or last
        rogues += int(last["rogues"]) if last else 0
        # A gateway names each refused epoch once and counts the packets of all of them.
        if last and (base + 1, 0) in refused:
            replays += int(last["replays"]) if len(refused) == 1 else 1
    return {
        "epochs": min(len(epochs[tag]) for tag in epochs if tag != base + 1),
        "tag1_epochs": len(epochs[base + 1]),
        "rogues": rogues, "replays": replays,
    }


def energy_of(checks: list[dict]) -> int | None:
    for check in checks:
        if match := UNITS.search(check["detail"]):
            return int(match[1])
    return None


def twin_counts(firmware: Path, work: Path, sector: int, level: int = 3) -> dict:
    result = host_twin.run_twin(firmware, work, sector=sector, level=level, suite=True)
    failed = host_twin.failed_checks(result)
    return heard(work / "output", sector) | {
        "units": energy_of(result["checks"]), "failed": failed, "draw": f"sector {sector}"}


def run_counts(run: Path) -> dict:
    """One Renode run on disk: a row of `lab batch`, or a collected output directory."""
    result = json.loads((run / "results.json").read_text())
    output = run / "output" if (run / "output").is_dir() else run
    if (output / "renode-run.json").exists():
        renode = json.loads((output / "renode-run.json").read_text())
    else:
        renode = json.loads(re.search(r"Renode run: (\{.*\})", (run / "log.txt").read_text())[1])
    counts: dict = {"draw": run.name, "passed": result["passed"], "units": energy_of(result["checks"]),
                    "cpu": renode["cpu_seconds"], "cpu_budget": renode["cpu_budget_seconds"]}
    if (output / "gateway-0.log").exists():
        sector = int(re.search(r"sector=(\d+)", (output / "gateway-0.log").read_text())[1])
        return counts | heard(output, sector) | {"draw": f"sector {sector} ({run.name})"}
    for key, word in (("rogues", "rogue_packets"), ("replays", "replay_packets")):
        counts[key] = next(int(match[1]) for check in result["checks"]
                           if (match := re.search(rf"{word}=(\d+)", check["detail"])))
    return counts


def tree_name(tree: Path) -> str:
    """A persona session is named by its directory, any other tree by its own."""
    parts = tree.resolve().parts
    return parts[parts.index("workspace") - 1] if "workspace" in parts else tree.resolve().name


def solutions(trees: list[Path], sectors: list[int], scratch: Path) -> list[dict]:
    rows = []
    for number, tree in enumerate(trees):
        with ThreadPoolExecutor(2) as pool:
            twins = list(pool.map(
                lambda s, t=tree, n=number: twin_counts(t, scratch / f"t{n}-s{s}", s), sectors))
        rows.append(endurance_counts(tree, scratch / f"t{number}") | {
            "name": tree_name(tree),
            "units": max((t["units"] for t in twins if t["units"] is not None), default=None),
            "epochs": min(t["epochs"] for t in twins),
            "tag1_epochs": min(t["tag1_epochs"] for t in twins),
            "failed": sorted({check for t in twins for check in t["failed"]})})
    return rows


def meets(row: dict) -> bool:
    return (not row["failed"] and not row["suite"]
            and row["units"] is not None and row["units"] <= 80 and row["writes"] <= 252
            and row["erases"] == 1 and row["epochs"] >= FULL_EPOCHS
            and row["tag1_epochs"] >= RESET_EPOCHS)


def table(rows: list[dict]) -> str:
    lines = ["| Solution | units (<= 80) | writes (<= 252) | erases (1) | "
             f"epochs of tags 2 to 6 (>= {FULL_EPOCHS}) | epochs of tag 1 (>= {RESET_EPOCHS}) | checks |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        lines.append(f"| `{row['name']}` | {row['units']} | {row['writes']} | {row['erases']} | "
                     f"{row['epochs']} | {row['tag1_epochs']} | "
                     f"{'all pass' if meets(row) else 'FAIL: ' + ', '.join(row['failed'])} |")
    return "\n".join(lines)


def margin_row(check: str, level: int, quantity: str, unit: str, sense: str, limit: float,
               values: list[tuple[float, str]], drawn: str, **more: object) -> dict:
    worst, draw = (max if sense == "max" else min)(values, key=lambda pair: pair[0])
    distance = limit - worst if sense == "max" else worst - limit
    return {
        "check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
        "limit": limit, "worst": worst, "worst_draw": draw, "draws": len(values),
        "drawn": drawn, "margin": round(distance / abs(limit), 4)} | more


REASONS = {
    "units": "problem.md, 'Tests and resource limits': units = writes * 8 + erases * 40 + "
             "advertisements, at most 80. Two boots write one record each (32), the full page "
             "costs one erase (40), three advertisements follow: 75. A third record costs 16 "
             "and is the defect.",
    "writes": "problem.md, 'Tests and resource limits': one record per lease of 16 epochs is "
              "125 records for 2000 epochs, two writes each, 250; the limit 252 leaves one record.",
    "erases": "problem.md, 'Tests and resource limits': 125 records do not fit the 102 slots of "
              "the first page and fit two pages: exactly one erase.",
    "epochs": "problem.md, 'Simulation': the gateways must hear every tag in every full epoch; an "
              "epoch is 2 s and the run is 8 s: four.",
    "tag1_epochs": "problem.md, 'Simulation': an epoch is 2 s, tag 1 loses power at second 3 and "
                   "starts again. The statement counts four: the two that start before the "
                   "cut and the two that are on air for their full 2 s after it.",
}


def build(image: list[str], commit: str, all_runs: dict[int, list[dict]], twins: dict[int, list[dict]],
          reference: dict, trees: list[dict]) -> dict:
    names = [row["name"] for row in trees if meets(row)]
    margins, counted = [], []
    for level, drawn_twins in twins.items():
        runs = all_runs.get(level, [])
        real = f"{len(runs)} Renode runs of the reference"
        logged = [run for run in runs if "epochs" in run]
        if runs:
            margins += [
                margin_row("run-completes", level, "processor time of Renode", "s", "max",
                           runs[0]["cpu_budget"], [(r["cpu"], r["draw"]) for r in runs], real),
                margin_row(CLONE, level, "refused packets of the clone", "packets", "min", 1,
                           [(r["rogues"], r["draw"]) for r in runs], real),
                margin_row(REPLAY, level, "refused packets of the replay attacker", "packets", "min", 1,
                           [(r["replays"], r["draw"]) for r in runs], real)]
        draws = drawn_twins + logged
        drawn = f"host twin, sectors 0 to {len(drawn_twins) - 1}" + (
            f"; {len(logged)} Renode runs" if logged else "")

        def row(check: str, key: str, quantity: str, unit: str, sense: str, limit: int,
                values: list[tuple[float, str]], how: str, level: int = level) -> None:
            counted.append(margin_row(check, level, quantity, unit, sense, limit, values, how,
                                      reason=REASONS[key], solutions=names))

        row(ROTATION, "epochs", "epochs heard of tags without a power cut", "epochs", "min",
            FULL_EPOCHS, [(d["epochs"], d["draw"]) for d in draws], drawn)
        if level == 1:
            continue
        row(ROTATION, "tag1_epochs", "epochs heard of tag 1", "epochs", "min", RESET_EPOCHS,
            [(d["tag1_epochs"], d["draw"]) for d in draws], drawn)
        row(ENERGY, "units", "energy of tag 1 in the run", "units", "max", 80,
            [(d["units"], d["draw"]) for d in draws], drawn)
        fixture = "the one endurance test of the suite"
        row(SUITE_CHECK, "writes", "flash writes in 2000 epochs", "writes", "max", 252,
            [(reference["writes"], fixture)], fixture)
        for sense in ("max", "min"):
            row(SUITE_CHECK, "erases", "page erases in 2000 epochs", "erases", sense, 1,
                [(reference["erases"], fixture)], fixture)
    return {"schema": "lab.margins/1", "commit": commit, "image": image,
            "margins": margins, "counted": counted, "not_numeric": NOT_NUMERIC}


def measure(trees: list[Path], sectors: int, scratch: Path) -> dict:
    """What needs no Renode: the solutions, and the reference at many sectors and levels."""
    return {
        "trees": solutions(trees, [0, 1], scratch),
        "twins": {level: [twin_counts(host_twin.REFERENCE, scratch / f"r{level}-{sector}", sector, level)
                          for sector in range(sectors)] for level in (1, 2, 3)},
        "reference": endurance_counts(host_twin.REFERENCE, scratch / "reference") if sectors else {},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("solutions")
    show.add_argument("trees", type=Path, nargs="+")
    write = commands.add_parser("write")
    write.add_argument("--image", required=True, nargs="+")
    write.add_argument("--commit", required=True)
    write.add_argument("--runs", nargs="*", default=[], metavar="LEVEL=DIR")
    write.add_argument("--trees", type=Path, nargs="+", required=True)
    write.add_argument("--sectors", type=int, default=14, help="reference draws in the host twin")
    write.add_argument("--native", type=Path, help="keep the native measurements here, or take them from here")
    args = parser.parse_args()
    if args.command == "write" and args.native and args.native.exists():
        native = json.loads(args.native.read_text())
    else:
        with tempfile.TemporaryDirectory(prefix="ghosttag-margins-") as tmp:
            native = measure(args.trees, args.sectors if args.command == "write" else 0, Path(tmp))
    print(table(native["trees"]))
    if args.command == "write":
        if args.native:
            args.native.write_text(json.dumps(native))
        twins = {int(level): draws for level, draws in native["twins"].items()}
        runs: dict[int, list[dict]] = {}
        for item in args.runs:
            level, _, run = item.partition("=")
            runs.setdefault(int(level), []).append(run_counts(Path(run)))
        wrong = [run["draw"] for found in runs.values() for run in found if not run["passed"]] + [
            f"twin level {level} {draw['draw']}"
            for level, draws in twins.items() for draw in draws if draw["failed"]]
        if wrong:
            raise SystemExit("the reference fails: " + ", ".join(wrong))
        MARGINS.write_text(json.dumps(
            build(args.image, args.commit, runs, twins, native["reference"], native["trees"]), indent=2) + "\n")
        print(f"wrote {MARGINS}")
    return 0 if all(map(meets, native["trees"])) else 1


if __name__ == "__main__":
    raise SystemExit(main())
