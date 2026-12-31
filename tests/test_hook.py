"""The power-cut hook (trusted/tools/cs_hook.py) on the host, with a stand-in for the monitor."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/native"))

import check_run  # noqa: E402
import cs_hook  # noqa: E402
from cs_plan import MRAM, draw  # noqa: E402
from fake_monitor import FakeMonitor  # noqa: E402

COPIES = {"A": MRAM["copy_a"], "B": MRAM["copy_b"]}


@pytest.mark.parametrize("gen_a, gen_b, newer, older", [
    (7, 6, "A", "B"), (6, 7, "B", "A"),
    (7, 7, "A", "B"),           # both copies hold the same state: A is the newer
    (0, 0, "A", "B"),           # nothing written
    (1, 0, "A", "B"), (0, 1, "B", "A"),     # one copy only
])
def test_choose_the_newer_and_the_older_copy(gen_a, gen_b, newer, older):
    assert cs_hook.choose_copy(gen_a, gen_b, "newer") == newer
    assert cs_hook.choose_copy(gen_a, gen_b, "older") == older


def test_the_seed_draws_which_cut_hits_the_newer_copy():
    firsts = []
    for seed in range(1, 41):
        flips = draw(seed, 2).flips
        assert [f["cut"] for f in flips] == [1, 2]
        assert {f["which"] for f in flips} == {"newer", "older"}
        firsts.append(flips[0]["which"])
    assert set(firsts) == {"newer", "older"}


def cut_twice(tmp_path, memory, flips, ignored=(), reset_words=None):
    """Both cuts on a computer whose memory is `memory`; the HOLD lines and the monitor."""
    log = tmp_path / "driver.log"
    memory.setdefault(cs_hook.RAM_WORD, cs_hook.RAM_FILL)       # as after the first boot
    memory.setdefault(cs_hook.RAM_WORD2, cs_hook.RAM_FILL)
    words = reset_words or (cs_hook.RAM_WORD, cs_hook.RAM_WORD2)

    def reset():
        for word in words:
            memory[word] = cs_hook.RAM_FILL

    mon = FakeMonitor(lambda a: memory.get(a, 0), memory.__setitem__, reset, ignored)
    cs_hook.start(mon, flips, COPIES, str(log))
    for n in (1, 2):
        cs_hook.hook_line(f"ANS n={n} t={n * 1000} bad=0")
        cs_hook.hook_line(f"REL n={n} t={n * 1000 + 300} dt=300")
    cs_hook.finish()
    return [x for x in log.read_text().splitlines() if x.startswith("HOLD")], mon


def test_the_newer_copy_is_hit_at_one_cut_and_the_older_at_the_other(tmp_path):
    memory = {COPIES["A"]: 4, COPIES["A"] + 4: 100, COPIES["B"]: 5, COPIES["B"] + 4: 101}
    holds, mon = cut_twice(tmp_path, memory, {1: ("older", 3), 2: ("newer", 0)})
    assert memory[COPIES["A"] + 4] == 100 ^ 8 and memory[COPIES["B"] + 4] == 101 ^ 1
    assert holds[0].startswith("HOLD idx=1 t_ms=1000 release_ms=1300 which=older copy=A generation=4 ")
    assert f"bitflip_addr=0x{COPIES['A'] + 4:08X} bitflip_bit=3 " in holds[0]
    assert holds[1].startswith("HOLD idx=2 t_ms=2000 release_ms=2300 which=newer copy=B generation=5 ")
    assert not mon.cpu.IsHalted
    assert all(x.endswith(" held=1") for x in holds)
    assert not check_run.cut_problems(tmp_path)


@pytest.mark.parametrize("ignored, said", [
    ("machine Reset", "RAM word 0x2001FFF0 is 0x5A5A5A5A"),
    ("cpu IsHalted true", "the CPU is not halted"),
    ("sysbus WriteDoubleWord 0x60", "word 0x60000044 is 0x00000064"),
    ("sysbus WriteDoubleWord 0x2001", "the mark at 0x2001FFF0 was not written"),
])
def test_a_cut_that_did_not_happen_voids_the_run(ignored, said, tmp_path):
    """Monitor.Parse prints an error and goes on: the hook must notice it by reading back."""
    memory = {COPIES["A"]: 4, COPIES["A"] + 4: 100, COPIES["B"]: 4, COPIES["B"] + 4: 100}
    holds, _ = cut_twice(tmp_path, memory, {1: ("newer", 1), 2: ("older", 1)}, (ignored,))
    errors = [x for x in (tmp_path / "driver.log").read_text().splitlines() if x.startswith("ERROR")]
    assert any(said in x for x in errors), errors
    assert holds[0].endswith(" held=0")
    assert check_run.cut_problems(tmp_path)


def test_a_cut_that_lost_the_upper_ram_word_voids_the_run(tmp_path):
    """The reset macro must fill the upper half of Renode's 256 KiB SRAM too."""
    memory = {COPIES["A"]: 4, COPIES["A"] + 4: 100, COPIES["B"]: 4, COPIES["B"] + 4: 100}
    holds, _ = cut_twice(tmp_path, memory, {1: ("newer", 1), 2: ("older", 1)},
                         reset_words=(cs_hook.RAM_WORD,))
    errors = [x for x in (tmp_path / "driver.log").read_text().splitlines() if x.startswith("ERROR")]
    assert any("RAM word 0x2003FFF0 is 0x5A5A5A5A" in x for x in errors), errors
    assert holds[0].endswith(" held=0")
    assert check_run.cut_problems(tmp_path)


def test_a_run_without_its_cuts_is_void(tmp_path):
    assert check_run.cut_problems(tmp_path)
    (tmp_path / "driver.log").write_text("DRV hook-only start\n")
    assert check_run.cut_problems(tmp_path) == ["driver.log shows the cuts [] held, not [1, 2]"]
