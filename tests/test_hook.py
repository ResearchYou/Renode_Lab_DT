"""The power-cut hook (trusted/tools/cs_hook.py) on the host, with a stand-in for the monitor."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/native"))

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


def cut_twice(tmp_path, memory, flips):
    """Both cuts on a computer whose memory is `memory`; the HOLD lines and the monitor."""
    log = tmp_path / "driver.log"
    mon = FakeMonitor(lambda a: memory.get(a, 0), memory.__setitem__, lambda: None)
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
