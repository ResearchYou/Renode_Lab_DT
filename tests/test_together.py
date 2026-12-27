"""D1: pulses raised at one instant are in every draw and a firmware that adds one per interrupt is
seen; D2: a student's own run has a fixed seed and an evaluation through the same service draws."""
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model")]
import meter  # noqa: E402


@pytest.mark.parametrize("level", [1, 2])
def test_1000_draws_hold_pulses_of_one_instant(level):
    for seed in range(1, 1001):
        p = meter.draw(seed, level)
        at = {t: n for t, n in Counter(p.edges).items() if n > 1}
        assert len(at) >= 3 and set(at.values()) <= {2, 3}, (seed, at)
        # one of them alone in a quiet stretch: a quiet window ends 2 ms before it, no pulse near it
        assert any(any(b == t - 2_000 or a == t + 2_000 for a, b in p.windows)
                   and all(abs(x - t) > 500_000 for x in p.edges if x != t) for t in at), seed


@pytest.mark.parametrize("level", [1, 2])
def test_references_pass_and_one_per_interrupt_is_caught_on_300_seeds(level):
    wrong = next(d for d in meter.mutants(level) if d.name == "count_once_per_interrupt")
    for seed in range(1, 301):
        p = meter.draw(seed, level)
        good, _ = meter.evaluate(meter.simulate(p, meter.reference(level)), p)
        assert meter.failed(good) == [], seed
        bad, _ = meter.evaluate(meter.simulate(p, wrong), p)
        assert "pulse-count" in meter.failed(bad), seed


def test_the_compose_file_sets_no_seed_and_the_run_path_passes_one():
    assert "QT_SEED" not in (ROOT / "docker-compose.yml").read_text()
    assert '"-e", "QT_SEED=" + os.environ.get("QT_SEED", "1")' in (ROOT / "ide/runner.py").read_text()
    for name in ("renode/README.md", "ide/problem/problem.md"):
        assert "run --rm -e QT_SEED=1 digital-twin" in (ROOT / name).read_text(), name


@pytest.mark.parametrize("name", ["ide/problem/problem.md"])
def test_the_statement_says_pulses_can_share_an_instant(name):
    assert "two or three pulses are raised at one instant" in " ".join((ROOT / name).read_text().split())
