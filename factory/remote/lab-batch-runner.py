#!/usr/bin/env python3
"""In-pod half of `lab batch`: run many firmware rows one after the other in one container.

`lab batch` ships this file inside the pack; nothing is installed on the cluster or in the
images. Standard library only.

ROWS.tsv, one row per line (blank lines and lines starting with # are skipped):

    label<TAB>tree<TAB>K=V K=V ...

    label   names the row and its result directory: letters, digits and . _ @ = + -
    tree    a directory of the pack holding a whole firmware tree (its CMakeLists.txt or
            Makefile at the top), or
            `base=DIR overlay=DIR [overlay=DIR ...]`: the files of each overlay are copied over
            the base; an overlay's `.lab-delete` lists (one per line) base files to remove
    K=V     environment of this row's entrypoint (optional; quote values with spaces)

For every row: fresh copy of the tree to --firmware, the image's entrypoint with the row's
environment, then results.json, report.html and log.txt are saved in OUTPUT/batch/<label>/ and
one line is added to OUTPUT/batch/table.tsv. A row that ends without pass or fail (void, crash,
timeout, inconsistent) also leaves its logs and Renode scripts in OUTPUT/batch/<label>/evidence/:
such a row may not come back, and only its logs say why it judged nothing. Between rows every process the row left behind is
killed and everything it added to the scratch directories is removed.

Exit code: 0 when every row was attempted (failing firmware is a result), 4 when rows were not
run (time budget) or the batch could not work, 2 for a bad rows file.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

LABEL_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._@=+-]{0,99}")
ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
COLUMNS = ("label", "exit", "verdict", "failed", "seconds", "peak_mib")
DELETE_LIST = ".lab-delete"
# Several entrypoints take the image's starter when the firmware directory has no build file at
# its top. GhostTag's nine attack trees, copied one level too deep, ran as the starter in every
# gt20 matrix run and were counted as nine killed mutants.
BUILD_FILES = ("CMakeLists.txt", "Makefile")
# Each table line is also printed with this mark: when a pod dies (out of memory, evicted) no
# file comes back, but its log does, and the client rebuilds the table from it.
ROW_MARK = "@@LAB_BATCH_ROW@@ "
MIN_ROW_S = 5.0
EVIDENCE = (".log", ".out", ".err", ".resc", ".json", ".txt", ".csv")
EVIDENCE_HEAD, EVIDENCE_TAIL = 1 << 20, 4 << 20  # of each file; the end of a run is what a void row is about
EVIDENCE_TOTAL = 64 << 20


class BadRows(ValueError):
    pass


class Row(NamedTuple):
    label: str
    base: str
    overlays: tuple[str, ...]
    env: dict[str, str]


def parse_env(text: str) -> dict[str, str]:
    env = {}
    for item in shlex.split(text):
        key, sep, value = item.partition("=")
        if not sep or not ENV_RE.fullmatch(key):
            raise ValueError(f"environment must be KEY=VALUE, got {item!r}")
        env[key] = value
    return env


def parse_tree(text: str) -> tuple[str, tuple[str, ...]]:
    if "base=" not in text and "overlay=" not in text:
        return text, ()
    base, overlays = "", []
    for item in text.split():
        key, _, value = item.partition("=")
        if key == "base" and value and not base:
            base = value
        elif key == "overlay" and value:
            overlays.append(value)
        else:
            raise ValueError(f"tree must be DIR or `base=DIR overlay=DIR`, got {text!r}")
    if not base:
        raise ValueError(f"tree has an overlay and no base: {text!r}")
    return base, tuple(overlays)


def parse_rows(text: str, pack: Path | None = None) -> list[Row]:
    """The rows of a ROWS.tsv; every mistake is reported at once, before any row runs."""
    rows: list[Row] = []
    problems: list[str] = []
    seen: set[str] = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        fields = line.split("\t")
        try:
            if len(fields) not in (2, 3):
                raise ValueError("need label<TAB>tree[<TAB>K=V ...]")
            label = fields[0].strip()
            if not LABEL_RE.fullmatch(label):
                raise ValueError(f"bad label {label!r}")
            if label in seen:
                raise ValueError(f"label {label!r} is used twice")
            seen.add(label)
            base, overlays = parse_tree(fields[1].strip())
            for rel in (base, *overlays):
                path = Path(rel)
                if not rel or path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"tree path must be relative and inside the pack: {rel!r}")
                if pack is not None and not (pack / path).is_dir():
                    raise ValueError(f"no directory {rel!r} in the pack")
            if pack is not None and not any((pack / rel / name).is_file()
                                            for rel in (base, *overlays) for name in BUILD_FILES):
                raise ValueError(f"{fields[1].strip()!r} has no {' or '.join(BUILD_FILES)} at its top: "
                                 "the entrypoint would run the image's starter instead")
            rows.append(Row(label, base, overlays, parse_env(fields[2]) if len(fields) == 3 else {}))
        except ValueError as exc:
            problems.append(f"line {number}: {exc}")
    if not rows and not problems:
        problems.append("no rows")
    if problems:
        raise BadRows("; ".join(problems))
    return rows


def remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def install_firmware(pack: Path, row: Row, firmware: Path) -> None:
    firmware.mkdir(parents=True, exist_ok=True)
    for entry in firmware.iterdir():
        remove(entry)
    shutil.copytree(pack / row.base, firmware, symlinks=True, dirs_exist_ok=True)
    for name in row.overlays:
        overlay = pack / name
        doomed = overlay / DELETE_LIST
        if doomed.is_file():
            for rel in filter(None, (line.strip() for line in doomed.read_text().splitlines())):
                target = firmware / rel
                if Path(rel).is_absolute() or ".." in Path(rel).parts or not os.path.lexists(target):
                    raise ValueError(f"{name}/{DELETE_LIST} names {rel!r}, which the base does not have")
                remove(target)
        shutil.copytree(overlay, firmware, symlinks=True, dirs_exist_ok=True,
                        ignore=lambda d, names, top=str(overlay): [DELETE_LIST] if d == top else [])


def become_subreaper() -> None:
    """Orphans of a row (daemonised by firmware tests, say) become our children, so
    descendants() finds them. Linux prctl PR_SET_CHILD_SUBREAPER."""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0)
    except (OSError, AttributeError):
        pass


def descendants() -> list[int]:
    children: dict[int, list[int]] = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            line = Path("/proc", entry, "stat").read_bytes().decode(errors="replace")
        except OSError:
            continue
        parent = int(line.rpartition(")")[2].split()[1])
        children.setdefault(parent, []).append(int(entry))
    found, queue = [], [os.getpid()]
    while queue:
        for pid in children.get(queue.pop(), []):
            found.append(pid)
            queue.append(pid)
    return found


def kill_descendants(wait_s: float = 10.0) -> None:
    deadline = time.monotonic() + wait_s
    while True:
        for pid in descendants():
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            pass
        if not descendants():
            return
        if time.monotonic() > deadline:
            raise RuntimeError("processes of the row are still alive after SIGKILL")
        time.sleep(0.05)


class Scratch:
    """Remembers what the scratch directories held before the first row; clean() removes the rest."""

    def __init__(self, dirs: list[Path], keep: Path) -> None:
        self.keep = keep.resolve()
        self.before = {d: set(os.listdir(d)) if d.is_dir() else set() for d in dirs}

    def added(self) -> list[Path]:
        """What the row put into the scratch directories."""
        return [d / name for d, names in self.before.items() if d.is_dir()
                for name in sorted(set(os.listdir(d)) - names) if (d / name).resolve() != self.keep]

    def clean(self) -> None:
        for directory, names in self.before.items():
            if not directory.is_dir():
                continue
            for name in set(os.listdir(directory)) - names:
                path = directory / name
                if path.resolve() != self.keep:
                    remove(path)


def keep_evidence(sources: list[Path], target: Path) -> None:
    """Copy the text files below ``sources`` to ``target`` + their absolute path.

    The row's own user may have written there: no link is followed and only regular files are read.
    Build trees are left out. A long file keeps its beginning and its end.
    """
    found = []
    for source in sources:
        if source.is_symlink():
            continue
        if source.is_file():
            found.append(source)
        for top, dirs, files in os.walk(source):
            if "CMakeCache.txt" in files:
                dirs.clear()
                files = [name for name in files if name.endswith(".log")]
            found += [Path(top, name) for name in files]
    left = EVIDENCE_TOTAL
    for path in found:
        if path.suffix not in EVIDENCE:
            continue
        try:
            handle = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")
        except OSError:
            continue
        with handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode):
                continue
            data = handle.read(EVIDENCE_HEAD + EVIDENCE_TAIL)
            if info.st_size > len(data):
                handle.seek(-EVIDENCE_TAIL, os.SEEK_END)
                cut = info.st_size - EVIDENCE_HEAD - EVIDENCE_TAIL
                data = data[:EVIDENCE_HEAD] + f"\n[lab-batch: {cut} bytes left out]\n".encode() + handle.read(EVIDENCE_TAIL)
        if len(data) > left:
            print(f"lab-batch: evidence of {target.parent.name} is over {EVIDENCE_TOTAL >> 20} MiB, "
                  f"without {path}", flush=True)
            continue
        left -= len(data)
        copy = target / path.relative_to("/")
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(data)


def memory_now(cgroup: Path) -> int | None:
    """Bytes the container cannot give back (usage without inactive file cache)."""
    try:
        usage = int((cgroup / "memory.current").read_text())
        detail = (cgroup / "memory.stat").read_text()
    except (OSError, ValueError):
        return None
    match = re.search(r"^inactive_file (\d+)$", detail, re.M)
    return max(0, usage - int(match.group(1))) if match else usage


def judge(results: Path, code: int) -> tuple[str, list[str]]:
    """Verdict and failed check ids of a row that ended by itself."""
    try:
        doc = json.loads(results.read_text(encoding="utf-8", errors="replace"))
        failed = [str(c["id"]) for c in doc["checks"] if c.get("passed") is False]
        if doc.get("void") or doc.get("verdict") == "void":
            return "void", failed
        verdict = "pass" if doc["passed"] else "fail"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "crash", []  # no usable results.json: the entrypoint broke, nobody was judged
    # Contract: 0 pass, 1 fail. Anything else and the two disagree about the verdict.
    return (verdict if (code == 0) == (verdict == "pass") else "inconsistent"), failed


def run_row(row: Row, args: argparse.Namespace, limit_s: float, save: Path,
            scratch: Scratch) -> tuple[str, str, list[str], float, str]:
    install_firmware(args.pack, row, args.firmware)
    env = dict(os.environ, **row.env)
    if args.id:
        env["LAB_RUN_ID"] = f"{args.id}/{row.label}"
    peak = memory_now(args.cgroup)
    start = time.monotonic()
    timed_out = False
    with (save / "log.txt").open("wb") as log:
        proc = subprocess.Popen(["bash", "-c", args.cmd], stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, env=env, start_new_session=True)
        while True:
            try:
                code = proc.wait(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                now = memory_now(args.cgroup)
                if now is not None:
                    peak = max(peak or 0, now)
                if time.monotonic() - start > limit_s:
                    timed_out = True
                    os.killpg(proc.pid, signal.SIGKILL)
                    code = proc.wait()
                    break
    seconds = time.monotonic() - start
    for name in ("results.json", "report.html"):
        if (args.output / name).is_file():
            shutil.copyfile(args.output / name, save / name)
    if args.full_output:
        shutil.copytree(args.output, save / "output", symlinks=True,
                        ignore=lambda d, names: ["batch"] if Path(d) == args.output else [])
    verdict, failed = judge(save / "results.json", code)
    if timed_out:
        verdict, failed = "timeout", []
    if verdict not in ("pass", "fail"):
        kill_descendants()  # nothing of the row may still write, or swap a file for a link
        keep_evidence(scratch.added(), save / "evidence")
    code = 128 - code if code < 0 else code
    return str(code), verdict, failed, seconds, "-" if peak is None else str(round(peak / 2**20))


def table_line(label: str, code: str = "-", verdict: str = "not-run", failed: list[str] | None = None,
               seconds: float | None = None, peak: str = "-") -> str:
    return "\t".join((label, code, verdict, ",".join(failed or []) or "-",
                      "-" if seconds is None else f"{seconds:.0f}", peak))


def run_batch(rows: list[Row], args: argparse.Namespace) -> int:
    start = time.monotonic()
    batch = args.output / "batch"
    batch.mkdir(parents=True, exist_ok=True)
    # The rows' own code runs as another user in the same container: it must reach neither the
    # firmware of later rows nor the results of earlier ones.
    os.chmod(batch, 0o700)
    os.chmod(args.pack, 0o700)
    become_subreaper()
    scratch = Scratch([args.output, *args.scratch], batch)
    not_run = 0
    broken = False
    with (batch / "table.tsv").open("w", encoding="utf-8", buffering=1) as table:
        table.write("\t".join(COLUMNS) + "\n")
        for number, row in enumerate(rows, 1):
            left = args.budget - (time.monotonic() - start) if args.budget else float("inf")
            if broken or left < MIN_ROW_S:
                line = table_line(row.label)
                not_run += 1
            else:
                save = batch / row.label
                save.mkdir()
                try:
                    scratch.clean()
                    code, verdict, failed, seconds, peak = run_row(row, args, min(args.row_timeout, left), save, scratch)
                    if verdict == "timeout" and left < args.row_timeout:
                        # Cut by the batch's budget, not by the row's own limit.
                        verdict = "not-run"
                        not_run += 1
                    line = table_line(row.label, code, verdict, failed, seconds, peak)
                except Exception as exc:  # noqa: BLE001 - one broken row must not end the batch
                    with (save / "log.txt").open("a") as log:
                        log.write(f"\nlab-batch: {type(exc).__name__}: {exc}\n")
                    line = table_line(row.label, verdict="crash")
                try:
                    kill_descendants()
                except RuntimeError as exc:
                    # A survivor would share the container with the next rows.
                    print(f"lab-batch: {row.label}: {exc}; stopping", flush=True)
                    broken = True
            table.write(line + "\n")
            print(f"{ROW_MARK}{line}", flush=True)
            print(f"lab-batch: {number}/{len(rows)} after {time.monotonic() - start:.0f} s", flush=True)
    scratch.clean()
    return 4 if not_run or broken else 0


def merge(rows: list[Row], out: Path) -> int:
    """Client side: one OUT/table.tsv in ROWS order from the tables (or logs) of all pods."""
    lines: dict[str, str] = {}
    for log in sorted(out.rglob("log.txt")):
        if "batch" in log.relative_to(out).parts:
            continue
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith(ROW_MARK):
                line = line[len(ROW_MARK):]
                lines[line.split("\t")[0]] = line
    for table in sorted(out.rglob("batch/table.tsv")):
        for line in table.read_text().splitlines()[1:]:
            lines[line.split("\t")[0]] = line
    merged = [lines.get(row.label) or table_line(row.label) for row in rows]
    text = "\n".join(["\t".join(COLUMNS), *merged]) + "\n"
    (out / "table.tsv").write_text(text)
    print(text, end="")
    missing = sum(line.split("\t")[2] == "not-run" for line in merged)
    if missing:
        print(f"lab batch: {missing} of {len(rows)} rows were not run", file=sys.stderr)
    return 4 if missing else 0


def split(text: str, rows: list[Row], count: int, out: Path) -> None:
    """ROWS.tsv in `count` parts (out/1.tsv ...), rows dealt in turn."""
    kept = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    for part in range(min(count, len(rows))):
        (out / f"{part + 1}.tsv").write_text("\n".join(kept[part::count]) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--check", action="store_true", help="only check the rows file; print the number of rows")
    parser.add_argument("--merge", type=Path, metavar="OUT", help="client side: merge the pods' tables in OUT")
    parser.add_argument("--split", nargs=2, metavar=("N", "DIR"), help="client side: write N part files to DIR")
    parser.add_argument("--id", default="", help="the run id; each row sees LAB_RUN_ID=ID/label")
    parser.add_argument("--cmd", default="/workspace/scripts/entrypoint.sh")
    parser.add_argument("--row-timeout", type=float, default=900)
    parser.add_argument("--budget", type=float, default=0, help="seconds for the whole batch, 0 = no limit")
    parser.add_argument("--full-output", action="store_true", help="save the row's whole output directory too")
    parser.add_argument("--firmware", type=Path, default=Path("/workspace/firmware"))
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--scratch", type=Path, action="append",
                        help="directories cleaned between rows (default /tmp and /workspace/build)")
    parser.add_argument("--cgroup", type=Path, default=Path("/sys/fs/cgroup"))
    args = parser.parse_args()
    if args.scratch is None:
        args.scratch = [Path("/tmp"), Path("/workspace/build")]
    try:
        text = args.rows.read_text(encoding="utf-8")
        rows = parse_rows(text, args.pack)
    except (OSError, UnicodeDecodeError, BadRows) as exc:
        print(f"lab batch: {args.rows}: {exc}", file=sys.stderr)
        return 2
    if args.check:
        print(len(rows))
        return 0
    if args.split:
        split(text, rows, int(args.split[0]), Path(args.split[1]))
        return 0
    if args.merge:
        return merge(rows, args.merge)
    if args.pack is None:
        parser.error("--pack is required to run rows")
    args.output = args.output.resolve()
    return run_batch(rows, args)


if __name__ == "__main__":
    raise SystemExit(main())
