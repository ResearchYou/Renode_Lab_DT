"""The shim, one behaviour per case of tests/twin/cases.c.  Times are us of virtual time."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TWIN = ROOT / "trusted" / "twin"


@pytest.fixture(scope="module")
def binary(tmp_path_factory):
    out = tmp_path_factory.mktemp("shim") / "cases"
    sources = [TWIN / "shim" / f"{n}.c" for n in ("kernel", "net", "bus")]
    includes = [TWIN / "shim" / "include", TWIN / "shim", TWIN, ROOT / "given" / "include"]
    subprocess.run(["gcc", "-std=gnu11", "-O1", "-o", str(out), *[f"-I{i}" for i in includes],
                    str(ROOT / "tests" / "twin" / "cases.c"), *map(str, sources)], check=True)
    return out


def run(binary, case) -> list[tuple[int, str]]:
    done = subprocess.run([str(binary), case], capture_output=True, text=True, timeout=30, check=True)
    return [(int(line.split()[0]), line.split(" ", 1)[1]) for line in done.stdout.splitlines()]


def test_a_poll_times_out_at_the_tick(binary):
    # started on tick 20 (+2 us of wake), 7 ms are 14 ticks and one more
    assert run(binary, "poll") == [(10002, "poll start"), (17502, "poll end n=0")]


def test_a_recv_returns_a_part_then_zero_and_send_fails_after_the_peer_left(binary):
    assert [what for _, what in run(binary, "stream")] == [
        "part n=4 abcd", "rest n=6 efghij", "empty n=-1 again=1", "closed n=0", "send n=-1 notconn=1"]


def test_two_accepts(binary):
    lines = [what for _, what in run(binary, "two")]
    assert lines[0] == "accepted 1 2"
    assert sorted(lines[1:]) == ["from fd=1 a", "from fd=2 b"]


def test_connect_without_a_listener_is_refused(binary):
    assert [what for _, what in run(binary, "refused")] == ["connect failed errno=111 refused=1"]


def test_contexts_and_the_poll_limit(binary):
    assert [what for _, what in run(binary, "limits")] == ["sockets 8", "poll6 -1 nomem=1", "poll5 0"]


def test_a_mutex_held_across_a_sleep(binary):
    lines = run(binary, "mutex")
    assert [what for _, what in lines] == ["first sleeps", "second wants", "first woke", "second has", "joined"]
    # 1200 us are 3 ticks and one more: the sleeper wakes on tick 24
    assert [t for t, _ in lines] == [10002, 10002, 12002, 12002, 12002]


def test_semaphore_queue_priority_and_thread_define(binary):
    # the thread of K_THREAD_DEFINE has the higher priority: it takes over at each give and put
    assert [what for _, what in run(binary, "sem")] == [
        "urgent runs at once", "main goes on", "got 1", "got 2", "got 3", "queue dry"]


def test_rs485_get_times_out_and_then_hears_the_bus(binary):
    lines = run(binary, "bus")
    assert lines[:2] == [(20002, "wait"), (22502, "got=0")]
    # the device is later on this bus than the machine that listens: it hears the byte in the next quantum
    assert lines[2] == (30102, "got=1 c=5a t=30102")


def test_a_loop_that_never_waits_is_stopped(binary):
    done = subprocess.run([str(binary), "spin"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 3 and "spins" in done.stderr
