import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
sys.path.insert(0, str(ROOT / "trusted/model"))
import motor  # noqa: E402
import gen_plan  # noqa: E402


def test_plan_generator_matches_draw(tmp_path):
    for level in (1, 2):
        for seed in (1, 7, 50001):
            stem = tmp_path / f"l{level}s{seed}"
            gen_plan.write(level, seed, stem)
            want = "\n".join(motor.plan_text(level, seed)) + "\n"
            assert stem.with_suffix(".txt").read_text(encoding="ascii") == want