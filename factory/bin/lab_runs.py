"""What is on disk about an image: its builds, its control runs and its mutant matrix.

Reads the run directories `lab run` and `lab batch` leave under ``~/lab-runs`` and the JSON line
`lab build` prints, kept there as ``build*.log``. ``factory/bin/registry`` and
``factory/personas/preflight.py`` share this module, so both mean the same by "a reference run
of this build". An evicted, stopped or void run judges nothing and is counted as not run.
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
from labkit import matrix  # noqa: E402

RUNS_ROOT = Path.home() / "lab-runs"
# The image's own entrypoint, with at most variables before it (`QN_SEED=1 /workspace/...`).
GRADED_CMD_RE = re.compile(r"(?:[A-Za-z_]\w*=[\w.,:+-]*\s+)*/workspace/scripts/entrypoint\.sh")
ROLE_RES = {
    "reference": re.compile(r"(?:^|[-_/])(?:ref|reference)(?=\d|[-_/@]|$)"),
    "starter": re.compile(r"(?:^|[-_/])(?:starter(?=\d|[-_/@]|$)|start(?=\d))"),
}
# HALO's ref_plus_b1 is the reference with one fault put back: a mutant.
MUTANT_RE = re.compile(r"(?:^|[-_/])(?:mut(?:ant)?s?(?=[-_/@]|$)|ref(?:erence)?[-_]plus(?=[-_/@]|$))")
# `lab run` and `lab batch` write one level down, a parallel batch one level further.
METRICS_GLOBS = ("*/metrics.json", "*/*/metrics.json", "*/*/*/metrics.json")
# In a top directory of ~/lab-runs: somebody's trial of an image with firmware of their own. Its rows
# are in no EXPECTED, and one named "reference" there is not the scenario's.
TRIAL_MARK = "NOT_EVIDENCE"
BUILD_GLOBS = ("*build*.log", "*build*.out", "*build*.stdout", "*/*build*.log", "*/*build*.out",
               "*/*build*.txt", "_builds/*.json")
COMMITS_SEARCHED = 40
# park-flight ends a pod after copying its finished rows and writes status "parked"; those rows count.
KEPT = ("completed", "parked")
# Never read, not even to hash them; `lab build` does not upload them either.
SECRET_FILES = (".git-credentials", ".netrc")


NO_MUTANT = ("harness", "red_team", "solution")  # verdicts of EXPECTED rows that are counted apart


class Run(NamedTuple):
    """One graded run of the image, found on disk."""

    path: Path
    role: str  # "reference", "starter" or ""
    digest: str
    created: float
    exit_code: int | None
    results: dict[str, Any] | None
    level: str | None = None  # the level a batch row set in its environment (YubiKey: LAB_LEVEL=4)

    @property
    def void(self) -> bool:
        return self.exit_code == 3 or bool(self.results and self.results.get("void"))

    @property
    def matrix_only(self) -> bool:
        """The run went on where a graded one stops: a switch that only a pack sets (`run.matrix_only`)."""
        return bool(((self.results or {}).get("run") or {}).get("matrix_only"))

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


def role_of_row(label: str) -> str:
    """The same for a batch row ``<name>@<setting>``: ``starter_early_end`` is a mutant of the starter."""
    name = re.sub(r"(?:[-_][a-z]*\d+)+$", "", label.partition("@")[0])
    return {"ref": "reference", "reference": "reference", "starter": "starter"}.get(name, "")


def planned_rows(run_dir: Path) -> dict[str, str | None]:
    """{label: level its environment sets} of the batch a pod belongs to."""
    home = next((home for home in (run_dir, run_dir.parent) if (home / "ROWS.tsv").is_file()), None)
    rows: dict[str, str | None] = {}
    for line in (home / "ROWS.tsv").read_text(encoding="utf-8").splitlines() if home else []:
        if line.strip() and not line.startswith("#"):
            cells = line.split("\t")
            level = re.search(r"(?:^|\s)(?:\w+_)?LEVEL=(\w+)", cells[2] if len(cells) > 2 else "")
            rows[cells[0]] = level[1] if level else None
    return rows


def planned_seeds(run_dir: Path) -> dict[str, str]:
    """{label: the seed its environment sets} of the batch a pod belongs to: ``AQL_SEED=7`` gives 7."""
    home = next((home for home in (run_dir, run_dir.parent) if (home / "ROWS.tsv").is_file()), None)
    lines = (home / "ROWS.tsv").read_text(encoding="utf-8").splitlines() if home else []
    cells = [line.split("\t") for line in lines if line.strip() and not line.startswith("#")]
    found = {c[0]: re.search(r"(?:^|\s)(?:[A-Z0-9]+_)?SEED=(\d+)(?=\s|$)", c[2] if len(c) > 2 else "") for c in cells}
    return {label: match[1] for label, match in found.items() if match}


def reference_rows(run_dir: Path) -> set[str]:
    """Names of the batch rows that run exactly the tree of a ``reference`` row, in another environment."""
    home = next((home for home in (run_dir, run_dir.parent) if (home / "ROWS.tsv").is_file()), None)
    lines = (home / "ROWS.tsv").read_text(encoding="utf-8").splitlines() if home else []
    cells = [line.split("\t") for line in lines if line.strip() and not line.startswith("#")]
    trees = {c[0]: c[1].strip() for c in cells if len(c) > 1}
    ours = {tree for label, tree in trees.items() if role_of_row(label) == "reference"}
    return {label.partition("@")[0] for label, tree in trees.items() if tree in ours} - {matrix.REFERENCE}


class Saved(NamedTuple):
    """What a build's batches leave besides the outcomes."""

    logs: dict[tuple[str, str], Path]  # {(row name, setting): directory with the row's log.txt}
    reference_rows: set[str]           # names of rows that run the reference's own tree
    seeds: dict[tuple[str, str], str]  # {(row name, setting): the seed the judged row set}
    occurrences: dict[str, set[str]]   # {row label: batch names it was seen in, for SUPERSEDED}


def at_level(row_level: str | None, level: str | None) -> bool:
    """Whether a row counts for an image of ``level``; without either there is nothing to tell apart."""
    return level is None or row_level in (None, level)


def table_rows(path: Path) -> list[list[str]]:
    try:
        return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()[1:] if line]
    except OSError:
        return []


def table_exits(path: Path) -> dict[str, int]:
    """label -> exit code of a ``lab batch`` table."""
    return {row[0]: int(row[1]) for row in table_rows(path) if len(row) > 1 and re.fullmatch(r"-?\d+", row[1])}


def load_metrics(runs_root: Path) -> list[tuple[Path, dict[str, Any]]]:
    """(run directory, metrics.json) of every run on disk, without the marked trials."""
    trials = {mark.parent.name for mark in runs_root.glob(f"*/{TRIAL_MARK}")}
    found = ((path.parent, read_json(path)) for glob in METRICS_GLOBS for path in sorted(runs_root.glob(glob))
             if path.relative_to(runs_root).parts[0] not in trials)
    return [(run_dir, doc) for run_dir, doc in found if doc is not None]


def of_image(metrics: Iterable[tuple[Path, dict[str, Any]]], image: str) -> list[tuple[Path, dict[str, Any]]]:
    wanted = split_image(image)
    return [(run_dir, doc) for run_dir, doc in metrics if split_image(str(doc.get("image") or "")) == wanted]


def of_build(metrics: Iterable[tuple[Path, dict[str, Any]]], image: str, digest: str) -> list[tuple[Path, dict[str, Any]]]:
    """The runs of a tag, and those another tag of the repository recorded with exactly this digest: one
    build under two names. A run that recorded no digest belongs to its own tag only."""
    repository, tag = split_image(image)
    return [(run_dir, doc) for run_dir, doc in metrics for name in [split_image(str(doc.get("image") or ""))]
            if name[0] == repository and (name[1] == tag or digest and digest_of(doc.get("image_id")) == digest)]


def taken_by_digest(root: Path, mine: list[tuple[Path, dict[str, Any]]], image: str) -> dict[str, list[str]]:
    """{other tag: its completed runs} among the runs ``of_build`` gave."""
    found: dict[str, list[str]] = {}
    for run_dir, doc in mine:
        tag = split_image(str(doc["image"]))[1]
        if tag != split_image(image)[1] and doc.get("status") in KEPT:
            found.setdefault(tag, []).append(run_dir.relative_to(root).as_posix())
    return {tag: sorted(runs) for tag, runs in sorted(found.items())}


def find_runs(runs_root: Path, image: str, metrics: list[tuple[Path, dict[str, Any]]] | None = None) -> list[Run]:
    """Runs of this image tag that went through its own entrypoint, single and batch.

    ``metrics`` are taken as chosen (``of_build``); without them the disk is searched for the tag."""
    found = []
    for run_dir, doc in of_image(load_metrics(runs_root), image) if metrics is None else metrics:
        if doc.get("status") not in KEPT:
            continue
        digest, created = digest_of(doc.get("image_id")), float(doc.get("job_created") or 0)
        batch = run_dir / "output" / "batch"
        if batch.is_dir():
            levels = planned_rows(run_dir)
            for label, code in table_exits(batch / "table.tsv").items():
                found.append(Run(batch / label, role_of_row(label), digest, created, code,
                                 read_json(batch / label / "results.json"), levels.get(label)))
        elif GRADED_CMD_RE.fullmatch(str(doc.get("cmd") or "").strip()):
            name = run_dir.relative_to(runs_root).as_posix()
            found.append(Run(run_dir, role_of(name), digest, created, doc.get("exit_code"),
                             read_json(run_dir / "output" / "output" / "results.json")))
    return found


# ---------------------------------------------------------------- builds

class Build(NamedTuple):
    """One successful `lab build`, from the JSON line it prints."""

    log: Path
    image: tuple[str, str]
    digest: str
    created: float
    revision: str        # the commit `lab build` recorded, "" when it recorded none
    dirty: bool | None   # whether the sources differed from that commit, None when nobody could tell
    build_args: dict[str, str]


def load_builds(runs_root: Path) -> list[Build]:
    found = []
    for path in sorted({path for glob in BUILD_GLOBS for path in runs_root.glob(glob) if path.is_file()}):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith("{") or '"build"' not in line:
                continue
            try:
                doc = json.loads(line)
            except ValueError:
                continue
            if doc.get("command") == "build" and doc.get("ok") and digest_of(doc.get("digest")):
                found.append(Build(path, split_image(str(doc.get("image") or "")), digest_of(doc["digest"]),
                                   path.stat().st_mtime, str(doc.get("revision") or ""), doc.get("dirty"),
                                   dict(doc.get("build_args") or {})))
    return found


def git(worktree: Path, *args: str) -> str:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}
    return subprocess.run(["git", "-C", str(worktree), *args], check=True, capture_output=True, text=True, env=env).stdout


def commit_files(worktree: Path, commit: str) -> dict[str, str]:
    """{path: blob id} of a commit, without credential files."""
    out = {}
    for line in git(worktree, "ls-tree", "-r", "-z", commit).split("\0"):
        if line:
            meta, name = line.split("\t", 1)
            if name.rsplit("/", 1)[-1] not in SECRET_FILES:
                out[name] = meta.split()[2]
    return out


def directory_files(root: Path) -> dict[str, str]:
    """{path: blob id git would give it} of a directory, without credential files and `.git`."""
    out = {}
    for folder, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name != ".git"]
        for name in names + [name for name in folders if (Path(folder) / name).is_symlink()]:
            path = Path(folder) / name
            if name in SECRET_FILES or name == ".git":
                continue
            data = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
            out[path.relative_to(root).as_posix()] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return out


def differing(a: dict[str, str], b: dict[str, str]) -> list[str]:
    return sorted(name for name in a.keys() | b.keys() if a.get(name) != b.get(name))


def source_copy(build: Build) -> Path | None:
    """The sources somebody unpacked beside the build log."""
    return next((c for c in (build.log.parent / f"src-{build.image[0]}", build.log.parent / "src") if c.is_dir()), None)


def built_sources(build: Build, worktree: Path) -> tuple[dict[str, str] | None, str, str]:
    """(files the image was built from, their commit, how that is known).

    The commit `lab build` recorded is taken when the sources were clean. Otherwise the copy
    beside the build log (``src/`` or ``src-<image name>/``, unpacked before the build) is compared with the last commits
    of the branch. Without either nothing is known.
    """
    if build.revision:
        if build.dirty:
            return None, "", f"built from {build.revision[:7]} with uncommitted changes"
        try:
            commit = git(worktree, "rev-parse", "--verify", f"{build.revision}^{{commit}}").strip()
            how = "recorded by lab build" if build.dirty is False else "as the caller of lab build said"
            return commit_files(worktree, commit), commit, how
        except subprocess.CalledProcessError:
            return None, "", f"recorded commit {build.revision[:12]} is not in the worktree's repository"
    copy = source_copy(build)
    if copy is None:
        return None, "", "lab build recorded no commit and no source copy lies beside its log"
    if copy.stat().st_mtime > build.created:
        return None, "", "the source copy beside the build log is newer than the build"
    files = directory_files(copy)
    for commit in git(worktree, "rev-list", f"--max-count={COMMITS_SEARCHED}", "HEAD").split():
        if commit_files(worktree, commit) == files:
            return files, commit, "the source copy beside the build log is this commit"
    return files, "", f"the source copy beside the build log is none of the last {COMMITS_SEARCHED} commits"


def ignore_rules(text: str) -> list[tuple[bool, re.Pattern[str]]]:
    """(keeps, pattern) per line of a .dockerignore; a pattern also covers what lies below it."""
    rules = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        body = line.lstrip("!").strip("/").removeprefix("./")
        words = re.split(r"(\*\*/|\*\*|\*|\?)", body)
        wild = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
        rules.append((line.startswith("!"), re.compile("".join(wild.get(w, re.escape(w)) for w in words) + "(?:/.*)?")))
    return rules


def docker_ignored(path: str, rules: list[tuple[bool, re.Pattern[str]]]) -> bool:
    ignored = False
    for keeps, pattern in rules:
        if pattern.fullmatch(path):
            ignored = not keeps
    return ignored


def copy_sources(dockerfile: str) -> list[tuple[int, str]]:
    """(line number, source) of every COPY from the build context."""
    out = []
    for number, line in enumerate(dockerfile.splitlines(), 1):
        found = re.match(r"COPY +(?!.*--from)(?:--\S+ +)*(.+) +\S+$", line)
        out += [(number, source.strip("\"'").removeprefix("./").rstrip("/") or ".")
                for source in (found[1].split() if found else [])]
    return out


def reaches_image(path: str, dockerfile: str, ignore: str) -> bool:
    """Whether a file of the tree can change the image: the Dockerfile, or a copied file."""
    if path in ("docker/Dockerfile", ".dockerignore"):
        return True
    if docker_ignored(path, ignore_rules(ignore)):
        return False
    for _, source in copy_sources(dockerfile):
        pattern = "".join("[^/]*" if part.startswith("$") else re.escape(part).replace(r"\*", "[^/]*")
                          for part in re.split(r"(\$\{?\w+\}?)", source))
        if source == "." or re.fullmatch(pattern + "(?:/.*)?", path):
            return True
    return False


# ---------------------------------------------------------------- what one image has on disk

def newest_build(tag_image: tuple[str, str], builds: list[Build], runs: list[Run]) -> tuple[str, Build | None]:
    """(digest, build) of the last push of a tag, as far as this disk knows.

    One build may be on disk twice, in ``_builds/`` and in the caller's log, or built again from the clean
    commit with the same digest: the record that says more about the sources is taken."""
    known = [b for b in builds if b.image == tag_image]
    last = max(known, key=lambda b: b.created, default=None)
    later = [r for r in runs if r.digest and r.digest not in {b.digest for b in known}
             and (last is None or r.created > last.created)]
    if later:
        return max(later, key=lambda r: r.created).digest, None
    same = [b for b in known if last and b.digest == last.digest]
    if not last:
        return "", None
    return last.digest, max(same, key=lambda b: (bool(b.revision and not b.dirty), bool(b.revision),
                                                 source_copy(b) is not None, b.created))


def role_facts(runs: list[Run], role: str) -> dict[str, Any]:
    mine = [run for run in runs if run.role == role]
    judged = [run for run in mine if not run.void]
    graded = [run for run in judged if not run.matrix_only]
    return {"passed": sum(run.exit_code == 0 for run in judged), "failed": sum(run.exit_code != 0 for run in judged),
            "void": len(mine) - len(judged),
            "failed_run": next((str(run.path) for run in judged if run.exit_code != 0), None),
            "matrix_only": len(judged) - len(graded),  # judged, but no measure of what the firmware passes
            "passed_ids": [list(ids) for ids in sorted({tuple(sorted(run.passed_ids)) for run in graded if run.results})]}


def drawn(results: dict[str, Any]) -> str:
    """What a run says it drew (seed, phase) and which pack's switch it had: two runs that differ here are no pair."""
    run = results.get("run") or {}
    return json.dumps({k: v for k, v in run.items() if re.search(r"seed|phase|matrix_only", k)}, sort_keys=True)


def evidence_hashes(row: Path, globs: Iterable[str]) -> tuple[dict[str, str], list[str]]:
    """({file: sha256} of the evidence a row saved below its ``output/``, the globs that match nothing)."""
    out, missing = row / "output", []
    hashes: dict[str, str] = {}
    for pattern in globs:
        files = [p for p in sorted(out.glob(pattern)) if p.is_file()] if out.is_dir() else []
        if not files:
            missing.append(pattern)
        for path in files:
            with path.open("rb") as stream:
                hashes[path.relative_to(out).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    return hashes, missing


def repeat_facts(runs_root: Path, metrics: list[tuple[Path, dict[str, Any]]], digest: str,
                 wanted: Callable[[str | None], bool], globs: list[str]) -> dict[str, Any]:
    """Whether two reference rows of one batch with the same tree and environment left the same evidence.

    Rows of two batches are no pair: ``lab batch --env`` is written down nowhere, so their environments may
    differ unseen. ``same``: pairs with equal hashes; ``differ``: pairs with the files that differ;
    ``no_evidence``: pairs without a file for a glob; ``unnamed``: pairs of a scenario that names no evidence."""
    groups: dict[tuple[str, ...], list[Path]] = {}
    for run_dir, doc in sorted(metrics, key=lambda m: float(m[1].get("job_created") or 0)):
        if doc.get("status") not in KEPT or digest_of(doc.get("image_id")) != digest:
            continue
        home = next((home for home in (run_dir, run_dir.parent) if (home / "ROWS.tsv").is_file()), None)
        levels = planned_rows(run_dir)
        for line in (home / "ROWS.tsv").read_text(encoding="utf-8").splitlines() if home else []:
            label, tree, env = (line.split("\t") + ["", ""])[:3]
            row = run_dir / "output/batch" / label
            if line.startswith("#") or role_of_row(label) != "reference" or not wanted(levels.get(label)):
                continue
            results = read_json(row / "results.json")
            if results and not results.get("void"):
                groups.setdefault((str(home), tree.strip(), " ".join(sorted(env.split())), drawn(results)), []).append(row)
    facts: dict[str, Any] = {"same": [], "differ": [], "no_evidence": [], "unnamed": []}
    for rows in groups.values():
        for other in rows[1:]:
            pair = [path.relative_to(runs_root).as_posix().replace("/output/batch/", " ") for path in (rows[0], other)]
            (a, no_a), (b, no_b) = evidence_hashes(rows[0], globs), evidence_hashes(other, globs)
            if not globs:
                facts["unnamed"].append({"pair": pair, "files": []})
            elif no_a or no_b:
                facts["no_evidence"].append({"pair": pair, "files": sorted({*no_a, *no_b})})
            else:
                files = differing(a, b)
                facts["differ" if files else "same"].append({"pair": pair, "files": files or sorted(a)})
    return facts


def batch_outcomes(metrics: list[tuple[Path, dict[str, Any]]], digest: str,
                   wanted: Callable[[str | None], bool] = lambda row_level: True,
                   saved: Saved | None = None) -> dict[str, dict[str, matrix.Outcome]]:
    """{mutant: {setting: outcome}} over all batches of a build; a later judged row replaces an earlier one.

    Every row of a batch is in it, also those a stopped pod never returned. ``wanted`` chooses rows by
    the level they set. ``saved`` receives where the logs are and which rows run the reference.
    """
    found: dict[str, dict[str, matrix.Outcome]] = {}
    seeds: dict[str, str] = {}

    def note(label: str, outcome: matrix.Outcome, home: Path | None = None) -> None:
        match = re.fullmatch(matrix.DEFAULT_LABEL, label)
        if match:
            settings, setting = found.setdefault(match["mutant"], {}), match["setting"] or ""
            if not outcome.unjudged or setting not in settings or settings[setting].unjudged:
                settings[setting] = outcome
                if saved is not None and home:
                    saved.logs[match["mutant"], setting] = home
                    saved.seeds.pop((match["mutant"], setting), None)
                    if label in seeds:
                        saved.seeds[match["mutant"], setting] = seeds[label]

    for run_dir, doc in sorted(metrics, key=lambda m: float(m[1].get("job_created") or 0)):
        if ".lab-batch/" not in str(doc.get("cmd")) or digest_of(doc.get("image_id")) not in ("", digest):
            continue
        planned, seeds = planned_rows(run_dir), planned_seeds(run_dir)
        aliases = matrix.batch_names(run_dir)
        table = table_rows(run_dir / "output/batch/table.tsv") \
            if doc.get("status") in KEPT and digest_of(doc.get("image_id")) else []
        if saved is not None:
            saved.reference_rows.update(reference_rows(run_dir))
            for label in [*planned, *(row[0] for row in table if row)]:
                saved.occurrences.setdefault(label, set()).update(aliases)
        for label, row_level in planned.items():
            if wanted(row_level):
                note(label, matrix.Outcome(unjudged="not run", batches=aliases))
        for row in table:
            if len(row) > 2 and wanted(planned.get(row[0])):
                outcome = matrix.read_outcome(run_dir / "output/batch" / row[0] / "results.json", row[2])
                note(row[0], outcome._replace(batches=aliases), run_dir / "output/batch" / row[0])
    return found


def harness_facts(row: dict[str, Any], outcomes: dict[str, dict[str, matrix.Outcome]], host: frozenset[str],
                  saved: dict[tuple[str, str], Path]) -> dict[str, Any]:
    """Whether the runs show what a row that must not build claims.

    ``shown``: red at every judged setting, for the build alone, and every log quotes something only
    this row's sources have (a control row's log must not have it). That is the proof that the build
    was tried on them: a pack that ran the image's starter instead is red or green for other reasons.
    """
    def words(name: str, setting: str) -> str:
        home = saved.get((name, setting))
        files = [home / part for part in ("log.txt", "results.json")] if home else []
        return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in files if f.is_file())

    label = row["name"] + (f"@{row['variant']}" if row.get("variant") else "")
    judged = {s: o for s, o in outcomes.get(row["name"], {}).items()
              if not o.unjudged and (not row.get("variant") or s == row["variant"])}
    fact = {"name": label, "level": row["level"], "status": "not_run", "why": "no judged run on this build"}
    if not judged:
        return fact
    if row["class"] == "build":  # the row names no check: GhostTag has none for the build
        wrong = ["it was built"] if any(o.built for o in judged.values()) else []
    else:
        wrong = list(matrix.classify(label, matrix.Expectation(frozenset(row["always"]), frozenset()), judged,
                                     sorted(judged), host).problems)
    if wrong:
        return {**fact, "status": "wrong", "why": "; ".join(wrong)}
    control = "\n".join(words(name, s) for name, s in saved if name in (matrix.REFERENCE, matrix.STARTER))
    marks = [mark for mark in row.get("marks") or [] if mark not in control]
    quoted = [next((mark for mark in marks if mark in words(row["name"], s)), None) for s in judged]
    if None in quoted:
        return {**fact, "status": "not_own", "why": "the log quotes nothing that only this row's sources have"}
    return {**fact, "status": "shown", "why": f"the build log quotes {quoted[0]!r}"}


def plain(name: str) -> str:
    """One spelling of an attack's name: a pack may write ``redteam_timeline`` for ``redteam/timeline.patch``."""
    return re.sub(r"^red_?team_", "", name.replace("-", "_"))


def at_fixed_seeds(rows: list[dict[str, Any]], outcomes: dict[str, dict[str, matrix.Outcome]],
                   seeds: dict[tuple[str, str], str]) -> dict[str, list[str]]:
    """Leave of each attack whose row names seeds (rule 8 of the gate) only the runs at those seeds.

    Such an attack passes a rare draw by chance, which a native table covers. ``missing``: named seeds
    without a verdict; ``passed_elsewhere``: passes at other seeds, which are not judged but are said."""
    facts: dict[str, list[str]] = {"rows": [], "missing": [], "passed_elsewhere": []}
    for row in rows:
        wanted, name = row.get("seeds"), row["name"]
        if not wanted:
            continue
        runs = outcomes.get(name, {})
        kept = {s: o for s, o in runs.items() if seeds.get((name, s)) in wanted}
        judged = {seeds[name, s] for s, o in kept.items() if not o.unjudged}
        facts["rows"].append(f"{name} at {', '.join(wanted)}")
        facts["missing"] += [f"{name} at seed {seed}" for seed in wanted if seed not in judged]
        facts["passed_elsewhere"] += [f"{name}@{s} (seed {seeds.get((name, s), 'not in its row')})" for s, o in sorted(runs.items())
                                      if s not in kept and not o.unjudged and o.built and not o.blocking]
        if runs:
            outcomes[name] = kept
    return facts


def compare_rows(rows: list[dict[str, Any]], host_suite: Iterable[str],
                 outcomes: dict[str, dict[str, matrix.Outcome]],
                 saved: Saved | None = None, attacks: Iterable[str] = (),
                 superseded: Iterable[matrix.Superseded] = ()) -> dict[str, Any]:
    """EXPECTED rows against the judged rows of a build, by the rules of ``labkit.matrix``.

    The facts of the mutants (``tally_rows``) and beside them, in no mutant count: ``harness``, rows that
    must not build; ``red_team``, rows of attacks; ``solutions``, rows that must pass. ``red_passes`` are
    runs of an attack that passed, whatever EXPECTED says about it or whether it has a row: attacks are
    the rows of that class and the names in ``attacks``. A setting at which the reference itself is void says
    nothing about a mutant: ``void_settings``, and the rows not judged for it are ``void_rows``.
    Runs without a line in EXPECTED are ``without_row``, or ``reference_rows`` when they run the
    reference's own tree and pass.
    """
    host = frozenset(host_suite)
    saved = saved or Saved({}, set(), {}, {})
    seen = {label: set(names) for label, names in saved.occurrences.items()}
    for mutant, runs in outcomes.items():
        for setting, outcome in runs.items():
            seen.setdefault(f"{mutant}@{setting}" if setting else mutant, set()).update(outcome.batches)
    row_names = {row["name"] for row in rows}
    superseded_entries = [entry for entry in superseded if entry.label.partition("@")[0] in row_names]
    matched: list[matrix.Superseded] = []
    absent: list[matrix.Superseded] = []
    missing: list[tuple[str, str]] = []
    if superseded_entries:
        outcomes, matched, absent, missing = matrix.supersede_rows(outcomes, superseded_entries, seen)
    outcomes, retired, _ = matrix.retire_rows(outcomes, list(superseded), row_names, seen)
    matched = matched + retired
    kinds: dict[str, list[dict[str, Any]]] = {kind: [r for r in rows if r["verdict"] == kind] for kind in NO_MUTANT}
    mutants = [row for row in rows if row["verdict"] not in NO_MUTANT]
    harness = [harness_facts(row, outcomes, host, saved.logs) for row in kinds["harness"]]
    names = {row["name"] for row in rows}
    control = outcomes.get(matrix.REFERENCE, {})
    void = sorted(s for s, o in control.items() if o.unjudged == "void" and set(control) != {s})
    void_rows = sorted(f"{name}@{s}" for name in names for s in void if s in outcomes.get(name, {}))
    outcomes = {name: {s: o for s, o in runs.items() if s not in void} for name, runs in outcomes.items()}

    fixed = at_fixed_seeds(kinds["red_team"], outcomes, saved.seeds)
    red = {row["name"] for row in kinds["red_team"]} | {name for name in outcomes if plain(name) in set(attacks)}
    red_passes = {name: sorted(s or "-" for s, o in outcomes.get(name, {}).items() if not o.unjudged and o.built and not o.blocking)
                  for name in sorted(red)}
    solutions = {row["name"]: [o for o in outcomes.get(row["name"], {}).values() if not o.unjudged] for row in kinds["solution"]}
    facts = {**tally_rows(mutants, outcomes, host, red), "harness": harness,
             "red_team": tally_rows(kinds["red_team"], outcomes, host, red, own_settings=True),
             "seeds": fixed, "red_passes": [f"{name} at {', '.join(at)}" for name, at in red_passes.items() if at],
             "solutions": {"passed": sorted(n for n, runs in solutions.items() if runs and not any(o.blocking for o in runs)),
                           "failed": sorted(n for n, runs in solutions.items() if any(o.blocking for o in runs)),
                           "not_run": sorted(n for n, runs in solutions.items() if not runs)},
             "void_settings": void, "void_rows": void_rows}
    starter = {o.print_ for o in outcomes.get(matrix.STARTER, {}).values() if not o.unjudged}
    facts["like_starter"] = sorted(name for name in names if any(
        not o.unjudged and o.print_ in starter for o in outcomes.get(name, {}).values()))
    strangers = set(outcomes) - names - {matrix.REFERENCE, matrix.STARTER}
    ours = {name: [o for o in outcomes[name].values() if not o.unjudged] for name in strangers & saved.reference_rows}
    facts["reference_rows"] = sorted(name for name, judged in ours.items() if judged and not any(o.blocking for o in judged))
    facts["without_row"] = sorted(name for name in strangers if name not in ours or any(o.blocking for o in ours[name]))
    facts["superseded"] = len(matched)
    facts["superseded_rows"] = [f"{entry.label} at {entry.batch}" for entry in matched]
    facts["superseded_problems"] = [f"SUPERSEDED names no row: {entry.label} at {entry.batch}" for entry in absent]
    facts["differs"].extend(f"{name}: superseded and not flown again{(' at ' + setting) if setting else ''}"
                            for name, setting in missing)
    return facts


def tally_rows(rows: list[dict[str, Any]], outcomes: dict[str, dict[str, matrix.Outcome]], host: frozenset[str],
               red: set[str], own_settings: bool = False) -> dict[str, Any]:
    """How many of the rows were judged, and which were not as EXPECTED says.

    ``survivors``: EXPECTED names failing checks and the run passed. ``differs``: it failed, but
    not as EXPECTED says. A row without a verdict is not a difference; it is ``not_run``. ``partial``: not
    judged at every setting of the mutants; ``own_settings`` asks that of no row. ``one_setting``: judged at
    one only, which cannot show a kill on every seed or phase.
    A mutant whose fault shows at one seed only is run there in place of a shared setting (GhostTag's
    ``arch_rollover_page_one@s3`` beside 44 rows ``@s1``): a setting that one mutant alone was run at is asked
    of no other, and that mutant is whole when it was judged at as many settings as the others share.
    A setting with a row of its own (GhostTag's ``name@keep``) is judged by that row and asked of no other
    mutant; such a row counts as a second setting only for a mutant without a general row.
    GhostTag's rows name the checks that must fail; others may fail too and are in ``more_failed``.
    The passes of an attack (``red``) are not repeated here.
    """
    facts: dict[str, Any] = {"expected": 0, "judged": 0, "not_run": [], "partial": [], "one_setting": [], "survivors": [],
                             "differs": [], "more_failed": []}
    names = {row["name"] for row in rows}
    general = {row["name"] for row in rows if not row.get("variant")}
    own = {(row["name"], row["variant"]) for row in rows if row.get("variant")}
    settings = set() if own_settings else \
        {s for name in names for s in outcomes.get(name, {})} - {variant for _, variant in own}
    count = collections.Counter(s for name in names for s in outcomes.get(name, {}))
    shared = {s for s in settings if count[s] > 1} or settings
    seen: dict[str, set[str]] = {}
    for row in rows:
        if row["class"] == "not_applicable":
            continue
        facts["expected"] += 1
        runs, variant = outcomes.get(row["name"], {}), row.get("variant")
        runs = {s: o for s, o in runs.items() if (s == variant if variant else (row["name"], s) not in own)}
        judged = {s: o for s, o in runs.items() if not o.unjudged}
        label = row["name"] + (f"@{variant}" if variant else "")
        if not judged:
            facts["not_run"].append(label)
            continue
        facts["judged"] += 1
        if not variant or row["name"] not in general:
            seen.setdefault(row["name"], set()).update(judged)
        if not variant and settings - set(judged) and len(judged) < len(settings & shared):
            facts["partial"].append(label)
        declared = (row["class"] or "").replace("_", "-")
        more = frozenset().union(*(o.failed for o in judged.values())) - set(row["always"]) if row.get("at_least") else frozenset()
        if more:
            facts["more_failed"].append(label)
        want = matrix.Expectation(frozenset(row["always"]), frozenset(row["sometimes"]) | more,
                                  declared if declared == matrix.HOST_ONLY
                                  or declared in matrix.DECLARED and not row["always"] else "",
                                  any=frozenset(row.get("any") or ()))
        suite = host | set(row["always"]) if row["class"] == "suite" else host  # the row names the suite's check
        wrong = list(matrix.classify(label, want, judged, sorted(judged), suite).problems)
        passing = [s for s, o in judged.items() if not o.blocking]
        if passing and (row["always"] or row.get("any") or row["name"] in red):
            if row["name"] not in red:
                facts["survivors"].append(f"{label} at {', '.join(sorted(s or '-' for s in passing))}")
        elif wrong:
            facts["differs"].append(f"{label}: {'; '.join(wrong)}")
    facts["one_setting"] = sorted(name for name, at in seen.items() if len(at) == 1)
    return facts


def image_facts(runs_root: Path, image: str, metrics: list[tuple[Path, dict[str, Any]]],
                builds: list[Build], level: str | None = None,
                saved: Saved | None = None) -> tuple[dict[str, Any], Build | None, dict[str, dict[str, matrix.Outcome]]]:
    """(facts for registry.json, the build, matrix outcomes) of the newest build of a tag."""
    digest, build = newest_build(split_image(image), builds, find_runs(runs_root, image, of_image(metrics, image)))
    mine = of_build(metrics, image, digest)
    runs = find_runs(runs_root, image, mine)
    here = [run for run in runs if run.digest and run.digest == digest and at_level(run.level, level)]
    stopped = [doc for _, doc in mine if doc.get("status") not in KEPT]
    return ({"digest": digest or None, "build_log": str(build.log) if build else None,
             "older_digests": len({r.digest for r in runs if r.digest} | {b.digest for b in builds
                                  if b.image == split_image(image)}) - bool(digest),
             "by_digest": taken_by_digest(runs_root, mine, image), "stopped_runs": len(stopped), "reference": role_facts(here, "reference"),
             "starter": role_facts(here, "starter")},
            build, batch_outcomes(mine, digest, lambda row_level: at_level(row_level, level), saved) if digest else {})
