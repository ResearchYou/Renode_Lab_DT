"""The cold restart of a cut is complete (D3) and the bench always ends a run (D5)."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402

cargo = gen_plan.cargo
BENCH = (ROOT / "trusted" / "renode" / "CargoBench.cs").read_text(encoding="utf-8")


def script(tmp_path, level):
    plan = tmp_path / "plan.txt"
    plan.write_text(gen_plan.text(cargo.draw(level, 1)), encoding="ascii")
    elf = tmp_path / "zephyr.elf"
    elf.write_bytes(b"")
    assert gen_resc.main(["--elf", str(elf), "--plan", str(plan), "--out", str(tmp_path / "o")]) == 0
    return (tmp_path / "o" / "run.resc").read_text(), tmp_path / "o"


def test_reset_fills_every_memory_that_lives_through_it_before_the_program(tmp_path):
    text, out = script(tmp_path, 1)
    macro = next(x for x in text.splitlines() if x.startswith("macro reset "))
    steps = macro.split('"')[1].split("; ")
    loaded = steps.index(next(s for s in steps if s.startswith("sysbus LoadELF ")))
    for base, size, value in ((0x20000000, 256 * 1024, 0xA5), (0x10000000, 64 * 1024, 0xA5),
                              (0x08000000, 2 * 1024 * 1024, 0xFF)):
        step = next(s for s in steps[:loaded] if s.endswith(f"0x{base:08X}"))
        assert Path(step.split("@")[1].split()[0]).read_bytes() == bytes([value]) * size
    writes = [s.split()[2:] for s in steps[:loaded] if s.startswith("sysbus WriteDoubleWord ")]
    assert writes[:20] == [[f"0x{0x40002850 + 4 * i:08X}", "0x00000000"] for i in range(20)]
    assert writes[20:] == [["0x40023C08", "0x08192A3B"], ["0x40023C08", "0x4C5D6E7F"], ["0x40023C14", "0x0FFFAAED"]]
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert f"sysbus Unregister sysbus.{name}" in text.splitlines()
    assert text.index("runMacro $reset") > text.index("Unregister sysbus.rom2")


def constant(name):
    return int(re.search(rf"\b{name} = (\d+)", BENCH).group(1))


@pytest.mark.parametrize("level,limit", [(1, 20), (2, 60)])
def test_run_for_is_the_benchs_limit_and_one_second(tmp_path, level, limit):
    text, _ = script(tmp_path, level)
    h, m, s = re.search(r'emulation RunFor "(\d+):(\d+):([\d.]+)"', text).groups()
    assert constant(f"RunLimitUs{level}") == limit * 1_000_000
    assert int(h) * 3600 + int(m) * 60 + float(s) == limit + 1


def test_the_bench_gives_up_in_a_sweep_too_and_at_the_limit():
    offer = BENCH[BENCH.index("private void Offer("):BENCH.index("private void Generate(")]
    assert re.search(r"if\(silent >= GiveUpAfter\)[^\n]*\n\s*\{\s*Write\(t \+ \" GIVEUP\"\)", offer)
    stamp = BENCH[BENCH.index("private void OnStamp("):]
    assert re.search(r"t >= \(level == 1 \? RunLimitUs1 : RunLimitUs2\)\)\s*\{\s*Write\(t \+ \" GIVEUP\"\)",
                     stamp)


def test_write_fills_writes_the_three_memories(tmp_path):
    gen_resc.write_fills(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(name for name, _, _, _ in gen_resc.FILLS)
    for name, _, size, value in gen_resc.FILLS:
        assert (tmp_path / name).read_bytes() == bytes([value]) * size
