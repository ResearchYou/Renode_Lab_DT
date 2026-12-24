#!/usr/bin/env python3
"""Everything of a run that compiles or executes the participant's file natively.

    python3 -P participant_build.py        (build_firmware.sh calls it, after the trusted builds)

Order: record the trusted files; compile, inspect and run the host suite; build and
inspect the tag firmware; kill every participant process; compare the trusted files. The
participant's side runs as uid 61234 in a scratch directory (labkit.sandbox), cannot read
the suite, the validator or the gateway object, and never writes a verdict: the judge is a
process of this user.

Exit code: 0 the tag ELF is in BUILD_DIR, 1 the participant's build or suite failed, 3 the
run is void, 4 trusted files changed and the results are already written.

Without root, as in the unit tests, the steps run as the caller and nothing is hidden.
"""

from __future__ import annotations

import contextlib
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True  # the trusted trees are compared at the end

SCRIPTS = Path(__file__).resolve().parent
BUILD = Path(os.environ.get("BUILD_DIR", "/workspace/build"))
OUTPUT = Path(os.environ.get("OUTPUT_DIR", "/workspace/output"))
SUPPORT = Path(os.environ.get("SUPPORT_DIR", "/workspace/support"))
SEED = Path(os.environ.get("SEED_DIR", "/workspace/firmware_seed"))
HARNESS = Path("/workspace/harness")
LABKIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
SDK = Path(os.environ.get("ZEPHYR_SDK_INSTALL_DIR", "/opt/zephyr-sdk"))
SNAPSHOT = BUILD / "participant-source"
JUDGE = BUILD / "protocol-tests/suite_judge"
SUITE_SECONDS = 300
TAG_SECONDS = 900
REFUSED = 10
REASON = re.compile(r"protocol suite refused: (.*)")
TWIN_AFTER_RED_SUITE = os.environ.get("GHOSTTAG_TWIN_AFTER_SUITE_FAIL", "0") == "1"


class Stop(Exception):
    """Ends the run here with this exit code."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class LocalOutcome:
    exit_code: int
    text: str
    leftovers: int = 0

    @property
    def ok(self) -> bool:
        return self.exit_code == 0

    def why(self) -> str:
        return f"exit code {self.exit_code}"


class LocalBox:
    """Sandbox's interface without another user, for the tests that run without root."""

    uid = None
    network_isolated = False

    def __enter__(self) -> "LocalBox":
        self.root = Path(tempfile.mkdtemp(prefix="ghosttag-"))
        self.work, self.given = self.root / "work", self.root / "given"
        self.work.mkdir()
        self.given.mkdir()
        return self

    def __exit__(self, *_exc: object) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, source: Path, name: str) -> Path:
        return Path(shutil.copytree(source, self.work / name))

    def give(self, source: Path, name: str) -> Path:
        return Path(shutil.copyfile(source, self.given / name))

    def run(self, argv: list[str], env: dict[str, str] | None = None) -> LocalOutcome:
        done = subprocess.run(argv, cwd=self.work, env=os.environ | (env or {}), check=False,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        return LocalOutcome(done.returncode, done.stdout)

    def fetch(self, name: str, dest: Path, *, magic: bytes = b"") -> Path:
        data = (self.work / name).read_bytes()
        if not data.startswith(magic):
            raise ValueError(f"{name} does not start with {magic!r}")
        dest.write_bytes(data)
        return dest

    def kill(self) -> int:
        return 0


def void(message: str) -> Stop:
    (OUTPUT / "infrastructure-error.txt").write_text(message + "\n", encoding="utf-8")
    print(message, file=sys.stderr)
    return Stop(3)


def write_status(name: str, text: object) -> None:
    (OUTPUT / name).write_text(f"{text}\n", encoding="utf-8")


def refused(log: str) -> str:
    """Record the reason the inspection printed last and return it."""
    reasons = REASON.findall(log) or ["the object inspection gave no reason"]
    write_status("protocol-refused.txt", reasons[-1])
    return reasons[-1]


def kill_and_say(box, stage: str) -> None:
    left = box.kill()
    if left:
        print(f"[INFO] {left} process(es) of the participant user were still running after "
              f"{stage} and were killed")


def give_tools(box) -> Path:
    for source in (SCRIPTS / "participant_steps.sh", SCRIPTS / "inspect_object.sh",
                   SCRIPTS / "preprocess_tag_source.py", SUPPORT / "tests/suite_child.c",
                   SUPPORT / "tests/suite_channel.h"):
        box.give(source, source.name)
    return box.given / "participant_steps.sh"


def child_limits() -> None:
    """For the judge, so that every child it starts inherits them."""
    for kind, value in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, 4 << 30),
                        (resource.RLIMIT_CPU, SUITE_SECONDS)):
        soft = value if resource.getrlimit(kind)[1] < 0 else min(value, resource.getrlimit(kind)[1])
        resource.setrlimit(kind, (soft, soft))


def child_command(box, child: Path) -> list[str]:
    """How the judge starts the process with the participant's object."""
    command = ["env", "-i", str(child)]
    if box.uid is None:
        return command
    if box.network_isolated:
        command = ["unshare", "--user", "--map-current-user", "--net", "--ipc", "--", *command]
    return ["setpriv", f"--reuid={box.uid}", f"--regid={box.uid}", "--clear-groups",
            "--no-new-privs", "prlimit", "--nproc=512:512", *command]


def host_suite(box) -> None:
    print(f"=== Host known-answer and tamper tests (uid {box.uid or os.getuid()}) ===", flush=True)
    steps = give_tools(box)
    box.put(SNAPSHOT, "host")
    made = box.run(["bash", str(steps), "host", str(box.work / "host"), str(box.work / "out")])
    build_log = made.text if made.ok else made.text + f"error: {made.why()}\n"
    (OUTPUT / "protocol-build.log").write_text(build_log, encoding="utf-8")
    suite_log = OUTPUT / "protocol-tests.log"
    if not made.ok:
        write_status("protocol-build.status", 1)
        write_status("protocol-tests.status", 1)
        suite_log.write_text("".join(f"[suite] {line}\n" for line in build_log.splitlines()), encoding="utf-8")
        print(suite_log.read_text(encoding="utf-8"), end="")
        if made.exit_code == REFUSED:
            print(f"[FAIL] protocol contract tests refused: {refused(made.text)}; "
                  "skipping firmware build and Renode")
        else:
            print("[FAIL] protocol contract tests did not compile; skipping firmware build and Renode")
        raise Stop(1)
    write_status("protocol-build.status", 0)
    # From here the child is a file of root that its own process cannot change.
    child = box.give(box.fetch("out/suite_child", JUDGE.parent / "suite_child", magic=b"\x7fELF"),
                     "suite_child")
    child.chmod(0o755)
    with suite_log.open("wb") as log:
        judge = subprocess.Popen([str(JUDGE), *child_command(box, child)], cwd="/", stdout=log,
                                 stderr=subprocess.STDOUT, preexec_fn=child_limits)
        try:
            status = judge.wait(timeout=SUITE_SECONDS)
        except subprocess.TimeoutExpired:
            judge.kill()
            judge.wait()
            status = 124
            log.write(f"[suite] the suite did not finish in {SUITE_SECONDS} s and was stopped\n".encode())
    kill_and_say(box, "the host suite")
    write_status("protocol-tests.status", status)
    print(suite_log.read_text(encoding="utf-8", errors="replace"), end="", flush=True)
    if status in (2, 70):
        raise void("the trusted protocol suite could not start its child process")
    if status != 0:
        if not TWIN_AFTER_RED_SUITE:
            print("[FAIL] protocol contract tests failed; skipping firmware build and Renode")
            write_status("twin-skipped.txt", "the host suite failed")
            raise Stop(1)
        print("[FAIL] protocol contract tests failed; the twin still runs "
              "(GHOSTTAG_TWIN_AFTER_SUITE_FAIL=1), but this run cannot pass")


def zephyr_build(box, source: Path, name: str, target: Path) -> tuple[str, str, str]:
    """Build a firmware tree in ``box``; (step that failed or "", its reason, log)."""
    # Zephyr looks for a cache directory that exists and can be written, and takes one inside
    # ZEPHYR_BASE when it finds none. That one is read-only here and CMake stops.
    cache = box.work / "home/cache"
    if not box.run(["mkdir", "-p", str(cache / "zephyr")]).ok:
        raise void("the scratch directory of the tag build cannot be written")
    options: dict[str, object] = {"env": {"XDG_CACHE_HOME": str(cache)}}
    if box.uid is not None:
        from labkit.sandbox import Limits

        options["limits"] = Limits(wall_s=TAG_SECONDS, cpu_s=TAG_SECONDS)
    firmware, log = box.put(source, name), ""
    for step, command in (
        ("configure", ["west", "build", "-p", "always", "--cmake-only", "-b", "nrf52840dk/nrf52840",
                       "-d", str(target), str(firmware), "--", f"-DUSER_CACHE_DIR={cache / 'zephyr'}"]),
        ("compile", ["ninja", "-C", str(target)]),
    ):
        made = box.run(command, **options)
        log += made.text
        if not made.ok:
            return step, made.why(), log + f"error: {made.why()}\n"
    return "", "", log


def tag_firmware(box, fetch_error: type[Exception]) -> None:
    print("=== Building participant nRF52840 tag firmware (Zephyr) ===", flush=True)
    steps = give_tools(box)
    firmware, tag = box.work / "firmware", box.work / "tag"
    failed, reason, log = zephyr_build(box, SNAPSHOT, "firmware", tag)
    (OUTPUT / "tag-build.log").write_text(log, encoding="utf-8")
    if failed:
        print(log)
        # CMake reads contract files only, so a red configure step is never the participant's.
        # A red compilation is, unless the untouched starter does not compile here either.
        if failed == "configure":
            raise void(f"the tag build could not be configured: {reason}")
        if zephyr_build(box, SEED, "control", box.work / "control-build")[0]:
            raise void("the untouched starter does not build here either")
        print(f"[FAIL] participant firmware build failed: {reason}", file=sys.stderr)
        raise Stop(1)

    # The host inspection saw the x86 object. This is the one that runs on the tag.
    nm = next(SDK.rglob("arm-zephyr-eabi-nm"), None)
    if nm is None:
        raise void(f"no arm-zephyr-eabi-nm under {SDK}: the tag object could not be inspected")
    seen = box.run(["bash", str(steps), "inspect-tag", str(firmware), str(tag), str(nm)[: -len("nm")]])
    if seen.exit_code == REFUSED:
        write_status("twin-skipped.txt", "the tag object was refused")
        print(seen.text, end="")
        print(f"[FAIL] tag object refused: {refused(seen.text)}; skipping Renode")
        raise Stop(1)
    if not seen.ok:
        print(seen.text)
        raise void("the tag object could not be inspected")
    target = BUILD / "tag/zephyr"
    target.mkdir(parents=True, exist_ok=True)
    try:
        box.fetch("tag/zephyr/zephyr.elf", target / "zephyr.elf", magic=b"\x7fELF")
    except fetch_error as error:
        print(f"[FAIL] the tag build left no usable ELF: {error}", file=sys.stderr)
        raise Stop(1) from error


def trusted_files_changed(manifest) -> bool:
    """Compare; when something differs, write the results here: the validator may be changed."""
    sys.path.insert(0, str(SCRIPTS))
    from ghosttag_checks import run_labels
    from labkit import Results

    changed = manifest.changes()
    if not changed:
        print(f"[INFO] {len(manifest.entries)} trusted files are unchanged")
        write_status("trusted-inputs.txt", f"{len(manifest.entries)} trusted files unchanged")
        return False
    results = Results("nrf52840-swarm-ghosttag-apocalypse",
                      "GhostTag Apocalypse: offline BLE rescue-tag protocol")
    manifest.check(results)
    rows = [{"id": re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_"), "title": label}
            for label in run_labels(int(os.environ.get("GHOSTTAG_LEVEL", "3")))]
    results.stop_after("comparison of the trusted files", rows, OUTPUT)
    return True


def with_root() -> int:
    sys.path.insert(0, str(LABKIT))
    from labkit.sandbox import FetchError, Manifest, Sandbox

    hide = [path for path in (SUPPORT, HARNESS, SCRIPTS, BUILD) if path.exists()]
    protect = [path for path in (OUTPUT, SEED, LABKIT) if path.exists()]
    quick = [path for path in (Path("/opt/renode"), Path("/opt/zephyrproject"),
                               Path("/opt/zephyr-venv"), SDK) if path.exists()]
    manifest = Manifest.take([SUPPORT, SCRIPTS, SEED, LABKIT, BUILD / "gateway", JUDGE,
                              *([HARNESS] if HARNESS.exists() else [])], quick)
    code = 0
    try:
        # A new scratch directory for the tag: what the suite's child left is gone.
        with Sandbox(hide=hide, protect=protect) as box:
            host_suite(box)
        with Sandbox(hide=hide, protect=protect) as box:
            tag_firmware(box, FetchError)
    except FetchError as error:
        raise void(f"the host build left no suite child: {error}") from error
    except Stop as stop:
        code = stop.code
    return 4 if code != 3 and trusted_files_changed(manifest) else code


def without_root() -> int:
    with LocalBox() as box:
        host_suite(box)
    with LocalBox() as box:
        tag_firmware(box, (OSError, ValueError))  # type: ignore[arg-type]
    return 0


def main() -> int:
    started = time.monotonic()
    try:
        code = with_root() if os.geteuid() == 0 else without_root()
    except Stop as stop:
        code = stop.code
    except Exception as error:  # noqa: BLE001 - SandboxError and defects here: never the participant's
        code = void(f"the build sandbox failed: {type(error).__name__}: {error}").code
    if code == 0:
        (OUTPUT / "firmware-built.txt").touch()
    with contextlib.suppress(OSError):
        print(f"[INFO] participant build and host suite took {time.monotonic() - started:.0f} s")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
