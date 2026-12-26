import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gen_family  # noqa: E402

SAMPLE = """\
#define U_HOVER_FF   0.60f
#define KP_V         0.35f /* throttle per m/s */
#define KI_V         0.25f /* throttle per (m/s * s) */
#define U_HOVER_FF_MAX 99.0f
"""


def test_patch_control_sets_exact_gains_and_keeps_ki_v():
    text = gen_family.patch_control_text(SAMPLE, 0.70, 0.53)
    assert "#define U_HOVER_FF   0.53f" in text
    assert "#define KP_V         0.70f /* throttle per m/s */" in text
    assert "#define KI_V         0.25f /* throttle per (m/s * s) */" in text
    assert "#define U_HOVER_FF_MAX 99.0f" in text


def test_generate_15_distinct_copies(tmp_path):
    base = tmp_path / "base"
    (base / "src").mkdir(parents=True)
    (base / "src" / "control.c").write_text(SAMPLE)
    out = tmp_path / "fam"
    made = gen_family.generate(base, out, [0.35, 0.70, 1.00],
                               [0.53, 0.57, 0.60, 0.65, 0.70])
    assert len(made) == 15
    seen = set()
    for dest in made:
        m = re.search(r"fam-([0-9.]+)-([0-9.]+)$", dest.name)
        assert m, dest.name
        kp, ff = float(m.group(1)), float(m.group(2))
        text = (dest / "src" / "control.c").read_text()
        assert re.search(rf"^#define KP_V\s+{kp:.2f}f\b", text, re.M)
        assert re.search(rf"^#define U_HOVER_FF\s+{ff:.2f}f\b", text, re.M)
        assert re.search(r"^#define KI_V\s+0\.25f\b", text, re.M)
        seen.add((kp, ff))
    assert seen == {(kp, ff) for kp in (0.35, 0.70, 1.00)
                    for ff in (0.53, 0.57, 0.60, 0.65, 0.70)}