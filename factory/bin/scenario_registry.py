"""Facts about every scenario: its tree at HEAD, the persona summaries, the builds and runs on disk.

Used by ``factory/bin/registry`` (writes registry.json and REGISTRY.md) and
``factory/bin/gate`` (judges the facts). Scenario worktrees are only read: the tree is taken
with ``git archive`` of the resolved HEAD, so uncommitted work of whoever sits in the
worktree is neither seen nor disturbed. `registry-sources.yaml` names two trees per scenario, the
one of record and the candidate; the candidate is judged where there is one.

Where a fact cannot be read the value is ``None`` or the line is counted as unparsed; nothing
is guessed.
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any, NamedTuple, Sequence

FACTORY = Path(__file__).resolve().parents[1]
VENV_PYTHON = Path.home() / "lab-sessions/venv/bin/python"

try:
    import yaml
except ImportError:  # the host python has no yaml; the persona venv does
    if VENV_PYTHON.exists() and Path(sys.executable) != VENV_PYTHON and Path(sys.argv[0]).is_file():
        os.execv(str(VENV_PYTHON), [str(VENV_PYTHON), *sys.argv])
    raise

sys.path.insert(0, str(FACTORY / "personas"))
import lab_runs  # noqa: E402
import pace  # noqa: E402
import round_table  # noqa: E402
from labkit import matrix  # noqa: E402  (lab_runs puts factory/kit on the path)

SCHEMA = "lab.registry/2"
# Only these parts of a scenario tree are unpacked (the root has files nobody should copy).
TREE_PARTS = ("scenario.yaml", "docs", "docker", "firmware", "harness", "redteam", "reference", "tests", "trusted",
              "margins.json", "levels", ".dockerignore")
SOURCE_SUFFIXES = (".py", ".sh")
# Checks that say nothing about a run in Renode: the compiler and the host suites.
HOST_CHECK = re.compile(r"^(build|native-(tests|suite)|.*_suite)$")
CONTROL_ROWS = ("reference", "starter")
# note=at seeds 1 and 288545019; ...   A mention of seeds further on in a note is prose and binds nothing.
FIXED_SEEDS = re.compile(r"at seeds? (\d+(?:(?:, *(?:and )?| and )\d+)*)(?![\w-])")
MUTANT_FOLDER = re.compile(r"(?:mutations|mutants)(?:[-_]l(\d))?")  # mutations_l2: the mutants of level 2
# A mutant no run check kills on every setting is excused only by one of these classes.
# "suite": the row itself names the host suite as the judge (GhostTag's attacks on the suite).
EXCUSED = ("equivalent", "not_required", "suite")


# ---------------------------------------------------------------- trees

def git(worktree: Path, *args: str) -> bytes:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["git", "-C", str(worktree), *args], check=True, capture_output=True, env=env).stdout


def export_head(worktree: Path, dest: Path, ref: str = "HEAD") -> dict[str, str]:
    """Unpack the wanted parts of a commit into ``dest``; returns branch and commit."""
    commit = git(worktree, "rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    branch = git(worktree, "rev-parse", "--abbrev-ref", "HEAD").decode().strip()
    with tarfile.open(fileobj=io.BytesIO(git(worktree, "archive", "--format=tar", commit))) as tar:
        for member in tar.getmembers():
            top = member.name.split("/")[0]
            if top in TREE_PARTS or top.startswith("firmware"):
                tar.extract(member, dest, filter="data")
    return {"branch": branch, "commit": commit}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def files_under(root: Path, *tops: str) -> list[Path]:
    return sorted(p for top in tops for p in (root / top).rglob("*") if p.is_file())


# ---------------------------------------------------------------- manifest and size

def _globs(evidence: Any) -> list[str]:
    """The evidence globs of a manifest that stay below the run's output."""
    return [str(glob) for glob in evidence if not str(glob).startswith("/") and ".." not in Path(str(glob)).parts] \
        if isinstance(evidence, list) else []


def manifest_facts(tree: Path) -> dict[str, Any]:
    path = tree / "scenario.yaml"
    if not path.is_file():
        return {"present": False, "id": None, "levels": [], "checks": None, "check_variants": {}, "baseline": None,
                "evidence_files": []}
    doc = yaml.safe_load(read(path)) or {}
    baseline, evidence = doc.get("baseline"), doc.get("evidence_files")
    if isinstance(baseline, dict):
        baseline = {str(level): ids for level, ids in baseline.items()}
    return {
        "present": True,
        "id": doc.get("id"),
        "levels": sorted(str(level) for level in doc.get("levels") or {}),
        "checks": doc.get("checks"),
        "check_variants": {key: ids for key, ids in doc.items() if key.startswith("checks_")},
        "baseline": baseline,
        # a list, or per level when the levels do not write the same logs: {1: [...], 2: [...]}
        "evidence_files": {str(level): _globs(globs) for level, globs in evidence.items()} if isinstance(evidence, dict)
        else _globs(evidence),
    }


def reference_dir(tree: Path) -> Path | None:
    """The reference tree that answers ``firmware/``: it shares file names with the starter.

    A tree of the whole task goes first; with one tree per level only (GridSync), the last level's."""
    starter = pace._files(tree / "firmware")
    if not (tree / "reference").is_dir():
        return None
    own_level = re.compile(r"[-_]l(\d)$")
    shared = [(len(starter & pace._files(p)), p) for p in sorted((tree / "reference").iterdir()) if p.is_dir()]
    shared = [entry for entry in shared if entry[0]]
    whole = [entry for entry in shared if not own_level.search(entry[1].name)]
    if whole:
        return max(whole, key=lambda entry: (entry[1].name == "firmware", entry[0], entry[1]))[1]
    return max((p for _, p in shared), key=lambda p: own_level.search(p.name)[1], default=None)


def given_files(tree: Path, level: str) -> dict[str, str]:
    """Starter files the Dockerfile replaces with reference files at ``level``: {starter: source}."""
    text = read(tree / "docker/Dockerfile")
    staged = {dest: src for src, dest in re.findall(r"^COPY (reference/\S+) (/\S+)$", text, re.M)}
    branch = re.search(rf"^[^\n]*?\b{re.escape(level)}\)(.*?);;", text, re.M | re.S)
    if not branch:
        return {}
    copies = re.findall(r"\bcp (/\S+) /workspace/firmware/(\S+)", branch.group(1))
    return {dest: staged[src] for src, dest in copies if src in staged}


def default_level(tree: Path) -> str | None:
    """The level an image gets without a build argument."""
    found = re.search(r"^ARG \w*LEVEL=(\w+)", read(tree / "docker/Dockerfile"), re.M)
    return found[1] if found else None


def tree_levels(tree: Path, manifest: dict[str, Any], named: list[str]) -> list[str]:
    """Every level the manifest, the sources file or a starter directory of the tree names."""
    found = set(manifest["levels"]) | set(named)
    found |= {match[1] for path in [*tree.glob("firmware_levels/*.c"), *tree.glob("levels/*"), *tree.glob("firmware[-_]l*")]
              if (match := re.fullmatch(r"(?:level|firmware[-_]l)?(\d+)", path.stem))}
    if not found or default_level(tree) is None:
        return sorted(found)
    return sorted(found | {default_level(tree)})


def level_file(tree: Path, level: str) -> dict[str, Path]:
    """``firmware_levels/level<n>.c`` and the starter file the Dockerfile replaces with it (GhostTag)."""
    source = tree / "firmware_levels" / f"level{level}.c"
    target = re.search(r"firmware_levels/level\$\{\w+\}\.c\"?[\s\\]+/workspace/firmware\w*/([\w./-]+)",
                       read(tree / "docker/Dockerfile"))
    return {target[1]: source} if target and source.is_file() else {}


def stage_starter(tree: Path, level: str) -> str | None:
    """The directory the Dockerfile's stage ``level-<n>`` copies to the firmware seed (QuakeNet)."""
    stage = re.search(rf"^FROM \S+ AS level-{re.escape(level)}$(.*?)(?=^FROM |\Z)", read(tree / "docker/Dockerfile"), re.M | re.S)
    seed = re.search(r"^COPY (\S+) /workspace/firmware_seed/?$", stage[1], re.M) if stage else None
    name = seed[1].strip("/") if seed else ""
    return name if name and (tree / name).is_dir() else None


def made_starter(tree: Path, level: str, scratch: Path) -> Path | None:
    """The starter the image build makes with ``reference/tools/make_level.py`` (VoltChain).

    That starter is written down nowhere else, so the tree's own tool is run, on the exported copy.
    """
    tool = tree / "reference/tools/make_level.py"
    if not tool.is_file():
        return None
    out = scratch / f"made-l{level}"
    scratch.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([sys.executable, "-I", str(tool), level, str(tree / "firmware"),
                           str(tree / "reference/firmware"), str(out)], capture_output=True, timeout=30)
    return out if done.returncode == 0 and out.is_dir() else None


def starter_dir(tree: Path, level: str | None, scratch: Path) -> tuple[Path, str]:
    """The starter tree of a level and how it was found."""
    if level is None:
        return tree / "firmware", "firmware"
    for name in (f"firmware-l{level}", f"firmware_l{level}"):
        if (tree / name).is_dir():
            return tree / name, name
    replaced = tree / "levels" / level / "firmware"
    if replaced.is_dir():
        files = {name: replaced / name for name in pace._files(replaced)}
        return (overlay(tree / "firmware", files, scratch / f"starter-l{level}"),
                f"firmware with levels/{level}/firmware")
    stage = stage_starter(tree, level)
    if stage:
        return tree / stage, stage
    single = level_file(tree, level)
    if single:
        return (overlay(tree / "firmware", single, scratch / f"starter-l{level}"),
                f"firmware with firmware_levels/level{level}.c")
    made = made_starter(tree, level, scratch)
    if made:
        return made, f"firmware through make_level.py {level}"
    given = given_files(tree, level)
    if not given:
        return tree / "firmware", "firmware"
    return (overlay(tree / "firmware", {name: tree / source for name, source in given.items()},
                    scratch / f"starter-l{level}"), "firmware with " + ", ".join(sorted(given)) + " given")


def overlay(base: Path, files: dict[str, Path], dest: Path) -> Path:
    """A copy of ``base`` with some files added or replaced."""
    for name, source in {**{name: base / name for name in pace._files(base)}, **files}.items():
        (dest / name).parent.mkdir(parents=True, exist_ok=True)
        (dest / name).write_bytes(source.read_bytes())
    return dest


def level_reference(tree: Path, level: str | None, reference: Path, scratch: Path) -> tuple[Path, str] | None:
    """A reference tree of this level alone: a whole tree, or the files that differ."""
    if level is None:
        return None
    # reference/alternatives-l2 holds other accepted solutions of level 2, not the one a participant is measured against
    for path in sorted((tree / "reference").glob(f"*[-_]l{level}")):
        if path.is_dir() and not path.name.startswith("alternative"):
            return path, f"reference/{path.name}"
    own = tree / "reference" / f"level{level}"
    if not own.is_dir():
        return None
    files = {name: own / name for name in pace._files(own)}
    return (overlay(reference, files, scratch / f"reference-l{level}"),
            f"{reference.relative_to(tree).as_posix()} with reference/level{level}")


def is_next_step(later: dict[str, int], earlier: dict[str, int]) -> bool:
    """Whether a level's starter is the reference of the level before it.

    Both arguments are typed lines per file up to the final reference. The later starter is the
    earlier one plus finished work: less is open in total and more in no file. Levels that open
    different modules of one tree are not steps of each other.
    """
    return sum(later.values()) < sum(earlier.values()) and all(n <= earlier.get(f, 0) for f, n in later.items())


def size_facts(tree: Path, levels: list[str], scratch: Path) -> list[dict[str, Any]]:
    """Typed lines per level, from its own starter to its own reference.

    A level's reference is its own tree under ``reference/``, else the next level's starter when
    that contains this level's solution, else the reference of the whole task. Files under ``tests/``
    are not part of the task and counted apart.
    """
    reference = reference_dir(tree)
    if reference is None:
        note = "no reference tree shares a file name with firmware/: no starter for this task yet"
        return [{"level": level, "typed": None, "files": {}, "test_lines": 0, "starter": None, "reference": None,
                 "note": note} for level in levels or [None]]
    starters = [starter_dir(tree, level, scratch) for level in levels or [None]]
    to_end = [task_lines(pace.typed_lines_by_file(start, reference)) for start, _ in starters]
    out = []
    for i, level in enumerate(levels or [None]):
        start, start_name = starters[i]
        goal, goal_name, note = reference, reference.relative_to(tree).as_posix(), None
        own = level_reference(tree, level, reference, scratch)
        if own:
            goal, goal_name = own
        elif i + 1 < len(starters) and is_next_step(to_end[i + 1], to_end[i]):
            goal, goal_name = starters[i + 1]
            note = f"its reference is the starter of level {levels[i + 1]}, whose open stubs count too"
        elif [name for _, name in starters].count(start_name) > 1:
            note = "levels share this starter and reference: an upper bound for the lower level"
        typed = pace.typed_lines_by_file(start, goal)
        files = task_lines(typed)
        out.append({"level": level, "typed": sum(files.values()), "files": files,
                    "test_lines": sum(typed.values()) - sum(files.values()), "starter": start_name,
                    "reference": goal_name, "note": note})
    return out


def task_lines(typed: dict[str, int]) -> dict[str, int]:
    return {name: n for name, n in typed.items() if not name.startswith("tests/")}


def hint_count(tree: Path) -> int | None:
    text = read(tree / "docs/hints.md")
    if not text:
        return None
    headed = set(re.findall(r"^#+ *Hint (\d+)\b", text, re.M))
    return len(headed or set(re.findall(r"^(\d+)\. ", text, re.M)))


# ---------------------------------------------------------------- mutants

def split_ids(text: str, known: list[str] | None) -> list[str] | None:
    """Check ids of a list, ``[]`` for none, ``None`` when a word is not a check id."""
    text = re.sub(r"\([^)]*\)", " ", text).replace("`", " ").strip()
    if text in ("", "-", "none"):
        return []
    ids = [word for word in re.split(r"[\s,]+", text) if word]
    if not all(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", word) for word in ids):
        return None
    return ids if known is None or set(ids) <= set(known) else None


def mutant_row(name: str, level: str | None, always: list[str], sometimes: list[str], cls: str | None = None,
               not_run: bool = False, variant: str | None = None, one_of: list[str] | None = None) -> dict[str, Any]:
    row = {"name": name, "level": level, "always": always, "sometimes": sometimes,
           "class": cls.replace("-", "_") if cls else None, "variant": variant, "not_run": not_run,
           **({"any": one_of} if one_of else {})}
    return {**row, "verdict": verdict_of(row)}


def verdict_of(row: dict[str, Any], host_suite: frozenset[str] = frozenset()) -> str:
    """What EXPECTED predicts for the row; ``host_suite`` are the ids the file itself declares."""
    if row["class"] == "not_applicable":
        return "not_applicable"
    if row["class"] in ("red_team", "solution"):
        return row["class"]  # an attack that must be stopped, a solution that must pass; no mutants
    if row["class"] == "build" or row["always"] == ["build"] and not row["sometimes"] and row["class"] is None:
        return "harness"  # firmware that must not build tests the harness; it is no mutant
    if [i for i in row["always"] if not HOST_CHECK.match(i) and i not in host_suite]:
        return "killed"
    if row.get("any") and not [i for i in row["any"] if HOST_CHECK.match(i) or i in host_suite]:
        return "killed"  # at every setting one of these run checks fails, which one depends on the draw
    if row["not_run"]:
        return "not_run"
    if row["sometimes"] and row["class"] != "host_only":
        return "sometimes"
    return "host_only" if row["always"] else "survives"


def parse_line(line: str, known: list[str] | None) -> dict[str, Any] | None:
    """One EXPECTED line in any of the line formats, ``None`` if it fits none of them."""
    # [L2 ]name: always=a,b sometimes=- [any=c,d] [class=equivalent] [note=text]   (labkit.matrix and older)
    one_of = re.search(r"^[^=]*always=\S+ sometimes=\S* any=(\S+)", line)
    if one_of:
        line = line.replace(f" any={one_of[1]}", "", 1)
    m = re.fullmatch(r"(?:L(\d) )?([\w.+-]+): *always=(\S+) sometimes=(\S*)(?: class=([\w-]+))?(?: note=(.*))?", line)
    if m:
        always, sometimes = split_ids(m[3], known), split_ids(m[4], known)
        either = split_ids(one_of[1], known) if one_of else []
        if either is None or set(either) - set(sometimes or []):
            return None
        if m[5] in ("host-only", "host_only") and not (m[6] or "").strip():
            return None
        if always is None or sometimes is None:
            return None
        row = mutant_row(m[2], m[1], always, sometimes, m[5], one_of=either)
        fixed = FIXED_SEEDS.match(m[6] or "") if row["verdict"] == "red_team" else None
        return {**row, "seeds": re.findall(r"\d+", fixed[1])} if fixed else row
    # name: pass [note=text]   (somebody's own solution, labkit.matrix)
    m = re.fullmatch(r"([\w.+-]+): *pass(?: note=.*)?", line)
    if m:
        return mutant_row(m[1], None, [], [], "solution")
    # L1 name: not-applicable   /   name L1: not applicable (...)
    m = re.fullmatch(r"L(\d) ([\w.-]+): not.applicable.*", line)
    if m:
        return mutant_row(m[2], m[1], [], [], "not_applicable")
    m = re.fullmatch(r"([\w.-]+) L(\d): not.applicable.*", line)
    if m:
        return mutant_row(m[1], m[2], [], [], "not_applicable")
    # name L2 FAIL: a b [sometimes: c (why)]   (HALO, VanGate)
    m = re.fullmatch(r"([\w.-]+) L(\d) FAIL: *(.*?)(?: *sometimes: *(.*))?", line)
    if m:
        always, sometimes = split_ids(m[3], known), split_ids(m[4] or "", known)
        return None if always is None or sometimes is None else mutant_row(m[1], m[2], always, sometimes)
    m = re.fullmatch(r"([\w.-]+) L(\d) SURVIVES(?: \((\w+)\))?.*", line)
    if m:
        return mutant_row(m[1], m[2], [], [], m[3])
    # name[@variant]: kind:[id,id] [KEY=value ...] [class=red-team]   (GhostTag; "suite" and "build" name the
    # judge, "survives" is a known hole and excuses nothing; an attack that must not build stays a harness row)
    m = re.fullmatch(r"([\w.-]+)(?:@([\w.-]+))?: ([a-z]+):(\S*)(?: [A-Z][A-Z0-9_]*=\S+)*( class=red-team)?", line)
    if m:
        always = split_ids(m[4], known)
        if always is None or bool(always) == (m[3] in ("build", "survives")):
            return None
        judge = m[3] if m[3] in ("suite", "build") else None
        row = mutant_row(m[1], None, always, [], "red_team" if m[5] and always else judge, variant=m[2])
        row = {**row, "by_suite": True} if m[3] == "suite" else row
        return {**row, "at_least": True} if always else row  # killed when the named checks fail, whatever else does
    # name a,b   (YubiKey)
    m = re.fullmatch(r"([\w.-]+) (\S+)", line)
    if m and known:
        always = split_ids(m[2], known)
        return None if always is None else mutant_row(m[1], None, always, [])
    return None


def parse_expected(text: str, known: list[str] | None) -> tuple[list[dict[str, Any]], list[tuple[int, str]], list[str]]:
    """(rows, lines nobody can read as (number, line and reason), host-suite ids) of one EXPECTED file."""
    rows: list[dict[str, Any]] = []
    bad: list[tuple[int, str]] = []
    host_suite: list[str] = []
    section, seen = None, set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).strip()
        if not line:
            continue
        header = re.fullmatch(r"\[level\s+(\S+)\]", line)
        if header:
            section = header[1]
            continue
        suite = re.fullmatch(r"host-suite: *(\S+)", line)
        if suite:
            host_suite += split_ids(suite[1], known) or []
            if split_ids(suite[1], known) is None:
                bad.append((number, f"{line[:80]} (names an id that is not a check)"))
            continue
        row = parse_line(line, known)
        if row is None:
            why = (" (names an id that is not a check)" if known is not None and parse_line(line, None) is not None
                   else " (class=host-only needs a note=)" if "class=host-only" in line else "")
            bad.append((number, line[:80] + why))
            continue
        row["level"] = row["level"] or section
        key = (row["name"], row["level"], row["variant"])
        if key in seen:
            bad.append((number, f"{line[:80]} (second line for {row['name']})"))
            continue
        seen.add(key)
        rows.append(row)
    for row in rows:
        row["verdict"] = verdict_of(row, frozenset(host_suite))
    return rows, bad, host_suite


def table_rows(text: str) -> list[dict[str, str]]:
    """Rows of every Markdown table as {lower-case header: cell}."""
    rows, header, previous = [], None, None
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            header = previous = None
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", cell) for cell in cells) and previous:
            header = [cell.lower() for cell in previous]
        elif header:
            rows.append(dict(zip(header, cells)))
        previous = cells
    return rows


def parse_markdown(text: str, known: list[str] | None) -> tuple[list[dict[str, Any]], int]:
    """A Markdown matrix with a `mutant` column and one `failed: <setting>` column per setting (SkyPatch).

    The failed columns are measurements; a check counts as always failed when every setting lists it.
    """
    rows, unparsed = [], 0
    for cells in table_rows(text):
        if "mutant" not in cells:
            continue
        failed = [value for key, value in cells.items() if key.startswith("failed")]
        verdicts = " ".join(value for key, value in cells.items() if key.startswith("verdict"))
        name = cells["mutant"].strip("`")
        cls = "equivalent" if re.search(r"\bequivalent\b", verdicts) else None
        if any(value.startswith("not run") for value in failed):
            rows.append(mutant_row(name, None, [], [], cls, not_run=True))
            continue
        ids = [split_ids(value, known) for value in failed]
        if not ids or any(value is None for value in ids):
            unparsed += 1
            continue
        always = [i for i in ids[0] if all(i in other for other in ids)]
        sometimes = sorted({i for other in ids for i in other} - set(always))
        rows.append(mutant_row(name, None, always, sometimes, cls))
    return rows, unparsed


def labkit_errors(text: str) -> str | None:
    """Why `labkit.matrix compare` cannot use an EXPECTED with ``always=`` lines, ``None`` if it can."""
    if not re.search(r"^[\w.+-]+: *always=", text, re.M):
        return None
    try:
        for level in re.findall(r"^\[level\s+(\S+)\]", text, re.M) or [None]:
            matrix.parse_expected(text, level)
    except matrix.MatrixError as exc:
        return str(exc)
    return None


GUARD = re.compile(r"#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)")
ARM = r"(?:defined\s*\(?\s*)?__(?:arm__|ARM_ARCH\w*)\s*\)?"


def host_view(lines: list[str]) -> list[str]:
    """What a compiler without ``__arm__`` sees of some lines of C, without comments and blanks."""
    out, stack = [], []  # per open #if: what is visible, None for a guard this function does not decide
    for line in re.sub(r"/\*.*?\*/", " ", "\n".join(lines), flags=re.S).splitlines():
        text = re.sub(r"//.*", "", line).strip()
        guard = GUARD.match(text)
        if guard:
            word, condition = guard[1], guard[2].strip()
            if word in ("if", "ifdef", "ifndef"):
                shown = None
                if word != "if" or re.fullmatch(rf"\(?\s*!?\s*\(?\s*{ARM}\s*\)?\s*\)?|{ARM}\s*&&.*", condition):
                    if re.search(ARM, condition):
                        shown = (word == "ifndef") != condition.lstrip("( ").startswith("!")
                stack.append(shown)
                if shown is not None:
                    continue
            elif stack and stack[-1] is not None and word in ("else", "endif"):
                if word == "endif":
                    stack.pop()
                else:
                    stack[-1] = not stack[-1]
                continue
            elif word == "endif" and stack:
                stack.pop()
            elif word == "elif" and stack:
                stack[-1] = None
        if text and False not in stack:
            out.append(re.sub(r"\s+", " ", text))
    return out


def patched_files(patch: str, tree: Path) -> list[tuple[list[str], list[str]]] | None:
    """[(lines before, lines after)] of every file a -p1 patch changes, ``None`` if it does not fit the tree."""
    found = []
    for part in re.split(r"^--- ", patch, flags=re.M)[1:]:
        header = re.match(r"\S+.*\n\+\+\+ [^/\s]+/(\S+)", part)
        path = tree / header[1] if header else tree
        if not path.is_file():
            return None
        before = read(path).splitlines()
        after, shift = list(before), 0
        for start, body in re.findall(r"^@@ -(\d+)[^\n]*\n((?:[ +\-\\][^\n]*(?:\n|\Z)|\n(?!\Z|diff |--- ))*)", part, re.M):
            lines = [line or " " for line in body.splitlines() if not line.startswith("\\")]
            old, new = ([line[1:] for line in lines if line[0] != sign] for sign in "+-")
            places = [n for n in range(len(after) - len(old) + 1) if after[n:n + len(old)] == old]
            if not places:
                return None
            at = min(places, key=lambda n: abs(n - (int(start) - 1 + shift)))
            after[at:at + len(old)] = new
            shift += len(new) - len(old)
        found.append((before, after))
    return found or None


def arm_only(patch: str, trees: Sequence[Path] = ()) -> bool:
    """Whether a patch leaves the code a host compiler sees as it was: no host suite can fail it.

    Judged on the whole files of the first tree the patch fits, so that a guard which opens far above
    the change counts; on the hunks alone when it fits none.
    """
    for tree in trees:
        files = patched_files(patch, tree)
        if files:
            return any(old != new for old, new in files) and all(host_view(old) == host_view(new) for old, new in files)
    hunks = re.split(r"^@@.*$|^(?:diff |--- |\+\+\+ ).*$", patch, flags=re.M)
    changed = False
    for hunk in hunks:
        lines = [line for line in hunk.splitlines() if line[:1] in (" ", "+", "-")]
        changed = changed or any(line[0] != " " for line in lines)
        if host_view([line[1:] for line in lines if line[0] != "-"]) != host_view([line[1:] for line in lines if line[0] != "+"]):
            return False
    return changed


def host_only_problem(row: dict[str, Any], suite: set[str], checks: list[str] | None, patches: dict[Any, str],
                      trees: Sequence[Path] = ()) -> str | None:
    """Why ``class=host-only`` does not hold for a row, ``None`` if it does."""
    if row["class"] != "host_only":
        return None
    if row["verdict"] == "killed":
        return "names a run check in always="
    graded = [i for i in row["always"] if i in (checks or []) and i != "build" and (i in suite or HOST_CHECK.match(i))]
    if not graded:
        return "no graded host suite in always="
    patch = patches.get((row["level"], row["name"])) or patches.get((None, row["name"]))
    if patch and arm_only(patch, trees):
        return "its patch changes only code under __arm__, which no host suite compiles"
    return None


def own_marks(text: str, common: str) -> list[str]:
    """What only this source can put into a build log: string literals and names with ``_`` or a digit
    that ``common`` (the reference and the starter) does not have."""
    strings = [piece.strip() for line in text.splitlines() if '"' in line for piece in re.split(r'["\\]', line)[1:-1]]
    names = re.findall(r"\b(?!__)(?=\w*[a-z])(?=\w*[_\d])[A-Za-z_]\w{4,}\b", text)
    return sorted({mark for mark in strings + names if len(mark) >= 5 and mark not in common
                   and (" " in mark or "/" in mark or re.search(r"[_\d]", mark))})


def harness_marks(tree: Path, row: dict[str, Any], patches: dict[Any, str]) -> list[str]:
    """The marks of a row that must not build: of its patch, or of the firmware tree with its name."""
    patch = patches.get((row["level"], row["name"])) or patches.get((None, row["name"]))
    if patch:
        text = "\n".join(line[1:] for line in patch.splitlines() if line[0:1] == "+" and line[:3] != "+++")
    else:
        text = "\n".join(read(p) for p in files_under(tree, "trusted", "tests") if row["name"] in p.relative_to(tree).parts[:-1])
    return own_marks(text, "\n".join(read(p) for p in files_under(tree, "firmware", "reference")))


def mutant_folder(path: Path) -> tuple[bool, str | None] | None:
    """(True, its level) when a file lies in ``mutations``, ``mutations_l2`` or ``mutations/l2``; else None."""
    last, above = path.parent.name, path.parent.parent.name
    if found := MUTANT_FOLDER.fullmatch(last):
        return True, found[1]
    below = re.fullmatch(r"l(\d)", last)
    return (True, below[1]) if below and above in ("mutations", "mutants") else None


def mutant_facts(tree: Path, known: list[str] | None, levels: list[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """(facts for registry.json, all rows of EXPECTED without the control rows)."""
    everything = files_under(tree, "trusted", "tests")
    folders = [p for p in everything if mutant_folder(p)]

    def level_of(path: Path) -> str | None:
        return mutant_folder(path)[1] or (path.stem[-1] if re.match(r"EXPECTED_L\d", path.name) else None)

    patches = [p for p in folders if p.suffix == ".patch"]
    expected = [p for p in folders if re.fullmatch(r"EXPECTED(_L\d)?(\.md)?", p.name)]
    suffixed = {level_of(p) for p in expected} - {None}
    rows: list[dict[str, Any]] = []
    unparsed: list[str] = []
    host_suite: set[str] = set()
    superseded: list[dict[str, Any]] = []
    superseded_errors: list[str] = []
    labkit_error = None
    for path in expected:
        rel, text = path.relative_to(tree).as_posix(), read(path)
        level = level_of(path)
        if level is None and suffixed and len(set(levels) - suffixed) == 1:
            level = (set(levels) - suffixed).pop()  # EXPECTED next to EXPECTED_L1 is the other level
        if path.suffix == ".md":
            found, bad_rows = parse_markdown(text, known)
            unparsed += [f"{rel}: table row"] * bad_rows
        else:
            found, bad, suite = parse_expected(text, known)
            unparsed += [f"{rel}:{number}: {line}" for number, line in bad]
            host_suite |= set(suite)
            labkit_error = labkit_error or labkit_errors(text)
        superseded_path = path.parent / "SUPERSEDED"
        if superseded_path.is_file():
            sup_rel = superseded_path.relative_to(tree).as_posix()
            try:
                entries = matrix.parse_superseded(read(superseded_path))
            except matrix.MatrixError as exc:
                superseded_errors.append(f"{sup_rel}: {exc}")
            else:
                superseded += [{"label": entry.label, "batch": entry.batch, "reason": entry.reason, "level": level}
                               for entry in entries]
        rows += [{**row, "level": row["level"] or level} for row in found if row["name"] not in CONTROL_ROWS]
    texts = {(level_of(p), p.stem): read(p) for p in patches}
    whole = [p for p in [reference_dir(tree), *sorted((tree / "reference").glob("*")), tree / "firmware", tree]
             if p and p.is_dir()]
    for row in rows:
        row["problem"] = host_only_problem(row, host_suite, known, texts, whole)
        if row["verdict"] == "harness":
            row["marks"] = harness_marks(tree, row, texts)
    split = [p.stem for p in patches if re.search(r"^\+.*__(arm__|ARM_ARCH)", read(p), re.M)]
    names = {row["name"] for row in rows}
    patch_names = {p.stem for p in patches}
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        per_level = counts.setdefault(row["level"] or "all", {})
        per_level[row["verdict"]] = per_level.get(row["verdict"], 0) + 1
    return {
        "expected_files": [p.relative_to(tree).as_posix() for p in expected],
        "patches": len(patches),
        "mutants": len({row["name"] for row in rows if row["verdict"] not in lab_runs.NO_MUTANT}),
        "red_team": [{k: r[k] for k in ("name", "level")} for r in rows if r["verdict"] == "red_team"],
        "solutions": [{k: r[k] for k in ("name", "level")} for r in rows if r["verdict"] == "solution"],
        "harness": [{k: r[k] for k in ("name", "level", "class")} for r in rows if r["verdict"] == "harness"],
        "counts": counts,
        "classes": {cls: sorted({r["name"] for r in rows if r["class"] == cls})
                    for cls in sorted({r["class"] for r in rows if r["class"]} - {"not_applicable", "build", "red_team", "solution"})},
        "excused": [{k: r[k] for k in ("name", "level", "class")} for r in rows
                    if r["class"] not in (None, "not_applicable", "build", "red_team", "solution")],
        "unexcused": [{k: r[k] for k in ("name", "level", "verdict", "class", "problem")} for r in rows if r["problem"]
                      or r["verdict"] == "red_team" and not r["always"] + r["sometimes"]
                      or r["verdict"] not in ("killed", "not_applicable", *lab_runs.NO_MUTANT) and r["class"] not in EXCUSED
                      and not (r["class"] == "host_only" and r["verdict"] == "host_only")],
        "unparsed": unparsed,
        "patches_without_row": sorted(patch_names - names) if expected else [],
        "split_patches": sorted(split),
        "host_suite": sorted(host_suite),
        "labkit_error": labkit_error,
        "superseded": superseded,
        "superseded_errors": superseded_errors,
    }, rows


def attack_names(tree: Path) -> set[str]:
    """Every tree and patch under a ``redteam/`` or ``attacks/`` directory, as ``lab_runs.plain`` spells it."""
    found = set()
    for path in tree.rglob("*"):
        parts = path.relative_to(tree).parts
        if len(parts) > 1 and parts[-2] in ("redteam", "attacks") and parts[-1] != "attacks" and (path.is_dir() or path.suffix == ".patch"):
            found.add(lab_runs.plain(path.name.removesuffix(".patch")))
    return found


def level_coverage(rows: list[dict[str, Any]], sizes: list[dict[str, Any]], variants: dict[str, Any],
                   default: str | None) -> dict[str, bool]:
    """{level: EXPECTED speaks about it}.

    Rows without a level speak about the default level, and about every other level with the same
    reference in a scenario whose levels have the same checks.
    """
    named = {row["level"] for row in rows if row["level"]}
    reference = {size["level"]: size["reference"] for size in sizes}
    home = default if default in reference else next(iter(reference), None)
    general = any(row["level"] is None for row in rows)
    own_checks = any("level" in key for key in variants)  # checks_level_2; AquaLine's checks_core is no level
    return {level: level in named or general and not named and
            (level == home or not own_checks and reference[level] == reference[home])
            for level in reference if level}


# ---------------------------------------------------------------- evidence table, void runs, margins

def evidence_facts(tree: Path, checks: list[str] | None) -> dict[str, Any]:
    """The table "check, evidence source, can the participant write it"."""
    near = None
    for path in sorted((tree / "docs").glob("*.md")):
        for header in re.findall(r"^(\|.*\|)[ \t]*\n\|[ :|-]+\|[ \t]*$", read(path), re.M):
            cells = [cell.strip() for cell in header.strip("|").split("|")]
            source = [c for c in cells if re.search(r"evidence|\bsource\b", c, re.I)]
            writes = [c for c in cells if re.search(r"\bwrit(e|es|able)\b|\bforge|\balter", c, re.I)]
            if source and [c for c in writes if c not in source[:1]]:
                if path.name in ("INSTRUCTOR.md", "SCENARIO.md"):
                    table = " ".join(" ".join(row.values()) for row in table_rows(read(path))
                                     if set(c.lower() for c in cells) <= set(row))
                    missing = [c for c in checks or [] if not re.search(rf"(?<![\w-]){re.escape(c)}(?![\w-])", table)]
                    return {"file": f"docs/{path.name}", "header": header, "checks_missing": missing}
                near = near or f"docs/{path.name} has it, but the contract asks for INSTRUCTOR.md or SCENARIO.md"
            elif source and re.search(r"evidence", header, re.I):
                near = near or (f"docs/{path.name} has a table with an evidence column but no column saying "
                                "whether the participant can write it")
    return {"file": None, "header": None, "checks_missing": [], "near": near}


def harness_lines(tree: Path) -> list[tuple[str, str]]:
    """(``file:line``, text) of the harness's own source: no tests, no labkit, no comments."""
    out = []
    for path in files_under(tree, "trusted", "harness", "docker"):
        rel = path.relative_to(tree)
        if path.suffix in SOURCE_SUFFIXES and not {"tests", "labkit"} & set(rel.parts):
            out += [(f"{rel.as_posix()}:{number}", line) for number, line in enumerate(read(path).splitlines(), 1)
                    if not line.lstrip().startswith("#")]
    return out


def void_facts(tree: Path) -> dict[str, Any]:
    kit = None
    for path in files_under(tree, "trusted", "harness", "docker"):
        if path.name == "__init__.py" and path.parent.name == "labkit":
            found = re.search(r'__version__ = "([^"]+)"', read(path))
            kit = found[1] if found else None
    base = re.findall(r"renode-lab/base:[\w.-]+", read(tree / "docker/Dockerfile"))
    named = re.search(r"-kit(\d+\.\d+\.\d+)$", base[0]) if base else None
    return {"calls": [where for where, line in harness_lines(tree) if re.search(r"\.infrastructure_error\(", line)],
            "kit_version": kit or (named[1] if named else None),
            "kit_from": "the tree" if kit else "the base image tag" if named else None,
            "base_image": base[0] if base else None}


# ---------------------------------------------------------------- participant code, end of the run

SANDBOX_USE = re.compile(r"labkit\.sandbox|from labkit import .*\bsandbox\b")
COMPLETION_USE = re.compile(r"labkit\.completion|from labkit import .*\bcompletion\b")
BUILD_COMMAND = re.compile(r"(?:^|[\s;&|(\"'])(?:west[\"']?,? +[\"']?build|cmake [^|]*-[BSG]|cmake --build|make -|ninja )"
                           r"|\$\{?WEST\w*\}?[\"']? +build")
# The kit's record of the trusted files; some harnesses report it only when a file changed.
TRUSTED_RECORD = re.compile(r"[\"']trusted-inputs[\"']|\bManifest\.(?:take|load)\(")
OTHER_USER = re.compile(r"\b(setpriv|runuser|gosu|su -|sudo -u)\b")
SERIAL = "emulation SetGlobalSerialExecution true"
MATRIX_ONLY = re.compile(r"\bmatrix_only\b")  # the field of results.json that names a pack's switch
RENODE_START = re.compile(r"\brenode --|run_renode\(|labkit\.resc run")


def copied_mutants(tree: Path) -> list[str]:
    """Dockerfile lines that copy a directory of mutants into the image and leave it there."""
    text = read(tree / "docker/Dockerfile")
    folders = {p.parent.relative_to(tree).as_posix() for p in files_under(tree, "trusted", "tests")
               if mutant_folder(p)}
    if re.search(r"\brm -[rf]+ [^\n]*(mutations|mutants)", text):
        return []
    rules = lab_runs.ignore_rules(read(tree / ".dockerignore"))
    folders = {folder for folder in folders if not lab_runs.docker_ignored(f"{folder}/x.patch", rules)}
    return [f"docker/Dockerfile:{number}" for number, source in lab_runs.copy_sources(text)
            if any(source == "." or f"{folder}/".startswith(f"{source}/") for folder in folders)]


def run_facts(tree: Path) -> dict[str, Any]:
    """How the entrypoint treats the participant's code and the end of the run."""
    lines = harness_lines(tree)

    def places(pattern: re.Pattern[str]) -> list[str]:
        return [where for where, line in lines if pattern.search(line)]

    return {"sandbox": places(SANDBOX_USE), "other_user": places(OTHER_USER), "builds": places(BUILD_COMMAND),
            "trusted_record": places(TRUSTED_RECORD), "mutants_in_image": copied_mutants(tree), "completion": places(COMPLETION_USE),
            "renode_starts": places(RENODE_START), "matrix_only": places(MATRIX_ONLY)}


def script_texts(path: Path) -> tuple[list[str], list[str]]:
    """(the monitor lines a file writes, the names it gives ``Resc.mach_create``); docstrings and comments left out.

    A computed part of a string or name is ``{}``."""
    text = read(path)
    if path.suffix != ".py":
        return [line for line in text.splitlines() if not line.lstrip().startswith("#")], []
    try:
        root = ast.parse(text)
    except SyntaxError:
        return [], []

    def words(node: ast.AST) -> str | None:
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        return "".join(words(part) or "{}" for part in node.values) if isinstance(node, ast.JoinedStr) else None

    lines, names, skip = [], [], set()
    for node in ast.walk(root):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skip.add(node.value)
        elif isinstance(node, ast.JoinedStr):
            skip.update(node.values)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "mach_create":
                names.append((words(node.args[0]) if node.args else None) or "{}")
            elif node.func.attr == "serial_execution":
                lines.append(SERIAL)
        if isinstance(node, (ast.Constant, ast.JoinedStr)) and node not in skip and words(node):
            lines += str(words(node)).splitlines()
    return lines, names


def machine_facts(tree: Path) -> list[dict[str, Any]]:
    """The files of the harness that create machines: how many, and whether they set serial execution.

    ``several`` when a name is computed (the call stands in a loop or a helper) or two names are given."""
    out = []
    for path in files_under(tree, "trusted", "harness", "docker"):
        rel = path.relative_to(tree)
        if path.suffix not in (*SOURCE_SUFFIXES, ".resc") or {"tests", "labkit"} & set(rel.parts):
            continue
        lines, names = script_texts(path)
        names += [name.strip().strip("\"'") for line in lines for name in re.findall(r"\bmach create\b([^;]*)", line)]
        if names:
            out.append({"file": rel.as_posix(), "several": len(set(names)) > 1 or any(re.search(r"[{$]", name) for name in names),
                        "serial": any(SERIAL in " ".join(line.split()) for line in lines)})
    return out


def margin_table(tree: Path) -> dict[str, Any] | None:
    """The table with a "Margin" column in INSTRUCTOR.md: numbers for people, not yet margins.json."""
    rows = [row for row in table_rows(read(tree / "docs/INSTRUCTOR.md")) if any("margin" in key for key in row)]
    if not rows:
        return None
    numbered, small = 0, []
    for row in rows:
        found = re.findall(r"(-?\d+(?:\.\d+)?) ?%", next(value for key, value in row.items() if "margin" in key))
        numbered += bool(found)
        if found and min(map(float, found)) < 25:
            small.append(f"{next(iter(row.values()))[:60]} ({min(map(float, found)):g} %)")
    return {"file": "docs/INSTRUCTOR.md", "rows": len(rows), "with_percent": numbered, "under_25": small}


def margin_facts(tree: Path) -> dict[str, Any]:
    """``margins.json`` as SCENARIO_CONTRACT.md specifies it, or that docs/MARGINS.md exists."""
    found = [p for p in [tree / "margins.json", *files_under(tree, "docs", "trusted", "tests")]
             if p.name == "margins.json" and p.is_file()]
    if found:
        rel = found[0].relative_to(tree).as_posix()
        try:
            doc = json.loads(read(found[0]))
        except json.JSONDecodeError as exc:
            return {"file": rel, "doc": None, "error": f"not JSON: {exc}"}
        return {"file": rel, "doc": doc, "error": None}
    table = margin_table(tree)
    if table:
        return {"file": None, "doc": None, "error": None, "table": table}
    if (tree / "docs/MARGINS.md").is_file():
        return {"file": "docs/MARGINS.md", "doc": None, "error": "prose only: no margins.json to check"}
    return {"file": None, "doc": None, "error": None}


# ---------------------------------------------------------------- persona rounds

def numbers(values: list[Any]) -> list[float]:
    return [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]


def started(entry: dict[str, Any]) -> str:
    """The start of a run or a local check as text; an entry without one is before everything."""
    return str(entry.get("started") or "")


def round_facts(tag: str, docs: list[dict[str, Any]]) -> dict[str, Any]:
    minutes = numbers([doc.get("minutes_at_pass") for doc in docs])
    sus = numbers([doc.get("sus") for doc in docs])
    rejected = numbers([doc.get("blocks_rejected") for doc in docs])
    level = re.search(r"-l(\d)$", tag)
    first = [doc for doc in docs if round_table.first_run_pass(doc)]
    local_sessions = local_total = local_failed = failed_first = untroubled = judged_fail = judged_fail_green = 0
    for doc in docs:
        checks = [check for check in doc.get("checks") or []
                  if isinstance(check, dict) and check.get("infra_error") is not True]
        if checks:
            local_sessions += 1
        local_total += len(checks)
        local_failed += sum(1 for check in checks if check.get("exit_code") != 0)
        runs = round_table.judged_runs(doc)
        failed_before_first = bool(runs) and any(
            check.get("exit_code") != 0 and started(check) < started(runs[0]) for check in checks)
        if failed_before_first:
            failed_first += 1
        if round_table.first_run_pass(doc) and not doc.get("hints") and not failed_before_first:
            untroubled += 1
        for run in runs:
            if run.get("passed"):
                continue
            judged_fail += 1
            earlier = [check for check in checks if started(check) < started(run)]
            if earlier and max(earlier, key=started).get("exit_code") == 0:
                judged_fail_green += 1
    return {
        "tag": tag,
        "level": level[1] if level else None,
        "last_started": max(doc["session_id"].rsplit("--", 1)[-1] for doc in docs),
        "sessions": len(docs),
        "personas": len({(doc.get("persona") or {}).get("id") for doc in docs}),
        "passed": sum(bool(doc.get("passed")) for doc in docs),
        "passed_in_budget": sum(round_table.passed_in_budget(doc) == "yes" for doc in docs),
        "median_minutes_at_pass": round(statistics.median(minutes), 1) if minutes else None,
        "minutes_known": len(minutes),
        "mean_sus": round(statistics.mean(sus), 1) if sus else None,
        "hints_taken": sum(len(doc.get("hints") or []) for doc in docs),
        "sessions_with_hints": sum(bool(doc.get("hints")) for doc in docs),
        "blocks_rejected": int(sum(rejected)) if rejected else None,
        "first_run_passes": len(first),
        "first_run_passes_no_hint": sum(not doc.get("hints") for doc in first),
        "sessions_with_local_checks": local_sessions,
        "local_checks": local_total,
        "local_checks_failed": local_failed,
        "sessions_failed_local_first": failed_first,
        "first_run_passes_untroubled": untroubled,
        "judged_failures": judged_fail,
        "judged_failures_after_green_local": judged_fail_green,
    }


def sessions_by_tag(results: Path) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for path, doc in round_table.load_summaries(results):
        doc.setdefault("session_id", path.parent.name)
        tag = str(doc.get("image") or "").rpartition(":")[2] or doc["session_id"].split("--")[0]
        groups.setdefault(tag, []).append(doc)
    return groups


def persona_rounds(results: Path) -> list[dict[str, Any]]:
    """Rounds in the order they were run: one per image tag."""
    return sorted((round_facts(tag, docs) for tag, docs in sessions_by_tag(results).items()), key=lambda r: (r["last_started"], r["tag"]))


def ended_at(doc: dict[str, Any], folder: str) -> dict[str, Any]:
    """The session as it goes when its run `folder` (r02: the second of its runs) passes and ends it."""
    runs = doc["runs"][:int(folder[1:])]
    last = runs[-1] | {"passed": True}
    minutes, budget = last.get("minute"), doc.get("minutes_budget")
    return doc | {
        "runs": [*runs[:-1], last], "passed": True, "end_reason": "passed", "minutes_at_pass": minutes,
        "passed_in_budget": minutes is None or budget is None or minutes <= budget,
        "checks": [check for check in doc.get("checks") or [] if started(check) < started(last)],
        "hints": [hint for hint in doc.get("hints") or [] if str(hint.get("at") or "") < started(last)]}


def carried_rounds(results: Path) -> list[dict[str, Any]]:
    """What carry_round.py wrote: which round's judged runs repeat on which later image.

    Where a repaired check ends sessions sooner, `facts` counts the round as it goes on the new image."""
    found = []
    for path in sorted(results.glob("carried-*.json")):
        doc = json.loads(read(path))
        entry = {key: doc[key] for key in ("from", "to", "judged_runs", "same", "carried", "reworded", "repaired") if key in doc}
        sooner = {line["session"]: line["run"].rpartition("-")[2] for line in doc.get("ended_sooner", [])}
        if sooner:
            docs = [ended_at(one, sooner[one["session_id"]]) if one["session_id"] in sooner else one
                    for one in sessions_by_tag(results)[doc["from"]]]
            entry |= {"ended_sooner": len(sooner), "facts": round_facts(doc["from"], docs)}
        found.append(entry)
    return found


def image_tags(tree: Path, image: str, results: Path, rounds: list[dict[str, Any]]) -> dict[str, list[str]]:
    pattern = re.compile(rf"(?<![\w-]){re.escape(image)}:([a-z][\w.-]*\d[\w.-]*)")
    text = "\n".join(read(p) for p in files_under(tree, "docs", "trusted", "tests")
                     if p.suffix in (".md", "") and p.stat().st_size < pace.MAX_TEXT_BYTES)
    recovered = read(results.parent / "recovered/p-runs.tsv")
    return {"persona_rounds": [r["tag"] for r in rounds],
            "tree_docs": sorted({t.rstrip(".") for t in pattern.findall(text)}),
            "recovered_runs": sorted({t.rstrip(".") for t in pattern.findall(recovered)})}


# ---------------------------------------------------------------- the registry

def load_sources(path: Path) -> dict[str, Any]:
    sources = yaml.safe_load(read(path))
    for name, source in sources["scenarios"].items():
        for basis in ("record", "candidate"):
            tree = source.get(basis)
            if tree is None and basis == "candidate":
                continue
            if not isinstance(tree, dict) or not tree.get("worktree") or not isinstance(tree.get("images", {}), dict):
                raise ValueError(f"{path}: {name}: {basis} needs a worktree and images as {{level: tag}}")
            named = {str(level): tag for level, tag in (tree.get("images") or {}).items()}
            tree["images"] = {level: tag for level, tag in named.items() if tag}
            tree["levels"] = sorted(set(named) - {"all"})  # a level without an image has the tag null
    return sources


class Disk(NamedTuple):
    """The runs and builds on this machine, read once for all scenarios."""

    root: Path
    metrics: list[tuple[Path, dict[str, Any]]]
    builds: list[lab_runs.Build]


def read_disk(runs_root: Path) -> Disk:
    return Disk(runs_root, lab_runs.load_metrics(runs_root), lab_runs.load_builds(runs_root))


def tag_facts(tag: str, level: str | None, image: str, worktree: Path, tree: Path, commit: str,
              disk: Disk, saved: lab_runs.Saved) -> tuple[dict[str, Any], dict[str, Any]]:
    """(which build a tag is, which commit that build is, what its control runs say; its matrix outcomes)."""
    facts, build, outcomes = lab_runs.image_facts(disk.root, f"{image}:{tag}", disk.metrics, disk.builds, level, saved)
    facts = {"tag": tag, "level": level, "built_from": None, "built_from_how": "no build of this tag is on disk",
             "changed_since": None, **facts}
    if build:
        files, facts["built_from"], facts["built_from_how"] = lab_runs.built_sources(build, worktree)
        facts["built_from"] = facts["built_from"] or None
        if files is not None:
            changed = lab_runs.differing(files, lab_runs.commit_files(worktree, commit))
            dockerfile, ignore = read(tree / "docker/Dockerfile"), read(tree / ".dockerignore")
            facts["changed_since"] = [name for name in changed if lab_runs.reaches_image(name, dockerfile, ignore)]
    return facts, outcomes


def images_on_disk(images: dict[str, str], image: str, worktree: Path, tree: Path, commit: str, disk: Disk,
                   rows: list[dict[str, Any]], host_suite: list[str], evidence_files: list[str] | dict[str, list[str]],
                   superseded: list[dict[str, Any]] = ()) -> list[dict[str, Any]]:
    """The facts of every image, with its matrix compared.

    An image can grade another level than its own when a row sets it (YubiKey runs its level 4 rows
    on the level 3 image). Such rows count for the other level when both images are the judged tree.
    """
    kept = [lab_runs.Saved({}, set(), {}, {}) for _ in images]
    found = [tag_facts(tag, None if level == "all" else level, image, worktree, tree, commit, disk, saved)
             for (level, tag), saved in zip(images.items(), kept)]
    for (facts, outcomes), saved in zip(found, kept):
        level, lent = facts["level"], {}
        globs = evidence_files.get(str(level), []) if isinstance(evidence_files, dict) else evidence_files
        runs = lab_runs.of_build(disk.metrics, f"{image}:{facts['tag']}", facts["digest"] or "")
        facts["repeats"] = lab_runs.repeat_facts(disk.root, runs, facts["digest"] or "-",
                                                 lambda row_level, level=level: lab_runs.at_level(row_level, level), globs)
        for other, _ in found:
            if other is not facts and level and other["digest"] and facts["changed_since"] == other["changed_since"] == []:
                there = lab_runs.Saved({}, set(), {}, {})
                runs = lab_runs.of_build(disk.metrics, f"{image}:{other['tag']}", other["digest"])
                pairs = lab_runs.repeat_facts(disk.root, runs, other["digest"], lambda row_level, level=level: row_level == level, globs)
                facts["repeats"] = {key: found + pairs[key] for key, found in facts["repeats"].items()}
                rows_there = lab_runs.batch_outcomes(runs, other["digest"], lambda row_level, level=level: row_level == level, there)
                saved.reference_rows.update(there.reference_rows)
                for label, names in there.occurrences.items():
                    saved.occurrences.setdefault(label, set()).update(names)
                for name, settings in rows_there.items():
                    for setting, outcome in settings.items():
                        known = outcomes.setdefault(name, {})
                        if setting not in known or known[setting].unjudged and not outcome.unjudged:
                            known[setting] = outcome
                            if (name, setting) in there.logs:
                                saved.logs[name, setting] = there.logs[name, setting]
                                saved.seeds.pop((name, setting), None)
                            if (name, setting) in there.seeds:
                                saved.seeds[name, setting] = there.seeds[name, setting]
                            if not outcome.unjudged:
                                lent[other["tag"]] = lent.get(other["tag"], 0) + 1
        mine = [row for row in rows if level is None or row["level"] in (None, level)]
        relevant = [matrix.Superseded(entry["label"], entry["batch"], entry["reason"])
                    for entry in superseded if level is None or entry.get("level") in (None, level)]
        facts["matrix"] = lab_runs.compare_rows(mine, host_suite, outcomes, saved, attack_names(tree), relevant)
        facts["matrix"]["from_siblings"] = ", ".join(f"{n} rows ran on {tag} set to level {level}" for tag, n in lent.items())
    return [facts for facts, _ in found]


def scenario_facts(name: str, source: dict[str, Any], basis: str, worktrees: Path, personas: Path,
                   disk: Disk) -> dict[str, Any]:
    results = personas / source["personas"]
    rounds = persona_rounds(results) if results.is_dir() else []
    chosen, images = source[basis], source[basis]["images"]
    candidate = source.get("candidate")
    # A tag need not name its level (YubiKey's level 3 is `yk17`): the sources file says which it is.
    # Without this the gate judged the rounds of the tags that do and left that level's round out.
    by_tag = {tag: str(level) for tree in (source["record"], candidate or {})
              for level, tag in (tree.get("images") or {}).items() if tag and str(level) != "all"}
    rounds = [{**r, "level": r["level"] or by_tag.get(r["tag"])} for r in rounds]
    entry: dict[str, Any] = {"name": name, "title": source.get("title", name), "basis": basis,
                             "worktree": str(chosen["worktree"]), "image": source["image"], "images": images,
                             "persona_images": list(source["record"]["images"].values()),
                             "candidate_images": list(candidate["images"].values()) if candidate else [],
                             "rounds": rounds, "carried": carried_rounds(results), "error": None}
    worktree = worktrees / Path(chosen["worktree"]).expanduser()
    with tempfile.TemporaryDirectory(prefix="registry-") as tmp:
        tree, scratch = Path(tmp) / "tree", Path(tmp) / "scratch"
        tree.mkdir()
        try:
            entry.update(export_head(worktree, tree, chosen.get("ref", "HEAD")))
        except (subprocess.CalledProcessError, OSError) as exc:
            detail = getattr(exc, "stderr", None)
            entry["error"] = f"worktree not readable: {detail.decode().strip() if detail else exc}"
            return entry
        manifest = manifest_facts(tree)
        entry["manifest"] = manifest
        levels = tree_levels(tree, manifest, chosen.get("levels", []))
        entry["levels"], entry["default_level"] = levels, default_level(tree)
        entry["size"] = size_facts(tree, levels, scratch)
        entry["hints"] = hint_count(tree)
        known = manifest["checks"] and list(dict.fromkeys(
            [*manifest["checks"], *(i for ids in manifest["check_variants"].values() if isinstance(ids, list) for i in ids)]))
        entry["mutants"], rows = mutant_facts(tree, known, levels)
        entry["mutants"]["covers"] = level_coverage(rows, entry["size"], manifest["check_variants"], entry["default_level"])
        entry["evidence"] = evidence_facts(tree, manifest["checks"])
        entry["void"] = void_facts(tree)
        entry["run"] = run_facts(tree)
        entry["machines"] = machine_facts(tree)
        entry["margins"] = margin_facts(tree)
        entry["image_tags"] = image_tags(tree, source["image"], results, rounds)
        entry["on_disk"] = images_on_disk(images, source["image"], worktree, tree, entry["commit"], disk, rows,
                                          entry["mutants"]["host_suite"], manifest["evidence_files"],
                                          entry["mutants"].get("superseded", []))
    return entry


def build(sources: dict[str, Any], personas: Path, only: list[str] | None = None, *, of_record: bool = False,
          runs_root: Path = lab_runs.RUNS_ROOT) -> dict[str, Any]:
    """The registry. ``scenarios`` are the trees to judge: the candidate where a scenario has one,
    or the trees of record with ``of_record``. ``of_record`` in the result has the facts of record of
    the scenarios judged by their candidate; the persona preflight needs them until the promotion."""
    worktrees, disk = Path(sources["worktrees"]).expanduser(), read_disk(runs_root)
    judged, record = [], []
    for name, source in sources["scenarios"].items():
        if only is not None and name not in only:
            continue
        basis = "candidate" if source.get("candidate") and not of_record else "record"
        judged.append(scenario_facts(name, source, basis, worktrees, personas, disk))
        if basis == "candidate":
            record.append(scenario_facts(name, source, "record", worktrees, personas, disk))
    return {"schema": SCHEMA, "scenarios": judged, "of_record": record}


def dash(value: Any) -> str:
    return "n/a" if value is None else round_table.number(value)


def baseline_label(manifest: dict[str, Any]) -> str:
    baseline = manifest["baseline"]
    if baseline is None:
        return "none"
    if isinstance(baseline, dict):
        return ", ".join(f"L{level}: {len(ids)}" for level, ids in baseline.items())
    return str(len(baseline))


def mutants_label(mutants: dict[str, Any]) -> str:
    if not mutants["expected_files"]:
        return f"{mutants['patches']} patches, no EXPECTED"
    parts = [("" if level == "all" else f"L{level}: ") + ", ".join(f"{n} {v}" for v, n in sorted(c.items()))
             for level, c in sorted(mutants["counts"].items())]
    if mutants["unparsed"]:
        parts.append(f"{len(mutants['unparsed'])} lines unparsed")
    return f"{mutants['mutants']} ({'; '.join(parts)})"


def image_table(entries: list[dict[str, Any]]) -> list[str]:
    lines = ["## Images", "",
             "What this machine knows about the newest build of each judged tag. `Commit`: `unknown` when neither",
             "`lab build` nor a source copy beside the build log says what was built. Mutants: rows of EXPECTED with a",
             "verdict on this build, of all rows for the level; evicted, stopped and void runs judge nothing. Kit: labkit in the",
             "judged tree, from its own copy or from the name of the base image.", "",
             "| Scenario | Level | Tag | Commit | Digest | Kit | Reference runs passed | Starter runs failed | Mutants judged | Survivors | Unlike EXPECTED |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for entry in entries:
        for image in entry["on_disk"]:
            runs, found = image["matrix"], (image["digest"] or "none")[7:19] or "none"
            cells = [entry["title"], image["level"] or "-", f"`{image['tag']}`", (image["built_from"] or "unknown")[:7], found,
                     entry["void"]["kit_version"] or "none",
                     *(f"{image[role][good]} of {image[role]['passed'] + image[role]['failed']}"
                       for role, good in (("reference", "passed"), ("starter", "failed"))),
                     f"{runs['judged']} of {runs['expected']}", len(runs["survivors"]), len(runs["differs"])]
            lines.append("| " + " | ".join(map(str, cells)) + " |")
        if not entry["on_disk"]:
            lines.append(f"| {entry['title']} | - | no tag named yet |" + " |" * 8)
    return [*lines, ""]


def markdown(registry: dict[str, Any]) -> str:
    lines = [
        "# Scenario registry", "",
        "Generated by `factory/bin/registry` from the scenarios' HEAD commits and the persona summaries;",
        "do not edit. The map of names, worktrees and images is `registry-sources.yaml`, the full record is",
        "`registry.json`, the verdicts are in `GATE.md`. `Judged` says whether a row is the scenario's",
        "candidate or its tree of record; persona rounds run on the images of record.", "",
        "## Scenarios", "",
        "| Scenario | Judged | Branch | HEAD | Checks | Baseline | Typed lines, starter to reference | Hints | Mutants (from EXPECTED) |",
        "|---|---|---|---|---|---|---|---|---|"]
    ok = [entry for entry in registry["scenarios"] if not entry["error"]]
    for entry in registry["scenarios"]:
        if entry["error"]:
            lines.append(f"| {entry['title']} | {entry['basis']} | {entry['error']} |" + " |" * 6)
            continue
        manifest = entry["manifest"]
        checks = "no `scenario.yaml`" if not manifest["present"] else str(len(manifest["checks"] or []))
        sizes = ", ".join((f"L{s['level']}: " if s["level"] else "") + dash(s["typed"]) for s in entry["size"])
        lines.append(f"| {entry['title']} | {entry['basis']} | `{entry['branch']}` | `{entry['commit'][:7]}` | {checks} | "
                     f"{baseline_label(manifest)} | {sizes} | {dash(entry['hints'])} | {mutants_label(entry['mutants'])} |")
    lines += ["", "Typed lines follow `factory/personas/pace.py`: non-blank lines new or rewritten, moved code free,",
              "files under `tests/` left out. Mutants: `killed` = EXPECTED names a run check that fails on every",
              "setting, `sometimes` = on some settings only, `host_only` = only the host suite fails, `survives` =",
              "nothing fails. `harness` rows must not build and are no mutants. EXPECTED is a prediction in most trees, not a measurement.", "",
              *image_table(ok),
              "## Task size per file", "", "| Scenario | Level | Starter | Typed lines | Files |", "|---|---|---|---|---|"]
    for entry in ok:
        for size in entry["size"]:
            files = ", ".join(f"`{name}` {n}" for name, n in sorted(size["files"].items(), key=lambda f: (-f[1], f[0])))
            note = f" ({size['note']})" if size["note"] else ""
            tests = f"; not counted: {size['test_lines']} under `tests/`" if size["test_lines"] else ""
            lines.append(f"| {entry['title']} | {size['level'] or '-'} | {size['starter'] or 'none'} | {dash(size['typed'])} | "
                         f"{files}{tests}{note} |")
    lines += ["", "## Checks and baseline", "",
              "Bold: the untouched starter passes it (`baseline` in `scenario.yaml`; at every level where the",
              "baseline is given per level).", ""]
    for entry in ok:
        manifest = entry["manifest"]
        baseline = manifest["baseline"]
        common = set(baseline or []) if not isinstance(baseline, dict) else set.intersection(*map(set, baseline.values()))
        ids = ", ".join(f"**{c}**" if c in common else c for c in manifest["checks"] or []) or "not declared"
        lines.append(f"- {entry['title']}: {ids}")
    lines += ["", "## Persona rounds", "",
              "One row per image tag, oldest first. `First run` counts sessions whose first judged run passed",
              "(infrastructure failures are not judged runs). `n/a`: the summaries of that time do not record it.", "",
              "| Scenario | Image tag | Sessions | Passed | In budget | Median minutes at pass | Mean SUS | Hints taken | Rejected blocks | First run |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for entry in registry["scenarios"]:
        for r in entry["rounds"]:
            minutes = dash(r["median_minutes_at_pass"])
            if r["median_minutes_at_pass"] is not None and r["minutes_known"] < r["passed"]:
                minutes += f" ({r['minutes_known']} of {r['passed']} known)"
            current = " (current)" if r["tag"] in entry["persona_images"] else ""
            lines.append(f"| {entry['title']} | `{r['tag']}`{current} | {r['sessions']} | {r['passed']} | {r['passed_in_budget']} | "
                         f"{minutes} | {dash(r['mean_sus'])} | {r['hints_taken']} | {dash(r['blocks_rejected'])} | {r['first_run_passes']} |")
        if not entry["rounds"]:
            lines.append(f"| {entry['title']} | no round |" + " |" * 8)
    lines += ["", "## Image tags seen", "",
              "| Scenario | Image of record | Candidate | In persona rounds | In the tree's documents | In the recovered runs |",
              "|---|---|---|---|---|---|"]
    for entry in ok:
        cells = [entry["persona_images"], entry["candidate_images"], *entry["image_tags"].values()]
        lines.append(f"| {entry['title']} | " + " | ".join(", ".join(f"`{t}`" for t in c) or "none" for c in cells) + " |")
    return "\n".join(lines) + "\n"
