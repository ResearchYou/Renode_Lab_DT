"""gen_plan.py's plan text equals stage.draw (3 seeds a level) and the parser round-trips."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import stage  # noqa: E402
import gen_plan  # noqa: E402


def test_plan_text_matches_draw_three_seeds_a_level(tmp_path):
    for level in (1, 2):
        for seed in (1, 2, 3):
            plan = stage.draw(level, seed)
            stem = tmp_path / f"l{level}s{seed}"
            gen_plan.write(plan, stem)
            text = stem.with_suffix(".txt").read_text(encoding="ascii")
            assert text.splitlines()[0] == "SSPLAN 1"
            assert text.splitlines()[-1] == "END"
            assert gen_plan.parse(text) == plan
            assert gen_plan.text(plan) == text
            again = gen_plan.parse(text)
            assert [(o.kind, o.x, o.y, o.stop, o.slip_us, o.slip_steps, o.line)
                    for o in again.ops] == \
                   [(o.kind, o.x, o.y, o.stop, o.slip_us, o.slip_steps, o.line)
                    for o in plan.ops]


def test_truncated_plan_is_not_a_plan():
    text = gen_plan.text(stage.draw(1, 1))
    try:
        gen_plan.parse("\n".join(text.splitlines()[:-1]) + "\n")
    except ValueError as e:
        assert "complete" in str(e)
    else:
        raise AssertionError("a plan without END was accepted")


def test_model_copy_is_the_hub_model_when_present():
    hub = Path.home() / "Renode_Lab_DT-factory/factory/plans/slidestage/stage.py"
    copy = ROOT / "trusted" / "model" / "stage.py"
    assert copy.exists()
    if hub.exists():
        assert copy.read_bytes() == hub.read_bytes()
