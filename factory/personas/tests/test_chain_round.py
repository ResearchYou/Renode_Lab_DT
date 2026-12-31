"""A persona session never straddles the engine's restart at 04:00."""
import os
import subprocess
import time
from datetime import datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "rounds" / "chain-round.sh"


@pytest.mark.parametrize(
    "start, minutes, answer",
    [
        ("2026-12-30 23:00", 120, "yes"),
        ("2026-12-31 01:50", 120, "yes"),
        ("2026-12-31 01:51", 120, "no"),
        ("2026-12-31 00:01", 230, "no"),
        ("2026-12-31 05:01", 150, "yes"),
    ],
)
def test_session_ends_before_the_restart(start, minutes, answer, tmp_path):
    (tmp_path / "lab-sessions" / "logs").mkdir(parents=True)
    env = dict(os.environ, HOME=str(tmp_path), NOW=str(int(datetime.fromisoformat(start).timestamp())))
    out = subprocess.run(
        ["bash", str(SCRIPT), "--may-start", str(minutes)], env=env, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == answer


@pytest.mark.parametrize("least, answer", [(None, "yes"), ("1", "yes"), ("99999999", "no")])
def test_no_session_starts_without_the_memory_asked_for(least, answer, tmp_path):
    logs = tmp_path / "lab-sessions" / "logs"
    logs.mkdir(parents=True)
    if least:
        (logs / "mem.min").write_text(least + "\n")
    out = subprocess.run(
        ["bash", str(SCRIPT), "--memory-ok"], env=dict(os.environ, HOME=str(tmp_path)), capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == answer


QUEUE = SCRIPT.with_name("round-queue.sh")


def _home(tmp_path):
    """A home in which a round is a line in rounds.txt and the engine answers at once."""
    logs = tmp_path / "lab-sessions" / "logs"
    logs.mkdir(parents=True)
    hub = tmp_path / "Renode_Lab_DT-factory" / "factory"
    (hub / "bin").mkdir(parents=True)
    (hub / "personas" / "hints").mkdir(parents=True)
    (hub / "bin" / "fep-probe.py").write_text('print("probe: first token after 0.5 s, total 1.0 s")\n')
    (hub / "personas" / "hints" / "h.md").write_text("hints\n")
    stub = logs / "chain-round.sh"
    stub.write_text('#!/usr/bin/env bash\necho "$1 $2 $3 $5 $6 TMO=$TMO CHECK=$CHECK" >> rounds.txt\n')
    stub.chmod(0o755)
    for surface in ("a-1", "b-1", "c-1"):
        (tmp_path / "lab-sessions" / "surfaces" / surface / "firmware").mkdir(parents=True)
    env = dict(os.environ, HOME=str(tmp_path), PAUSE="0.2", TOKEN_GUARD="2099-01-01 00:00", TOKEN_END="2099-01-01 01:00")
    return logs, env


def _row(tag, flag, hints="h.md"):
    return "\t".join([tag, f"{tag[0]}:1", hints, "results", "150", "600", str(flag), "bash run.sh"]) + "\n"


def test_the_queue_runs_a_round_once_its_flag_exists_and_each_only_once(tmp_path):
    logs, env = _home(tmp_path)
    ready, later = tmp_path / "ready", tmp_path / "later"
    ready.touch()
    rows = logs / "rounds.tsv"
    rows.write_text(_row("a1", later) + _row("b1", ready) + "END\n")
    queue = subprocess.Popen(["bash", str(QUEUE), str(rows), "2"], env=env)
    try:
        done = logs / "rounds.txt"
        for _ in range(100):
            if done.exists():
                break
            time.sleep(0.1)
        time.sleep(1)
        assert done.read_text() == "b1 b:1 b-1 results 150 TMO=600 CHECK=bash run.sh\n"
        later.touch()
        assert queue.wait(timeout=20) == 0
    finally:
        queue.kill()
    assert [line.split()[0] for line in done.read_text().splitlines()] == ["b1", "a1"]


def test_the_queue_says_which_hints_are_missing_and_goes_on(tmp_path):
    logs, env = _home(tmp_path)
    ready = tmp_path / "ready"
    ready.touch()
    rows = logs / "rounds.tsv"
    rows.write_text(_row("a1", ready, "none.md") + _row("c1", ready) + "END\n")
    subprocess.run(["bash", str(QUEUE), str(rows), "1"], env=env, check=True, timeout=30)
    assert "NO HINTS none.md" in (logs / "chain.log").read_text()
    assert [line.split()[0] for line in (logs / "rounds.txt").read_text().splitlines()] == ["c1"]


def test_no_session_starts_above_the_common_limit(tmp_path):
    logs, env = _home(tmp_path)
    (logs / "sessions.max").write_text("0\n")
    launched = logs / "launched.txt"
    (logs / "launch-session.sh").write_text('#!/usr/bin/env bash\necho "$2" >> launched.txt\n')
    (logs / "launch-session.sh").chmod(0o755)
    hour = datetime.now().hour
    if hour in (3, 4) or hour == 2:
        pytest.skip("no session starts in these hours anyway")
    env.update(NOCHECK="1", NOREPLAY="1", TOKEN_GUARD="2099-01-01 00:00", WALL_MIN="1")
    chain = subprocess.Popen(["bash", str(SCRIPT), "t1", "a:1", "a-1", "h.md", "results", "1", "ana-georgescu"], env=env)
    try:
        time.sleep(3)
        assert not launched.exists()
    finally:
        chain.kill()


def test_a_round_that_is_cut_short_waits_for_its_running_session(tmp_path):
    logs, env = _home(tmp_path)
    (logs / "launch-session.sh").write_text('#!/usr/bin/env bash\ntouch chain.stop\nsleep 3\necho "$2" >> ended.txt\n')
    (logs / "launch-session.sh").chmod(0o755)
    if datetime.now().hour in (2, 3, 4):
        pytest.skip("no session starts in these hours anyway")
    env.update(NOCHECK="1", NOREPLAY="1", WALL_MIN="1", CONC="1", STEP="0.2")
    args = [f"cut{os.getpid()}", "a:1", "a-1", "h.md", "results", "1", "ana-georgescu darius-stan"]
    subprocess.run(["bash", str(SCRIPT), *args], env=env, check=True, timeout=30)
    assert (logs / "ended.txt").read_text() == "ana-georgescu\n"
    log = (logs / "chain.log").read_text()
    assert "stopped before" in log and "DONE, cut short" in log
