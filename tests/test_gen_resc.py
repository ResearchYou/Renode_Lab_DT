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
    assert "CreateFileBackend" in text and "uart.log" in text
    assert "sysbus.spi1.tm24 LogPath" in text and "tm24.log" in text
    assert "sysbus.spi1.tm24 Plan" in text and "plan.txt" in text
    assert 'emulation RunFor "00:00:10.000000"' in text
    assert 'echo "LABKIT-END ' in text and text.rstrip().endswith("quit")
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