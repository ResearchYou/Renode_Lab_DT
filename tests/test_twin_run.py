"""Whole runs of the twin with the smoke gateway: the logs, their repeatability, what does not build."""
import filecmp
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import check_smoke  # noqa: E402
import twin_run  # noqa: E402
from trusted.model.cg_plan import CLIENTS, draw  # noqa: E402

SMOKE = ROOT / "trusted" / "smoke" / "gw"
LOGS = ("scada.log", "panel.log", "fridge.log", "rack.log", "gw.log")


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    return twin_run.build(SMOKE, tmp_path_factory.mktemp("build"))


@pytest.mark.parametrize("seed, level", [(1, 1), (2, 2)])
def test_the_smoke_gateway_sees_every_planned_event(smoke, tmp_path, seed, level):
    assert twin_run.run(smoke, seed, level, tmp_path) == []
    logs = {n: check_smoke.parse_log((tmp_path / f"{n}.log").read_text()) for n in (*CLIENTS, "fridge", "rack", "gw")}
    for name, planned, sent, _, _ in check_smoke.event_table(draw(seed, level), logs):
        assert sent == planned, name
    assert check_smoke.report(tmp_path)


def test_a_seed_twice_is_the_same_run_and_two_seeds_differ(smoke, tmp_path):
    for out, seed in (("a", 1), ("b", 1), ("c", 2)):
        assert twin_run.run(smoke, seed, 1, tmp_path / out) == []
    for log in LOGS:
        assert filecmp.cmp(tmp_path / "a" / log, tmp_path / "b" / log, shallow=False), log
        assert not filecmp.cmp(tmp_path / "a" / log, tmp_path / "c" / log, shallow=False), log


def test_a_name_outside_the_subset_fails_the_build(tmp_path):
    (tmp_path / "tree" / "src").mkdir(parents=True)
    (tmp_path / "tree" / "src" / "rtu_rx.h").write_text("struct rtu_rx { int n; };\n")
    (tmp_path / "tree" / "src" / "gateway.c").write_text(
        "int socket(int, int, int);\nvoid gateway_run(void)\n{\n\t(void)socket(1, 1, 6);\n}\n")
    with pytest.raises(twin_run.BuildError, match="socket"):
        twin_run.build(tmp_path / "tree", tmp_path / "build")


def test_many_seeds_in_one_call(tmp_path, capsys):
    assert twin_run.main(["--seeds", "1-3", "--gateway", str(SMOKE), "--out", str(tmp_path)]) == 0
    assert "seeds=3 ended=3" in capsys.readouterr().out
    assert not list(tmp_path.glob("s*"))
