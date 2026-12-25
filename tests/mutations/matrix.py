"""The mutant matrix behind run_mutations.sh: firmware trees, run commands, verdicts."""

from __future__ import annotations

import hashlib
import io
import json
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
    kind: str  # suite, run, build or survives
    checks: list[str]
    environment: dict[str, str] = field(default_factory=dict)

    @property
    def tree(self) -> str:
        return self.name.partition("@")[0]


def read_expected(path: Path) -> list[Row]:
    """`name: kind:check_id[,check_id] [KEY=value ...]`; see the head of EXPECTED."""
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, _, rest = line.partition(":")
        spec, *settings = rest.split()
        kind, _, checks = spec.partition(":")
        if kind not in ("suite", "run", "build", "survives"):
            raise SystemExit(f"EXPECTED: unknown kind {kind!r} in row {name}")
        wanted = [check for check in checks.split(",") if check]
        if bool(wanted) == (kind in ("survives", "build")):
            raise SystemExit(f"EXPECTED: row {name} needs check ids exactly when a check kills it")
        rows.append(Row(name.strip(), kind, wanted, dict(item.split("=", 1) for item in settings)))
    if len({row.name for row in rows}) != len(rows):
        raise SystemExit("EXPECTED: a row name appears twice")
    return rows


def write_tree(root: Path, name: str, target: Path) -> Path:
    """The firmware tree of one row: a full tree in tests/attacks or redteam, or a
    patch on the reference.  Raises when the tree would not be the row's own."""
    for source in (root / "tests/attacks" / name, root / "redteam" / name):
        if source.is_dir():
            shutil.copytree(source, target)
            break
    else:
        patch = root / "tests/mutations" / f"{name}.patch"
        if not patch.is_file():
            raise SystemExit(f"{name}: no tree and no patch of this name")
        shutil.copytree(root / "reference/firmware", target)
        subprocess.run(
            ["patch", "-p1", "-s", "-d", str(target), "-i", str(patch)], check=True
        )
    missing = [item for item in TREE_FILES if not (target / item).is_file()]
    if missing:
        raise SystemExit(f"{name}: {target} lacks {', '.join(missing)}")
    code = (target / "ghost_protocol.c").read_bytes()
    for other in ("firmware", "reference/firmware"):
        if code == (root / other / "ghost_protocol.c").read_bytes():
            raise SystemExit(f"{name}: the tree is a copy of {other}")
    return target


def prepare(root: Path, trees: Path, image: str, runs: Path) -> int:
    for row in read_expected(root / "tests/mutations/EXPECTED"):
        target = trees / row.name
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        write_tree(root, row.tree, target)
        environment = " ".join(f"--env {k}={v}" for k, v in (DEFAULTS | row.environment).items())
        print(
            f"lab run --image {image} --firmware {target} --cpu 2 --mem 4Gi {environment} "
            f"--collect /workspace/output --id {image.rpartition(':')[2]}-mut-"
            f"{row.name.replace('@', '-')} --out {runs}/mut-{row.name}"
        )
    return 0


# --- lab batch ---

PACK_LIMIT = 700_000  # bytes of the compressed pack that `lab batch` uploads
CONTROLS = {  # label: (tree, environment); they are judged by eye, not by EXPECTED
    "reference@s0": ("reference", {}),
    "reference@s1": ("reference", {"SECTOR_INDEX": "1"}),
    "starter@twin": ("starter", {"GHOSTTAG_TWIN_AFTER_SUITE_FAIL": "1"}),
    # The write count (docs/INSTRUCTOR.md, "Open"): passes, and fails the energy check.
    "reference@count": ("reference", {"COUNT_JOURNAL_WRITES": "1"}),
    "uncounted_writes@count": ("uncounted_writes", {"COUNT_JOURNAL_WRITES": "1"}),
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


def pack(root: Path, target: Path, only: list[str]) -> int:
    """Write base/, overlay/<tree>/ and ROWS.tsv for `lab batch --rows ROWS.tsv --pack DIR`."""
    if target.exists() and any(target.iterdir()):
        raise SystemExit(f"{target} is not empty")
    rows = [(row.name, row.tree, row.environment) for row in read_expected(root / "tests/mutations/EXPECTED")]
    rows = [(name, tree, env) for name, (tree, env) in CONTROLS.items()] + rows
    unknown = set(only) - {name for name, _, _ in rows}
    if unknown:
        raise SystemExit(f"no such row: {', '.join(sorted(unknown))}")
    rows = [row for row in rows if not only or row[0] in only]
    base = target / "base"
    shutil.copytree(root / "reference/firmware", base)
    lines = ["# label\ttree\tenvironment"]
    with tempfile.TemporaryDirectory() as tmp:
        for name, tree, environment in rows:
            source = "base=base"
            if tree != "reference":
                source += f" overlay=overlay/{tree}"
                if not (target / "overlay" / tree).exists():
                    full = root / "firmware" if tree == "starter" else write_tree(root, tree, Path(tmp) / tree)
                    write_overlay(base, full, target / "overlay" / tree)
            settings = " ".join(f"{key}={value}" for key, value in (DEFAULTS | environment).items())
            lines.append(f"{name}\t{source}\t{settings}")
    (target / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with io.BytesIO() as buffer:
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            archive.add(target, arcname=".")
        size = buffer.tell()
    if size > PACK_LIMIT:
        raise SystemExit(f"the pack has {size} bytes, more than {PACK_LIMIT}: name fewer rows")
    print(f"{len(rows)} rows, {size} bytes compressed, in {target}")
    return 0


def read_batch(runs: Path) -> dict[str, tuple[str, Path]] | None:
    """{label: (verdict, row directory)} of a `lab batch --out` directory, None for single runs.

    The client writes table.tsv at the top; the rows are in output/batch/<label>/, or in
    p1/output/batch/<label>/, p2/... after --parallel."""
    if not (runs / "table.tsv").is_file():
        return None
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
    if row.kind == "survives":
        return ("MATCH SURVIVED" if not failed else "MISMATCH"), shown
    # A mutant whose host suite passes must be killed by a run check of its own.
    missing = [check for check in row.checks if check not in failed]
    if missing:
        return "MISMATCH", f"{shown}, expected {','.join(missing)}"
    if row.kind == "run" and not run_checks:
        return "MISMATCH", f"{shown}: no run check failed"
    return "MATCH KILLED", shown


def compare(root: Path, runs: Path) -> int:
    rows = read_expected(root / "tests/mutations/EXPECTED")
    batch = read_batch(runs)
    counts: dict[str, int] = {}
    for row in rows:
        with tempfile.TemporaryDirectory() as tmp:
            source = (write_tree(root, row.tree, Path(tmp) / "tree") / "ghost_protocol.c").read_bytes()
        if batch is None:
            verdict, detail = judge(row, runs / f"mut-{row.name}", source)
        elif row.name not in batch:
            verdict, detail = "MISSING", "the row is not in table.tsv"
        else:
            said, directory = batch[row.name]
            verdict, detail = judge(row, directory, source)
            if said not in ("pass", "fail") and verdict != "INVALID":
                verdict, detail = "MISSING", f"table.tsv says {said}"
        counts[verdict] = counts.get(verdict, 0) + 1
        print(f"MUTATION {row.name} expected={row.kind}:{','.join(row.checks)} {verdict}: {detail}")
    for name in sorted(set(batch or {}) & set(CONTROLS)):
        print(f"CONTROL {name} verdict={batch[name][0]}")
    print("MUTATIONS", len(rows), *(f"{name.replace(' ', '_')}={n}" for name, n in sorted(counts.items())))
    return 0 if set(counts) <= {"MATCH KILLED", "MATCH SURVIVED"} else 1


def main(arguments: list[str]) -> int:
    if arguments[0] == "prepare":
        return prepare(Path(arguments[1]), Path(arguments[2]), arguments[3], Path(arguments[4]))
    if arguments[0] == "pack":
        return pack(Path(arguments[1]), Path(arguments[2]), arguments[3:])
    return compare(Path(arguments[1]), Path(arguments[2]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
