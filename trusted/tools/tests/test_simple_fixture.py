import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "simple_fusion.c"
NATIVE = ROOT / "trusted" / "native"


def test_simple_complementary_fixture_is_a_correct_estimator(tmp_path):
    """The fixed-gain simple fixture (no offset learning after the first rangefinder
    window) passes the trusted host suite against the reference controller and health
    modules.  This is a test fixture, not a mutation patch."""
    if shutil.which("cc") is None:
        return
    stage = tmp_path / "stage"
    (stage / "src").mkdir(parents=True)
    (stage / "include").mkdir()
    shutil.copy2(FIXTURE, stage / "src" / "fusion.c")
    shutil.copy2(ROOT / "reference" / "firmware" / "src" / "control.c",
                 stage / "src" / "control.c")
    shutil.copy2(ROOT / "reference" / "firmware" / "src" / "health.c",
                 stage / "src" / "health.c")
    work = tmp_path / "work"
    work.mkdir()
    subprocess.run(["bash", str(NATIVE / "run_native.sh"), str(stage), str(work)],
                   check=True)
    log = (work / "native_suite.log").read_text()
    first = log.splitlines()[0]
    assert first.startswith("NATIVE_SUITE passed=31 failed=0 rc=0"), log