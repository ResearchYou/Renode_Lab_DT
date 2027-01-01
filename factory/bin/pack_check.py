#!/usr/bin/env python3
"""Is a `lab batch` pack the tree its commit and rows say it is?

    pack-check --worktree WT --commit REV --level N --pack DIR --rows FILE [--rows FILE ...] \\
               --generate 'COMMAND with {out} and {level}' [--given GLOB ...] [--image NAME:TAG] \\
               [--expected FILE ...] [--no-controls] [--json]
    pack-check --all [--scenario NAME] [--level N] [--file YAML]

The commit is unpacked with `git archive` into scratch below $TMPDIR (the worktree is never
touched).  The scenario's pack command runs in that copy with `{out}` a fresh path in scratch
and `{level}` the level, and PYTHONPATH pointing at the hub's factory/kit.  Every label a rows
file flies is materialized from the shipped pack and from the regenerated pack (base + overlay
+ .lab-delete, or a whole tree), and every file is compared byte for byte (symlinks by target).
With --expected (repeatable) the level's rows of all EXPECTED files count together against
the flown labels and settings.  The rows files must hold a reference pair (reference@X and
reference@X-again, same tree and environment) and a starter row; --no-controls skips that for
a supplementary pack.  --image accepts the build record's commit, or another commit when no
path that differs between it and the build record's commit goes into the image (the rule of
gate item (k), through lab_runs).  --all runs every level of factory/results/pack-commands.yaml
and prints one line per level.

Exit status: 0 every label equal, (with --expected) no missing, unknown or settings mismatch,
the controls present (unless --no-controls) and the image record passes; 1 a difference or a
mismatch; 2 wrong usage or a generator that failed or wrote no rows file.
"""

from __future__ import annotations

import argparse
import collections
import difflib
import filecmp
import fnmatch
import functools
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, NamedTuple

try:
    import yaml
except ImportError:  # the host python has no yaml; the persona venv does
    VENV_PYTHON = Path.home() / "lab-sessions/venv/bin/python"
    if VENV_PYTHON.exists() and Path(sys.executable) != VENV_PYTHON and Path(sys.argv[0]).is_file():
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])
    raise

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import lab_runs  # noqa: E402
import scenario_registry  # noqa: E402
from labkit import matrix  # noqa: E402

LOCAL_KIT = BIN.parent / "kit"
HUB_KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
DEFAULT_YAML = BIN.parent / "results" / "pack-commands.yaml"
SKIP_ANYWHERE = matrix.SKIP_ANYWHERE
SKIP_TOP = matrix.SKIP_TOP
DELETE_LIST = matrix.DELETE_LIST
CONTROLS = (matrix.REFERENCE, matrix.STARTER)
SETTING_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(\S+)")


class Row(NamedTuple):
    label: str
    base_label: str
    base: str
    overlays: tuple[str, ...]
    env: str


class PackSpec(NamedTuple):
    name: str
    pack: Path
    rows: list[Path]
    worktree: Path
    commit: str
    generate: str
    given: tuple[str, ...]
    image: str | None
    replaces: frozenset[str]


def parse_tree(spec: str) -> tuple[str, tuple[str, ...]]:
    spec = spec.strip()
    if "base=" not in spec and "overlay=" not in spec:
        if not spec or spec.startswith("/") or ".." in Path(spec).parts:
            raise ValueError(f"bad tree {spec!r}")
        return spec, ()
    base, overlays = "", []
    for item in spec.split():
        key, sep, value = item.partition("=")
        if key == "base" and value and not base:
            base = value
        elif key == "overlay" and value:
            overlays.append(value)
        else:
            raise ValueError(f"tree must be DIR or `base=DIR overlay=DIR`, got {spec!r}")
    if not base:
        raise ValueError(f"tree has an overlay and no base: {spec!r}")
    for rel in (base, *overlays):
        if rel.startswith("/") or ".." in Path(rel).parts:
            raise ValueError(f"tree path must be relative and inside the pack: {rel!r}")
    return base, tuple(overlays)


def read_rows(path: Path) -> list[Row]:
    rows = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = raw.split("\t")
        label = fields[0].strip()
        if len(fields) < 2 or not label:
            raise ValueError(f"{path}: need label<TAB>tree[<TAB>environment]")
        base, overlays = parse_tree(fields[1])
        rows.append(Row(label, label.partition("@")[0], base, overlays, fields[2] if len(fields) > 2 else ""))
    return rows


@functools.lru_cache(maxsize=None)
def files_of_tree(root: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for folder, folders, names in os.walk(root):
        here = Path(folder)
        rel_dir = here.relative_to(root)
        folders[:] = [d for d in folders
                      if d not in SKIP_ANYWHERE and not (rel_dir == Path(".") and d in SKIP_TOP)]
        for name in names:
            path = here / name
            if name in SKIP_ANYWHERE or name == DELETE_LIST:
                continue
            out[(rel_dir / name).as_posix()] = path
        for name in list(folders):
            path = here / name
            if path.is_symlink():
                folders.remove(name)
                if name not in SKIP_ANYWHERE:
                    out[(rel_dir / name).as_posix()] = path
    return out


def materialize(pack: Path, base: str, overlays: tuple[str, ...]) -> dict[str, Path]:
    root = pack / base
    if not root.is_dir():
        raise ValueError(f"no tree {base!r} in {pack}")
    files = dict(files_of_tree(root))
    for rel in overlays:
        overlay = pack / rel
        if not overlay.is_dir():
            raise ValueError(f"no overlay {rel!r} in {pack}")
        doomed = overlay / DELETE_LIST
        if doomed.is_file():
            for line in doomed.read_text(encoding="utf-8").splitlines():
                name = line.strip().rstrip("/")
                if not name:
                    continue
                prefix = name + "/"
                for key in [k for k in files if k == name or k.startswith(prefix)]:
                    del files[key]
        files.update(files_of_tree(overlay))
    return files


@functools.lru_cache(maxsize=None)
def tree_fingerprint(pack: Path, base: str, overlays: tuple[str, ...]) -> str:
    """Content identity of one row tree in its pack, for comparing trees between packs."""
    files = materialize(pack, base, overlays)
    digest = hashlib.sha256()
    for rel in sorted(files):
        path = files[rel]
        digest.update(rel.encode("utf-8") + b"\0")
        if path.is_symlink():
            digest.update(b"L" + os.readlink(path).encode("utf-8") + b"\0")
        else:
            digest.update(b"F")
            with open(path, "rb") as handle:
                for chunk in iter(lambda: handle.read(65536), b""):
                    digest.update(chunk)
            digest.update(b"\0")
    return digest.hexdigest()


def same_file(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return a.is_file() and b.is_file() and filecmp.cmp(a, b, shallow=False)


def text_diff(a: Path, b: Path, rel: str) -> list[str]:
    try:
        da, db = a.read_bytes(), b.read_bytes()
    except OSError:
        return []
    if b"\0" in da[:8000] or b"\0" in db[:8000]:
        return []
    try:
        ta, tb = da.decode("utf-8"), db.decode("utf-8")
    except UnicodeDecodeError:
        return []
    lines = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(),
                                      fromfile=f"pack/{rel}", tofile=f"regenerated/{rel}",
                                      lineterm="", n=3))
    return lines[:10]


def compare_trees(pack: Path, shipped: tuple[str, tuple[str, ...]], out: Path,
                  regenerated: tuple[str, tuple[str, ...]], given_globs: list[str]
                  ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    actual = materialize(pack, *shipped)
    expected = materialize(out, *regenerated)
    diffs: list[dict[str, Any]] = []
    given: list[dict[str, Any]] = []
    for rel in sorted(set(actual) | set(expected)):
        a, b = actual.get(rel), expected.get(rel)
        if any(fnmatch.fnmatchcase(rel, pattern) for pattern in given_globs):
            if a is not None and b is not None and same_file(a, b):
                given.append({"path": rel, "status": "equal"})
            elif a is not None and b is not None:
                given.append({"path": rel, "status": "differs"})
            elif a is not None:
                given.append({"path": rel, "status": "differs", "detail": "present only in pack"})
            else:
                given.append({"path": rel, "status": "differs", "detail": "missing in pack"})
            continue
        if a is None:
            diffs.append({"path": rel, "kind": "missing in pack", "diff": []})
        elif b is None:
            diffs.append({"path": rel, "kind": "extra in pack", "diff": []})
        elif not same_file(a, b):
            diffs.append({"path": rel, "kind": "differs", "diff": text_diff(a, b, rel)})
    return diffs, given


def stale_trees(pack: Path, referenced: set[str]) -> list[str]:
    stale = []
    for entry in sorted(pack.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if entry.name == "overlay":
            for child in sorted(entry.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    rel = f"overlay/{child.name}"
                    if rel not in referenced:
                        stale.append(rel)
        elif entry.name not in referenced:
            stale.append(entry.name)
    return stale


def env_settings(env: str) -> frozenset[tuple[str, str]]:
    pairs = []
    for key, value in SETTING_ASSIGNMENT.findall(env):
        if key == "SECTOR_INDEX" or key == "SEED" or key.endswith("_SEED") \
                or key == "PHASE" or key.endswith(("_PHASE", "_PHASE_MS")):
            pairs.append((key, value.strip("\"'")))
    return frozenset(pairs)


def fmt_settings(settings: frozenset[tuple[str, str]]) -> str:
    return ",".join(f"{k}={v}" for k, v in sorted(settings)) or "-"


def legacy_expected(text: str, level: str) -> matrix.Expected | None:
    """The older GhostTag format `name: kind:checks [KEY=value]` in `[level N]` sections."""
    mutants: dict[str, matrix.Expectation] = {}
    current = ""
    sections: set[str] = set()
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        header = re.fullmatch(r"\[level\s+(\S+)\]", line)
        if header:
            current = header[1]
            sections.add(current)
            continue
        match = re.fullmatch(r"([A-Za-z0-9_][A-Za-z0-9._+-]*):\s*(.*)", line)
        if not match:
            return None
        name, rest = match[1], match[2]
        kind = rest.split(":", 1)[0].split()[0] if ":" in rest else ""
        if kind not in ("run", "suite", "build", "survives"):
            return None
        if current == level:
            if name in mutants:
                return None
            own = re.findall(r"(?:^|\s)([A-Z][A-Z0-9_]*=\S+)", rest)
            refused = "build" if kind == "build" else ""  # never runs, so it has no start to vary: a class of its own
            mutants[name] = matrix.Expectation(frozenset(), frozenset(), refused, " ".join(["with", *own]) if own else "")
    if level not in sections or not mutants:
        return None
    return matrix.Expected(frozenset(), mutants)


def parse_expected_compat(text: str, level: str) -> matrix.Expected:
    has_levels = bool(re.search(r"^[ \t]*\[level\s+\S+\]", text, re.M))
    section = level if has_levels else None
    try:
        return matrix.parse_expected(text, section)
    except matrix.MatrixError as first:
        legacy = legacy_expected(text, level) if has_levels else None
        if legacy is None:
            raise first
        return legacy


def expected_facts(paths: list[Path], level: int, flown: set[str],
                   settings_by_label: dict[str, set[frozenset[tuple[str, str]]]]) -> dict[str, Any]:
    mutants: dict[str, matrix.Expectation] = {}
    host_suite: set[str] = set()
    for path in paths:
        text = path.read_text(encoding="utf-8")
        try:
            part = parse_expected_compat(text, str(level))
        except matrix.MatrixError as exc:
            if "has no [level" in str(exc) and re.search(r"^[ \t]*\[level\s+\S+\]", text, re.M):
                continue
            raise
        for name, want in part.mutants.items():
            if name in mutants:
                raise matrix.MatrixError(f"{path}: second row for {name}")
            mutants[name] = want
        host_suite.update(part.host_suite)
    if not mutants:
        raise matrix.MatrixError(f"EXPECTED names no mutant for level {level}")
    expected = matrix.Expected(frozenset(host_suite), mutants)
    missing, not_applicable = [], []
    for name, want in sorted(expected.mutants.items()):
        if name not in flown:
            (not_applicable if want.declared == "not-applicable" else missing).append(name)
    unknown = sorted(label for label in flown
                     if label not in expected.mutants and label not in CONTROLS)
    classes: dict[str, list[str]] = collections.defaultdict(list)
    own_settings: dict[str, frozenset[tuple[str, str]]] = {}  # the KEY=value the older format gives a row itself
    setting_problems = []
    for label in sorted(flown):
        if label in CONTROLS or label not in expected.mutants:
            continue
        want = expected.mutants[label]
        fixed = scenario_registry.FIXED_SEEDS.match(want.note)
        if re.match(r"with [A-Z][A-Z0-9_]*=", want.note):
            own_settings[label] = env_settings(want.note[len("with "):])
        if fixed is None:
            flown_at = {pair for one in settings_by_label.get(label, set()) for pair in one}
            if not flown_at and "graded as a participant is" in want.note:
                continue  # the platform's own way: no variable at all, the image draws the seed
            classes[want.declared or ""].append(label)
            continue
        # Contract rule 8: such a row flies at the seeds its note names, whatever its class flies at. A pack may hold
        # a part of them (QuakeNet makes one pack a seed); that both are judged is the gate's to say.
        named = set(re.findall(r"\d+", fixed[1]))
        seeds = {value for one in settings_by_label.get(label, set()) for key, value in one if key.endswith("SEED")}
        if not seeds or seeds - named:
            setting_problems.append({"label": label, "flown": ",".join(sorted(seeds)) or "-",
                                     "common": "seeds " + ",".join(sorted(named)), "class": want.declared})
    for declared, labels in sorted(classes.items()):
        by_label = {label: frozenset(pair for one in settings_by_label.get(label, set()) for pair in one)
                    for label in labels}
        counts = collections.Counter(by_label.values())
        if not counts:
            continue
        common = sorted(counts.items(), key=lambda item: (-item[1], -len(item[0]), sorted(item[0])))[0][0]
        for label in labels:
            # More settings than its class is a stricter row (AquaLine flies a repaired one at the seed it failed too).
            # A setting the row's own EXPECTED line names takes the place of its class's.
            own = own_settings.get(label, frozenset())
            wanted = own | {pair for pair in common if pair[0] not in dict(own)}
            if wanted - by_label[label]:
                setting_problems.append({"label": label,
                                         "flown": fmt_settings(by_label[label]),
                                         "common": fmt_settings(wanted),
                                         "class": declared})
    return {"missing": missing, "not_applicable": not_applicable, "unknown": unknown,
            "settings": setting_problems}


def missing_controls(rows: list[Row]) -> list[str]:
    """Control kinds a rows set lacks: the reference pair and a starter row."""
    references: dict[str, list[Row]] = collections.defaultdict(list)
    again: list[tuple[str, Row]] = []
    for row in rows:
        if not row.label.startswith(matrix.REFERENCE + "@"):
            continue
        rest = row.label[len(matrix.REFERENCE) + 1:]
        if rest.endswith("-again") and len(rest) > len("-again"):
            again.append((rest[:-len("-again")], row))
        elif rest and not rest.endswith("-again"):
            references[rest].append(row)
    pair = any(other.base == row.base and other.overlays == row.overlays and other.env == row.env
               for key, row in again for other in references.get(key, []))
    starter = any(row.label == matrix.STARTER or row.label.startswith(matrix.STARTER + "@")
                  for row in rows)
    missing = []
    if not pair:
        missing.append("pair")
    if not starter:
        missing.append("starter")
    return missing


def image_build(image: str, runs_root: Path) -> lab_runs.Build | None:
    builds = [b for b in lab_runs.load_builds(runs_root) if b.image == lab_runs.split_image(image)]
    return max(builds, key=lambda b: b.created, default=None)


def git_text(worktree: Path, rev: str, path: str) -> str:
    try:
        return lab_runs.git(worktree, "show", f"{rev}:{path}")
    except (subprocess.CalledProcessError, OSError):
        return ""


def image_status(worktree: Path, resolved: str, image: str, runs_root: Path) -> tuple[bool, str, str]:
    """(passes, case, output lines) for --image against the newest build record of the tag."""
    build = image_build(image, runs_root)
    if not build or not build.revision:
        case = "built from <no build record>"
        return False, case, f"image built from <no build record>"
    revision = build.revision
    if resolved == revision or (len(revision) >= 7 and resolved.startswith(revision)):
        case = f"built from {revision}"
        return True, case, f"image built from {revision}\nimage {image}: {case}"
    files, built_from, how = lab_runs.built_sources(build, worktree)
    if files is None:
        case = f"built from {revision}; cannot tell what goes into the image: {how}"
        return False, case, f"image built from {revision}\nimage {image}: {case}"
    try:
        changed = lab_runs.differing(files, lab_runs.commit_files(worktree, resolved))
    except (subprocess.CalledProcessError, OSError) as exc:
        case = f"built from {revision}; cannot compare the sources: {exc}"
        return False, case, f"image built from {revision}\nimage {image}: {case}"
    dockerfile = git_text(worktree, resolved, "docker/Dockerfile")
    ignore = git_text(worktree, resolved, ".dockerignore")
    reaching = [name for name in changed if lab_runs.reaches_image(name, dockerfile, ignore)]
    if not reaching:
        case = f"built from {revision}, not {resolved}, but nothing that goes into the image differs"
        return True, case, f"image {image}: {case}"
    case = f"built from {revision}; {len(reaching)} paths that go into the image differ: {', '.join(reaching[:3])}"
    return False, case, f"image {image}: {case}"


def check_pack(spec: PackSpec, level: int, runs_root: Path) -> dict[str, Any]:
    """One pack against its commit: rows, regenerated trees, differences and image record."""
    out: dict[str, Any] = {"code": 2, "labels": 0, "equal": 0, "differs": 0, "unknown": 0,
                           "image_ok": True, "image_case": "not given", "image_text": "",
                           "resolved": "", "error": "", "rows": [], "shipped": {}, "results": [],
                           "stale": [], "referenced": set()}
    try:
        resolved = lab_runs.git(spec.worktree, "rev-parse", "--verify", f"{spec.commit}^{{commit}}").strip()
    except (subprocess.CalledProcessError, OSError) as exc:
        out["error"] = f"pack-check: cannot resolve {spec.commit} in {spec.worktree}: {exc}"
        return out
    out["resolved"] = resolved
    if spec.image:
        image_ok, image_case, image_text = image_status(spec.worktree, resolved, spec.image, runs_root)
        out.update(image_ok=image_ok, image_case=image_case, image_text=image_text)
    try:
        all_rows: list[Row] = []
        shipped: dict[tuple[str, str, tuple[str, ...]], Row] = {}
        referenced: set[str] = set()
        for path in spec.rows:
            for row in read_rows(path):
                all_rows.append(row)
                shipped.setdefault((row.base_label, row.base, row.overlays), row)
                referenced.add(row.base)
                referenced.update(row.overlays)
    except (OSError, ValueError) as exc:
        out["error"] = f"pack-check: {exc}"
        return out
    out.update(rows=all_rows, shipped=shipped, referenced=referenced, labels=len(shipped))
    kit = HUB_KIT if HUB_KIT.is_dir() else LOCAL_KIT
    with tempfile.TemporaryDirectory(prefix="pack-check-") as scratch:
        scratch_path = Path(scratch)
        source = scratch_path / "src"
        source.mkdir()
        archived = subprocess.run(["git", "-C", str(spec.worktree), "archive", "--format=tar", resolved],
                                  capture_output=True)
        if archived.returncode:
            out["error"] = archived.stderr.decode(errors="replace")
            return out
        with tarfile.open(fileobj=io.BytesIO(archived.stdout)) as tar:
            tar.extractall(source, filter="data")
        generated = scratch_path / "out"
        env = {**os.environ, "PYTHONPATH": str(kit)}
        command = spec.generate.replace("{level}", str(level)).replace("{out}", shlex.quote(str(generated)))
        done = subprocess.run(command, shell=True, cwd=source, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if done.returncode or not (generated / "ROWS.tsv").is_file():
            lines = done.stdout.splitlines()[-20:]
            out["error"] = "\n".join(lines) if lines else (
                f"pack-check: generator exited {done.returncode} without writing ROWS.tsv")
            return out
        try:
            regenerated = {row.base_label: row for row in read_rows(generated / "ROWS.tsv")}
        except (OSError, ValueError) as exc:
            out["error"] = f"pack-check: {exc}"
            return out
        results: list[dict[str, Any]] = []
        counts = collections.Counter()
        trees_of: collections.Counter[str] = collections.Counter(key[0] for key in shipped)
        for key in sorted(shipped):
            row = shipped[key]
            label = row.base_label
            if trees_of[label] > 1:
                label = f"{label} [{row.base}{''.join(' + ' + o for o in row.overlays)}]"
            if row.base_label not in regenerated:
                results.append({"label": label, "status": "UNKNOWN"})
                counts["unknown"] += 1
                continue
            regen = regenerated[row.base_label]
            try:
                diffs, given = compare_trees(spec.pack, (row.base, row.overlays),
                                             generated, (regen.base, regen.overlays), list(spec.given))
            except (OSError, ValueError) as exc:
                diffs, given = [{"path": ".", "kind": str(exc), "diff": []}], []
            status = "DIFFERS" if diffs else "EQUAL"
            counts[status.lower()] += 1
            results.append({"label": label, "status": status, "diffs": diffs, "given": given})
        stale = stale_trees(spec.pack, referenced) if spec.pack.is_dir() else []
    out.update(equal=counts["equal"], differs=counts["differs"], unknown=counts["unknown"],
               results=results, stale=stale)
    return out


def settings_by_label_of(rows: list[Row]) -> dict[str, set[frozenset[tuple[str, str]]]]:
    settings: dict[str, set[frozenset[tuple[str, str]]]] = collections.defaultdict(set)
    for row in rows:
        settings[row.base_label].add(env_settings(row.env))
    return settings


def run_check(args: argparse.Namespace, runs_root: Path, quiet: bool = False) -> dict[str, Any]:
    def show(text: str = "", err: bool = False) -> None:
        if not quiet:
            print(text, file=sys.stderr if err else sys.stdout)

    result: dict[str, Any] = {"code": 2, "labels": 0, "equal": 0, "differs": 0, "unknown": 0,
                              "expected_missing": 0, "expected_unknown": 0, "expected_settings": 0,
                              "controls_missing": 0, "controls_asked": not args.no_controls,
                              "image_case": "not given", "error": ""}

    def error(code: int, message: str) -> dict[str, Any]:
        if message:
            show(message, err=True)
        result["code"] = code
        result["error"] = message
        return result

    spec = PackSpec("pack", args.pack, list(args.rows), args.worktree, args.commit,
                    args.generate, tuple(args.given or ()), args.image, frozenset())
    check = check_pack(spec, args.level, runs_root)
    result["image_case"] = check["image_case"]
    if check["image_text"] and not args.json:
        for line in check["image_text"].splitlines():
            show(line)
    if check["error"]:
        return error(2, check["error"])
    all_rows, shipped = check["rows"], check["shipped"]
    settings_by_label = settings_by_label_of(all_rows)
    controls_missing = [] if args.no_controls else missing_controls(all_rows)
    result["controls_missing"] = len(controls_missing)
    result["labels"] = check["labels"]
    result["controls_asked"] = not args.no_controls

    expected = None
    if args.expected:
        try:
            expected = expected_facts(args.expected, args.level, {key[0] for key in shipped}, settings_by_label)
        except (matrix.MatrixError, OSError, UnicodeDecodeError) as exc:
            return error(2, f"pack-check: {exc}")

    counts = {"equal": check["equal"], "differs": check["differs"], "unknown": check["unknown"]}
    result.update({"equal": counts["equal"], "differs": counts["differs"], "unknown": counts["unknown"]})
    if expected is not None:
        result.update({"expected_missing": len(expected["missing"]),
                       "expected_unknown": len(expected["unknown"]),
                       "expected_settings": len(expected["settings"])})
    failed = bool(counts["differs"] or counts["unknown"] or controls_missing or not check["image_ok"])
    if expected is not None:
        failed = failed or bool(expected["missing"] or expected["unknown"] or expected["settings"])
    result["code"] = 1 if failed else 0

    if args.json:
        if not quiet:
            print(json.dumps({
                "level": args.level, "commit": check["resolved"], "image": args.image,
                "image_case": result["image_case"],
                "labels": len(shipped), "equal": counts["equal"], "differs": counts["differs"],
                "unknown": counts["unknown"], "results": check["results"], "stale": check["stale"],
                "controls": {"asked": not args.no_controls, "missing": len(controls_missing),
                             "missing_kinds": controls_missing},
                "expected": None if expected is None else {
                    "missing": len(expected["missing"]), "missing_names": expected["missing"],
                    "not_applicable": len(expected["not_applicable"]),
                    "not_applicable_names": expected["not_applicable"],
                    "unknown": len(expected["unknown"]), "unknown_names": expected["unknown"],
                    "settings": len(expected["settings"]), "settings_names": expected["settings"],
                },
            }))
        return result

    for item in check["results"]:
        if item["status"] == "UNKNOWN":
            show(f"UNKNOWN {item['label']}")
        elif item["status"] == "EQUAL":
            show(f"EQUAL {item['label']}")
            for given_item in item["given"]:
                show(f"  given: {given_item['status']} {given_item['path']}")
        else:
            names = ", ".join(entry["path"] for entry in item["diffs"])
            show(f"DIFFERS {item['label']}: {names}")
            for entry in item["diffs"]:
                show(f"  {entry['path']}: {entry['kind']}")
                for line in entry["diff"]:
                    show(f"    {line}")
            for given_item in item["given"]:
                show(f"  given: {given_item['status']} {given_item['path']}")
    for tree in check["stale"]:
        show(f"STALE {tree}")
    if expected is not None:
        for name in expected["missing"]:
            show(f"EXPECTED-MISSING {name}")
        for name in expected["not_applicable"]:
            show(f"EXPECTED-NOT-APPLICABLE {name}")
        for name in expected["unknown"]:
            show(f"EXPECTED-UNKNOWN {name}")
        for item in expected["settings"]:
            show(f"EXPECTED-SETTINGS {item['label']}: flown {item['flown']}; "
                 f"class '{item['class']}' has {item['common']}")
    for kind in controls_missing:
        show(f"CONTROLS-MISSING {kind}")
    e_missing = len(expected["missing"]) if expected is not None else 0
    e_unknown = len(expected["unknown"]) if expected is not None else 0
    e_settings = len(expected["settings"]) if expected is not None else 0
    controls_text = "not asked" if args.no_controls else f"missing {len(controls_missing)}"
    show(f"labels {len(shipped)}: equal {counts['equal']}, differs {counts['differs']}, "
         f"unknown {counts['unknown']}; expected: missing {e_missing}, unknown {e_unknown}, "
         f"settings {e_settings}; controls: {controls_text}")
    return result


def run_level_packs(packs: list[PackSpec], level: int, expected_paths: list[Path],
                    no_controls: bool, runs_root: Path) -> dict[str, Any]:
    """Judge a level over its own pack and all its supplementary packs together."""
    checks = [check_pack(spec, level, runs_root) for spec in packs]
    for spec, check in zip(packs, checks):
        if check["error"]:
            return {"code": 2, "error": check["error"],
                    "image_case": check["image_case"], "image_ok": check["image_ok"]}
    all_rows = [row for check in checks for row in check["rows"]]
    labels: set[tuple[str, str]] = set()
    counts: list[tuple[str, int]] = []
    locations: dict[str, dict[int, set[str]]] = collections.defaultdict(lambda: collections.defaultdict(set))
    for index, (spec, check) in enumerate(zip(packs, checks)):
        own: set[tuple[str, str]] = set()
        for key, row in check["shipped"].items():
            try:
                fingerprint = tree_fingerprint(spec.pack, row.base, row.overlays)
            except (OSError, ValueError):
                fingerprint = f"error:{row.base}:{row.overlays}"
            tree_key = (row.base_label, fingerprint)
            labels.add(tree_key)
            own.add(tree_key)
            locations[row.base_label][index].add(fingerprint)
        counts.append((spec.name, len(own)))
    replaces = frozenset().union(*(spec.replaces for spec in packs))
    conflicts: list[str] = []
    replaced: set[str] = set()
    for label, by_pack in locations.items():
        if len(by_pack) < 2:
            continue
        fingerprints = set().union(*by_pack.values())
        if len(fingerprints) > 1:
            if label in replaces:
                replaced.add(label)
            else:
                conflicts.append(f"label {label} is in two packs with different trees")
    controls_missing = [] if no_controls else missing_controls(all_rows)
    settings_by_label = settings_by_label_of(all_rows)
    expected = None
    if expected_paths:
        try:
            expected = expected_facts(expected_paths, level, {key[0] for key in labels}, settings_by_label)
        except (matrix.MatrixError, OSError, UnicodeDecodeError) as exc:
            return {"code": 2, "error": f"pack-check: {exc}", "image_case": "not given", "image_ok": True}
    image_case = checks[0]["image_case"]
    image_ok = all(check["image_ok"] for check in checks)
    if not image_ok:
        image_case = next(check["image_case"] for check in checks if not check["image_ok"])
    result: dict[str, Any] = {
        "code": 0, "labels": len(labels),
        "equal": sum(check["equal"] for check in checks),
        "differs": sum(check["differs"] for check in checks),
        "unknown": sum(check["unknown"] for check in checks),
        "controls_missing": len(controls_missing), "image_case": image_case, "image_ok": image_ok,
        "expected_missing": 0, "expected_unknown": 0, "expected_settings": 0,
        "packs": counts, "replaced": len(replaced), "conflicts": conflicts,
    }
    if expected is not None:
        result.update({"expected_missing": len(expected["missing"]),
                       "expected_unknown": len(expected["unknown"]),
                       "expected_settings": len(expected["settings"])})
    failed = bool(result["differs"] or result["unknown"] or controls_missing or not image_ok or conflicts)
    if expected is not None:
        failed = failed or bool(expected["missing"] or expected["unknown"] or expected["settings"])
    result["code"] = 1 if failed else 0
    return result


def run_all(args: argparse.Namespace, runs_root: Path) -> int:
    path = Path(str(args.file)).expanduser() if args.file else DEFAULT_YAML
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        print(f"pack-check: {exc}", file=sys.stderr)
        return 2
    scenarios = (document or {}).get("scenarios") if isinstance(document, dict) else None
    if not isinstance(scenarios, dict):
        print(f"pack-check: {path}: no scenarios mapping", file=sys.stderr)
        return 2
    names = [args.scenario] if args.scenario else list(scenarios)
    if args.scenario and args.scenario not in scenarios:
        print(f"pack-check: {args.scenario} is not in {path}", file=sys.stderr)
        return 2
    failed = False

    def rows_of(pack: Path, entries: Any) -> list[Path]:
        rows = []
        for entry in entries or []:
            text = str(entry)
            rows.append(Path(text).expanduser() if text.startswith(("~", "/")) else pack / text)
        return rows

    held = tempfile.TemporaryDirectory(prefix="pack-check-expected-")  # removed when run_all returns

    def expected_of(worktree: Path, entries: Any, rev: str | None = None) -> list[Path]:
        """The EXPECTED files: of the worktree, or of expected_commit when the worktree is already
        ahead of the image of record (a row written for the next image was never flown)."""
        expected = []
        for number, entry in enumerate(entries or []):
            text = str(entry)
            candidate = Path(text).expanduser()
            if not text.startswith(("~", "/")):
                candidate = worktree / text
                if rev:
                    candidate = Path(held.name) / f"{worktree.name}-{number}"
                    candidate.write_text(lab_runs.git(worktree, "show", f"{rev}:{text}"), encoding="utf-8")
            expected.append(candidate)
        return expected

    for name in names:
        spec = scenarios.get(name) or {}
        if not isinstance(spec, dict) or not spec.get("generator") or not spec.get("levels"):
            print(f"{name}: no pack command")
            continue
        worktree = Path(str(spec["worktree"])).expanduser()
        commit = str(spec.get("commit") or "HEAD")
        expected_commit = str(spec["expected_commit"]) if spec.get("expected_commit") else None
        generator = str(spec["generator"])
        levels: list[tuple[str, int, dict[str, Any]]] = []
        for key, level_spec in (spec.get("levels") or {}).items():
            if not isinstance(level_spec, dict):
                continue
            level_number = int(level_spec.get("level", key))
            if args.level is not None and level_number != args.level:
                continue
            levels.append((f"{name} level {level_number}", level_number, level_spec))
        extras_by_level: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
        for extra in spec.get("supplementary") or []:
            if not isinstance(extra, dict):
                continue
            level_number = int(extra.get("level", 1))
            if args.level is not None and level_number != args.level:
                continue
            extras_by_level[level_number].append(extra)
        for title, level_number, level_spec in levels:
            pack = Path(str(level_spec["pack"])).expanduser()
            extras = extras_by_level.get(level_number, [])
            if not extras:
                level_args = argparse.Namespace(
                    worktree=worktree, commit=commit, level=level_number, pack=pack,
                    rows=rows_of(pack, level_spec.get("rows")), generate=generator,
                    given=list(level_spec.get("given") or []), image=level_spec.get("image"),
                    expected=expected_of(worktree, level_spec.get("expected"), expected_commit), json=False,
                    no_controls=bool(level_spec.get("no_controls", False)),
                    all_=False, scenario=None, file=None)
                result = run_check(level_args, runs_root, quiet=True)
                if result["code"] == 2:
                    print(f"{title}: ERROR {result.get('error', '').splitlines()[-1] if result.get('error') else ''}")
                    failed = True
                elif result["code"] == 0:
                    print(f"{title}: OK labels {result['labels']}")
                else:
                    image_case = result["image_case"] if level_spec.get("image") else "not given"
                    print(f"{title}: FAIL differs {result['differs']}, unknown {result['unknown']}, "
                          f"expected missing {result['expected_missing']} unknown {result['expected_unknown']} "
                          f"settings {result['expected_settings']}, controls missing {result['controls_missing']}, "
                          f"image {image_case}")
                    failed = True
                continue
            packs = [PackSpec("pack", pack, rows_of(pack, level_spec.get("rows")), worktree, commit,
                              generator, tuple(level_spec.get("given") or ()), level_spec.get("image"),
                              frozenset(level_spec.get("replaces") or []))]
            for extra in extras:
                extra_pack = Path(str(extra["pack"])).expanduser()
                extra_name = extra.get("name") or "supplementary"
                given = extra.get("given", level_spec.get("given") or [])
                image = extra["image"] if "image" in extra else level_spec.get("image")
                packs.append(PackSpec(
                    str(extra_name), extra_pack, rows_of(extra_pack, extra.get("rows")),
                    worktree, str(extra.get("commit") or commit),
                    str(extra.get("generator") or generator), tuple(given), image,
                    frozenset(extra.get("replaces") or [])))
            result = run_level_packs(packs, level_number,
                                     expected_of(worktree, level_spec.get("expected"), expected_commit),
                                     bool(level_spec.get("no_controls", False)), runs_root)
            parts = [f"{pack_name} {count}" for pack_name, count in result.get("packs", [])]
            if result.get("replaced"):
                parts.append(f"replaced {result['replaced']}")
            breakdown = f" ({', '.join(parts)})"
            if result["code"] == 2:
                print(f"{title}: ERROR {result.get('error', '').splitlines()[-1] if result.get('error') else ''}")
                failed = True
            elif result["code"] == 0:
                print(f"{title}: OK labels {result['labels']}{breakdown}")
            else:
                image_case = result["image_case"] if level_spec.get("image") else "not given"
                line = (f"{title}: FAIL differs {result['differs']}, unknown {result['unknown']}, "
                        f"expected missing {result['expected_missing']} unknown {result['expected_unknown']} "
                        f"settings {result['expected_settings']}, controls missing {result['controls_missing']}, "
                        f"image {image_case}")
                if result.get("conflicts"):
                    line += "; " + "; ".join(result["conflicts"])
                print(line + breakdown)
                failed = True
    return 1 if failed else 0


def main(argv: list[str] | None = None, *, runs_root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--worktree", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--level", type=int)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--rows", action="append", type=Path, default=[])
    parser.add_argument("--generate")
    parser.add_argument("--given", action="append", default=[], metavar="GLOB")
    parser.add_argument("--image")
    parser.add_argument("--expected", action="append", type=Path, default=[], metavar="FILE")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-controls", action="store_true")
    parser.add_argument("--all", action="store_true", dest="all_",
                        help="run every level in the pack-commands yaml")
    parser.add_argument("--scenario", help="with --all: only this scenario")
    parser.add_argument("--file", type=Path, default=DEFAULT_YAML,
                        help="with --all: the yaml file (default factory/results/pack-commands.yaml)")
    args = parser.parse_args(argv)
    root = runs_root or lab_runs.RUNS_ROOT
    if args.all_:
        return run_all(args, root)
    missing = [name for name in ("worktree", "commit", "level", "pack", "generate")
               if getattr(args, name) is None]
    if missing or not args.rows:
        parser.error("the following arguments are required: --worktree, --commit, --level, --pack, --rows, --generate")
    return run_check(args, root)["code"]


if __name__ == "__main__":
    raise SystemExit(main())
