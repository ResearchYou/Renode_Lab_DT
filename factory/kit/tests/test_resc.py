from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import types
import time
from pathlib import Path

import pytest

from labkit import completion, resc as resc_module
from labkit.resc import Resc, format_duration, mark_token, pace_mark, paced_run, ram_fill, run_renode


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


ABORT_SINGLE = ("03:03:08.2414 [ERROR] cpu: CPU abort [PC=0x60000000]: "
                "Trying to execute code outside RAM or ROM at 0x60000000.")
ABORT_GATEWAY = ("04:40:29.0012 gateway-2/cpu: CPU abort [PC=0xC07EA8C]: "
                 "Trying to execute code outside RAM or ROM")


@pytest.mark.parametrize("line, machine, pc", [
    (ABORT_SINGLE, "", "0x60000000"),
    (ABORT_GATEWAY, "gateway-2", "0xC07EA8C"),
    (ABORT_GATEWAY + "x" * 500, "gateway-2", "0xC07EA8C"),
])
def test_run_renode_stops_at_a_cpu_abort_and_reports_it(tmp_path: Path, line: str, machine: str, pc: str) -> None:
    path, _ = finished_script(tmp_path)
    body = f"echo '{line}'\nsleep 30\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=10, renode=fake_renode(tmp_path, body))
    assert info["exit_code"] == 154 and info["cpu_abort"] == {
        "machine": machine, "pc": pc, "line": line.split(" ", 1)[1][:300]}
    assert info["wall_seconds"] < 8 and not info["timed_out"]


@pytest.mark.parametrize("line", [
    "03:03:08.2414 [INFO] n0/usart2: [host: 1.2s (+1.2s)|virt: 0.5s (+0.5s)] gateway-2/cpu: CPU abort [PC=0x60000000]: x",
    "console says gateway-2/cpu: CPU abort [PC=0x60000000]",
    "03:03:08.2414 [ERROR] cpu: CPU abort [PC=nowhere]",
])
def test_a_line_that_quotes_an_abort_is_none(tmp_path: Path, line: str) -> None:
    path, _ = finished_script(tmp_path)
    info = run_renode(path, tmp_path / "renode.log", timeout_s=10, renode=fake_renode(tmp_path, f"echo '{line}'\nexit 0\n"))
    assert info["exit_code"] == 0 and info["cpu_abort"] is None


def test_an_abort_line_split_over_two_writes_is_seen(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    cut = ABORT_SINGLE.index("abort") + 3
    body = (f"printf '%s' '{ABORT_SINGLE[:cut]}'\nsleep 0.3\n"
            f"printf '%s\\n' '{ABORT_SINGLE[cut:]}'\nsleep 30\n")
    info = run_renode(path, tmp_path / "renode.log", timeout_s=10, renode=fake_renode(tmp_path, body))
    assert info["exit_code"] == 154 and info["cpu_abort"] == {
        "machine": "", "pc": "0x60000000", "line": ABORT_SINGLE.split(" ", 1)[1]}


def test_renode_that_ends_after_an_abort_keeps_its_exit_code(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    body = f"echo '{ABORT_SINGLE}'\nexit 7\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body))
    assert info["exit_code"] == 7 and info["cpu_abort"]["pc"] == "0x60000000"


def test_an_abort_and_a_wall_limit_in_one_run_still_fail_the_firmware(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    body = f"echo '{ABORT_SINGLE}'\nsleep 30\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=0.5, renode=fake_renode(tmp_path, body))
    assert info["timed_out"] and info["exit_code"] == 124 and info["cpu_abort"]["pc"] == "0x60000000"
    ending = completion.judge(info, [completion.TrustedLog("host", tmp_path / "none.log", end="END")])
    assert ending.cause == "firmware" and "0x60000000" in ending.text


def test_a_50_mb_log_with_the_abort_at_its_end_is_read_under_a_second(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    blob = tmp_path / "big.log"
    row = b"2026-12-31 03:03:00.0000 [INFO] device: a line of log output padding padding padding\n"
    with blob.open("wb") as out:
        for _ in range((50 * 2**20) // len(row)):
            out.write(row)
    body = f"cat '{blob}'\nprintf '%s\\n' '{ABORT_SINGLE}'\nsleep 30\n"
    before = time.process_time()
    info = run_renode(path, tmp_path / "renode.log", timeout_s=10, renode=fake_renode(tmp_path, body))
    spent = time.process_time() - before
    assert blob.stat().st_size > 49.9 * 2**20
    assert info["cpu_abort"] and info["cpu_abort"]["pc"] == "0x60000000"
    assert spent + info["cpu_seconds"] < 1.0, (spent, info["cpu_seconds"])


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
    assert (tmp_path / "ram_20000000.bin").read_bytes() == b"\xa5" * 262144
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


def test_run_for_without_marks_keeps_the_script_text_byte_for_byte() -> None:
    script = (Resc()
              .comment("demo kit marks")
              .mach_create("a")
              .platform("/lab/a.repl")
              .load_elf("/lab/fw.elf")
              .uart_file("usart1", "/tmp/a.uart")
              .log_file("/tmp/a.log")
              .quantum(0.5)
              .serial_execution()
              .lift_realtime_hold()
              .run_for(10.6)
              .run_for(2.5))
    assert script.text() == (
        '# demo kit marks\n'
        'mach create "a"\n'
        'machine LoadPlatformDescription @/lab/a.repl\n'
        'sysbus LoadELF @/lab/fw.elf\n'
        'sysbus.usart1 CreateFileBackend @/tmp/a.uart true\n'
        'logFile @/tmp/a.log true\n'
        'emulation SetGlobalQuantum "00:00:00.500000"\n'
        'emulation SetGlobalSerialExecution true\n'
        'emulation SetGlobalAdvanceImmediately true\n'
        'emulation RunFor "00:00:10.600000"\n'
        'emulation RunFor "00:00:02.500000"\n'
    )


def _duration_micros(line: str) -> int:
    match = re.fullmatch(r'emulation RunFor "(\d\d):(\d\d):(\d\d)\.(\d{6})"', line)
    assert match
    hours, minutes, seconds, micros = (int(value) for value in match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1_000_000 + micros


def _mark_tokens(text: str) -> list[str]:
    return re.findall(rf"{resc_module.MARK_WORD} ([0-9a-f]+) at=", text)


def test_marks_split_the_run_into_exact_slices_with_one_token() -> None:
    script = Resc().mach_create("a").quantum(0.0001).run_for(10.6, marks=10)
    lines = script.text().splitlines()
    runs = [line for line in lines if line.startswith("emulation RunFor ")]
    marks = [line for line in lines if resc_module.MARK_WORD in line]

    assert len(runs) == 10 and len(marks) == 9
    assert sum(_duration_micros(line) for line in runs) == 10_600_000
    assert all(line.startswith('python "') and line.count('"') == 2 for line in marks)
    tokens = set(_mark_tokens("\n".join(marks)))
    assert len(tokens) == 1
    assert script._planned == 10.6

    other = Resc().mach_create("a").quantum(0.0001).run_for(10.6, marks=10)
    assert tokens.isdisjoint(_mark_tokens(other.text()))


def test_marks_lie_on_whole_quanta_and_the_last_slice_takes_the_rest() -> None:
    lines = Resc().quantum(0.0001).run_for(1, marks=3).text().splitlines()
    runs = [line for line in lines if line.startswith("emulation RunFor ")]
    assert runs == ['emulation RunFor "00:00:00.333300"', 'emulation RunFor "00:00:00.333300"',
                    'emulation RunFor "00:00:00.333400"']
    # 32.5 s in 33 slices, the row that gave another run when its slices were equal microseconds
    runs = [_duration_micros(line) for line in Resc().quantum(0.0001).run_for(32.5, marks=33).text().splitlines()
            if line.startswith("emulation RunFor ")]
    assert len(runs) == 33 and sum(runs) == 32_500_000 and all(part % 100 == 0 for part in runs)
    # a plan that is no whole number of quanta: only the last slice is off the quantum
    runs = [_duration_micros(line) for line in Resc().quantum(0.3).run_for(1, marks=3).text().splitlines()
            if line.startswith("emulation RunFor ")]
    assert runs == [300_000, 300_000, 400_000]


def test_bad_mark_counts_are_refused() -> None:
    with pytest.raises(ValueError):
        Resc().quantum(0.0001).run_for(1, marks=1)
    with pytest.raises(ValueError):
        Resc().quantum(0.0001).run_for(1, marks=-1)
    with pytest.raises(ValueError, match="more marks than quanta"):
        Resc().quantum(0.0001).run_for(0.0001, marks=2)
    with pytest.raises(ValueError, match="marks need the quantum"):
        Resc().run_for(1, marks=2)


def _marked_script(tmp_path: Path) -> tuple[Path, str, str]:
    script = Resc().mach_create("a").quantum(0.0001).run_for(10.6, marks=10).finish()
    text = script.text()
    token = _mark_tokens(text)[0]
    marker = text.splitlines()[-2].split('"')[1]
    return script.write(tmp_path / "run.resc"), token, marker


def test_mark_lines_of_the_right_token_are_read_and_others_are_ignored(tmp_path: Path) -> None:
    path, token, _ = _marked_script(tmp_path)
    wrong = "f" * 16 if token != "f" * 16 else "0" * 16
    proof_lines = [
        f"{resc_module.MARK_WORD} {token} at=1.06",
        f"{resc_module.MARK_WORD} {token} at=2.12",
        f"{resc_module.MARK_WORD} {token} at=3.18",
        f"{resc_module.MARK_WORD} {wrong} at=9.0",
        f"{resc_module.MARK_WORD} {token} at=abc",
        f"{resc_module.MARK_WORD} {token} at=5.5 trailing",
        f"x {resc_module.MARK_WORD} {token} at=6.5",
    ]
    body = "".join(f"echo '{line}' >> \"$LABKIT_END_FILE\"\n" for line in proof_lines) + "exit 0\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body))
    assert info["reached_seconds"] == 3.18 and info["end_reached"] is False


def test_a_marked_script_that_reached_no_mark_has_zero_reached_seconds(tmp_path: Path) -> None:
    path, _, _ = _marked_script(tmp_path)
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, "exit 0\n"))
    assert info["reached_seconds"] == 0.0 and info["end_reached"] is False


def test_a_script_without_marks_has_no_reached_seconds(tmp_path: Path) -> None:
    path, marker = finished_script(tmp_path)
    body = f"echo '{marker} at=12.5' >> \"$LABKIT_END_FILE\"\necho '{marker}'\nexit 0\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body))
    expected = {"exit_code": 0, "cpu_abort": None, "cpu_budget_seconds": None, "timed_out": False,
                "cpu_exceeded": False, "output_exceeded": "", "output_limit_mib": 64.0, "end_reached": True,
                "end_seen_in": ["file", "console"], "planned_seconds": 12.5, "virtual_seconds": 12.5}
    for key, value in expected.items():
        assert info[key] == value
    assert set(info) == set(expected) | {"reached_seconds", "wall_seconds", "cpu_seconds", "output_mib"}
    assert info["reached_seconds"] is None

    plain = tmp_path / "plain.resc"
    plain.write_text("quit\n")
    bare = run_renode(plain, tmp_path / "bare.log", timeout_s=30, renode=fake_renode(tmp_path, "exit 0\n"))
    assert bare["reached_seconds"] is None
    expected_bare = {"exit_code": 0, "cpu_abort": None, "cpu_budget_seconds": None, "timed_out": False,
                     "cpu_exceeded": False, "output_exceeded": "", "output_limit_mib": 64.0, "end_reached": None,
                     "end_seen_in": [], "planned_seconds": None, "virtual_seconds": None}
    for key, value in expected_bare.items():
        assert bare[key] == value
    assert set(bare) == set(expected_bare) | {"reached_seconds", "wall_seconds", "cpu_seconds", "output_mib"}


def test_all_marks_and_the_end_marker_reach_the_planned_time(tmp_path: Path) -> None:
    path, token, marker = _marked_script(tmp_path)
    marks = "".join(f"echo '{resc_module.MARK_WORD} {token} at={1.06 * k:.2f}' >> \"$LABKIT_END_FILE\"\n"
                    for k in range(1, 10))
    body = marks + f"echo '{marker} at=10.6' >> \"$LABKIT_END_FILE\"\necho '{marker}'\nexit 0\n"
    info = run_renode(path, tmp_path / "renode.log", timeout_s=30, renode=fake_renode(tmp_path, body))
    assert info["end_reached"] is True and info["reached_seconds"] == 10.6


def test_a_hand_written_script_gets_the_same_lines_as_run_for() -> None:
    script = Resc().quantum(0.0001).run_for(12.02, marks=7)
    token = _mark_tokens(script.text())[0]
    lines = paced_run(12.02, marks=7, quantum_s=0.0001, token=token)
    assert lines == script.text().splitlines()[1:]
    assert len(mark_token()) == 16 and mark_token() != mark_token()


def test_paced_runs_of_one_script_share_the_token_and_are_read(tmp_path: Path) -> None:
    token = mark_token()
    text = "\n".join(paced_run(0.2, marks=4, quantum_s=0.0001, token=token) + [pace_mark(token), "machine Reset"]
                     + paced_run(0.2, marks=4, quantum_s=0.0001, token=token)) + "\n"
    script = tmp_path / "run.resc"
    script.write_text(text)
    assert text.count("emulation RunFor \"00:00:00.050000\"") == 8 and set(_mark_tokens(text)) == {token}
    proof = tmp_path / "proof"
    proof.write_text(f"{resc_module.MARK_WORD} {token} at=0.05\n{resc_module.MARK_WORD} {token} at=0.25\n")
    log = tmp_path / "renode.log"
    log.write_text("")
    assert resc_module._end_reached(script, log, proof)["reached_seconds"] == 0.25


def test_a_bad_token_or_quantum_is_refused() -> None:
    with pytest.raises(ValueError, match="mark token"):
        pace_mark("not hex")
    with pytest.raises(ValueError, match="marks need the quantum"):
        paced_run(1, marks=2, quantum_s=0, token=mark_token())
    with pytest.raises(ValueError, match="at least 2"):
        paced_run(1, marks=1, quantum_s=0.0001, token=mark_token())


def _busy_line(token: str, at: float, busy: dict[str, tuple[int, int]]) -> str:
    tail = " ".join(f"{name}:{instr}/{mips}" for name, (instr, mips) in busy.items())
    return f"{resc_module.MARK_WORD} {token} at={at} busy={tail}"


def _busy_script(tmp_path: Path, busy: tuple[str, ...] = ("c0",)) -> tuple[Path, str]:
    script = Resc().mach_create("a").quantum(0.0001).run_for(10.6, marks=10, busy=busy).finish()
    text = script.text()
    return script.write(tmp_path / "run.resc"), _mark_tokens(text)[0]


def test_a_busy_mark_names_each_machine_and_checks_its_name() -> None:
    line = pace_mark("ab", busy=("c0", "c1"))
    assert "f.write('LABKIT-AT ab at=' + str(t) + ' busy=' + ' '.join(b)" in line
    assert "x.ToString()=='c0'" in line and "x.ToString()=='c1'" in line
    with pytest.raises(ValueError, match="machine name"):
        pace_mark("ab", busy=("c 0",))
    with pytest.raises(ValueError, match="not one string"):
        pace_mark("ab", busy="c0")
    assert pace_mark("ab", busy=()) == pace_mark("ab")
    assert paced_run(1, marks=3, quantum_s=0.0001, token="ab", busy=()) == \
        paced_run(1, marks=3, quantum_s=0.0001, token="ab")


def test_the_first_offending_mark_wins_whatever_the_polling(tmp_path: Path) -> None:
    path, token = _busy_script(tmp_path)
    lines = [_busy_line(token, 1.0, {"c0": (90_000_000, 100)}),
             _busy_line(token, 2.0, {"c0": (200_000_000, 100)})]
    body = "".join(f"echo '{line}' >> \"$LABKIT_END_FILE\"\n" for line in lines) + "sleep 30\n"
    info = run_renode(path, tmp_path / "log", timeout_s=10, renode=fake_renode(tmp_path, body),
                      busy_limit=0.6, busy_after_s=1.0)
    assert info["exit_code"] == resc_module.BUSY_EXIT_CODE
    assert info["busy_exceeded"] == {"machine": "c0", "share": 0.9, "at": 1.0}
    assert info["busy"] == {"c0": 1.0} and info["busy_last"] == {"c0": 1.1}


def test_a_run_below_the_busy_limit_is_not_stopped(tmp_path: Path) -> None:
    path, token, marker = _marked_script(tmp_path)
    one = _busy_line(token, 1.06, {"c0": (10_600_000, 100)})
    two = _busy_line(token, 2.12, {"c0": (60_000_000, 100)})
    body = (f"echo '{one}' >> \"$LABKIT_END_FILE\"\necho '{two}' >> \"$LABKIT_END_FILE\"\n"
            f"echo '{marker} at=10.6' >> \"$LABKIT_END_FILE\"\necho '{marker}'\nexit 0\n")
    info = run_renode(path, tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, body), busy_limit=0.6)
    assert info["exit_code"] == 0 and info["busy_exceeded"] is None
    assert info["busy"] == {"c0": 0.283019} and info["busy_last"] == {"c0": 0.466038}
    assert info["slice_busy"] == {"c0": [0.1, 0.466038]} and len(info["slice_cpu"]) == 2
    (tmp_path / "h.log").write_text("E end\n")
    assert completion.judge(info, [completion.TrustedLog("h", tmp_path / "h.log", end="E")]).complete


def test_two_machines_one_of_them_ours(tmp_path: Path) -> None:
    path, token = _busy_script(tmp_path, busy=("c0", "c1"))
    line = _busy_line(token, 2.0, {"c0": (10_000_000, 100), "c1": (200_000_000, 100)})
    body = f"echo '{line}' >> \"$LABKIT_END_FILE\"\nsleep 30\n"
    info = run_renode(path, tmp_path / "log", timeout_s=10, renode=fake_renode(tmp_path, body), busy_limit=0.6)
    assert info["busy_exceeded"] == {"machine": "c1", "share": 1.0, "at": 2.0}
    (tmp_path / "h.log").write_text("E end\n")
    trusted = [completion.TrustedLog("h", tmp_path / "h.log", end="E")]
    assert completion.judge(info, trusted, participants="c0").cause == "platform"
    assert "c1" in completion.judge(info, trusted, participants="c0").text
    assert completion.judge(info, trusted, participants="c0|c1").cause == "firmware"


def test_no_marks_with_a_busy_limit(tmp_path: Path) -> None:
    path, _ = finished_script(tmp_path)
    info = run_renode(path, tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, "exit 0\n"),
                      busy_limit=0.6)
    assert info["busy_exceeded"] is None and info["busy"] == {} and info["busy_last"] == {}


def test_old_lines_without_busy_are_still_read(tmp_path: Path) -> None:
    path, token, _ = _marked_script(tmp_path)
    proof = tmp_path / "proof"
    proof.write_text(f"{resc_module.MARK_WORD} {token} at=1.5\n{resc_module.MARK_WORD} {token} at=3.5\n")
    assert resc_module._mark_reached(proof, token) == 3.5
    proof.write_text(f"{resc_module.MARK_WORD} {token} at=1.5 busy=c0:1000000/100\n"
                     f"{resc_module.MARK_WORD} {token} at=3.5 busy=c0:2000000/100\n")
    assert resc_module._mark_reached(proof, token) == 3.5


def test_a_short_run_is_judged_the_same(tmp_path: Path) -> None:
    path, token = _busy_script(tmp_path)
    line = _busy_line(token, 2.0, {"c0": (200_000_000, 100)})
    body = f"echo '{line}' >> \"$LABKIT_END_FILE\"\nexit 0\n"
    info = run_renode(path, tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, body), busy_limit=0.6)
    assert info["busy_exceeded"] == {"machine": "c0", "share": 1.0, "at": 2.0}
    assert info["exit_code"] == resc_module.BUSY_EXIT_CODE
    (tmp_path / "h.log").write_text("E end\n")
    ending = completion.judge(info, [completion.TrustedLog("h", tmp_path / "h.log", end="E")], participants="c0")
    assert ending.cause == "firmware" and "kept the processor of c0 busy 100 %" in ending.text


def test_busy_option_does_not_change_the_old_calls(tmp_path: Path) -> None:
    script = (Resc().mach_create("a").quantum(0.0001).run_for(10.6))
    text = script.text()
    assert "busy=" not in text
    assert pace_mark("ab") == pace_mark("ab", busy=())
    path = script.write(tmp_path / "run.resc")
    info = run_renode(path, tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, "exit 0\n"))
    assert not {"busy", "busy_limit", "busy_exceeded", "slice_busy"} & info.keys()


def test_what_a_machine_executed_before_its_reset_counts(tmp_path: Path) -> None:
    path, token = _busy_script(tmp_path)
    counts = ((1.0, 100_000_000), (2.0, 20_000_000), (3.0, 120_000_000))  # reset between the first two marks
    body = "".join(f"echo '{_busy_line(token, at, {'c0': (count, 100)})}' >> \"$LABKIT_END_FILE\"\n"
                   for at, count in counts) + "exit 0\n"
    info = run_renode(path, tmp_path / "log", timeout_s=30, renode=fake_renode(tmp_path, body), busy_limit=1.0)
    assert info["busy"] == {"c0": 0.733333} and info["busy_last"] == {"c0": 1.0}
    assert info["slice_busy"] == {"c0": [1.0, 0.2, 1.0]}


def _cpu_script(tmp_path: Path, steps: list[tuple[str, object]], token: str) -> str:
    """A fake Renode that writes proof marks and burns processor time for real."""
    helper = tmp_path / "renode_cpu.py"
    helper.write_text(
        "import os, sys, time\n"
        "proof = os.environ['LABKIT_END_FILE']\n"
        f"token = {token!r}\n"
        "def mark(items):\n"
        "    with open(proof, 'a') as handle:\n"
        "        handle.write(''.join(f'LABKIT-AT {token} at={at}\\n' for at in items))\n"
        "def burn(seconds):\n"
        "    end = time.process_time() + seconds\n"
        "    while time.process_time() < end:\n"
        "        pass\n"
        f"steps = {steps!r}\n"
        "for op, arg in steps:\n"
        "    if op == 'mark':\n"
        "        mark([arg])\n"
        "    elif op == 'marks':\n"
        "        mark(arg)\n"
        "    elif op == 'sleep':\n"
        "        time.sleep(arg)\n"
        "    elif op == 'burn':\n"
        "        burn(arg)\n",
        encoding="utf-8",
    )
    return fake_renode(tmp_path, f"exec {sys.executable} {helper}\n")


def _late_script(tmp_path: Path) -> tuple[Path, str]:
    script = Resc().mach_create("a").quantum(0.0001).run_for(20, marks=10).finish()
    text = script.text()
    return script.write(tmp_path / "run.resc"), _mark_tokens(text)[0]


def test_slice_cpu_records_each_finished_slice_and_the_open_tail(tmp_path: Path) -> None:
    path, token = _late_script(tmp_path)
    renode = _cpu_script(tmp_path, [
        ("burn", 0.08), ("mark", 2.0), ("sleep", 0.25),
        ("burn", 0.08), ("mark", 4.0), ("sleep", 0.25),
        ("burn", 0.08), ("mark", 6.0), ("sleep", 0.25),
        ("burn", 0.04),
    ], token)
    info = run_renode(path, tmp_path / "log", timeout_s=15, renode=renode)
    assert info["exit_code"] == 0
    assert info["last_mark_s"] == 6.0
    assert len(info["slice_cpu"]) == 3
    assert all(value == round(value, 3) and value > 0.04 for value in info["slice_cpu"])
    assert info["open_cpu"] > 0.03
    assert abs(sum(info["slice_cpu"]) + info["open_cpu"] - info["cpu_seconds"]) < 0.02


def test_two_marks_seen_in_one_look_share_the_cpu_of_the_look(tmp_path: Path) -> None:
    path, token = _late_script(tmp_path)
    renode = _cpu_script(tmp_path, [
        ("burn", 0.08), ("marks", [2.0, 4.0]),
    ], token)
    info = run_renode(path, tmp_path / "log", timeout_s=15, renode=renode)
    assert info["slice_cpu"][0] > 0.05 and info["slice_cpu"][1] == 0.0
    assert info["last_mark_s"] == 4.0 and len(info["slice_cpu"]) == 2


def test_a_late_loop_is_blamed_on_the_firmware(tmp_path: Path) -> None:
    path, token = _late_script(tmp_path)
    renode = _cpu_script(tmp_path, [
        ("burn", 0.12), ("mark", 2.0), ("sleep", 0.25),
        ("burn", 0.12), ("mark", 4.0), ("sleep", 0.25),
        ("burn", 5.0),
    ], token)
    info = run_renode(path, tmp_path / "log", timeout_s=15, cpu_budget_s=1.8, renode=renode)
    assert info["cpu_exceeded"] and info["exit_code"] == 152
    assert info["last_mark_s"] == 4.0 and len(info["slice_cpu"]) == 2
    assert info["open_cpu"] > 5.0 * max(info["slice_cpu"])
    assert info["open_cpu"] >= 0.9
    node = tmp_path / "node.log"
    node.write_text("NODE BOOT\n", encoding="utf-8")
    ending = completion.judge(info, [completion.TrustedLog("node", node, end="NODE END", boot="NODE BOOT")])
    assert ending.cause == "firmware" and ending.reached_s == 4.0
    assert "the simulation was stopped at about 4.0 s of 20 s: until 4.0 s it had used" in ending.text
    assert "without getting 2 s further" in ending.text and "resets itself again and again" in ending.text


def test_marks_but_no_budget_stop_leave_a_complete_run_unchanged(tmp_path: Path) -> None:
    path, token, marker = _marked_script(tmp_path)
    lines = "".join(f"echo '{resc_module.MARK_WORD} {token} at={1.06 * k:.2f}' >> \"$LABKIT_END_FILE\"\n"
                    for k in range(1, 10))
    body = lines + f"echo '{marker} at=10.6' >> \"$LABKIT_END_FILE\"\necho '{marker}'\nexit 0\n"
    info = run_renode(path, tmp_path / "log", timeout_s=15, renode=fake_renode(tmp_path, body))
    assert info["end_reached"] is True and info["slice_cpu"] and info["open_cpu"] >= 0.0
    node = tmp_path / "node.log"
    node.write_text("NODE BOOT\nNODE END\n", encoding="utf-8")
    ending = completion.judge(info, [completion.TrustedLog("node", node, end="NODE END", boot="NODE BOOT")])
    assert ending.complete and ending.reached_s == 10.6
