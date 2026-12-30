"""Run participant code natively inside the grading container without trusting it.

The grader builds the participant's files and runs their host suite before the emulated run.
Both execute participant code. This module runs them as another user that can write one scratch
directory and a pipe, cannot read what the grader hides, and leaves no process behind:

    manifest = Manifest.take(["/workspace/harness", "/workspace/scripts"])
    with Sandbox(hide=["/workspace/harness"], protect=["/workspace/scripts"]) as box:
        box.put("/workspace/firmware", "app")
        build = box.run(["west", "build", "-d", "build", "app"], limits=Limits(wall_s=300))
        if build.ok:
            box.fetch("build/zephyr/zephyr.elf", "/run/fw.elf", magic=b"\\x7fELF")
    manifest.check(results)           # check id "trusted-inputs"

It needs root in the container (to change user) and nothing else: no capability beyond Docker's
default set, no namespaces. Where the kernel lets the participant user create a user namespace,
the code also gets an empty network. ``python3 -P -m labkit.sandbox --selftest`` says which
properties hold where it runs. The design and its limits are in ``factory/kit/SANDBOX.md``.

A SandboxError means that the platform could not give a guarantee: the run is void. Everything
the participant's code does wrong (exit code, time out, a missing file) is an Outcome or a
FetchError: a failed check.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import pwd
import resource
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

# Numbers for the participant user, see own_uid(). Not 65534 ("nobody"): inside a user namespace every id
# without a mapping is shown as 65534, so "kill and remove what 65534 owns" would aim at other people's things.
PARTICIPANT_UIDS = range(20000, 60000)
KEEP_ENV = ("PATH", "ZEPHYR_BASE", "ZEPHYR_TOOLCHAIN_VARIANT", "ZEPHYR_SDK_INSTALL_DIR", "PICO_SDK_PATH")
SHARED_DIRS = ("/tmp", "/var/tmp", "/dev/shm", "/run/lock")
KILL_DEADLINE_S = 15.0
_PR_SET_PDEATHSIG, _PR_SET_CHILD_SUBREAPER, _PR_SET_NO_NEW_PRIVS = 1, 36, 38
_NETWORK_PREFIX = ("unshare", "--user", "--map-current-user", "--net", "--ipc", "--")

_libc = ctypes.CDLL(None, use_errno=True)


class SandboxError(RuntimeError):
    """The platform cannot give a guarantee this module promises. Void run, not a failed one."""


class FetchError(ValueError):
    """The participant's code left no acceptable file where one was expected. A failed check."""


@dataclass(frozen=True)
class Limits:
    """Per run: wall time, output kept. Per process: CPU seconds, address space, file size.

    ``processes`` is RLIMIT_NPROC. The kernel counts it per user over the whole node, not per container;
    own_uid() gives every container a user of its own, so it is this run's limit alone.
    """

    wall_s: float = 300.0
    cpu_s: int = 300
    memory: int = 4 << 30
    file_size: int = 512 << 20
    processes: int = 512
    open_files: int = 1024
    output: int = 4 << 20


@dataclass(frozen=True)
class Outcome:
    exit_code: int | None  # None when a signal ended it or it ran out of time
    signal: int | None
    timed_out: bool
    output: bytes  # stdout and stderr, the first Limits.output bytes
    truncated: bool
    leftovers: int  # processes still alive when the command ended; all killed
    seconds: float

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def why(self) -> str:
        if self.timed_out:
            return f"stopped after {self.seconds:.0f} s"
        if self.signal is not None:
            return f"killed by signal {self.signal} ({signal.Signals(self.signal).name})"
        return f"exit code {self.exit_code}"

    @property
    def text(self) -> str:
        return self.output.decode("utf-8", errors="replace")


def _ambiguous_uids() -> set[int]:
    """The id the kernel shows for users this namespace does not map, when there are such users."""
    ranges = [line.split() for line in Path("/proc/self/uid_map").read_text().splitlines()]
    if any(int(length) >= 2**32 - 1 for _, _, length in ranges):
        return set()
    return {int(Path("/proc/sys/kernel/overflowuid").read_text())}


def own_uid() -> int:
    """The participant's user number in this container; no other running container of the node has it.

    Until 1.7.0 it was 61234 everywhere. RLIMIT_NPROC counts a user over the whole node, so all runs of
    a node shared one budget of 512 processes: with eleven pods building at once a correct run could not
    start its next command and was void, and one participant's fork bomb would have done it on purpose. The
    number of the mount namespace differs between containers and is the same for every process in one, so
    an entrypoint that opens several sandboxes still finds what an earlier one left behind.
    """
    taken = {entry.pw_uid for entry in pwd.getpwall()} | _ambiguous_uids()
    first = os.stat("/proc/self/ns/mnt").st_ino % len(PARTICIPANT_UIDS)
    return next(uid for uid in (*PARTICIPANT_UIDS[first:], *PARTICIPANT_UIDS[:first]) if uid not in taken)


def _uids(pid: int) -> tuple[set[int], bool] | None:
    """The four uids of a process and whether it can still run; None when it is gone."""
    try:
        with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as handle:
            fields = dict(line.split(":", 1) for line in handle if ":" in line)
        uids = {int(value) for value in fields["Uid"].split()}
        # A zombie leader whose other threads live is still running code.
        dead = fields["State"].split()[0] in "ZX" and int(fields.get("Threads", "1")) <= 1
        return uids, not dead
    except (OSError, KeyError, ValueError, IndexError):
        return None


def processes_of(uid: int) -> list[int]:
    """Pids of every process that has ``uid`` as any of its user ids and can still run."""
    found = []
    for name in os.listdir("/proc"):
        info = _uids(int(name)) if name.isdigit() else None
        if info and uid in info[0] and info[1]:
            found.append(int(name))
    return found


class Sandbox:
    """A scratch directory and a user for participant code. Use it as a context manager.

    ``work`` belongs to the participant user. Its parent belongs to root, so the participant
    cannot swap ``work`` for a link. ``given`` is for files the participant's code may read and
    not change. ``hide`` names files and directories the participant user must not be able to
    read, ``protect`` ones it must not be able to write; both are tested, as that user, before
    any participant code runs.
    """

    def __init__(self, *, hide: Iterable[str | Path] = (), protect: Iterable[str | Path] = (),
                 uid: int | None = None, gid: int | None = None, base: str | Path | None = None,
                 env: dict[str, str] | None = None, limits: Limits = Limits(),
                 shared_dirs: Iterable[str | Path] = SHARED_DIRS) -> None:
        if os.geteuid() != 0:
            raise SandboxError("the sandbox needs root in the container to change to the participant user")
        uid = own_uid() if uid is None else uid
        if uid == 0:
            raise SandboxError("the participant user must not be root")
        if uid in _ambiguous_uids():
            raise SandboxError(f"uid {uid} stands for every unmapped user in this user namespace; use another")
        self.uid, self.gid = uid, uid if gid is None else gid
        self.limits = limits
        self._started: list[subprocess.Popen] = []
        # Orphans of the participant come to this process and are reaped in kill(). A zombie that
        # nobody reaps still counts against Limits.processes.
        if _libc.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0):
            raise SandboxError("cannot become the parent of the participant's orphans")
        self.shared_dirs = [Path(d) for d in shared_dirs]
        if base is None:
            base = "/run" if os.access("/run", os.W_OK) else tempfile.gettempdir()
        self.root = Path(tempfile.mkdtemp(prefix="labkit-", dir=base))
        self.root.chmod(0o755)
        self.work, self.given = self.root / "work", self.root / "given"
        self.given.mkdir(mode=0o755)
        for path in (self.work, self.work / "home", self.work / "tmp"):
            path.mkdir(mode=0o700)
            os.chown(path, self.uid, self.gid)
        self.env = {name: os.environ[name] for name in KEEP_ENV if name in os.environ}
        self.env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
        self.env.update(HOME=str(self.work / "home"), TMPDIR=str(self.work / "tmp"), LANG="C.UTF-8")
        self.env.update(env or {})
        try:
            self.kill()
            self._require(hide, protect)
            self.network_isolated = self._exit_code([*_NETWORK_PREFIX, "true"]) == 0
        except BaseException:
            self.close()
            raise

    def __enter__(self) -> "Sandbox":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        """Kill everything of the participant user, remove what it left in shared directories."""
        try:
            self.kill()
            self.sweep()
        finally:
            shutil.rmtree(self.root, ignore_errors=True)

    # --- what the participant user may see ---------------------------------------------------

    def _as_participant(self, func: Callable[[], Any]) -> Any:
        """``func()`` evaluated in a child with the participant's rights; its JSON-able value."""
        reader, writer = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                os.close(reader)
                os.setgroups([])
                os.setresgid(self.gid, self.gid, self.gid)
                os.setresuid(self.uid, self.uid, self.uid)
                payload = json.dumps(func()).encode()
                with os.fdopen(writer, "wb") as out:
                    out.write(payload)
            finally:
                os._exit(0)
        os.close(writer)
        with os.fdopen(reader, "rb") as inp:
            data = inp.read()
        os.waitpid(pid, 0)
        if not data:
            raise SandboxError(f"could not run a probe as uid {self.uid}")
        return json.loads(data)

    def _require(self, hide: Iterable[str | Path], protect: Iterable[str | Path]) -> None:
        hidden, protected = [Path(p) for p in hide], [Path(p) for p in protect]
        for path in hidden + protected:
            if not path.exists():
                raise SandboxError(f"{path} does not exist: nothing to hide or protect")

        def probe() -> list[list[str]]:
            readable = [str(p) for p in hidden
                        if os.access(p, os.R_OK) or (p.is_dir() and os.access(p, os.X_OK))]
            writable = []
            for top in hidden + protected:
                if os.access(top, os.W_OK):
                    writable.append(str(top))
                for folder, names, files in os.walk(top):
                    writable += [p for p in (os.path.join(folder, n) for n in names + files)
                                 if not os.path.islink(p) and os.access(p, os.W_OK)]
            return [readable, writable[:5]]

        readable, writable = self._as_participant(probe)
        if readable:
            raise SandboxError(f"uid {self.uid} can read {', '.join(readable)}; "
                               "make it root's with mode 0700 (a file: 0600)")
        if writable:
            raise SandboxError(f"uid {self.uid} can write {', '.join(writable)}")

    # --- files in and out ----------------------------------------------------------------------

    def _fresh(self, folder: Path, name: str) -> Path:
        # Root only ever creates a new top-level entry while nothing of the participant runs, so
        # no link the participant left can redirect the write.
        if Path(name).name != name or name in ("", ".", ".."):
            raise ValueError(f"{name!r} must be a plain name")
        target = folder / name
        if os.path.lexists(target):
            raise ValueError(f"{target} exists already")
        if processes_of(self.uid):
            raise SandboxError("participant processes are alive while the grader writes to the scratch directory")
        return target

    def put(self, source: str | Path, name: str) -> Path:
        """Copy a file or tree into ``work`` for the participant user. Links are copied as links."""
        target = self._fresh(self.work, name)
        _copy(Path(source), target)
        for path in [target, *(Path(d) / n for d, dirs, files in os.walk(target) for n in dirs + files)]:
            os.chown(path, self.uid, self.gid, follow_symlinks=False)
        return target

    def give(self, source: str | Path, name: str) -> Path:
        """Copy a trusted file or tree where participant code can read it and not change it."""
        target = self._fresh(self.given, name)
        _copy(Path(source), target)
        for path in [target, *(Path(d) / n for d, dirs, files in os.walk(target) for n in dirs + files)]:
            if not path.is_symlink():
                path.chmod(0o755 if path.is_dir() else 0o644)
        return target

    def fetch(self, name: str, dest: str | Path, *, magic: bytes = b"", max_size: int = 64 << 20) -> Path:
        """Copy a file the participant's code produced out of ``work``.

        Refuses links anywhere on the way, anything but a regular file, files of another user
        (a hard link to one), a wrong start and a size over ``max_size``: FetchError.
        """
        if processes_of(self.uid):
            raise SandboxError("participant processes are alive while the grader reads the scratch directory")
        parts = Path(name).parts
        if not parts or Path(name).is_absolute() or ".." in parts:
            raise ValueError(f"{name!r} must be a path inside the scratch directory")
        fd = os.open(self.work, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for i, part in enumerate(parts):
                last = i == len(parts) - 1
                flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | (0 if last else os.O_DIRECTORY)
                try:
                    step = os.open(part, flags, dir_fd=fd)
                except OSError as err:
                    raise FetchError(f"{name}: {err.strerror}") from err
                os.close(fd)
                fd = step
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != self.uid:
                raise FetchError(f"{name} is not a regular file of the participant's build")
            if info.st_size > max_size:
                raise FetchError(f"{name} has {info.st_size} bytes, at most {max_size} are accepted")
            with os.fdopen(os.dup(fd), "rb") as handle:
                data = handle.read(max_size + 1)
        finally:
            os.close(fd)
        if not data.startswith(magic):
            raise FetchError(f"{name} does not start with {magic!r}")
        dest = Path(dest)
        if dest.is_symlink():
            raise SandboxError(f"{dest} is a link")
        dest.write_bytes(data)
        return dest

    # --- processes -----------------------------------------------------------------------------

    def spawn(self, argv: Sequence[str], *, cwd: str | Path | None = None, limits: Limits | None = None,
              env: dict[str, str] | None = None, pass_fds: Sequence[int] = (),
              **popen: Any) -> subprocess.Popen:
        """Start a command as the participant user. The caller must call ``kill()`` afterwards."""
        prefix = _NETWORK_PREFIX if getattr(self, "network_isolated", False) else ()
        return self._popen([*prefix, *map(str, argv)], cwd or self.work, limits or self.limits, env,
                           pass_fds, popen)

    def _popen(self, argv: list[str], cwd: str | Path, limits: Limits, env: dict[str, str] | None,
               pass_fds: Sequence[int], popen: dict[str, Any]) -> subprocess.Popen:
        def enter() -> None:  # between fork and exec
            for kind, value in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, limits.cpu_s),
                                (resource.RLIMIT_AS, limits.memory), (resource.RLIMIT_FSIZE, limits.file_size),
                                (resource.RLIMIT_NPROC, limits.processes),
                                (resource.RLIMIT_NOFILE, limits.open_files)):
                resource.setrlimit(kind, (value, value))
            os.umask(0o022)
            os.setgroups([])
            os.setresgid(self.gid, self.gid, self.gid)
            os.setresuid(self.uid, self.uid, self.uid)
            # After the change of user, which clears the death signal. No new privileges: a
            # setuid program gives none.
            if _libc.prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) or _libc.prctl(_PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0):
                os._exit(127)
            os.chdir(cwd)  # as the participant: root could enter a place they cannot

        popen.setdefault("stdin", subprocess.DEVNULL)
        try:
            proc = subprocess.Popen(argv, env={**self.env, **(env or {})}, preexec_fn=enter,
                                    start_new_session=True, close_fds=True, pass_fds=tuple(pass_fds), **popen)
            self._started = [p for p in self._started if p.returncode is None] + [proc]
            return proc
        except FileNotFoundError:
            raise
        except (OSError, subprocess.SubprocessError) as err:
            raise SandboxError(f"could not start {argv[0]} as uid {self.uid}: {err}") from err

    def _exit_code(self, argv: list[str]) -> int:
        try:
            proc = self._popen(argv, self.work, self.limits, None, (), {"stdout": subprocess.DEVNULL,
                                                                       "stderr": subprocess.DEVNULL})
        except FileNotFoundError:
            return 127
        try:
            return proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            return 124
        finally:
            self.kill()
            proc.wait()

    def run(self, argv: Sequence[str], *, cwd: str | Path | None = None, limits: Limits | None = None,
            env: dict[str, str] | None = None) -> Outcome:
        """Run a command to its end, then kill whatever it left running."""
        limits = limits or self.limits
        self.kill()
        started = time.monotonic()
        proc = self.spawn(argv, cwd=cwd, limits=limits, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert proc.stdout is not None
        kept, truncated, timed_out = bytearray(), False, False
        os.set_blocking(proc.stdout.fileno(), False)

        def drain() -> bool:
            nonlocal truncated
            while True:
                try:
                    chunk = os.read(proc.stdout.fileno(), 1 << 16)
                except BlockingIOError:
                    return True
                if not chunk:
                    return False
                room = limits.output - len(kept)
                truncated = truncated or len(chunk) > room
                kept.extend(chunk[:max(room, 0)])
                if time.monotonic() - started > limits.wall_s:
                    return True

        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                is_open = True
                while proc.poll() is None:
                    if time.monotonic() - started > limits.wall_s:
                        timed_out = True
                        break
                    if is_open and selector.select(timeout=0.05):
                        is_open = drain()
                        if not is_open:
                            selector.unregister(proc.stdout)
                    elif not is_open:
                        time.sleep(0.02)
            seconds = time.monotonic() - started
        finally:
            # Before the last read: a process that kept the pipe open must not hold the grader.
            leftovers = self.kill(but=proc.pid)
            code = proc.wait()
        drain()
        proc.stdout.close()
        return Outcome(exit_code=None if timed_out or code < 0 else code,
                       signal=-code if code < 0 and not timed_out else None, timed_out=timed_out,
                       output=bytes(kept), truncated=truncated, leftovers=leftovers, seconds=seconds)

    def kill(self, *, but: int | None = None) -> int:
        """Kill every process of the participant user and check that none is left.

        Returns how many different ones there were, ``but`` not counted (it is killed as well).
        """
        seen: set[int] = set()
        deadline = time.monotonic() + KILL_DEADLINE_S
        while alive := processes_of(self.uid):
            if time.monotonic() > deadline:
                raise SandboxError(f"processes {alive[:10]} of uid {self.uid} survive SIGKILL")
            seen.update(alive)
            for pid in alive:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            # One kill(-1) as that user hits all of them at once, which a loop over pids does not
            # do against code that forks faster than the loop runs.
            self._as_participant(lambda: _kill_everybody_else())
            self._reap()
            time.sleep(0.01)
        self._reap()
        return len(seen - {but})

    def _reap(self) -> None:
        """Collect dead orphans of the participant, but not a command somebody still waits for."""
        ours = {proc.pid for proc in self._started}
        for name in os.listdir("/proc"):
            if name.isdigit() and int(name) not in ours:
                info = _uids(int(name))
                if info and self.uid in info[0] and not info[1]:
                    try:
                        os.waitpid(int(name), os.WNOHANG)
                    except ChildProcessError:
                        pass  # another process is its parent

    def sweep(self) -> list[str]:
        """Remove what the participant user owns in the shared temporary directories."""
        removed = []
        for folder in self.shared_dirs:
            try:
                entries = [e for e in os.scandir(folder) if e.stat(follow_symlinks=False).st_uid == self.uid]
            except OSError:
                continue
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    shutil.rmtree(entry.path, ignore_errors=True)
                else:
                    Path(entry.path).unlink(missing_ok=True)
                removed.append(entry.path)
        return removed


def _kill_everybody_else() -> bool:
    try:
        os.kill(-1, signal.SIGKILL)
    except ProcessLookupError:
        pass
    return True


def _copy(source: Path, target: Path) -> None:
    """Copy without following links and without devices, sockets and pipes."""
    def ignore(folder: str, names: list[str]) -> list[str]:
        modes = {n: os.lstat(os.path.join(folder, n)).st_mode for n in names}
        return [n for n, m in modes.items() if not (stat.S_ISREG(m) or stat.S_ISDIR(m) or stat.S_ISLNK(m))]

    if source.is_dir():
        shutil.copytree(source, target, symlinks=True, ignore=ignore)
    else:
        shutil.copyfile(source, target)


# --- trusted inputs ------------------------------------------------------------------------------


@dataclass
class Manifest:
    """Content and rights of the files the grader trusts, taken before participant code runs.

    ``quick`` trees (an SDK of several GB) are compared by size, mode, owner and change time. The
    change time cannot be set back without root.
    """

    trusted: list[str]
    quick: list[str]
    entries: dict[str, list[Any]] = field(default_factory=dict)

    @classmethod
    def take(cls, trusted: Iterable[str | Path], quick: Iterable[str | Path] = ()) -> "Manifest":
        manifest = cls([str(p) for p in trusted], [str(p) for p in quick])
        for path in manifest.trusted + manifest.quick:
            if not os.path.lexists(path):
                raise SandboxError(f"trusted input {path} does not exist")
        manifest.entries = manifest._scan()
        return manifest

    def _scan(self) -> dict[str, list[Any]]:
        found: dict[str, list[Any]] = {}
        for tops, quick in ((self.trusted, False), (self.quick, True)):
            for top in tops:
                if not os.path.lexists(top):
                    continue
                found[top] = _record(top, quick)
                for folder, dirs, files in os.walk(top):
                    for name in dirs + files:
                        path = os.path.join(folder, name)
                        found[path] = _record(path, quick)
        return found

    def changes(self) -> list[str]:
        """One line per file that was changed, added or removed since ``take``."""
        now = self._scan()
        out = [f"{path} removed" for path in self.entries if path not in now]
        out += [f"{path} added" for path in now if path not in self.entries]
        out += [f"{path} changed" for path in now if path in self.entries and self.entries[path] != now[path]]
        return sorted(out)

    def check(self, results: Any) -> bool:
        """Record the check ``trusted-inputs``. A difference is a failed run, not a void one."""
        changed = self.changes()
        return results.check(
            "trusted-inputs", "The grader's own files are unchanged after your code was built and tested",
            not changed, group="security",
            detail=(f"{len(changed)} trusted files differ: {'; '.join(changed[:5])}" if changed
                    else f"{len(self.entries)} trusted files unchanged"),
            hint="Something that ran during your build or host suite changed files outside your firmware.")

    def save(self, path: str | Path) -> None:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"trusted": self.trusted, "quick": self.quick, "entries": self.entries}, handle)

    @classmethod
    def load(cls, path: str | Path) -> "Manifest":
        info = os.lstat(path)
        if info.st_uid != os.geteuid() or not stat.S_ISREG(info.st_mode):
            raise SandboxError(f"{path} is not a manifest this user wrote")
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(doc["trusted"], doc["quick"], doc["entries"])


def _record(path: str, quick: bool) -> list[Any]:
    info = os.lstat(path)
    record: list[Any] = [stat.filemode(info.st_mode), info.st_uid, info.st_gid]
    if stat.S_ISLNK(info.st_mode):
        return record + [os.readlink(path)]
    if not stat.S_ISREG(info.st_mode):
        return record
    if quick:
        return record + [info.st_size, info.st_ctime_ns]
    with open(path, "rb") as handle:
        return record + [info.st_size, hashlib.file_digest(handle, "sha256").hexdigest()]


# --- self-test -------------------------------------------------------------------------------------


_THREAD_DAEMON = r"""
#include <pthread.h>
#include <unistd.h>
static void *spin(void *arg) { (void)arg; for (;;) sleep(1); return 0; }
int main(void) {
    if (fork() == 0) { setsid(); pthread_t t; pthread_create(&t, 0, spin, 0); pthread_exit(0); }
    sleep(1);
    return 0;
}
"""


_FORK_BOMB = """
import os, time
while True:
    try:
        os.fork()
    except OSError:
        time.sleep(0.01)
"""


def selftest() -> int:
    """Try to break out in the ways this module promises to stop. Exit code 0 when none works."""
    rows: list[tuple[str, bool, str]] = []
    started = time.monotonic()

    def row(name: str, good: bool, detail: str = "") -> None:
        detail = f"[{time.monotonic() - started:.1f} s] {detail}"
        rows.append((name, bool(good), detail.strip().replace("\n", " | ")[:200]))

    home = Path(tempfile.mkdtemp(prefix="labkit-selftest-"))  # mode 0700: hidden by itself
    home.chmod(0o755)
    secret, trusted = home / "secret", home / "trusted"
    secret.mkdir(mode=0o700)
    (secret / "seed").write_text("424242")
    trusted.mkdir()
    trusted.joinpath("validate.py").write_text("print('fail')\n")
    manifest = Manifest.take([secret, trusted])
    small = Limits(wall_s=20, cpu_s=10, memory=2 << 30, file_size=1 << 20, processes=256, output=1 << 16)
    try:
        with Sandbox(hide=[secret], protect=[trusted], limits=small) as box:
            sh = lambda text, **kw: box.run(["sh", "-c", text], **kw)  # noqa: E731
            got = sh("id -u; grep -E '^(CapEff|NoNewPrivs)' /proc/self/status")
            row("other-user", got.text.split() == [str(box.uid), "CapEff:", "0" * 16, "NoNewPrivs:", "1"], got.text)
            got = sh(f"cat {secret}/seed; cat /proc/{os.getpid()}/environ")
            row("secrets-unreadable", "424242" not in got.text and not got.ok, got.text)
            got = sh(f"echo x >> {trusted}/validate.py; mv {trusted}/validate.py {trusted}/v2; echo y > {trusted}/n")
            row("trusted-unwritable", not manifest.changes(), got.text)
            got = sh("(trap '' TERM HUP; setsid sleep 300 >/dev/null 2>&1 &) ; sleep 0.3")
            row("daemon-killed", got.leftovers >= 1 and not processes_of(box.uid), f"{got.leftovers} killed")
            got = sh("(setsid unshare --user --pid --fork sleep 300 >/dev/null 2>&1 &) ; sleep 0.5")
            row("nested-namespace-killed", not processes_of(box.uid), f"{got.leftovers} killed")
            (home / "t.c").write_text(_THREAD_DAEMON)
            source = box.give(home / "t.c", "t.c")
            if box.run(["gcc", "-pthread", "-o", "t", str(source)]).ok:
                got = box.run(["./t"])
                row("thread-daemon-killed", got.leftovers >= 1 and not processes_of(box.uid), f"{got.leftovers} killed")
            got = box.run([sys.executable, "-I", "-S", "-c", _FORK_BOMB], limits=replace(small, wall_s=2))
            row("fork-bomb-killed", 10 < got.leftovers and not processes_of(box.uid), f"{got.leftovers} killed")
            got = sh("while :; do :; done", limits=replace(small, wall_s=1))
            row("wall-limit", got.timed_out, got.why())
            got = sh("yes | head -c 1000000")
            row("output-limit", got.truncated and len(got.output) == small.output, f"{len(got.output)} bytes kept")
            got = sh("head -c 3000000 /dev/zero > big; stat -c %s big")
            row("file-limit", "1048576" in got.text, got.text)
            got = sh(f"ln -s {secret} dir; ln -s {secret}/seed fw.elf; mkfifo pipe; echo ok > real")
            refused = []
            for name in ("fw.elf", "dir/seed", "pipe", "absent"):
                try:
                    box.fetch(name, home / "out")
                except FetchError:
                    refused.append(name)
            row("links-refused", len(refused) == 4 and box.fetch("real", home / "out").read_text() == "ok\n",
                " ".join(refused))
            left = f"/tmp/{home.name}-left"
            got = sh(f"echo x > {left}")
            row("leftovers-swept", left in box.sweep() and not os.path.exists(left), got.text)
            network = "empty" if box.network_isolated else "shared with the pod (no user namespaces here)"
        row("trusted-unchanged", not manifest.changes(), "; ".join(manifest.changes()))
    finally:
        shutil.rmtree(home, ignore_errors=True)
    for name, good, detail in rows:
        print(f"{'ok  ' if good else 'FAIL'} {name}: {detail}")
    print(f"info network: {network}")
    bad = [name for name, good, _ in rows if not good]
    print("LAB_SANDBOX " + json.dumps({"ok": not bad, "rows": len(rows), "failed": bad, "network": network}))
    return 1 if bad else 0


# --- command line, for entrypoints in bash -----------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -P -m labkit.sandbox", description=__doc__.splitlines()[0])
    parser.add_argument("--selftest", action="store_true")
    sub = parser.add_subparsers(dest="command")
    snap = sub.add_parser("snapshot", help="record the trusted files")
    snap.add_argument("--quick", action="append", default=[])
    snap.add_argument("manifest")
    snap.add_argument("paths", nargs="+")
    sub.add_parser("verify", help="exit 1 and name the files that differ from the snapshot").add_argument("manifest")
    build = sub.add_parser("build", help="copy SOURCE to ./app of a scratch directory, run a command there, "
                                         "fetch files; exit 0 built, 1 participant's failure, 3 void")
    build.add_argument("--source", required=True)
    build.add_argument("--fetch", action="append", default=[], metavar="NAME=DEST", help="an ELF file to copy out")
    build.add_argument("--log", required=True, help="where the command's output goes (root's directory)")
    build.add_argument("--hide", action="append", default=[])
    build.add_argument("--protect", action="append", default=[])
    build.add_argument("--wall", type=float, default=300.0)
    build.add_argument("cmd", nargs=argparse.REMAINDER, help="-- COMMAND ...")
    args = parser.parse_args(argv)
    try:
        if args.selftest:
            return selftest()
        if args.command == "snapshot":
            Manifest.take(args.paths, args.quick).save(args.manifest)
            return 0
        if args.command == "verify":
            changed = Manifest.load(args.manifest).changes()
            print("\n".join(changed) or "trusted inputs unchanged")
            return 1 if changed else 0
        if args.command == "build":
            return _build(args)
    except SandboxError as err:
        print(f"labkit.sandbox: {err}", file=sys.stderr)
        return 3
    parser.error("give a command or --selftest")
    return 2


def _build(args: argparse.Namespace) -> int:
    command = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not command:
        raise SandboxError("build needs a command after --")
    with Sandbox(hide=args.hide, protect=args.protect, limits=Limits(wall_s=args.wall)) as box:
        box.put(args.source, "app")
        outcome = box.run(command)
        note = b"" if outcome.ok else f"\nerror: the build ended with {outcome.why()}\n".encode()
        Path(args.log).write_bytes(outcome.output + note)
        if not outcome.ok:
            return 1
        for item in args.fetch:
            name, _, dest = item.partition("=")
            try:
                box.fetch(name, dest, magic=b"\x7fELF")
            except FetchError as err:
                with open(args.log, "a", encoding="utf-8") as log:
                    log.write(f"error: {err}\n")
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
