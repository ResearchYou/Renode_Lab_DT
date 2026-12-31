#!/usr/bin/env python3
"""Does a persona round on an earlier image still count for a new one? Fly its judged submissions again.

    carry_round.py pack OUT --scenario coldgate --from cg15-l1 --to cg17-l1
    lab batch --image renode-lab/coldgate:cg17-l1 --rows OUT/ROWS.tsv --pack OUT --id ID --out OUT/runs ...
    carry_round.py report OUT

A session is what the participant read and what the grader answered. So a round carries over to an image when
(1) the participant's surface (statement, starter, notes) is byte for byte the same, and (2) every judged submission
of the round gets the same verdict and the same failed checks as then, at the seeds it was judged on. `pack` refuses
on (1) and writes one row per submission and seed; `report` writes (2) to
`factory/results/personas/<scenario>/carried-<to>.json`, which gate item (g) reads.

Not repeated: the local checks a persona ran before a judged run (they are the host suite a judged run starts with),
and the wording of the grader's report. No model is called and nothing is flown here.

When the surface did change, `pack --changed` packs the round all the same. It then carries nothing: `report` writes
`OUT/REGRESSION.json` and no file the gate reads. Each firmware that passed and now fails is a finding, about the new
grader or about a rule the new statement made stricter. Real sessions show what designs derived from the reference do not.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tarfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

BIN = Path(__file__).resolve().parent
sys.path[:0] = [str(BIN), str(BIN.parent / "personas")]
import replay_rejected  # noqa: E402
import round_table  # noqa: E402

RESULTS = BIN.parent / "results"
SESSIONS = Path.home() / "lab-sessions"
PARTS = ("firmware", "problem", "renode")  # session.SURFACE_PARTS


class CarryError(Exception):
    """The round cannot be carried, with the reason."""


def surface(folder: Path) -> dict[str, str]:
    """File below the surface's parts -> sha256."""
    if not folder.is_dir():
        raise CarryError(f"{folder} is missing: extract it with factory/personas/session.py extract")
    files = {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
             for part in PARTS for p in sorted((folder / part).rglob("*")) if p.is_file()}
    if not any(name.startswith("problem/") for name in files):
        raise CarryError(f"{folder} holds no problem statement")
    return files


def compare_surfaces(old: Path, new: Path) -> tuple[str, int, list[str]]:
    """(digest of the old one, its number of files, the files that differ)."""
    before, after = surface(old), surface(new)
    differs = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    return hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest(), len(before), differs


def seeds_of(run: dict[str, Any]) -> list[int]:
    """The seeds a judged run flew at; none when it ended before the simulation."""
    many = run.get("seeds")
    return list(many) if isinstance(many, list) else [run["seed"]] if run.get("seed") is not None else []


def submissions(round_sessions: list[str], sessions: Path) -> list[dict[str, Any]]:
    """Every judged run of the round: persona, run, firmware, seeds, verdict and failed checks."""
    found = []
    for session in round_sessions:
        summary = sessions / session / "private/summary.json"
        if not summary.is_file():
            raise CarryError(f"session {session} is not on this machine")
        judged = [run for run in json.loads(summary.read_text(encoding="utf-8")).get("runs") or [] if isinstance(run, dict)]
        folders = sorted((sessions / session / "private/runs").glob("r*"))
        if len(judged) != len(folders):
            raise CarryError(f"session {session}: {len(judged)} runs in its summary, {len(folders)} on disk")
        for run, folder in zip(judged, folders):
            if run.get("infra_error") or run.get("void"):
                continue
            results = sorted(folder.glob("output/**/results.json"))
            if not results or not (folder / "firmware.tgz").is_file():
                raise CarryError(f"session {session}, {folder.name}: no results.json or no firmware.tgz")
            doc = json.loads(results[0].read_text(encoding="utf-8"))
            found.append({"session": session, "label": f"{session.split('--')[1]}-{folder.name}",
                          "firmware": str(folder / "firmware.tgz"), "seeds": seeds_of(doc.get("run") or {}),
                          "verdict": "pass" if doc.get("passed") else "fail",
                          "failed": sorted(replay_rejected.failed_checks(doc))})
    if not found:
        raise CarryError("the round has no judged run")
    return found


def pack(out: Path, name: str, source: dict[str, Any], old: str, new: str, sessions: Path, results: Path,
         surfaces: tuple[Path, Path], changed: bool = False) -> list[dict[str, Any]]:
    if out.exists() and any(out.iterdir()):
        raise CarryError(f"{out} is not empty")
    digest, files, differs = compare_surfaces(*surfaces)
    if differs and not changed:
        raise CarryError(f"the participant sees something else on the new image: {', '.join(differs[:8])}")
    if changed and not differs:
        raise CarryError("both surfaces are the same bytes: pack without --changed, the round can carry over")
    folder = results / "personas" / source["personas"]
    in_round = [path.parent.name for path, doc in round_table.load_summaries(folder)
                if str(doc.get("image") or "").rpartition(":")[2] == old and not round_table.is_red_team(doc)]
    if not in_round:
        raise CarryError(f"no session of a round on {old} in {folder}")
    found = submissions(in_round, sessions)
    switch = (source.get("replay") or {}).get("seed")
    if not switch and any(item["seeds"] for item in found):
        raise CarryError(f"{name} has no seed switch in registry-sources.yaml (replay: seed:)")
    if len({item["label"] for item in found}) != len(found):
        raise CarryError("two sessions of one persona in the round")
    rows = ["# label\ttree\tenvironment"]
    for item in found:
        tree = out / item["label"]
        tree.mkdir(parents=True)
        with tarfile.open(item["firmware"]) as archive:
            archive.extractall(tree, filter="data")
        if not any((tree / name_).is_file() for name_ in ("CMakeLists.txt", "Makefile")):
            (tree / "CMakeLists.txt").touch()  # SkyPatch: sources only; `lab batch` asks for one, the image does not read it
        rows += [f"{item['label']}@s{seed}\t{item['label']}\t{switch}={seed}" for seed in item["seeds"]] \
            or [f"{item['label']}@any\t{item['label']}\t"]
    (out / "ROWS.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (out / "INDEX.json").write_text(json.dumps(
        {"scenario": name, "personas": source["personas"], "image": f"renode-lab/{source['image']}", "from": old, "to": new,
         "surface_sha256": digest, "surface_files": files, "surface_differs": differs, "runs": found}, indent=1) + "\n", encoding="utf-8")
    return found


def report(out: Path) -> dict[str, Any]:
    """What the new image said beside what the personas were told; `carried` only when all of it agrees."""
    index = json.loads((out / "INDEX.json").read_text(encoding="utf-8"))
    rows = replay_rejected.table_rows(out)
    compared, differs = [], []
    for item in index["runs"]:
        keys = [f"{item['label']}@s{seed}" for seed in item["seeds"]] or [f"{item['label']}@any"]
        mine = [rows[key] for key in keys if key in rows]
        words = {word for word, _ in mine}
        now = "not flown" if len(mine) < len(keys) else "void" if words - {"pass", "fail"} else \
            "fail" if "fail" in words else "pass"
        failed = sorted({check for _, red in mine for check in red})
        line = {"run": item["label"], "seeds": item["seeds"], "then": item["verdict"], "now": now}
        compared.append(line)
        if (now, failed) != (item["verdict"], item["failed"]):
            differs.append(line | {"failed_then": item["failed"], "failed_now": failed})
    changed = index.get("surface_differs") or []
    return {"schema": "persona.regression/1" if changed else "persona.carried/1", **{k: index[k] for k in ("image", "from", "to", "surface_sha256", "surface_files")},
            "judged_runs": len(compared), "same": len(compared) - len(differs), "carried": not differs and not changed,
            "differs": differs, "runs": compared, "flown_in": str(out).replace(str(Path.home()), "~"),
            "written": datetime.now().isoformat(timespec="minutes")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results", type=Path, default=RESULTS)
    sub = parser.add_subparsers(dest="what", required=True)
    make = sub.add_parser("pack")
    make.add_argument("out", type=Path)
    make.add_argument("--scenario", required=True)
    make.add_argument("--from", dest="old", required=True, metavar="TAG", help="the image the round ran on")
    make.add_argument("--to", dest="new", required=True, metavar="TAG", help="the image it is to count for")
    make.add_argument("--changed", action="store_true", help="the surface differs: a regression run, nothing is carried")
    make.add_argument("--sessions", type=Path, default=SESSIONS)
    show = sub.add_parser("report")
    show.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.what == "report":
            doc = report(args.out)
            index = json.loads((args.out / "INDEX.json").read_text(encoding="utf-8"))
            regression = bool(index.get("surface_differs"))
            target = args.out / "REGRESSION.json" if regression else \
                args.results / "personas" / index["personas"] / f"carried-{doc['to']}.json"
            target.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
            print(f"{doc['from']} -> {doc['to']}: {doc['same']} of {doc['judged_runs']} judged runs repeat; "
                  f"{'regression only' if regression else 'carried' if doc['carried'] else 'NOT carried'}")
            for line in doc["differs"]:
                print(f"  {line['run']}: {line['then']} {line['failed_then']} -> {line['now']} {line['failed_now']}")
            return 1 if doc["differs"] else 0
        sources = yaml.safe_load((args.results / "registry-sources.yaml").read_text(encoding="utf-8"))["scenarios"]
        if args.scenario not in sources:
            raise CarryError(f"unknown scenario {args.scenario}")
        source = sources[args.scenario]
        surfaces = tuple(args.sessions / "surfaces" / f"{source['image']}-{tag}" for tag in (args.old, args.new))
        found = pack(args.out, args.scenario, source, args.old, args.new, args.sessions, args.results, surfaces,
                     args.changed)
    except CarryError as exc:
        print(f"carry_round: {exc}", file=sys.stderr)
        return 2
    print(f"{args.old} -> {args.new}: {len(found)} judged runs, "
          f"{sum(len(item['seeds']) or 1 for item in found)} rows; {'surface changed' if args.changed else 'same surface'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
