"""Every wrong firmware and variant applies to its reference, and the stage holds what a pod needs."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_stage_builds_every_variant(tmp_path):
    out = tmp_path / "stage"
    subprocess.run(["bash", str(ROOT / "trusted/tools/stage.sh"), str(out)], check=True, capture_output=True)
    patches = sorted((ROOT / "trusted/smoke").glob("*/*.patch"))
    assert len(patches) == 29
    for p in patches:
        level = p.stem.split("_")[0]
        changed = [f.name for f in (out / "variants" / p.stem / "src").glob("*.c")
                   if f.read_text() != (ROOT / f"reference/firmware-{level}/src" / f.name).read_text()]
        assert changed, p.name
    assert len(list((out / "plans").glob("l[12]_s*.txt"))) == 80
    assert not list(out.rglob(".git-credentials"))
