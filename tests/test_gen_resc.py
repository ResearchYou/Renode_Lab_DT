"""gen_resc.py writes the plan and a Renode script with the model, wiring, quantum and end marker."""

import gen_resc
import plan


def test_resc_has_one_machine_quantum_serial_model_wiring_and_end(tmp_path):
    resc = gen_resc.write(2, 1, "/tmp/fw.elf", tmp_path, seconds=10.0)
    text = resc.read_text()
    assert "include @" in text and "TM24.cs" in text
    assert text.count('mach create "') == 1
    assert "Miscellaneous.TM24 @ spi1 { IRQ -> nvic@62 }" in text
    assert "gpioPortA: { 4 -> tm24@0 }" in text
    assert 'emulation SetGlobalQuantum "00:00:00.000100"' in text
    assert "emulation SetGlobalSerialExecution true" in text
    assert "emulation SetGlobalAdvanceImmediately true" in text
    assert "CreateFileBackend" not in text
    assert 'sysbus.usart2 AddLineHook "" "import uart_hook; uart_hook.line_hook(line, monitor)"' in text
    hook = (tmp_path / "uart_hook.py").read_text()
    assert "def line_hook(line, monitor)" in hook and "uart.log" in hook
    assert (tmp_path / "uart.log").is_file() and (tmp_path / "uart.log").read_text() == ""
    assert "sysbus.spi1.tm24 LogPath" in text and "tm24.raw.log" in text and "tm24.log" in text
    assert "sysbus.spi1.tm24 Plan" in text and "plan.txt" in text
    assert text.count('emulation RunFor "00:00:01.000000"') == gen_resc.MARKS
    assert "' END' + chr(10)" in text
    assert 'echo "LABKIT-END ' in text and text.rstrip().endswith("quit")
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert f"sysbus Unregister sysbus.{name}" in text
    assert text.count("LABKIT-AT") == gen_resc.MARKS - 1
    assert text.count("'n0:'") == gen_resc.MARKS - 1 and "busy=" in text
    assert "tm24.log" in text and "plan.txt" in text
    d = plan.load(tmp_path / "plan.txt")
    assert d["seed"] == 2 and d["level"] == 1
    assert d["ff_ms"] == 0 and d["brownout_us"] is None


def test_fault_switches_show_in_the_plan(tmp_path):
    gen_resc.write(2, 2, "/tmp/fw.elf", tmp_path, seconds=1.0,
                   force_prom_bad=True, force_ff_ms=150, brownout_us=10_000_123)
    d = plan.load(tmp_path / "plan.txt")
    assert d["prom_bad"] is True and d["ff_ms"] == 150
    assert d["brownout_us"] == 10_000_123


def test_write_pair_writes_a_and_b_with_their_durations(tmp_path):
    for level, secs_a in ((1, "00:00:01.000000"), (2, "00:00:03.000000")):
        out = tmp_path / f"l{level}"
        pa, pb = gen_resc.write_pair(2, level, "/tmp/fw.elf", out)
        assert pa == out / "a" / "run.resc" and pb == out / "b" / "run.resc"
        ta = pa.read_text()
        tb = pb.read_text()
        assert ta.count(f'emulation RunFor "{secs_a}"') == gen_resc.MARKS
        assert tb.count('emulation RunFor "00:00:00.200000"') == gen_resc.MARKS
        a = plan.load(out / "a" / "plan.txt")
        b = plan.load(out / "b" / "plan.txt")
        assert a["seed"] == 2 and a["level"] == level
        assert a["prom_bad"] is False and a["prom_bit"] == -1
        assert b["seed"] == 2 and b["level"] == level
        assert b["prom_bad"] is True and 0 <= b["prom_bit"] < 16
        assert b["cal"] == a["cal"]
        assert b["ff_ms"] == 0 and b["brownout_us"] is None
        if level == 1:
            assert a["ff_ms"] == 0 and a["brownout_us"] is None
        else:
            assert 20 <= a["ff_ms"] <= 200
            assert 8_000_000 <= a["brownout_us"] <= 22_000_000
        assert str(out / "a" / "uart.log") in (out / "a" / "uart_hook.py").read_text()
        assert str(out / "b" / "tm24.log") in tb and str(out / "b" / "tm24.raw.log") in tb


def test_the_script_restarts_from_flash_with_ram_kept_on_a_firmware_reset(tmp_path):
    resc = gen_resc.write(2, 1, "/tmp/fw.elf", tmp_path, seconds=10.0)
    rows = resc.read_text().splitlines()
    resets = [row for row in rows if row.startswith("macro reset")]
    assert resets == ['macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                      'sysbus.nvic Frequency 168000000"']
    assert "LoadELF" not in resets[0]
    load = next(i for i, row in enumerate(rows) if row.startswith("sysbus LoadELF "))
    assert rows[load + 1] == resets[0]
    assert rows.index(resets[0]) < next(i for i, row in enumerate(rows) if row.startswith("emulation RunFor"))
    for level in (1, 2):
        out = tmp_path / f"pair{level}"
        for path in gen_resc.write_pair(2, level, "/tmp/fw.elf", out):
            assert resets[0] in path.read_text().splitlines()
