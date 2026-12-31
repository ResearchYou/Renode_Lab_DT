"""Matrices start in the order of the list, one at a time, when there is room, and never twice."""
import os
import subprocess
import time
from pathlib import Path

QUEUE = Path(__file__).resolve().parents[1] / "flight-queue"


def until(condition, seconds=10):
    for _ in range(seconds * 20):
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_order_room_reserve_and_end(tmp_path):
    started = tmp_path / "kept.txt"
    keep = tmp_path / "keep"
    keep.write_text(f'#!/bin/bash\necho "$1 $4" >> {started}\n')
    room = tmp_path / "room"  # MEM CPU: there is as much memory as the file says; it writes down what it was asked
    room.write_text(f'#!/bin/bash\necho "$1 $2" >> {tmp_path}/asked.txt\n[ "$1" -le "$(cat {tmp_path}/free)" ]\n')
    for script in (keep, room):
        script.chmod(0o755)
    (tmp_path / "free").write_text("9000\n")
    rows = tmp_path / "flights.tsv"
    line = "{0}\t6\t{1}\t2\t{2}/{0}mx\t{2}/{0}/go.sh\n".format
    rows.write_text("# order of 31 Dec\n" + line("big", 8000, tmp_path) + line("small", 1000, tmp_path))
    (tmp_path / "flights.tsv.reserve").write_text("2000 3\n")
    env = dict(os.environ, KEEP=str(keep), ROOM=str(room), PAUSE="0.05")
    queue = subprocess.Popen(["bash", str(QUEUE), str(rows)], env=env)
    try:
        log = tmp_path / "flights.tsv.log"
        assert until(lambda: log.exists() and "big waits for room" in log.read_text())
        assert (tmp_path / "asked.txt").read_text().splitlines()[0] == "10000 9"
        assert not started.exists()  # the small one fits and still waits: the order is the list's

        (tmp_path / "free").write_text("10000\n")
        assert until(started.exists)
        time.sleep(0.5)
        assert started.read_text() == f"big {tmp_path}/big/go.sh\n"  # it holds one level's pods only

        out = tmp_path / "bigmx"
        out.mkdir()
        (out / "orch.log").write_text("t start l1-rest 9 rows, 2 pods\n")
        time.sleep(0.5)
        assert len(started.read_text().splitlines()) == 1
        with (out / "orch.log").open("a") as f:
            f.write("t start l2-rest 9 rows, 2 pods\n")
        assert until(lambda: len(started.read_text().splitlines()) == 2)

        with rows.open("a") as f:
            f.write("END\n")
        time.sleep(0.5)
        assert queue.poll() is None  # `small` has not reached its pods
        (tmp_path / "smallmx").mkdir()
        (tmp_path / "smallmx" / "orch.log").write_text("t build small-l1 from 0 rc=1\n")
        assert queue.wait(timeout=10) == 0
    finally:
        queue.kill()
    assert (tmp_path / "flights.tsv.started").read_text() == "big\nsmall\n"


def test_a_stop_file_ends_it(tmp_path):
    rows = tmp_path / "flights.tsv"
    rows.write_text("")
    (tmp_path / "flights.tsv.stop").touch()
    subprocess.run(["bash", str(QUEUE), str(rows)], check=True, timeout=10, env=dict(os.environ, PAUSE="0.05"))
    assert "stopped" in (tmp_path / "flights.tsv.log").read_text()
