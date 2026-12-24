from __future__ import annotations

import os
import stat
import time
from pathlib import Path

from labkit.resc import Resc, format_duration, run_renode


def fake_renode(tmp_path: Path, body: str) -> str:
    script = tmp_path / "renode"
    script.write_text("#!/usr/bin/env bash\n" + body)
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return str(script)


def test_format_duration() -> None:
    assert format_duration(1.5) == "00:00:01.500000"
    assert format_duration(3725.25) == "01:02:05.250000"
    assert format_duration(0) == "00:00:00.000000"


def test_builder_emits_hub_and_run_commands_in_order(tmp_path: Path) -> None:
    script = Resc()
    script.comment("demo plant")
    script.mach_create("plc")
    script.platform("/lab/plc.repl")
    script.uart_hub("bus", [("plc", "usart1"), ("hmi", "usart2")])
    script.quantum(0.5)
    script.run_for(10)
    script.quit()
    path = script.write(tmp_path / "run.resc")

    assert path.read_text().splitlines() == [
        "# demo plant",
        'mach create "plc"',
        "machine LoadPlatformDescription @/lab/plc.repl",
        'emulation CreateUARTHub "bus"',
        'mach set "plc"',
        "connector Connect sysbus.usart1 bus",
        'mach set "hmi"',
        "connector Connect sysbus.usart2 bus",
        'emulation SetGlobalQuantum "00:00:00.500000"',
        'emulation RunFor "00:00:10.000000"',
        "quit",
    ]
    assert script.text().endswith("\n")


def test_run_renode_returns_exit_code(tmp_path: Path) -> None:
    renode = fake_renode(tmp_path, 'echo "args: $*"\nexit 3\n')
    resc = tmp_path / "run.resc"
    resc.write_text("quit\n")
    log = tmp_path / "renode.log"

    info = run_renode(resc, log, timeout_s=30, renode=renode)

    assert info["exit_code"] == 3
    assert info["timed_out"] is False
    assert info["wall_seconds"] >= 0
    assert f"args: --disable-xwt --console {resc}" in log.read_text()


def test_run_renode_times_out_and_kills_group(tmp_path: Path) -> None:
    pidfile = tmp_path / "child.pid"
    # The backgrounded child keeps the group busy if the group is not killed.
    renode = fake_renode(tmp_path, f"sleep 30 &\necho $! > {pidfile}\nsleep 30\nexit 0\n")
    resc = tmp_path / "run.resc"
    resc.write_text("quit\n")

    info = run_renode(resc, tmp_path / "renode.log", timeout_s=1, renode=renode)

    assert info["exit_code"] == 124
    assert info["timed_out"] is True
    assert info["wall_seconds"] < 20
    child = int(pidfile.read_text())
    # run_renode waits for its own child only; on a loaded host the killed grandchild needs a
    # moment to go. Left alive it would sleep for 30 s.
    deadline = time.monotonic() + 5
    while Path(f"/proc/{child}").exists() and not _zombie(child) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not Path(f"/proc/{child}").exists() or _zombie(child)


def _zombie(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split()[2]
    except OSError:
        return True
    return state == "Z"


def test_run_renode_writes_output_to_log(tmp_path: Path) -> None:
    renode = fake_renode(tmp_path, 'echo monitor line\necho problem >&2\nexit 0\n')
    resc = tmp_path / "run.resc"
    resc.write_text("quit\n")
    log = tmp_path / "renode.log"

    run_renode(resc, log, timeout_s=30, renode=renode)

    assert os.path.isfile(log)
    assert log.read_text().splitlines() == ["monitor line", "problem"]