"""The tree's copy of the host model: unchanged, and the one the tools take."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "trusted" / "model" / "parti.py"
SHA256 = "e50dbcae7dcb764837c5d85eeb91e0d4e970dd65b7d1877e93c06e7a9cc47af6"


def test_tree_model_is_the_copy_taken():
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256


def test_tools_take_the_tree_copy_first():
    sys.path.insert(0, str(ROOT / "trusted" / "tools"))
    import gen_plan
    import judge

    assert Path(judge.parti.__file__).resolve() == MODEL.resolve()
    assert Path(gen_plan.parti.__file__).resolve() == MODEL.resolve()
    assert gen_plan.MODEL_DIR == ROOT / "trusted" / "model"


def test_model_readme_names_source_and_hub_commit():
    lines = (ROOT / "trusted" / "model" / "README.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5
    text = "\n".join(lines)
    assert "factory/plans/partisafe/parti.py" in text and "d0782b27" in text and "copy" in text
