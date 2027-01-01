"""Host tests of the trusted BMS_PHASE_US knob in gen_resc.py (bms11)."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))


def load_gen_resc():
    labkit_path = os.environ.get("LABKIT_PATH")
    if not Path("/opt/labkit").is_dir():
        for candidate in (Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit",
                          Path.home() / "lab-wt" / "kit" / "factory" / "kit"):
            if candidate.is_dir():
                labkit_path = str(candidate)
                break
    if labkit_path and labkit_path not in sys.path:
        sys.path.insert(0, labkit_path)
    import gen_resc

    return gen_resc


def renode_run(directory: Path, **change) -> str:
    """The record labkit.resc leaves of a Renode process that came to its end marker."""
    path = directory / "renode.json"
    path.write_text(json.dumps({"exit_code": 0, "wall_seconds": 200.0, "cpu_seconds": 390.0, "timed_out": False,
                                "cpu_budget_seconds": 860.0, "cpu_exceeded": False, "end_reached": True,
                                "planned_seconds": 41.0, **change}))
    return str(path)


def script_text(phase_us: int) -> str:
    gen_resc = load_gen_resc()
    out = Path("/tmp/vc-phase-test")
    script = gen_resc.build_script(Path("cmu.elf"), Path("pdu.elf"), Path("bmu.elf"),
                                   True, False, 41.0, out, phase_us)
    return script.text()


RUNFOR = re.compile(r'^emulation RunFor "([0-9:.]+)"$', re.M)


def run_seconds(text: str) -> list[float]:
    out = []
    for stamp in RUNFOR.findall(text):
        h, m, s = stamp.split(":")
        out.append(int(h) * 3600 + int(m) * 60 + float(s))
    return out


def slice_seconds(text: str) -> list[float]:
    seconds = run_seconds(text)
    return seconds[1:] if "IsHalted" in text else seconds


def test_the_run_is_ten_whole_quantum_slices_with_marks() -> None:
    text = script_text(0)
    assert "IsHalted" not in text
    slices = slice_seconds(text)
    assert len(slices) == 10 and all(abs(part - 4.1) < 1e-9 for part in slices)
    assert all(round(part * 1_000_000) % 100 == 0 for part in slices)  # whole 100 us quanta
    assert sum(round(part * 1_000_000) for part in slices) == 41_000_000
    marks = re.findall(r'LABKIT-AT ([0-9a-f]+) at=', text)
    assert len(marks) == 9 and len(set(marks)) == 1
    assert text.count(" busy=") == 9
    assert text.count("=='n0'") == 9
    assert 'echo "LABKIT-END ' in text


def test_the_script_resets_n0_from_flash_and_keeps_the_ram() -> None:
    text = script_text(0)
    macro = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'
    lines = text.splitlines()
    assert lines.count(macro) == 1
    at = lines.index(macro)
    # after n0's LoadELF and before its role word; no other machine has it
    assert lines[at - 1].startswith("sysbus LoadELF ")
    assert lines[at + 1].startswith("sysbus WriteDoubleWord 0x080FC000 ")
    assert lines[:at].count('mach create "n0"') == 1
    assert "LoadELF" not in macro  # a reset keeps flash and the RAM, including __noinit
    role = 0x080FC000
    assert 0x08000000 <= role < 0x08100000  # in the 1 MiB flash, kept over a reset


def test_the_script_names_its_planned_end() -> None:
    """The end marker carries a random word, so that no text of the firmware can stand for it."""
    end = re.compile(r'^echo "LABKIT-END ([0-9a-f]{16}) t=(\d+\.\d+)"\nquit\n\Z', re.M)
    first, second = end.search(script_text(0)), end.search(script_text(7000))
    assert (first[2], second[2]) == ("41.000000", "41.007000") and first[1] != second[1]


def test_phase_nonzero_halts_and_delays_only_n0() -> None:
    text = script_text(7000)
    assert "BMS_PHASE_US=7000" in text
    # the n0 halt is emitted after n0's uart setup and only for n0
    assert text.count("cpu IsHalted true") == 1
    assert text.count("cpu IsHalted false") == 1
    lines = text.splitlines()
    halt = lines.index("cpu IsHalted true")
    assert any('mach set "n0"' == line for line in lines[:halt])
    assert not any(line.startswith('mach create "n0"') for line in lines[halt:])
    assert lines.index('emulation RunFor "00:00:00.007000"') > halt
    assert run_seconds(text)[0] == 0.007 and len(slice_seconds(text)) == 10
    assert text.index('emulation RunFor "00:00:00.007000"') < text.index("cpu IsHalted false")
    assert text.index("cpu IsHalted false") < text.rindex('emulation RunFor "')


def test_results_json_records_the_phase_and_labkit_version(tmp_path: Path, monkeypatch) -> None:
    load_gen_resc()  # puts the host labkit tree on sys.path
    import lab_results

    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--output", str(tmp_path),
                                      "--build-failed", "test", "--phase-us", "12345"])
    code = lab_results.main()
    assert code != 0
    doc = json.loads((tmp_path / "results.json").read_text())
    assert doc["run"]["phase_us"] == 12345
    assert tuple(int(part) for part in doc["run"]["labkit_version"].split(".")) >= (1, 4, 0)  # stop_after, windows, sandbox
    assert any(e["source"] == "phase" and "BMS_PHASE_US=12345" in e["text"]
               for e in doc["timeline"])


def test_the_platform_banks_the_board_does_not_have_are_unregistered() -> None:
    text = script_text(0)
    assert text.count("machine LoadPlatformDescription @stm32f4_discovery-kit.repl") == 6
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert text.count(f"sysbus Unregister sysbus.{name}\n") == 6
