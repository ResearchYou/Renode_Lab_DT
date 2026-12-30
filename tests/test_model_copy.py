"""trusted/model/link.py is the hub's file byte for byte; the tools take the tree's copy first."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "trusted" / "model" / "link.py"
SHA256 = "68abeb9d4f1712db35b51c3ecc543ec557cba0d588d934bbcd27656724cd6a53"


def test_model_copy_sha256():
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256


def test_judge_and_gen_plan_import_tree_copy():
    sys.path.insert(0, str(ROOT / "trusted" / "tools"))
    import gen_plan
    import judge
    want = str(MODEL.resolve())
    assert Path(judge.link.__file__).resolve() == Path(want)
    assert Path(gen_plan.link.__file__).resolve() == Path(want)


def test_readme_names_hub_commit():
    text = (ROOT / "trusted" / "model" / "README.md").read_text()
    assert "f5418989" in text and "copy" in text