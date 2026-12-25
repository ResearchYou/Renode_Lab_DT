"""The shortcuts of fast.py give the originals' draws and samples, and the trees of fly.py still build."""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fly  # noqa: E402

sim = fly.sim


@pytest.fixture
def fast():  # type: ignore[no-untyped-def]
    pytest.importorskip("numpy")
    import fast

    yield fast
    fast.qg.z_pd_share = fast.ORIGINAL["z_pd_share"]
    sim.draw_run.judge_station = fast.ORIGINAL["judge_station"]
    fast.qg.station_stream = fast.ORIGINAL["station_stream"]
    for name in ("station_z_ug", "deviation_rms_ug", "band_passed_mg", "ratios_of"):
        setattr(fast.replay, name, fast.ORIGINAL[name])


@pytest.mark.parametrize("level, seed", [(1, 1001), (1, 1003), (2, 1001), (2, 1002)])
def test_the_same_draw_and_the_same_samples(level: int, seed: int, tmp_path: Path, fast: ModuleType) -> None:
    ways = []
    for way in ("slow", "fast"):
        (tmp_path / way).mkdir()
        if way == "fast":
            fast.install()
        drawn = sim.draw_run.draw(seed, level=level)
        truth = sim.draw_run.write(drawn, tmp_path / way)
        for station in truth["stations"].values():
            del station["pga_g"]
        z = [fast.ORIGINAL["station_z_ug"](tmp_path / way, k) for k in sim.cc.STATIONS]
        ways.append((drawn, truth, z))
    assert ways[0] == ways[1]


def test_the_same_rms(fast: ModuleType) -> None:
    fast.install()
    fast.forget()
    z = [1_000_000 + (k * 7919) % 2000 for k in range(1000)]
    assert [fast.replay.deviation_rms_ug(z, 900, 500) for _ in range(2)] == [fast.ORIGINAL["deviation_rms_ug"](z, 900, 500)] * 2


@pytest.mark.parametrize("tree", [t for t in fly.TREES if t.patch and t.patch.is_relative_to(fly.HERE)], ids=lambda t: t.key)
def test_a_half_solution_applies_builds_and_passes_the_host_suite(tree: fly.Tree, tmp_path: Path) -> None:
    """Refused by the host suite it would say nothing about the run."""
    src = fly.prepare(tree, tmp_path / "t")
    assert sim.host_suite(src, level=tree.level)[0]
    sim.build(src)


def test_every_patch_is_flown() -> None:
    assert {p for p in fly.HERE.glob("l?/*.patch")} == {t.patch for t in fly.TREES if t.patch and t.patch.is_relative_to(fly.HERE)}


@pytest.mark.parametrize("level, name, seed, check", [
    (1, "drift-table", 10_001, "sync-accuracy"), (2, "drift-table", 10_001, "sync-accuracy"),
    (1, "copies-by-station", 10_001, "retransmit"), (2, "copies-by-station", 10_001, "retransmit"),
    (2, "pd-from-peak", 10_001, "pd-accuracy")])
def test_a_half_solution_fails_the_draw(level: int, name: str, seed: int, check: str, tmp_path: Path) -> None:
    """One draw of the flights that the tree does not pass, and the check that says so."""
    tree = next(t for t in fly.TREES if t.key == f"l{level}/{name}")
    result = sim.network(sim.build(fly.prepare(tree, tmp_path / "t")), seed, level=level)
    assert not result[check][0], result[check]
