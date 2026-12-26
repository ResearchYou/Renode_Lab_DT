"""tm06 item 2: the trusted UART line listener and completeness of uart.log / tm24.log."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import checks
import gen_resc
import plan
import flight


def test_gen_resc_writes_the_line_hook_and_end_marker(tmp_path):
    resc = gen_resc.write(2, 1, "/tmp/fw.elf", tmp_path, seconds=10.0)
    text = resc.read_text()
    assert "CreateFileBackend" not in text
    assert 'sysbus.usart2 AddLineHook "" "import uart_hook; uart_hook.line_hook(line, monitor)"' in text
    assert "python \"import sys; sys.path.insert(0, " in text
    assert "str(t) + ' END'" in text
    hook = tmp_path / "uart_hook.py"
    assert hook.is_file()
    src = hook.read_text()
    assert "def line_hook(line, monitor)" in src
    assert str(tmp_path / "uart.log") in src
    assert (tmp_path / "uart.log").is_file() and (tmp_path / "uart.log").read_text() == ""
    compile(src, str(hook), "exec")


def test_hook_writes_virtual_time_of_the_last_byte(tmp_path):
    out = tmp_path / "run"
    out.mkdir()
    gen_resc.write(2, 1, "/tmp/fw.elf", out, seconds=10.0)
    hook_path = out / "uart_hook.py"
    spec = importlib.util.spec_from_file_location("tm06_uart_hook", hook_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mon = SimpleNamespace(Machine=SimpleNamespace(
        ElapsedVirtualTime=SimpleNamespace(TimeElapsed=SimpleNamespace(TotalMicroseconds=12345.6))))
    mod.line_hook("T=12 P=101325 C=2150\r\n", mon)
    mod.line_hook("FAULT PROM\n", mon)
    lines = (out / "uart.log").read_text().splitlines()
    assert lines == ["12346 T=12 P=101325 C=2150", "12346 FAULT PROM"]
    parsed = checks.parse_uart((out / "uart.log").read_text())
    assert [(u.t_us, u.text) for u in parsed] == [
        (12346, "T=12 P=101325 C=2150"), (12346, "FAULT PROM")]


def _run_dir(base: Path, run: str, level: int, seed: int, log: str) -> None:
    d = base / run
    d.mkdir(parents=True, exist_ok=True)
    d_plan = plan.draw_a(seed, level) if run == "a" else plan.draw_b(seed, level)
    plan.write(d_plan, d / "plan.txt", level)
    (d / "tm24.log").write_text(log, encoding="utf-8")
    (d / "uart.log").write_text("", encoding="utf-8")


def test_uart_without_end_marker_is_void(tmp_path):
    base = tmp_path / "eval"
    _run_dir(base, "b", 1, 1, "2000000 END\n")
    # A timed UART line with a model log that lacks the END line: truncated log -> void.
    _run_dir(base, "a", 1, 1,
             "100 CS_EDGE 0 frame=1\n100 FRAME_START n=1\n"
             "100 BYTE frame=1 n=1 tx=0x0f rx=0x00\n"
             "100 WRITE addr=0x0f value=0x5a\n100 SOFT_RESET\n"
             "100 BYTE frame=1 n=2 tx=0x5a rx=0x00\n"
             "100 FRAME_END n=1 bytes=2 dur_us=0\n100 CS_EDGE 1 frame=1\n")
    (base / "a" / "uart.log").write_text("200000 T=200 P=101325 C=2150\n", encoding="utf-8")
    findings, code = flight.judge_dir(base, 1, quiet=True)
    assert code == 3
    assert findings and all(f.status == "void" for f in findings)


def test_cut_tm24_log_is_void(tmp_path):
    base = tmp_path / "eval"
    _run_dir(base, "b", 1, 1, "2000000 END\n")
    # Cut inside a frame: no CS rise for frame 1.
    _run_dir(base, "a", 1, 1,
             "100 CS_EDGE 0 frame=1\n100 FRAME_START n=1\n"
             "100 BYTE frame=1 n=1 tx=0x0f rx=0x00\n100 WRITE addr=0x0f value=0x5a\n"
             "30000000 END\n")
    (base / "a" / "uart.log").write_text("200000 T=200 P=101325 C=2150\n", encoding="utf-8")
    findings, code = flight.judge_dir(base, 1, quiet=True)
    assert code == 3
    assert findings and all(f.status == "void" for f in findings)