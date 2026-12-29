"""One record per run for the instructor, kept where the student cannot reach it.

``token = start()`` before the twin starts, ``finish(token, returncode)`` when it ends.
Neither raises. Layout and settings: see "Run records" in ide/README.md.

The runner is root and both folders it reads are the student's, so only regular files are
read and symbolic links are never followed.
"""

import hashlib
import io
import json
import os
import re
import stat
import sys
import tarfile
import time

MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 20 * 1024 * 1024
SKIP_DIRS = {"build", ".git", "node_modules"}
OUTPUT_NAMES = {"results.json", "metrics.json"}
STAMP = "%Y%m%dT%H%M%SZ"
ISO = "%Y-%m-%dT%H:%M:%SZ"


def _warn(exc):
    print("[run-record] " + " ".join(f"{type(exc).__name__}: {exc}".split()), file=sys.stderr, flush=True)


def clean_name(value):
    value = re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9_.-]+", "-", value))
    return value[:40].strip("-") or "x"  # a "-" at an end would make "---" in the folder name


def _mkdir(path):
    os.makedirs(path, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)


def _write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        os.fchmod(fd, 0o600)
        fh.write(data)


def _open_regular(path):
    """A binary handle on a regular file; OSError for a link, a pipe or a device."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(f"not a regular file: {path}")
    return os.fdopen(fd, "rb")


def _session(records, klass, student):
    pattern = re.compile(rf"{re.escape(klass)}--{re.escape(student)}--\d{{8}}T\d{{6}}Z")
    found = sorted(n for n in os.listdir(records) if pattern.fullmatch(n))
    name = found[-1] if found else f"{klass}--{student}--{time.strftime(STAMP, time.gmtime())}"
    return os.path.join(records, name)


def _sources(root):
    """Sorted ``(relative path, content)`` of the firmware, and whether it passed MAX_TOTAL."""
    paths = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        paths += [os.path.relpath(os.path.join(folder, f), root) for f in files]
    found, total = [], 0
    for rel in sorted(paths):
        try:
            with _open_regular(os.path.join(root, rel)) as fh:
                data = fh.read(MAX_FILE + 1)
        except OSError:
            continue
        if len(data) > MAX_FILE:
            continue
        total += len(data)
        if total > MAX_TOTAL:
            return found, True
        found.append((rel, data))
    return found, False


def _snapshot(firmware, run_dir):
    if not os.path.isdir(firmware):
        return {"firmware": "missing", "source_sha256": None, "source_files": 0}
    files, too_large = _sources(firmware)
    if too_large:
        return {"firmware": "too large", "source_sha256": None, "source_files": len(files)}
    digest, packed = hashlib.sha256(), io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        for rel, data in files:
            digest.update(os.fsencode(rel) + b"\0" + str(len(data)).encode() + b"\0" + data)
            info = tarfile.TarInfo(rel)
            info.size, info.mode = len(data), 0o600
            tar.addfile(info, io.BytesIO(data))
    _write(os.path.join(run_dir, "firmware.tgz"), packed.getvalue())
    return {"firmware": "firmware.tgz", "source_sha256": digest.hexdigest(), "source_files": len(files)}


def _start(env):
    records = env.get("LAB_RECORDS", "/var/lab-records")
    if not records:
        return None
    klass = clean_name(env.get("LAB_CLASS", "class"))
    student = clean_name(env.get("LAB_STUDENT") or env.get("COMPOSE_PROJECT_NAME") or "student")
    _mkdir(records)
    runs = _session(records, klass, student)
    for part in ("", "private", "runs"):
        runs = os.path.join(runs, part) if part else runs
        _mkdir(runs)
    number = 1 + max((int(n[1:]) for n in os.listdir(runs) if re.fullmatch(r"r\d+", n)), default=0)
    run_dir = os.path.join(runs, f"r{number:03d}")  # three digits: folders are read in name order
    os.mkdir(run_dir, 0o700)
    os.chmod(run_dir, 0o700)
    # The new folder's mtime comes from the clock that stamps the output files; time.time()
    # can run a few milliseconds ahead of it and would drop a file written right away.
    since_ns = os.stat(run_dir).st_mtime_ns
    record = {"schema": 1, "class": klass, "student": student, "run": number,
              "started_utc": time.strftime(ISO, time.gmtime())}
    token = {"dir": run_dir, "since_ns": since_ns, "clock": time.monotonic(), "record": record,
             "output": env.get("LAB_OUTPUT", "/home/coder/challenge/output")}
    try:
        record.update(_snapshot(env.get("LAB_FIRMWARE", "/home/coder/challenge/firmware"), run_dir))
    except Exception as exc:  # the run is still worth recording without its sources
        _warn(exc)
        record.update({"firmware": "missing", "source_sha256": None, "source_files": 0})
    return token


def _copy_output(token):
    output, copied = token["output"], []
    for folder, _, files in os.walk(output):
        for name in OUTPUT_NAMES.intersection(files):
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, output)
            try:
                with _open_regular(path) as fh:
                    if os.fstat(fh.fileno()).st_mtime_ns < token["since_ns"]:
                        continue  # left by an earlier run
                    data = fh.read()
                target = token["dir"]
                for part in ["output", *rel.split(os.sep)[:-1]]:
                    target = os.path.join(target, part)
                    _mkdir(target)
                _write(os.path.join(target, name), data)
                copied.append(rel)
            except OSError as exc:
                _warn(exc)
    return sorted(copied)


def start(env=None):
    """Open the record of a new run; ``None`` when recording is off or failed."""
    try:
        return _start(os.environ if env is None else env)
    except Exception as exc:
        _warn(exc)
        return None


def finish(token, returncode):
    """Keep this run's results and write its record.json."""
    if token is None:
        return
    try:
        record = dict(token["record"], ended_utc=time.strftime(ISO, time.gmtime()),
                      seconds=round(time.monotonic() - token["clock"], 3), returncode=returncode)
        record["copied"] = _copy_output(token)
        _write(os.path.join(token["dir"], "record.json"), json.dumps(record, indent=1).encode())
    except Exception as exc:
        _warn(exc)
