from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import types
import time
from pathlib import Path

import pytest

from labkit import completion, resc as resc_module
from labkit.resc import Resc, format_duration, ram_fill, run_renode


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


def test_realtime_hold_stays_unless_the_generator_lifts_it() -> None:
    script = Resc().mach_create("a").quantum(0.0001).serial_execution().run_for(1)
    assert "AdvanceImmediately" not in script.text()


def test_lifting_the_realtime_hold_emits_one_line_before_the_run() -> None:
    script = Resc().mach_create("a").mach_create("b").serial_execution().lift_realtime_hold().run_for(1)
    assert script.text().splitlines() == [
        'mach create "a"',
        'mach create "b"',
        "emulation SetGlobalSerialExecution true",
        "emulation SetGlobalAdvanceImmediately true",
        'emulation RunFor "00:00:01.000000"',
    ]


def test_a_machine_created_after_the_hold_was_lifted_needs_a_second_call() -> None:
    script = Resc().mach_create("a").lift_realtime_hold().run_for(1).mach_create("replay")
    with pytest.raises(ValueError, match="created after lift_realtime_hold"):
        script.run_for(1)
    script.lift_realtime_hold().run_for(1)
    assert script.text().count("SetGlobalAdvanceImmediately true") == 2


def test_run_renode_returns_exit_code(tmp_path: Path) -> None:
    renode = fake_renode(tmp_path, 'echo "args: $*"\nexit 3\n')
    resc = tmp_path / "run.resc"
    resc.write_text("quit\n")
    log = tmp_path / "renode.log"

    info = run_renode(resc, log, timeout_s=30, renode=renode)

    assert info["exit_code"] == 3
    assert info["timed_out"] is False
    assert info["wall_seconds"] >= 0
    assert f"args: --disable-xwt --console --plain {resc}" in log.read_text()


@pytest.mark.parametrize("options, plain, held", [
    ({}, True, True),
    ({"args": (*resc_module.RENODE_ARGS, "--plain"), "hold_stdin": True}, True, True),  # as written for 1.5.0
    ({"args": resc_module.COLOUR_CONSOLE_ARGS}, False, False),
    ({"args": resc_module.COLOUR_CONSOLE_ARGS, "hold_stdin": True}, False, True),
])
def test_input_is_held_open_unless_the_old_console_is_asked_for(
        tmp_path: Path, options: dict[str, object], plain: bool, held: bool) -> None:
    # read -t: 1 at end of file, above 128 when the input stays open and says nothing
    renode = fake_renode(tmp_path, 'read -r -t 0.5 line; rc=$?\necho "args: $*"\n[ $rc -gt 128 ] && echo held\nexit 0\n')
    (tmp_path / "run.resc").write_text("quit\n")
    run_renode(tmp_path / "run.resc", tmp_path / "log", timeout_s=30, renode=renode, **options)
    text = (tmp_path / "log").read_text()
    assert (text.count("--plain"), "held" in text.splitlines()) == (int(plain), held)


def test_the_command_line_can_ask_for_the_old_console(tmp_path: Path) -> None:
    (tmp_path / "run.resc").write_text("quit\n")
    for option, plain in (("--plain", True), ("--no-plain", False)):
        code = resc_module.main(["run", str(tmp_path / "run.resc"), str(tmp_path / "log"), "--timeout", "30", "--out",
                                 str(tmp_path / "o"), "--renode", fake_renode(tmp_path, 'echo "$*"\n'), option])
        assert code == 0 and ("--plain" in (tmp_path / "log").read_text()) is plain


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
    # SIGKILL is delivered at once but the child leaves /proc a moment later.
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


def test_a_power_cut_resets_and_then_overwrites_both_rams(tmp_path: Path) -> None:
    fill = ram_fill(tmp_path)
    script = Resc()
    script.mach_create("tag").platform("/lab/tag.repl")
    script.reset_macro("/lab/fw.elf", "sysbus.nvic Frequency 168000000")
    script.run_for(2).power_cut("tag", fill).run_for(15.5)

    assert script.text().splitlines()[2:] == [
        'macro reset "sysbus LoadELF @/lab/fw.elf; sysbus.nvic Frequency 168000000"',
        "runMacro $reset",
        'emulation RunFor "00:00:02.000000"',
        'mach set "tag"',
        "machine Reset",
        f"sysbus LoadBinary @{tmp_path}/ram_20000000.bin 0x20000000",
        f"sysbus LoadBinary @{tmp_path}/ram_10000000.bin 0x10000000",
        'emulation RunFor "00:00:15.500000"',
    ]
    assert (tmp_path / "ram_20000000.bin").read_bytes() == b"\xa5" * 131072
    assert (tmp_path / "ram_10000000.bin").read_bytes() == b"\xa5" * 65536


def test_the_macro_form_for_hooks_fills_after_the_elf(tmp_path: Path) -> None:
    """The form SkyPatch runs (sp09-a-trial-cut: the word reads a5a5a5a5 after the cut)."""
    fill = ram_fill(tmp_path, [(0x20000000, 16)])
    line = Resc().reset_macro("/b.elf", *fill).text().splitlines()[0]
    assert line == f'macro reset "sysbus LoadELF @/b.elf; sysbus LoadBinary @{tmp_path}/ram_20000000.bin 0x20000000"'


def test_a_power_cut_without_a_fill_is_refused() -> None:
    with pytest.raises(ValueError, match="keeps the RAM"):
        Resc().power_cut("tag", [])


def finished_script(tmp_path: Path) -> tuple[Path, str]:
    script = Resc().run_for(10).run_for(2.5).finish()
    assert script.text().splitlines()[-1] == "quit"
    return script.write(tmp_path / "run.resc"), script.text().splitlines()[-2].split('"')[1]


def test_the_end_marker_names_the_time_and_differs_per_script(tmp_path: Path) -> None:
    _, marker = finished_script(tmp_path)
    _, other = finished_script(tmp_path)
    assert marker.endswith(" t=12.500000") and marker != other


@pytest.mark.parametrize("body, reached", [
    ("echo '{marker}'", True),
    ("printf '\\033[;032m{marker}\\033[0m\\r\\n'", True),
    ("echo 'LABKIT-END 0000000000000000 t=12.500000'", False),
    ("echo 'uart: {marker}'", False),
    ("echo nothing", False),
])
def test_only_the_scripts_own_marker_counts(tmp_path: Path, body: str, reached: bool) -> None:
    path, marker = finished_script(tmp_path)
    renode = fake_renode(tmp_path, body.replace("{marker}", marker) + "\n")
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=renode)
    assert info["end_reached"] is reached and info["planned_seconds"] == 12.5


# What yk17's void row most likely looked like: a line of the log thread inside the echo.
SPLIT = "echo '{head}05:20:18.3003 [INFO] mockUsb: MOCK_USB_HOST: END t=600000'\necho '{rest}'"


@pytest.mark.parametrize("body, seen", [
    ("echo '{marker} at=12.5' >> $LABKIT_END_FILE; echo '{marker}'", ["file", "console"]),
    ("echo '{marker} at=12.5' >> $LABKIT_END_FILE; " + SPLIT, ["file"]),
    (SPLIT, []),
    # Firmware prints the marker's text: on a UART the console shows, whole, on a line of its own.
    ("printf 'x\\rLABKIT-END 0123456789abcdef t=12.500000 at=12.5\\r\\nLABKIT-END 0123456789abcdef t=12.500000\\n'", []),
    ("echo 'LABKIT-END 0123456789abcdef t=12.500000 at=12.5' >> $LABKIT_END_FILE", []),
    # Renode quotes the command that failed.
    ("echo \"There was an error executing command 'echo {marker}'\"", []),
])
def test_the_file_proves_the_end_when_the_console_is_torn(tmp_path: Path, body: str, seen: list[str]) -> None:
    path, marker = finished_script(tmp_path)
    for name, text in (("{marker}", marker), ("{head}", marker[:17]), ("{rest}", marker[17:])):
        body = body.replace(name, text)
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body + "\n"))
    assert info["end_reached"] is bool(seen) and info["end_seen_in"] == seen
    assert info["virtual_seconds"] == (12.5 if "file" in seen else None)


def test_the_proof_is_private_and_gone_after_the_run(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    renode = fake_renode(tmp_path, 'echo "$LABKIT_END_FILE"; stat -c %a "$(dirname "$LABKIT_END_FILE")"\n')
    run_renode(path, tmp_path / "log", timeout_s=30, renode=renode)
    place, mode = (tmp_path / "log").read_text().split()
    assert mode == "700" and not Path(place).parent.exists()


def test_the_markers_command_writes_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The python command itself, with Renode's classes replaced."""
    path, marker = finished_script(tmp_path)
    command = path.read_text().splitlines()[-3]
    assert command.startswith('python "') and command.count('"') == 2
    core = types.ModuleType("Antmicro.Renode.Core")
    now = types.SimpleNamespace(ElapsedVirtualTime=types.SimpleNamespace(TotalSeconds=12.5))
    core.EmulationManager = types.SimpleNamespace(  # type: ignore[attr-defined]
        Instance=types.SimpleNamespace(CurrentEmulation=types.SimpleNamespace(MasterTimeSource=now)))
    for name in ("Antmicro", "Antmicro.Renode"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    monkeypatch.setitem(sys.modules, "Antmicro.Renode.Core", core)
    monkeypatch.delenv(resc_module.END_FILE, raising=False)
    exec(command[8:-1], {})  # started without run_renode: does nothing
    monkeypatch.setenv(resc_module.END_FILE, str(tmp_path / "end"))
    exec(command[8:-1], {})
    assert (tmp_path / "end").read_text() == f"{marker} at=12.5\n"


def test_a_script_without_a_marker_says_so(tmp_path: Path) -> None:
    (tmp_path / "run.resc").write_text("quit\n")
    info = run_renode(tmp_path / "run.resc", tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, "exit 0\n"))
    assert info["end_reached"] is None and info["planned_seconds"] is None


def test_the_processor_budget_stops_a_busy_child(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    renode = fake_renode(tmp_path, f"{sys.executable} -c 'while True: pass'\n")
    info = run_renode(path, tmp_path / "log", timeout_s=60, cpu_budget_s=0.5, renode=renode)
    assert info["cpu_exceeded"] and not info["timed_out"] and info["exit_code"] == 152
    assert 0.5 < info["cpu_seconds"] < 10


FLOODS = {
    "renode.log": "while :; do echo 'WARNING: WriteDoubleWord to non existing peripheral at 0x{0:08X}, padding padding'; done",
    "uart.log": "mkdir {dir}/renode-out; exec 7>>{dir}/renode-out/uart.log; while :; do echo 'a line of the console of the node, padding padding' >&7; done",
    "hook.log": "while :; do head -c 60000 /dev/zero >> {dir}/hook.log; done",
}


@pytest.mark.parametrize("name", FLOODS)
def test_a_flood_of_output_stops_the_run_and_is_the_firmwares(tmp_path: Path, name: str) -> None:
    """HALO hc20: a warning per write to a register that does not exist, until the container was killed."""
    path, _ = finished_script(tmp_path)
    renode = fake_renode(tmp_path, "sleep 0.3\n" + FLOODS[name].replace("{dir}", str(tmp_path)) + "\n")
    info = run_renode(path, tmp_path / "renode.log", timeout_s=60, cpu_budget_s=50, renode=renode,
                      output_limit_mib=2, outputs=[tmp_path / "hook.log"])
    assert info["output_exceeded"] == name and info["exit_code"] == 153 and info["output_mib"] > 2
    assert not info["timed_out"] and not info["cpu_exceeded"] and info["end_reached"] is False
    assert 2 * 2**20 < next(tmp_path.rglob(name)).stat().st_size  # what was written is still there
    ending = completion.judge(info, [completion.TrustedLog("host", tmp_path / "none.log", end="END")])
    assert ending.cause == "firmware" and "more than 2 MiB" in ending.text and name in ending.text


def test_a_normal_run_stays_below_the_output_limit(tmp_path: Path) -> None:
    path, marker = finished_script(tmp_path)
    (tmp_path / "earlier.log").write_bytes(b"x" * (3 << 20))  # of an earlier segment
    os.mkdir(tmp_path / "renode-1")
    body = (f"exec 7>>{tmp_path}/earlier.log 8>{tmp_path}/renode-1/memory 9<{tmp_path}/earlier.log\necho more >&7\n"
            f"head -c 5000000 /dev/zero >&8\nhead -c 1000000 /dev/zero\necho\nsleep 0.5\necho '{marker}'\n")
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body), output_limit_mib=2)
    assert info["exit_code"] == 0 and info["end_reached"] and info["output_exceeded"] == ""
    assert 0.9 < info["output_mib"] < 1.1


def test_waiting_uses_no_budget(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    info = run_renode(path, tmp_path / "log", timeout_s=3, cpu_budget_s=2.5, renode=fake_renode(tmp_path, "sleep 30\n"))
    assert info["timed_out"] and not info["cpu_exceeded"] and info["cpu_seconds"] < 1


def test_a_budget_above_the_wall_limit_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="below the wall clock limit"):
        run_renode(tmp_path / "x", tmp_path / "log", timeout_s=10, cpu_budget_s=10)


def test_the_command_for_shell_entrypoints(tmp_path: Path) -> None:
    path, marker = finished_script(tmp_path)
    renode = fake_renode(tmp_path, f"echo \"$*\"\necho '{marker}'\nread -t 0.2 line\n[ $? -gt 128 ] || exit 9\nexit 5\n")
    done = subprocess.run([sys.executable, "-P", "-m", "labkit.resc", "run", str(path), str(tmp_path / "log"),
                           "--timeout", "30", "--out", str(tmp_path / "run.json"), "--renode", renode],
                          env={**os.environ, "PYTHONPATH": str(Path(resc_module.__file__).parents[1])}, cwd="/")
    assert done.returncode == 5  # 9: standard input was at end of file
    assert json.loads((tmp_path / "run.json").read_text())["end_reached"] is True
    assert "--console --plain" in (tmp_path / "log").read_text()
