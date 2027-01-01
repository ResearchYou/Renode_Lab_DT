"""The Renode script of one run."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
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
    loads = [i for i, line in enumerate(lines) if line.startswith("sysbus LoadELF")]
    assert [lines[i + 1] for i in loads] == [
        f'macro reset "sysbus.cpu VectorTableOffset 0x{a:08X}; sysbus.nvic Frequency 216000000"'
        for a in (0x08000000, 0x08020000)]
    assert [line for line in lines if "RunFor" in line] == ['emulation RunFor "00:00:10.200000"']
    assert 'emulation SetGlobalQuantum "00:00:00.000100"' in lines
    assert f"sysbus LoadBinary @{plan} 0x080C0000" in lines
    assert lines.index(f"sysbus LoadBinary @{plan} 0x080C0000") < lines.index('mach set "s"')
    assert lines[-2:] == ['python "sg_end()"', "quit"]
    assert str(out / "frames.txt") in (out / "capture.py").read_text()
