"""trusted/model/link.py is the hub's file byte for byte; the tools take the tree's copy first."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "trusted" / "model" / "link.py"
SHA256 = "f3f8b815fcef5345ad9d77135d23bddc512c52693d2b01c66b179b3af4ee6dfd"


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
    assert "53bc15c0" in text and "copy" in text