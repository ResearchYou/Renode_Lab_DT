#!/usr/bin/env python3
"""Persona firmwares that only a host suite stopped, flown past it: does the twin find anything wrong with them?

    replay_rejected.py pack OUT [--scenario NAME ...] [--seeds 1,2] [--all-tags] [--image LEVEL-TAG=NEW-TAG ...]
    lab batch --image renode-lab/IMAGE --rows OUT/TAG/ROWS.tsv --pack OUT/TAG --id ID --out OUT/TAG/runs ...
    replay_rejected.py report OUT

A red host suite ends a judged run before the simulation, so a case that is wrong looks like a student's mistake.
PinVault's level 2 suite failed 21 correct journals and CarpatSat's five of six first planners while matrix,
accepted designs and gate were green (30 December). `pack` collects every judged submission of `~/lab-sessions`
whose only failed check was the host suite, one tree per different firmware, with the scenario's switch for a run
past a red suite. `report` names the rows where the host suite is still the only failed check on every seed: either
the suite is wrong, or the twin has no check for what it found. Both need a person to look at the case.

The switches are `replay:` in `factory/results/registry-sources.yaml`. No model is called and nothing is flown here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tarfile
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterator

import yaml

SOURCES = Path(__file__).resolve().parents[1] / "results/registry-sources.yaml"
SESSIONS = Path.home() / "lab-sessions"
HOST = ("native-tests", "host-tests", "native-suite", "protocol_persistence_and_endurance_suite")
# How the detail of a check that did not run begins; further on, the words are part of a finding.
NOT_RUN = re.compile(r"\s*not (run|judged)\b", re.I)


def failed_checks(results: dict[str, Any]) -> list[str]:
    """Ids that were judged and failed; a check that did not run is not among them."""
    return [c["id"] for c in results.get("checks") or []
            if c.get("passed") is False and not NOT_RUN.match(str(c.get("detail") or c.get("message") or ""))]


def host_line(participant: str) -> str:
    """The failed cases, as the persona read them."""
    match = re.search(r"^\[FAIL\].*?cases right; (.*)$", participant, re.M) \
        or re.search(r"^\[FAIL\] (.*)$", participant, re.M)
    return match[1].strip() if match else ""


def rejected(sessions: Path) -> Iterator[dict[str, Any]]:
    """Judged runs that failed one check only, the host suite."""
    for session in sorted(sessions.glob("*--*--*")):
        state = session / "private/summary.json"
        if not state.is_file():
            continue
        image = str(json.loads(state.read_text(encoding="utf-8")).get("image") or "")
        tag, persona = image.rpartition(":")[2], session.name.split("--")[1]
        for run in sorted((session / "private/runs").glob("r*")):
            found = sorted(run.glob("output/**/results.json"))
            if not found or not (run / "firmware.tgz").is_file():
                continue
            try:
                red = failed_checks(json.loads(found[0].read_text(encoding="utf-8")))
            except (json.JSONDecodeError, AttributeError):
                continue
            if len(red) == 1 and red[0] in HOST:
                text = run / "participant.txt"
                yield {"image": image, "tag": tag, "persona": persona, "run": run.name,
                       "firmware": str(run / "firmware.tgz"), "check": red[0],
                       "said": host_line(text.read_text(encoding="utf-8", errors="replace")) if text.is_file() else ""}


def level_of(tag: str, record: dict[int, str]) -> int | None:
    """The level a tag was built for: its own `-lN`, else the level whose image of record has the bare name."""
    match = re.search(r"-l(\d)$", tag)
    if match:
        return int(match[1])
    bare = [level for level, name in record.items() if not re.search(r"-l\d$", name)]
    return bare[0] if len(bare) == 1 else None


def tree_digest(tree: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in tree.rglob("*") if p.is_file()):
        digest.update(f"{path.relative_to(tree)}\0".encode() + path.read_bytes() + b"\0")
    return digest.hexdigest()


def pack(out: Path, sources: dict[str, Any], sessions: Path, seeds: list[str], only: list[str], all_tags: bool,
         images: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    by_image = {f"renode-lab/{s['image']}": (name, s) for name, s in sources.items()}
    packs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for item in rejected(sessions):
        name, source = by_image.get(item["image"].rpartition(":")[0], (None, None))
        if source is None or (only and name not in only) or "past_red_suite" not in source.get("replay", {}):
            continue
        record = {int(k): v for k, v in source["record"]["images"].items()}
        level = level_of(item["tag"], record)
        if level not in record or not (all_tags or item["tag"] == record[level]):
            continue
        target = images.get(record[level], record[level])
        label = f"{item['persona']}-{item['run']}" + ("" if item["tag"] == record[level] else f"-{item['tag']}")
        tree = out / target / label
        if tree.exists():          # a second session of the persona on the image
            label += "-" + hashlib.sha256(item["firmware"].encode()).hexdigest()[:4]
            tree = out / target / label
        tree.mkdir(parents=True)
        with tarfile.open(item["firmware"]) as archive:
            archive.extractall(tree, filter="data")
        twin = seen.setdefault((target, tree_digest(tree)), item | {"label": label})
        if twin["label"] != label:
            for path in sorted(tree.rglob("*"), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
            tree.rmdir()
            twin.setdefault("same_as", []).append(label)
            continue
        packs[target].append(twin)
        replay = source["replay"]
        with (out / target / "ROWS.tsv").open("a", encoding="utf-8") as rows:
            for seed in seeds:
                settings = [replay["past_red_suite"], *([f"{replay['seed']}={seed}"] if replay.get("seed") else [])]
                rows.write(f"{label}@s{seed}\t{label}\t{' '.join(settings)}\n")
    for target, items in packs.items():
        index = {"image": f"{items[0]['image'].rpartition(':')[0]}:{target}", "seeds": seeds, "firmwares": items}
        (out / target / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    return packs


def table_rows(folder: Path) -> dict[str, tuple[str, list[str]]]:
    rows: dict[str, tuple[str, list[str]]] = {}
    for table in sorted(folder.glob("runs*/**/table.tsv")):
        for line in table.read_text(encoding="utf-8").splitlines():
            cells = line.split("\t")
            if len(cells) >= 4 and "@" in cells[0]:
                rows[cells[0]] = (cells[2], [c for c in cells[3].split(",") if c not in ("-", "")])
    return rows


def verdict(rows: list[tuple[str, list[str]]]) -> str:
    """SUSPECT: only the host suite objects, on every seed. ACCEPTED: the suite of this image passes it."""
    if not rows:
        return "NOT FLOWN"
    if any(word not in ("pass", "fail") for word, _ in rows):
        return "VOID"
    if all(word == "pass" for word, _ in rows):
        return "ACCEPTED"
    if all(set(red) <= set(HOST) for _, red in rows):
        return "SUSPECT"
    return "WRONG"


def report(out: Path) -> tuple[str, int]:
    lines, suspects = [], 0
    for index in sorted(out.glob("*/INDEX.json")):
        doc = json.loads(index.read_text(encoding="utf-8"))
        rows = table_rows(index.parent)
        lines += ["", f"## `{doc['image']}`", "", "| Firmware | Verdict | Failed on the twin | The host suite said |",
                  "|---|---|---|---|"]
        for item in doc["firmwares"]:
            mine = [rows[key] for seed in doc["seeds"] if (key := f"{item['label']}@s{seed}") in rows]
            word = verdict(mine)
            suspects += word == "SUSPECT"
            twin = sorted({c for _, red in mine for c in red if c not in HOST})
            said = item["said"].replace("|", "\\|")
            lines.append(f"| {item['label']} | {word} | {', '.join(twin) or '-'} | {said[:300]} |")
    return "\n".join(["# Firmwares only a host suite stopped, flown past it", *lines, "",
                      f"{suspects} suspect: the host suite is the only check that objects on every seed.", ""]), suspects


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="what", required=True)
    make = sub.add_parser("pack")
    make.add_argument("out", type=Path)
    make.add_argument("--scenario", nargs="*", default=[])
    make.add_argument("--seeds", default="1,2")
    make.add_argument("--all-tags", action="store_true", help="also submissions to older images of the level")
    make.add_argument("--image", nargs="*", default=[], metavar="RECORD=NEW", help="fly on NEW instead of the image of record")
    make.add_argument("--sessions", type=Path, default=SESSIONS)
    make.add_argument("--sources", type=Path, default=SOURCES)
    show = sub.add_parser("report")
    show.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    if args.what == "report":
        text, suspects = report(args.out)
        print(text)
        return 1 if suspects else 0
    sources = yaml.safe_load(args.sources.read_text(encoding="utf-8"))["scenarios"]
    unknown = set(args.scenario) - set(sources)
    if unknown:
        parser.error(f"unknown scenario {', '.join(sorted(unknown))}")
    packs = pack(args.out, sources, args.sessions, args.seeds.split(","), args.scenario, args.all_tags,
                 dict(pair.split("=", 1) for pair in args.image))
    for target, items in sorted(packs.items()):
        print(f"{target}: {len(items)} firmwares, {len(items) * len(args.seeds.split(','))} rows")
    if not packs:
        print("no submission was stopped by a host suite alone")
    return 0


if __name__ == "__main__":
    sys.exit(main())
