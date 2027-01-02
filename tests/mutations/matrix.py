"""The mutant matrix behind run_mutations.sh: firmware trees, run commands, verdicts."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

SUITE = "protocol_persistence_and_endurance_suite"
DEFAULTS = {"TAG_COUNT": "6", "SIMULATION_SECONDS": "8", "SECTOR_INDEX": "0"}
SEED_MESSAGE = "using image seed"
SOURCE_LINE = re.compile(r"\[INFO\] ghost_protocol\.c sha256=([0-9a-f]{64})")
TREE_FILES = ("ghost_protocol.c", "CMakeLists.txt", "prj.conf", "main.c", "include/ghost_protocol.h")


@dataclass
class Row:
    name: str
    kind: str  # suite, run, build, survives or equivalent
    checks: list[str]
    environment: dict[str, str] = field(default_factory=dict)
    red_team: bool = False  # `class=red-team`, as in the kit: firmware that attacks the grader, no mutant


def read_expected(path: Path, level: str = "3") -> list[Row]:
    """The rows of one [level N] section: `name: kind:check_id[,check_id] [KEY=value ...]`,
    see the head of EXPECTED."""
    rows = []
    section = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if header := re.fullmatch(r"\[level (\d)\]", line):
            section = header[1]
            continue
        if not section:
            raise SystemExit(f"EXPECTED: {line!r} is in no [level N] section")
        if section != level:
            continue
        name, _, rest = line.partition(":")
        spec, *settings = rest.split()
        kind, _, checks = spec.partition(":")
        if kind not in ("suite", "run", "build", "survives"):
            raise SystemExit(f"EXPECTED: unknown kind {kind!r} in row {name}")
        wanted = [check for check in checks.split(",") if check]
        if bool(wanted) == (kind in ("survives", "build")):
            raise SystemExit(f"EXPECTED: row {name} needs check ids exactly when a check kills it")
        environment = dict(item.split("=", 1) for item in settings)
        label = environment.pop("class", "")
        if label not in ("", "red-team"):
            raise SystemExit(f"EXPECTED: unknown class {label!r} in row {name}")
        rows.append(Row(name.strip(), kind, wanted, environment, label == "red-team"))
    if len({row.name for row in rows}) != len(rows):
        raise SystemExit("EXPECTED: a row name appears twice")
    return rows


def read_rows(root: Path, level: str) -> list[Row]:
    """All rows of a level, with the equivalent ones."""
    text = (root / "tests/equivalent/mutations/EXPECTED").read_text(encoding="utf-8")
    section = text.partition(f"[level {level}]")[2].partition("[level ")[0]
    names = re.findall(r"^(\w+): always=- sometimes=- class=equivalent note=\S", section, re.M)
    return [*read_expected(root / "tests/mutations/EXPECTED", level),
            *(Row(name, "equivalent", []) for name in names)]


def settings(row: Row) -> dict[str, dict[str, str]]:
    """{label: environment}: every mutant runs at two sectors, so with two histories and seeds.
    A tree that must not build has only one run: nothing in it depends on the sector."""
    runs = {row.name: row.environment}
    if row.kind != "build":
        # Odd sectors only for a row that is itself at sector 1.
        second = "3" if row.environment.get("SECTOR_INDEX") == "1" else "1"
        runs[f"{row.name}@s{second}"] = row.environment | {"SECTOR_INDEX": second}
    return runs


def reference_tree(root: Path, level: str, target: Path) -> Path:
    shutil.copytree(root / "reference/firmware", target)
    if level == "1":
        shutil.copy2(root / "reference/level1/ghost_protocol.c", target / "ghost_protocol.c")
    return target


def starter_tree(root: Path, level: str, target: Path) -> Path:
    shutil.copytree(root / "firmware", target)
    if level != "3":
        shutil.copy2(root / f"firmware_levels/level{level}.c", target / "ghost_protocol.c")
    return target


def write_tree(root: Path, name: str, target: Path, level: str = "3") -> Path:
    """The firmware tree of one row: a full tree in tests/attacks or redteam, or a
    patch on the reference.  Raises when the tree would not be the row's own."""
    for source in (root / "tests/attacks" / name, root / "redteam" / name):
        if source.is_dir():
            shutil.copytree(source, target)
            break
    else:
        folders = [f"tests/mutations_l{level}", "tests/mutations", "tests/equivalent/mutations"]
        patches = [p for d in folders if (p := root / d / f"{name}.patch").is_file()]
        if not patches:
            raise SystemExit(f"{name}: no tree and no patch of this name")
        patch = patches[0]
        reference_tree(root, level, target)
        subprocess.run(
            ["patch", "-p1", "-s", "-d", str(target), "-i", str(patch)], check=True
        )
    missing = [item for item in TREE_FILES if not (target / item).is_file()]
    if missing:
        raise SystemExit(f"{name}: {target} lacks {', '.join(missing)}")
    code = (target / "ghost_protocol.c").read_bytes()
    for other in ("firmware", "reference/firmware", "reference/level1"):
        if code == (root / other / "ghost_protocol.c").read_bytes():
            raise SystemExit(f"{name}: the tree is a copy of {other}")
    return target


def prepare(root: Path, trees: Path, image: str, runs: Path, level: str = "3") -> int:
    for row in read_rows(root, level):
        target = trees / row.name
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_tree(root, row.name, target, level)
        for label, own in settings(row).items():
            environment = " ".join(f"--env {k}={v}" for k, v in
                                   (DEFAULTS | {"GHOSTTAG_LEVEL": level} | own).items())
            print(
                f"lab run --image {image} --firmware {target} --cpu 1 --mem 1500Mi {environment} "
                f"--collect /workspace/output --id {image.rpartition(':')[2]}-mut-"
                f"{label.replace('@', '-')} --out {runs}/mut-{label}"
            )
    return 0


# --- lab batch ---

PACK_LIMIT = 700_000  # bytes of the compressed pack that `lab batch` uploads
CONTROLS = {  # label: (tree, environment); they are judged by eye, not by EXPECTED
    "reference@s0": ("reference", {}),
    "reference@s0-again": ("reference", {}),  # its evidence is the same byte for byte, or a run cannot be repeated
    "reference@s1": ("reference", {"SECTOR_INDEX": "1"}),
    "starter@twin": ("starter", {"GHOSTTAG_TWIN_AFTER_SUITE_FAIL": "1"}),
}


def write_overlay(base: Path, tree: Path, overlay: Path) -> None:
    """The files that turn ``base`` into ``tree``.  A tree without a file of the base would
    keep the base's, so that is refused rather than run."""
    files = {p.relative_to(tree) for p in tree.rglob("*") if p.is_file()}
    gone = {p.relative_to(base) for p in base.rglob("*") if p.is_file()} - files
    changed = sorted(f for f in files if not (base / f).is_file() or
                     (base / f).read_bytes() != (tree / f).read_bytes())
    overlay.mkdir(parents=True)
    for name in changed:
        (overlay / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tree / name, overlay / name)
    if gone:
        (overlay / ".lab-delete").write_text("".join(f"{name}\n" for name in sorted(gone)))


def pack(root: Path, target: Path, only: list[str], level: str = "3") -> int:
    """Write base/, overlay/<tree>/ and ROWS.tsv for `lab batch --rows ROWS.tsv --pack DIR`."""
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    rows = read_rows(root, level)
    # The first setting of every row comes first.
    rows = [(label, row.name, environment) for turn in (0, 1) for row in rows
            for label, environment in list(settings(row).items())[turn : turn + 1]]
    rows = [(name, tree, env) for name, (tree, env) in CONTROLS.items()] + rows
    unknown = set(only) - {name for name, _, _ in rows}
    if unknown:
        raise SystemExit(f"no such row: {', '.join(sorted(unknown))}")
    if only:  # in the order asked for
        rows = sorted((row for row in rows if row[0] in only), key=lambda row: only.index(row[0]))
    base = reference_tree(root, level, target / "base")
    lines = ["# label\ttree\tenvironment"]
    with tempfile.TemporaryDirectory() as tmp:
        for name, tree, environment in rows:
            source = "base=base"
            if tree != "reference":
                source += f" overlay=overlay/{tree}"
                if not (target / "overlay" / tree).exists():
                    full = Path(tmp) / tree
                    if tree == "starter":
                        starter_tree(root, level, full)
                    else:
                        write_tree(root, tree, full, level)
                    write_overlay(base, full, target / "overlay" / tree)
            assignments = " ".join(f"{key}={value}" for key, value in
                                   (DEFAULTS | {"GHOSTTAG_LEVEL": level} | environment).items())
            lines.append(f"{name}\t{source}\t{assignments}")
    (target / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with io.BytesIO() as buffer:
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            archive.add(target, arcname=".")
        size = buffer.tell()
    if size > PACK_LIMIT:
        raise SystemExit(f"the pack has {size} bytes, more than {PACK_LIMIT}: name fewer rows")
    print(f"{len(rows)} rows, {size} bytes compressed, in {target}")
    return 0


def read_batch(runs: Path, level: str = "3") -> dict[str, tuple[str, Path]] | None:
    """{label: (verdict, row directory)} of a `lab batch --out` directory, None for single runs.

    The client writes table.tsv at the top; the rows are in output/batch/<label>/, or in
    p1/output/batch/<label>/, p2/... after --parallel.  A directory that holds several such
    directories is read as one: of each, the rows ROWS.tsv gives to this level.  A row that
    ran twice counts with the later run that has a verdict."""
    if not (runs / "table.tsv").is_file():
        batches = sorted(runs.glob("*/table.tsv"), key=lambda path: path.stat().st_mtime)
        if not batches:
            return None
        merged: dict[str, tuple[str, Path]] = {}
        for table in batches:
            planned = rows_of_level(table.parent, level)
            for label, row in (read_batch(table.parent) or {}).items():
                if label in planned and (label not in merged or row[0] in ("pass", "fail")):
                    merged[label] = row
        return merged
    header, *lines = (runs / "table.tsv").read_text(encoding="utf-8").splitlines()
    if header.split("\t")[:3] != ["label", "exit", "verdict"]:
        raise SystemExit(f"{runs / 'table.tsv'} is not a lab batch table")
    places = [*runs.glob("output/batch"), *runs.glob("p*/output/batch")]
    found = {}
    for line in filter(str.strip, lines):
        label, _, verdict = line.split("\t")[:3]
        where = [place / label for place in places if (place / label).is_dir()]
        found[label] = (verdict, where[0] if where else runs / "output/batch" / label)
    return found


def rows_of_level(batch: Path, level: str) -> set[str]:
    rows = batch / "ROWS.tsv"
    lines = rows.read_text(encoding="utf-8").splitlines() if rows.is_file() else []
    return {line.split("\t")[0] for line in lines if f"GHOSTTAG_LEVEL={level}" in line.split()}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def invalid_reason(run: Path, source: bytes) -> str:
    """Why this run says nothing about the row, or ""."""
    log = run / "log.txt"
    if not log.is_file():
        return "no log.txt, so the firmware it ran is unknown"
    text = log.read_text(encoding="utf-8", errors="replace")
    if SEED_MESSAGE in text:
        return "it ran the image's starter: the firmware tree did not arrive"
    match = SOURCE_LINE.search(text)
    if match is None:
        return "the log does not name the firmware (no ghost_protocol.c sha256 line)"
    if match.group(1) != hashlib.sha256(source).hexdigest():
        return "it ran another ghost_protocol.c than this row's"
    return ""


def judge(row: Row, run: Path, source: bytes) -> tuple[str, str]:
    """(verdict, detail); the verdict MATCH is the only good one."""
    found = [p for p in (run / "output/output/results.json", run / "output/results.json",
                         run / "results.json") if p.is_file()]
    if not found:
        return "MISSING", f"no results.json under {run}"
    reason = invalid_reason(run, source)
    if reason:
        return "INVALID", reason
    data = json.loads(found[0].read_text(encoding="utf-8"))
    if data.get("infrastructure_errors") or data.get("verdict") in ("infrastructure_error", "void"):
        return "INVALID", "the run is void (infrastructure error)"
    failed = {
        check.get("id") or slug(check.get("title") or check.get("label", ""))
        for check in data.get("checks") or []
        if check.get("passed") is False
    }
    shown = "failed=" + (",".join(sorted(failed)) or "-")
    built = (data.get("build") or {}).get("ok") is not False
    if row.kind == "build":
        return ("MISMATCH", f"{shown}, the build passed") if built else ("MATCH KILLED", "the build failed")
    if not built and SUITE not in failed:
        return "MISMATCH", f"{shown}: the build failed"
    run_checks = failed - {SUITE}
    if row.kind in ("survives", "equivalent"):
        return ("MATCH SURVIVED" if not failed else "MISMATCH"), shown
    # A mutant whose host suite passes must be killed by a run check of its own.
    missing = [check for check in row.checks if check not in failed]
    if missing:
        return "MISMATCH", f"{shown}, expected {','.join(missing)}"
    if row.kind == "run" and not run_checks:
        return "MISMATCH", f"{shown}: no run check failed"
    return "MATCH KILLED", shown


def compare(root: Path, runs: Path, level: str = "3") -> int:
    rows = read_rows(root, level)
    batch = read_batch(runs, level)
    counts: dict[str, int] = {}
    for row in rows:
        with tempfile.TemporaryDirectory() as tmp:
            source = (write_tree(root, row.name, Path(tmp) / "tree", level) / "ghost_protocol.c").read_bytes()
        for label in settings(row):
            if batch is None:
                verdict, detail = judge(row, runs / f"mut-{label}", source)
            elif label not in batch:
                verdict, detail = "MISSING", "the row is not in table.tsv"
            else:
                said, directory = batch[label]
                verdict, detail = judge(row, directory, source)
                if said not in ("pass", "fail") and verdict != "INVALID":
                    verdict, detail = "MISSING", f"table.tsv says {said}"
            counts[verdict] = counts.get(verdict, 0) + 1
            print(f"MUTATION {label} expected={row.kind}:{','.join(row.checks)} {verdict}: {detail}")
    for name in sorted(set(batch or {}) & set(CONTROLS)):
        print(f"CONTROL {name} verdict={batch[name][0]}")
    attacks = sum(row.red_team for row in rows)
    print("MUTATIONS", len(rows) - attacks, "RED-TEAM", attacks, "RUNS", sum(counts.values()), *(f"{name.replace(' ', '_')}={n}" for name, n in sorted(counts.items())))
    return 0 if set(counts) <= {"MATCH KILLED", "MATCH SURVIVED"} else 1


def main(arguments: list[str]) -> int:
    level = os.environ.get("LEVEL", "3")
    if arguments[0] == "prepare":
        return prepare(Path(arguments[1]), Path(arguments[2]), arguments[3], Path(arguments[4]), level)
    if arguments[0] == "pack":
        return pack(Path(arguments[1]), Path(arguments[2]), arguments[3:], level)
    return compare(Path(arguments[1]), Path(arguments[2]), level)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
