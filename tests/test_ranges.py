"""A controller set to either end of a stated range passes; one clearly beyond it fails."""
import re
from pathlib import Path

import corridor
import pytest

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (1, 2, 3)


@pytest.fixture
def fly(monkeypatch):
    start = corridor.Controller.start_startup

    def go(level, check, *, flash=1500, red=500, restart=None, half=50):
        monkeypatch.setattr(corridor, "STARTUP_ALLRED_MS", red)
        monkeypatch.setattr(corridor, "FLASH_HALF_MS", half)

        def startup(self):
            boot = self.p.t_us < 1_000_000
            corridor.STARTUP_FLASH_MS = flash if boot or restart is None else restart
            return start(self)

        monkeypatch.setattr(corridor, "STARTUP_FLASH_MS", flash)
        monkeypatch.setattr(corridor.Controller, "start_startup", startup)
        failed = set()
        for seed in SEEDS:
            corridor.STARTUP_FLASH_MS = flash
            found, _ = corridor.evaluate(corridor.Plant(seed, level=level).run())
            failed |= {c for c in found if c == check} or ({"other: " + str(sorted(found))} if found else set())
        return failed

    return go


@pytest.mark.parametrize("level", [1, 2, 3])
@pytest.mark.parametrize("flash,red,half", [(1000, 300, 25), (2500, 800, 100)])
def test_both_ends_of_the_start_up_ranges_pass(fly, level, flash, red, half):
    assert fly(level, "startup-sequence", flash=flash, red=red, half=half) == set()


@pytest.mark.parametrize("level,kw", [(1, {"flash": 990}), (1, {"flash": 2510}), (1, {"red": 290}), (1, {"red": 810}),
                                      (2, {"flash": 990}), (3, {"flash": 990})])
def test_ten_ms_beyond_a_start_up_range_fails(fly, level, kw):
    assert fly(level, "startup-sequence", **kw) == {"startup-sequence"}


@pytest.mark.parametrize("level", [2, 3])
def test_the_flash_after_reset_is_counted_from_reset(fly, level):
    """The fail-safe flash is still running when RESET comes; its half period is not the restart's."""
    for restart in (0, 2500):
        assert fly(level, "fail-safe-flash", restart=restart) == set()
    assert fly(level, "fail-safe-flash", restart=2520) == {"fail-safe-flash"}


@pytest.mark.parametrize("path", ["ide/problem/problem.md", "levels/2/problem/problem.md", "levels/3/problem/problem.md"])
def test_the_statement_tells_the_allowance(path):
    text = " ".join((ROOT / path).read_text().split())
    assert f"The bench allows {corridor.RANGE_TOL_MS} ms beyond either end" in text


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_range_rows_set_the_stated_ends(level):
    ends = {"ranges_low": (corridor.STARTUP_FLASH_MIN_MS, corridor.STARTUP_ALLRED_MIN_MS, corridor.FLASH_MIN_MS),
            "ranges_high": (corridor.STARTUP_FLASH_MAX_MS, corridor.STARTUP_ALLRED_MAX_MS, corridor.FLASH_MAX_MS)}
    for name, (flash, red, period) in ends.items():
        patch = (ROOT / f"trusted/mutations/l{level}/{name}.patch").read_text()
        assert re.search(rf"^\+#define STARTUP_FLASH_MS {flash}$", patch, re.M)
        assert re.search(rf"^\+#define STARTUP_ALLRED_MS {red}$", patch, re.M)
        assert level == 1 or f"(ph == PH_FAIL_FLASH ? {period // 2} : FLASH_HALF_MS)" in patch
        assert level == 1 or name == "ranges_high" or re.search(rf"^\+#define CUT_GREEN_MS {corridor.MIN_GREEN_MS} ", patch, re.M)
