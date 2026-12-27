"""The level 2 parts (reference/l2-parts: frame.c) compile and pass their host cases."""
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT / "reference/l2-parts"
sys.path[:0] = [str(ROOT / "trusted/native"), str(PARTS)]
import frame_cases  # noqa: E402
import suite  # noqa: E402


def test_level2_frame_parts_compile_and_pass(tmp_path):
    native = Path(sys.modules[suite.Case.__module__].__file__).with_name("native")
    exe = tmp_path / "producer"
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{native}", f"-I{PARTS}",
                    f"-I{ROOT / 'reference/firmware-l1/include'}", str(PARTS / "frame_driver.c"),
                    str(PARTS / "frame.c"), "-o", str(exe)], check=True)
    cases = frame_cases.cases(random.Random(1), suite.corridor, suite.Case)
    got = suite.run_local(exe, cases)
    assert [name for name, ok in got.items() if not ok] == []
    assert len(cases) == 18
