"""Unit tests of the cs01 Renode script generator and log analyser (no cluster run)."""
from pathlib import Path

import analyze
import gen_resc


def test_script_has_labstmcan_tree_and_power_cut_reset(tmp_path):
    elf = tmp_path / "zephyr.elf"
    board = tmp_path / "board.repl"
    model = tmp_path / "LabSTMCAN.cs"
    script = gen_resc.build_script(elf, tmp_path, board, model, 124.0)
    assert f"include @{model}" in script
    assert script.count("machine LoadPlatformDescription") == 3
    assert script.count("macro reset") == 3
    assert script.count("sysbus WriteDoubleWord 0x40006400 0x10000") == 3
    # the cut destroys all STM32F407 RAM explicitly before reloading the ELF
    assert script.count("sysbus LoadBinary @") == 6
    for name, _addr, _size in gen_resc.RAM_REGIONS:
        assert script.count(str(tmp_path / name)) == 3
    # reset macro order: zero RAM, then LoadELF, then NVIC and CAN MCR
    macro = [ln for ln in script.splitlines() if ln.startswith("macro reset")][0]
    assert macro.index("LoadELF") < macro.index("0x40006400") < macro.index("LoadBinary")
    assert "emulation CreateCANHub \"hub\"" in script
    assert script.count("connector Connect sysbus.can1 hub") == 3
    assert "emulation SetGlobalSerialExecution true" in script
    assert "emulation SetGlobalQuantum \"00:00:00.000100\"" in script
    assert "cs_hook.hook_line(line)" in script
    assert "cs_hook.finish()" in script
    assert 'AddLineHook "ANS n=5 "' in script
    assert 'AddLineHook "ANS n=40 "' in script
    assert 'AddLineHook "REL n=40 "' in script
    assert "cs_hook.start(monitor)" in script
    assert f'emulation RunFor "00:02:04.000000"' in script


def test_hook_source_is_valid_python_and_carries_cut_config(tmp_path):
    src = gen_resc.hook_source(tmp_path, (5, 40), 300, 1, 124.0)
    compile(src, "cs_hook.py", "exec")
    assert "CUT_ANSWERS = (5, 40)" in src
    assert "HOLD_MS = 300" in src
    assert "machine Reset" in src
    assert "cpu IsHalted true" in src
    assert "cpu IsHalted false" in src
    assert "CUT_ANSWERS = (5, 40)" in src
    assert "WriteDoubleWord" in src


def _make_run(tmp_path: Path, answer_recovery_ms: int = 700):
    (tmp_path / "driver.log").write_text(
        "CUT idx=1 ans=5 t_ms=5000 radio_t=5002 raw=ANS n=5 t=5002 bad=0\n"
        "HOLD idx=1 t_ms=5000 release_ms=5300 bitflip_addr=0x60000020 bitflip_val=1 held=1\n"
        "RELEASE t_ms=5300 hold_ms=300\n"
        "CUT idx=2 ans=40 t_ms=40000 radio_t=40002 raw=ANS n=40 t=40002 bad=0\n"
        "HOLD idx=2 t_ms=40000 release_ms=40300 bitflip_addr=0x60000020 bitflip_val=3 held=1\n"
        "RELEASE t_ms=40300 hold_ms=300\n")
    (tmp_path / "bus.log").write_text(
        "BOOT role=1 setup_bad=0\n"
        "BUS t=123000 tx100=1226 tx110=1226 txerr=0 bad=0 rx300=123 rx301=492 "
        "rx310=123 rx311=492 rxother=0 state=0 tec=0 rec=0\n")
    (tmp_path / "radio.log").write_text(
        "BOOT role=2 setup_bad=0\n"
        "CMD n=5 t=5000\nANS n=5 t=5002 bad=0\n"
        "CMD n=6 t=6000\nANS n=6 t=6002 bad=0\n"
        "CMD n=40 t=40000\nANS n=40 t=40002 bad=0\n"
        f"CMD n=41 t=41000\nANS n=41 t={40002 + 300 + answer_recovery_ms} bad=0\n"
        "RADIO t=123000 cmds=123 ans=122 rx100=1226 rx110=1226 gap100=0 gap110=0 "
        "gap_ans=0 dup100=0 dup110=0 bad=0 txerr=0 state=0 tec=0 rec=0\n")
    (tmp_path / "obc.log").write_text(
        "BOOT role=3 boots=1 commands=0 reports=0 bitflip=0 missed=0 ram_ticks=0 "
        "ram_boots=0 ram_addr=0x20000000/0x20000004 setup_bad=0\n"
        "EVT first_report t=5 rx100=1 rx110=1 reports=2 last100=1 last110=1\n"
        "EVT first_answer t=12 n=1\n"
        "OBCANS t=12 n=5 boots=1 commands=5 reports=99 bitflip=0 missed=0 ram_ticks=6 "
        "ram_boots=1 bad=0\n"
        "OBC t=1000 boots=1 answers=5 commands=5 reports=99 missed=0 bitflip=0 ram_ticks=499 "
        "ram_boots=1 rx100=50 rx110=50 rx300=5 rx301=20 rxother=0 bad=0 txerr=0 state=0 tec=0 rec=0\n"
        "BOOT role=3 boots=2 commands=5 reports=99 bitflip=1 missed=6 ram_ticks=2779096485 "
        "ram_boots=2779096485 ram_addr=0x20000000/0x20000004 setup_bad=0\n"
        "EVT first_report t=98 rx100=1 rx110=1 reports=101 last100=50 last110=50\n"
        "EVT first_answer t=702 n=6\n"
        "OBCANS t=702 n=40 boots=2 commands=40 reports=1299 bitflip=1 missed=6 ram_ticks=351 "
        "ram_boots=1 bad=0\n"
        "OBC t=1000 boots=2 answers=35 commands=40 reports=1299 missed=6 bitflip=1 ram_ticks=499 "
        "ram_boots=1 rx100=636 rx110=636 rx300=35 rx301=140 rxother=0 bad=0 txerr=0 state=0 tec=0 rec=0\n"
        "BOOT role=3 boots=3 commands=40 reports=1299 bitflip=3 missed=12 ram_ticks=2779096485 "
        "ram_boots=2779096485 ram_addr=0x20000000/0x20000004 setup_bad=0\n"
        "EVT first_report t=98 rx100=1 rx110=1 reports=1301 last100=400 last110=400\n"
        "EVT first_answer t=702 n=41\n"
        "OBC t=1000 boots=3 answers=83 commands=123 reports=2449 missed=12 bitflip=3 ram_ticks=499 "
        "ram_boots=1 rx100=1174 rx110=1174 rx300=83 rx301=332 rxother=0 bad=0 txerr=0 state=0 tec=0 rec=0\n")


def test_analyze_extracts_cut_recovery_and_counters(tmp_path):
    _make_run(tmp_path, answer_recovery_ms=700)
    s = analyze.summarize(tmp_path)
    assert s["cuts"]["1"]["hold_ms"] == 300
    assert s["cuts"]["1"]["report_recovery_ms"] == 100
    assert s["cuts"]["1"]["answer_recovery_ms"] == 700
    assert s["cuts"]["2"]["bitflip_val_after"] == 3
    ct = s["counter_table"]
    assert ct["1"]["before"]["commands"] == 5 and ct["1"]["after_boot"]["commands"] == 5
    assert ct["1"]["after_boot"]["ram_ticks"] == 0xA5A5A5A5
    assert ct["2"]["before"]["reports"] == 1299 and ct["2"]["after_boot"]["reports"] == 1299
    assert ct["2"]["before"]["ram_ticks"] == 351 and ct["2"]["after_boot"]["ram_ticks"] == 0xA5A5A5A5
    ok, reasons = analyze.verdict(s)
    assert ok, reasons


def test_analyze_flags_slow_recovery_and_lost_report(tmp_path):
    _make_run(tmp_path, answer_recovery_ms=2100)
    s = analyze.summarize(tmp_path)
    ok, reasons = analyze.verdict(s)
    assert not ok
    assert any("answer recovery 2100" in r for r in reasons)
    lost = tmp_path / "lost"
    lost.mkdir()
    _make_run(lost)
    radio = (lost / "radio.log").read_text().replace("gap100=0", "gap100=1")
    (lost / "radio.log").write_text(radio)
    ok2, reasons2 = analyze.verdict(analyze.summarize(lost))
    assert not ok2 and any("gaps" in r for r in reasons2)