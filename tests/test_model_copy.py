"""The trusted model copy: byte-for-byte constant, and tools prefer the tree copy."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "trusted" / "model" / "panel.py"
SHA256 = "38445b3334ae87dcadec46e4272f0f0c3be081f0e96f8340cba3faba78d44a41"


def test_tree_model_sha256_constant():
    assert hashlib.sha256(MODEL.read_bytes()).hexdigest() == SHA256


def test_tools_take_the_tree_copy_first():
    sys.path.insert(0, str(ROOT / "trusted" / "tools"))
    import judge
    import gen_plan

    assert Path(judge.panel.__file__).resolve() == MODEL.resolve()
    assert Path(gen_plan.panel.__file__).resolve() == MODEL.resolve()
    assert judge.MODEL_DIR == ROOT / "trusted" / "model"
    assert gen_plan.MODEL_DIR == ROOT / "trusted" / "model"


def test_model_readme_names_source_and_hub_commit():
    lines = (ROOT / "trusted" / "model" / "README.md").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 5
    assert "0b8a4acb" in "\n".join(lines)
    assert "copy" in "\n".join(lines).lower()
