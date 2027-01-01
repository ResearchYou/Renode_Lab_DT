"""The Renode script of one run: machines, ten paced slices, marks on s, end marker."""
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path[:0] = [str(ROOT / "trusted" / "tools"), str(KIT)]
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402


def elf(path, paddr):
    """A 32-bit ELF with an empty segment below and one loaded segment at paddr."""
    head = bytearray(52)
    head[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<I", head, 28, 52)
    struct.pack_into("<HH", head, 42, 32, 2)
    bss = struct.pack("<IIIIIIII", 1, 0, 0x100, 0x100, 0, 64, 6, 4)
    text = struct.pack("<IIIIIIII", 1, 116, paddr, paddr, 4, 4, 5, 4)
    path.write_bytes(bytes(head) + bss + text + b"abcd")
    return path


def test_image_start(tmp_path):
    assert gen_resc.image_start(elf(tmp_path / "a.elf", 0x08000000)) == 0x08000000


def test_script(tmp_path):
    plan = tmp_path / "plan.bin"
    plan.write_bytes(gen_plan.text(gen_plan.make(1, 1)).encode() + b"\0")
    out = tmp_path / "out"
    assert gen_resc.main(["--s", str(elf(tmp_path / "s.elf", 0x08000000)),
                          "--p", str(elf(tmp_path / "p.elf", 0x08020000)),
                          "--plan", str(plan), "--out", str(out)]) == 0
    lines = (out / "run.resc").read_text().splitlines()
    assert lines[0] == 'mach create "s"'
    loads = [i for i, line in enumerate(lines) if line.startswith("sysbus LoadELF")]
    assert [lines[i + 1] for i in loads] == [
        f'macro reset "sysbus.cpu VectorTableOffset 0x{a:08X}; sysbus.nvic Frequency 216000000"'
        for a in (0x08000000, 0x08020000)]
    runs = [line for line in lines if "RunFor" in line]
    assert len(runs) == 10
    assert runs == ['emulation RunFor "00:00:01.020000"'] * 10
    assert 'emulation SetGlobalQuantum "00:00:00.000100"' in lines
    assert f"sysbus LoadBinary @{plan} 0x080C0000" in lines
    assert lines.index(f"sysbus LoadBinary @{plan} 0x080C0000") < lines.index('mach set "s"')
    marks = [line for line in lines if "LABKIT-AT " in line]
    assert len(marks) == 9 and "'s:'" in marks[0] and "'p:'" not in marks[0]
    assert lines[-1] == "quit" and lines[-2].startswith('echo "LABKIT-END ')
    assert lines[-2].endswith('t=9.700000"')
    assert lines.index('python "sg_end()"') < len(lines) - 3
    assert str(out / "frames.txt") in (out / "capture.py").read_text()


def test_slices_are_whole_quanta_but_the_last():
    for level, seed in ((1, 1), (2, 1)):
        plan = gen_plan.make(level, seed)
        run_us = gen_plan.T0_US + plan.end_us + gen_resc.TAIL_US
        quantum_us = round(gen_resc.QUANTUM_S * 1e6)
        quantum_total = run_us // quantum_us
        parts = [(quantum_total * (i + 1) // gen_resc.MARK_SLICES
                  - quantum_total * i // gen_resc.MARK_SLICES) * quantum_us
                 for i in range(gen_resc.MARK_SLICES)]
        assert sum(parts) + (run_us - quantum_total * quantum_us) == run_us
        assert all(p % quantum_us == 0 for p in parts)
        assert gen_resc.MARK_SLICES == 10 and gen_resc.BUSY_MACHINE == ("s",)
