"""One seed of sim.py separates the correct variants from the numeric mutants (needs numpy)."""
import re
from pathlib import Path

try:
    import numpy as np
    import sim
except ImportError:  # the factory's test environment has no numpy
    import pytest
    pytest.skip("numpy is not installed", allow_module_level=True)

SPEC = (Path(__file__).parent / "SPEC.md").read_text()


def test_fir_fits_a_32_bit_accumulator_and_stops_the_whine():
    h = sim.fir_q15()
    assert len(h) == 63 and 1.95 < np.abs(h).sum() / 32768 < 2
    assert np.abs(np.fft.rfft(h / 32768, 16000))[5000:7001].max() < 10 ** (-70 / 20)


def test_limits_separate_correct_from_wrong():
    for level, variants in sim.VARIANTS.items():
        x, pieces, p = sim.stimulus(1, hum=level == 2)
        g = sim.gains(level == 2, 1)
        ref = sim.ideal(x, level, g)
        for name, kw in variants.items():
            kw = dict(kw)
            gv = sim.gains(True, 1, *kw.pop("ramp")) if "ramp" in kw else g
            r = sim.score(sim.chain(x, level, gv, **kw), ref, pieces, p, level)
            ok = max(r[k] for k in ("speech", "silence", "loud", "quiet")) <= sim.NOISE_LIMIT
            ok &= r["whine"] <= sim.WHINE_LIMIT and r.get("hum", -99) <= sim.HUM_LIMIT
            ok &= r.get("ramp", -99) <= sim.RAMP_LIMIT
            assert ok == (not name.startswith("M ")), (name, r)


def test_mutants_name_existing_checks():
    checks = set(re.findall(r"^\| `([a-z-]+)` \| [12] \|", SPEC, re.M))
    assert len(checks) == 11
    section = SPEC.split("## 6. Mutants")[1].split("## 7.")[0]
    named = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", section))
    assert named and named <= checks
