"""labkit.sandbox: what participant code can reach, and that nothing of it survives."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from labkit import Results
from labkit import sandbox as sb
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError, processes_of

KIT = Path(__file__).resolve().parents[1]
QUICK = Limits(wall_s=60, cpu_s=30, memory=2 << 30, processes=256)


@pytest.fixture
def place():
    """A directory the participant user can reach (pytest's tmp_path is mode 0700)."""
    path = Path(tempfile.mkdtemp(prefix="labkit-test-"))
    path.chmod(0o755)
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def harness(place):
    folder = place / "harness"
    folder.mkdir()
    (folder / "validate.py").write_text("print('honest')\n")
    (folder / "run.resc").write_text("start\n")
    return folder


def box_for(place, **kw):
    shared = place / "shared"
    shared.mkdir(exist_ok=True)
    shared.chmod(0o1777)
    return Sandbox(limits=QUICK, shared_dirs=[shared], **kw)


def test_needs_root_and_another_user(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with pytest.raises(SandboxError, match="needs root"):
        Sandbox()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(SandboxError, match="must not be root"):
        Sandbox(uid=0)


def test_every_container_has_a_user_of_its_own(monkeypatch):
    # RLIMIT_NPROC counts a user over the whole node: one number for all made the runs of a node share it.
    class Entry:
        pw_uid = 20008

    inode = {"value": 40000 * 9 + 7}
    monkeypatch.setattr(sb.os, "stat", lambda path: type("S", (), {"st_ino": inode["value"]}))
    monkeypatch.setattr(sb.pwd, "getpwall", lambda: [Entry])
    monkeypatch.setattr(sb, "_ambiguous_uids", set)
    assert sb.own_uid() == 20007 == sb.own_uid()
    inode["value"] += 1  # the next container; its first choice is a user of the image
    assert sb.own_uid() == 20009
    inode["value"] = 40000 * 9 + 39999
    assert sb.own_uid() == 59999


def test_the_uid_of_unmapped_users_is_refused(monkeypatch):
    # The first version used 65534; in a user namespace that is every file of the host's root.
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(sb, "_ambiguous_uids", lambda: {65534})
    with pytest.raises(SandboxError, match="unmapped"):
        Sandbox(uid=65534)


@pytest.mark.root
def test_selftest_passes():
    done = subprocess.run([sys.executable, "-P", "-m", "labkit.sandbox", "--selftest"], cwd="/",
                          env={**os.environ, "PYTHONPATH": str(KIT)}, capture_output=True, text=True)
    summary = json.loads(done.stdout.splitlines()[-1].removeprefix("LAB_SANDBOX "))
    assert done.returncode == 0 and summary["ok"] and summary["rows"] == 13, done.stdout + done.stderr


@pytest.mark.root
def test_refuses_to_start_when_a_secret_is_readable_or_a_trusted_file_writable(place, harness):
    with pytest.raises(SandboxError, match="can read"):
        box_for(place, hide=[harness])
    (harness / "run.resc").chmod(0o666)
    with pytest.raises(SandboxError, match="can write.*run.resc"):
        box_for(place, protect=[harness])
    with pytest.raises(SandboxError, match="does not exist"):
        box_for(place, hide=[place / "absent"])
    harness.chmod(0o700)
    (harness / "run.resc").chmod(0o644)
    with box_for(place, hide=[harness]):
        pass


@pytest.mark.root
def test_environment_and_descriptors_of_the_grader_do_not_leak(place, monkeypatch):
    monkeypatch.setenv("PG_SEED", "424242")
    secret = place / "seed"
    secret.write_text("424242")
    secret.chmod(0o600)
    with open(secret) as held, box_for(place) as box:
        os.set_inheritable(held.fileno(), True)
        got = box.run(["sh", "-c", "env; ls -l /proc/self/fd; cat /proc/self/fd/*[3-9]"])
    assert "424242" not in got.text and "PG_SEED" not in got.text


@pytest.mark.root
def test_a_daemon_that_ignores_sigterm_is_dead_when_run_returns(place):
    with box_for(place) as box:
        before = time.monotonic()
        got = box.run(["sh", "-c", "(trap '' TERM HUP INT; setsid sh -c 'while :; do sleep 1; done' &); sleep 0.5; echo done"])
        # The daemon holds the output pipe: run() must not wait for it.
        assert time.monotonic() - before < 30
        assert got.ok and got.text == "done\n" and got.leftovers >= 1
        assert processes_of(box.uid) == []


@pytest.mark.root
def test_a_zombie_leader_with_a_live_thread_counts_as_alive(place):
    (place / "t.c").write_text(sb._THREAD_DAEMON)
    with box_for(place) as box:
        source = box.give(place / "t.c", "t.c")
        assert box.run(["gcc", "-pthread", "-o", "t", str(source)]).ok
        proc = box.spawn(["./t"], stdout=subprocess.DEVNULL)
        assert proc.wait(timeout=30) == 0
        assert processes_of(box.uid) != []
        assert box.kill() >= 1 and processes_of(box.uid) == []


@pytest.mark.root
def test_limits_end_a_run_as_an_outcome_not_as_an_error(place):
    with box_for(place) as box:
        slow = box.run(["sleep", "60"], limits=Limits(wall_s=0.5))
        assert slow.timed_out and not slow.ok and "stopped after" in slow.why()
        busy = box.run(["sh", "-c", "while :; do :; done"], limits=Limits(wall_s=60, cpu_s=1))
        assert busy.signal is not None and "signal" in busy.why()
        loud = box.run(["sh", "-c", "yes | head -c 300000"], limits=Limits(output=1000))
        assert loud.truncated and len(loud.output) == 1000
        big = box.run([sys.executable, "-c", "x = bytearray(3 << 30)"], limits=Limits(memory=1 << 30))
        assert not big.ok and "MemoryError" in big.text


@pytest.mark.root
def test_fetch_takes_only_the_participants_own_regular_file(place, harness):
    out = place / "fw.elf"
    with box_for(place) as box:
        box.run(["sh", "-c", f"mkdir build; printf '\\177ELFdata' > build/fw.elf; ln -s {harness} linkdir; "
                             f"ln -s {harness}/validate.py link; ln {harness}/validate.py hard; mkfifo pipe"])
        assert box.fetch("build/fw.elf", out, magic=b"\x7fELF").read_bytes() == b"\x7fELFdata"
        for name in ("link", "linkdir/validate.py", "hard", "pipe", "build", "absent"):
            with pytest.raises(FetchError):
                box.fetch(name, out)
        with pytest.raises(FetchError, match="does not start with"):
            box.run(["sh", "-c", "echo text > notelf"])
            box.fetch("notelf", out, magic=b"\x7fELF")
        with pytest.raises(FetchError, match="at most 4"):
            box.fetch("build/fw.elf", out, max_size=4)
        for name in ("../given", "/etc/passwd", ""):
            with pytest.raises(ValueError):
                box.fetch(name, out)


@pytest.mark.root
def test_put_copies_links_as_links_and_never_through_a_name_the_participant_made(place, harness):
    firmware = place / "firmware"
    firmware.mkdir()
    (firmware / "main.c").write_text("int main;\n")
    (firmware / "leak").symlink_to(harness / "validate.py")
    with box_for(place) as box:
        app = box.put(firmware, "app")
        assert (app / "leak").is_symlink() and (app / "main.c").stat().st_uid == box.uid
        assert (harness / "validate.py").stat().st_uid == 0
        box.run(["ln", "-s", str(harness), "next"])
        with pytest.raises(ValueError, match="exists already"):
            box.put(firmware, "next")
        given = box.give(harness / "run.resc", "run.resc")
        assert not box.run(["sh", "-c", f"echo x >> {given} || rm -f {given}"]).ok and given.read_text() == "start\n"


@pytest.mark.root
def test_the_scratch_directory_cannot_be_swapped_for_a_link(place, harness):
    # With /tmp/<user dir> owned by the participant, `mv` and `ln -s` redirect root's next write.
    with box_for(place) as box:
        got = box.run(["sh", "-c", f"mv {box.work} {box.work}2; ln -s {harness} {box.work}"], cwd="/")
        assert "ermission denied" in got.text and box.work.is_dir() and not box.work.is_symlink()


@pytest.mark.root
def test_files_left_in_shared_directories_are_removed(place):
    with box_for(place) as box:
        shared = place / "shared"
        (shared / "graders").write_text("keep")
        box.run(["sh", "-c", f"echo x > {shared}/plan.json; mkdir {shared}/d; ln -s /etc/passwd {shared}/link"])
        assert sorted(Path(p).name for p in box.sweep()) == ["d", "link", "plan.json"]
        assert [p.name for p in shared.iterdir()] == ["graders"]


def test_manifest_names_what_changed(tmp_path):
    tree = tmp_path / "harness"
    tree.mkdir()
    for name in ("a.py", "b.py", "c.py", "d.py"):
        (tree / name).write_text("1")
    (tree / "link").symlink_to("a.py")
    manifest = Manifest.take([tree])
    manifest.save(tmp_path / "m.json")
    assert Manifest.load(tmp_path / "m.json").changes() == []
    info = (tree / "a.py").stat()
    (tree / "a.py").write_text("2")
    os.utime(tree / "a.py", ns=(info.st_atime_ns, info.st_mtime_ns))  # same size, same mtime
    (tree / "b.py").unlink()
    (tree / "c.py").chmod(0o666)
    (tree / "e.py").write_text("new")
    (tree / "link").unlink()
    (tree / "link").symlink_to("d.py")
    names = [line.replace(f"{tree}/", "") for line in Manifest.load(tmp_path / "m.json").changes()]
    assert names == ["a.py changed", "b.py removed", "c.py changed", "e.py added", "link changed"]


def test_quick_manifest_sees_a_change_with_the_old_mtime(tmp_path):
    (tmp_path / "sdk").mkdir()
    lib = tmp_path / "sdk" / "lib.a"
    lib.write_text("1")
    manifest = Manifest.take([], quick=[tmp_path / "sdk"])
    assert manifest.changes() == []
    info = lib.stat()
    time.sleep(0.02)
    lib.write_text("2")
    os.utime(lib, ns=(info.st_atime_ns, info.st_mtime_ns))
    assert manifest.changes() == [f"{lib} changed"]


def test_a_changed_trusted_file_is_a_failed_run_with_its_own_check(tmp_path):
    harness = tmp_path / "h"
    harness.mkdir()
    (harness / "v.py").write_text("1")
    manifest = Manifest.take([harness])
    (harness / "v.py").write_text("2")
    results = Results("example", "Example")
    results.check("other", "Other", True)
    assert manifest.check(results) is False
    assert results.write(tmp_path / "out") == 1
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    check = doc["checks"][-1]
    assert (check["id"], check["passed"], doc["verdict"]) == ("trusted-inputs", False, "fail")
    assert "v.py changed" in check["detail"]


def cli(*args):
    return subprocess.run([sys.executable, "-P", "-m", "labkit.sandbox", *map(str, args)], cwd="/",
                          env={**os.environ, "PYTHONPATH": str(KIT)}, capture_output=True, text=True)


@pytest.mark.root
def test_command_line_build_for_a_bash_entrypoint(place, harness):
    firmware = place / "firmware"
    firmware.mkdir()
    (firmware / "Makefile").write_text("fw.elf:\n\tprintf '\\177ELF' > fw.elf\nbad:\n\tfalse\nnone:\n\ttrue\n")
    common = ["build", "--source", firmware, "--log", place / "build.log", "--protect", harness]
    done = cli(*common, "--fetch", f"app/fw.elf={place}/fw.elf", "--", "make", "-C", "app", "fw.elf")
    assert done.returncode == 0 and (place / "fw.elf").read_bytes() == b"\x7fELF", done.stderr
    assert cli(*common, "--", "make", "-C", "app", "bad").returncode == 1
    assert "error: the build ended with exit code 2" in (place / "build.log").read_text()
    assert cli(*common, "--fetch", f"app/fw.elf={place}/x", "--", "make", "-C", "app", "none").returncode == 1
    assert "error: app/fw.elf" in (place / "build.log").read_text()
    # The platform's own problem has another exit code than the participant's.
    assert cli(*common, "--hide", harness, "--", "true").returncode == 3


def test_command_line_snapshot_and_verify(tmp_path):
    harness = tmp_path / "h"
    harness.mkdir()
    (harness / "v.py").write_text("1")
    assert cli("snapshot", tmp_path / "m", harness).returncode == 0
    assert cli("verify", tmp_path / "m").returncode == 0
    (harness / "v.py").write_text("2")
    done = cli("verify", tmp_path / "m")
    assert done.returncode == 1 and "v.py changed" in done.stdout
