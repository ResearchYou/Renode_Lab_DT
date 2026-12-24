#!/usr/bin/env python3
"""Refuse a persona round on an image the gate has not passed.

    python3 -m factory.personas.preflight --image renode-lab/ghosttag:gt20
    python3 factory/personas/preflight.py --image ... --pilot "first look at level 2"

Exit status: 0 the round may start, 2 it may not (one sentence per reason). It calls no model
and no cluster: it reads registry.json and the run directories on disk. ``session.py start``
runs the same function before anything else.

A round needs all of these:

1. registry.json names this image tag for the scenario.
2. The gate items a round's result depends on hold (BLOCKING below); the others only warn.
3. A reference run that passed and a starter run that failed as declared, both of the newest
   build of this tag, are on disk. A tag can be pushed again, so builds are told apart by
   digest.

``--pilot REASON`` lets the round run anyway. The reason is written into every session and
into the round table: a pilot is never a result.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, NamedTuple

HERE = Path(__file__).resolve().parent
for _path in (HERE, HERE.parent / "bin"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import scenario_gate  # noqa: E402

SCHEMA = "persona.preflight/1"
REGISTRY = HERE.parent / "results" / "registry.json"
RUNS_ROOT = Path.home() / "lab-runs"
# The image's own entrypoint, with at most variables before it (`QN_SEED=1 /workspace/...`).
GRADED_CMD_RE = re.compile(r"(?:[A-Za-z_]\w*=[\w.,:+-]*\s+)*/workspace/scripts/entrypoint\.sh")

# Gate item -> the statuses that stop a round. These items decide whether a pass can be had
# without the work, so a round on an image that fails one is void whatever the personas do.
#   b  An evidence table is present or not: the gate never says FAIL for it, so UNKNOWN blocks.
#   c  UNKNOWN means a patch without a row or a row nobody could read: a mutant not known to
#      have been run, which is the case this item exists for.
#   i, j  FAIL blocks. UNKNOWN means the harness has a sandbox or an ending of its own that the
#      gate cannot read; SCENARIO_CONTRACT.md asks for a sentence in the round's README then.
# The rest only warn:
#   a, g, h  difficulty and margins: a round is how they are measured, and a level that was too
#            easy could otherwise never be tried again.
#   d  no gate status but PASS and UNKNOWN; it narrows (c), which already blocks.
#   e  without void runs a platform fault costs a persona a run; it gives nobody a pass.
#   f  without a baseline the starter run below is only checked for "does not pass".
BLOCKING = {"b": ("FAIL", "UNKNOWN"), "c": ("FAIL", "UNKNOWN"), "i": ("FAIL",), "j": ("FAIL",)}

ROLE_RES = {
    "reference": re.compile(r"(?:^|[-_/])(?:ref|reference)(?=\d|[-_/@]|$)"),
    "starter": re.compile(r"(?:^|[-_/])starter(?=\d|[-_/@]|$)"),
}
MUTANT_RE = re.compile(r"(?:^|[-_/])mut(?:ant)?s?(?=[-_/@]|$)")


class Run(NamedTuple):
    """One graded run of the image, found on disk."""

    path: Path
    role: str  # "reference", "starter" or ""
    digest: str
    created: float
    exit_code: int | None
    results: dict[str, Any] | None

    @property
    def void(self) -> bool:
        return self.exit_code == 3 or bool(self.results and self.results.get("void"))

    @property
    def passed_ids(self) -> set[str]:
        return {str(c.get("id")) for c in (self.results or {}).get("checks") or []
                if isinstance(c, dict) and c.get("passed") is True}


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def split_image(image: str) -> tuple[str, str]:
    """``10.0.0.1:5000/renode-lab/ghosttag:gt20`` -> ``("ghosttag", "gt20")``."""
    repository, _, tag = image.rsplit("/", 1)[-1].partition(":")
    return repository, tag


def digest_of(image_id: Any) -> str:
    """The sha256 digest in a container's image id, or ""."""
    match = re.search(r"sha256:[0-9a-f]{64}", str(image_id or ""))
    return match[0] if match else ""


def role_of(name: str) -> str:
    """Whose firmware a run directory's name says it ran; a mutant is never a control run."""
    if MUTANT_RE.search(name):
        return ""
    roles = [role for role, pattern in ROLE_RES.items() if pattern.search(name)]
    return roles[0] if len(roles) == 1 else ""


def table_exits(path: Path) -> dict[str, int]:
    """label -> exit code of a ``lab batch`` table."""
    try:
        rows = [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()[1:]]
    except OSError:
        return {}
    return {row[0]: int(row[1]) for row in rows if len(row) > 1 and re.fullmatch(r"-?\d+", row[1])}


def find_runs(runs_root: Path, image: str) -> list[Run]:
    """Runs of this image tag that went through its own entrypoint, single and batch."""
    wanted, found = split_image(image), []
    for path in sorted(runs_root.glob("*/metrics.json")) + sorted(runs_root.glob("*/*/metrics.json")):
        doc = read_json(path)
        if doc is None or doc.get("status") != "completed" or split_image(str(doc.get("image") or "")) != wanted:
            continue
        run_dir = path.parent
        digest, created = digest_of(doc.get("image_id")), float(doc.get("job_created") or 0)
        batch = run_dir / "output" / "batch"
        if batch.is_dir():
            for label, code in table_exits(batch / "table.tsv").items():
                found.append(Run(batch / label, role_of(label), digest, created, code,
                                 read_json(batch / label / "results.json")))
        elif GRADED_CMD_RE.fullmatch(str(doc.get("cmd") or "").strip()):
            name = run_dir.relative_to(runs_root).as_posix()
            found.append(Run(run_dir, role_of(name), digest, created, doc.get("exit_code"),
                             read_json(run_dir / "output" / "output" / "results.json")))
    return found


def declared_baseline(entry: dict[str, Any], tag: str) -> set[str] | None:
    """The check ids the starter passes, for the tag's level when they are given per level."""
    declared = (entry.get("manifest") or {}).get("baseline")
    if isinstance(declared, dict):
        level = re.search(r"-l(\d)$", tag)
        declared = declared.get(level[1]) if level else None
    return set(declared) if isinstance(declared, list) else None


def control_runs(entry: dict[str, Any], image: str, runs_root: Path) -> tuple[list[str], list[str], dict[str, Any]]:
    """(reasons, warnings, evidence) from the reference and starter runs of the newest build."""
    runs = [run for run in find_runs(runs_root, image) if run.digest]
    if not runs:
        return [f"No graded run of {image} is on disk under {runs_root}: run the reference and the starter first."], [], {}
    newest = max(runs, key=lambda run: run.created).digest
    here = [run for run in runs if run.digest == newest]
    short, reasons, warnings = newest[7:19], [], []
    evidence: dict[str, Any] = {"image_digest": newest}
    older = {run.digest for run in runs} - {newest}
    if older:
        warnings.append(f"The tag was pushed more than once ({len(older) + 1} builds have runs on disk); only runs of "
                        f"the newest, {short}, count.")

    def ran(role: str) -> list[Run]:
        return [run for run in here if run.role == role and not run.void]

    references, starters = ran("reference"), ran("starter")
    passed = [run for run in references if run.exit_code == 0]
    failed = [run for run in references if run.exit_code != 0]
    if not references:
        reasons.append(f"No reference run of exactly this build ({short}) is on disk.")
    elif not passed:
        reasons.append(f"The reference fails on this build ({short}): {references[-1].path}.")
    else:
        evidence["reference_run"] = str(passed[-1].path)
        if failed:
            warnings.append(f"{len(failed)} of {len(references)} reference runs of this build failed, for example "
                            f"{failed[0].path}.")

    baseline = declared_baseline(entry, split_image(image)[1])
    if not starters:
        reasons.append(f"No starter run of exactly this build ({short}) is on disk.")
        return reasons, warnings, evidence
    green = [run for run in starters if run.exit_code == 0]
    if green:
        reasons.append(f"The untouched starter passes this build ({short}): {green[0].path}.")
        return reasons, warnings, evidence
    evidence["starter_run"] = str(starters[-1].path)
    if baseline is None:
        warnings.append("No baseline is declared for this image, so the starter run is only known to fail, not to "
                        "fail as declared.")
    else:
        off = [(run, run.passed_ids ^ baseline) for run in starters if run.passed_ids != baseline]
        if off:
            run, ids = off[0]
            reasons.append(f"The starter run {run.path} does not match the declared baseline; the difference is in "
                           f"{', '.join(sorted(ids))}.")
    return reasons, warnings, evidence


def check(image: str, *, registry: Path = REGISTRY, runs_root: Path = RUNS_ROOT,
          pilot: str | None = None) -> dict[str, Any]:
    """The preflight record of one image; ``ok`` says whether its round may start."""
    record: dict[str, Any] = {"schema": SCHEMA, "image": image, "scenario": None, "gate": None, "image_digest": None,
                              "reasons": [], "warnings": [], "pilot": None, "ok": False}
    if pilot is not None:
        if not pilot.strip():
            raise ValueError("--pilot needs a reason: say why this round runs on an image that is not ready")
        record["pilot"] = " ".join(pilot.split())
    reasons, warnings = record["reasons"], record["warnings"]
    repository, tag = split_image(image)
    entries = (read_json(registry) or {}).get("scenarios") or []
    entry = next((e for e in entries if e.get("image") == repository), None)
    if not entries:
        reasons.append(f"{registry} holds no registry, so nothing is known about this image.")
    elif entry is None:
        reasons.append(f"The registry has no scenario with the image name {repository!r}.")
    else:
        record["scenario"] = entry["name"]
        named = entry.get("persona_images") or []
        if tag not in named:
            reasons.append(f"The registry names {', '.join(named) or 'no image'} for {entry['name']}, not "
                           f"{tag or 'an untagged image'}.")
        items = scenario_gate.judge(entry)
        record["gate"] = {"commit": entry.get("commit"), "items": {item.key: item.status for item in items}}
        for item in items:
            text = f"Gate item ({item.key}) {item.title} is {item.status}: {item.evidence}."
            if item.status in BLOCKING.get(item.key, ()):
                reasons.append(text)
            elif item.status != scenario_gate.PASS:
                warnings.append(text)
        more, notes, evidence = control_runs(entry, image, runs_root)
        reasons += more
        warnings += notes
        record.update(evidence)
    record["ok"] = not reasons or record["pilot"] is not None
    return record


def render(record: dict[str, Any]) -> str:
    lines = [f"warning: {text}" for text in record["warnings"]]
    lines += [f"{'overridden' if record['ok'] else 'refused'}: {text}" for text in record["reasons"]]
    if record["pilot"]:
        lines.append(f"PILOT, not a result: {record['pilot']}")
    lines.append(f"preflight: {record['image']} " + ("may start" if record["ok"] else "may NOT start")
                 + f" ({len(record['reasons'])} reasons against, {len(record['warnings'])} warnings)")
    return "\n".join(lines)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """The options shared with ``session.py start``."""
    parser.add_argument("--pilot", metavar="REASON", default=None,
                        help="run although the preflight refuses; the reason goes into every record of the round")
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--lab-runs", type=Path, default=RUNS_ROOT, help="where the reference and starter runs are")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", required=True, metavar="NAME:TAG")
    parser.add_argument("--json", action="store_true", help="print the record instead of sentences")
    add_arguments(parser)
    args = parser.parse_args()
    try:
        record = check(args.image, registry=args.registry, runs_root=args.lab_runs, pilot=args.pilot)
    except ValueError as exc:
        print(f"preflight: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(record, indent=2) if args.json else render(record))
    return 0 if record["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
