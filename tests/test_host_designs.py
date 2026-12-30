"""Other correct codec designs must pass the host suite as written; host-suite mutants must fail.

Each tests/data/codecs/*.c file is a complete different student design. It is compiled with
trusted/native/driver.c like grade.py's host producer and judged by trusted/native/suite.py for
20 drawn suites at both levels. The six level 1 host-suite mutants and level 2's no_modulo stay
red in all 20 draws.
"""
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "trusted/native"))
sys.path.insert(0, str(ROOT / "trusted/model"))

import suite  # noqa: E402
import test_suite  # noqa: E402

CODECS = sorted((ROOT / "tests/data/codecs").glob("*.c"))
DESIGNS = {"table_crc", "residue_rx", "raw_rx", "outstanding_ne", "ack_loop",
           "stuff_helper", "info_on_success", "info_early"}
HOST_MUTANTS_1 = ("crc_init_zero", "fcs_high_first", "no_unstuff", "no_stuff",
                  "fcs_unchecked", "flag_not_reused")
HOST_MUTANT_2 = "no_modulo"


def draws(name, level, count=20):
    for i in range(count):
        yield random.Random(f"ml-host-design:{name}:{level}:{i}")


def test_the_design_files_are_all_named_designs():
    assert len(CODECS) >= 6
    assert {p.stem for p in CODECS} == DESIGNS


@pytest.mark.parametrize("codec", CODECS, ids=[p.stem for p in CODECS])
def test_each_other_design_passes_the_host_suite(tmp_path, codec):
    for level in (1, 2):
        exe = test_suite.compile_producer(tmp_path, codec, level)
        for i, rng in enumerate(draws(codec.stem, level)):
            cases = suite.cases(rng, level)
            failures = test_suite.run_suite_cases(exe, cases)
            assert not failures, (codec.stem, level, i, failures[:3])


def patched_codec(tmp_path, name, level):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-l{level}", app)
    patch = ROOT / f"trusted/mutations/l{level}" / f"{name}.patch"
    subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                   cwd=app, check=True, env={"PATH": "/usr/bin:/bin"})
    return app / "src/ml_frame.c"


@pytest.mark.parametrize("name", HOST_MUTANTS_1)
def test_level1_host_mutants_still_fail_every_draw(tmp_path, name):
    codec = patched_codec(tmp_path, name, 1)
    exe = test_suite.compile_producer(tmp_path, codec, 1)
    for i, rng in enumerate(draws(name, 1)):
        assert test_suite.run_suite_cases(exe, suite.cases(rng, 1)), (name, i)


def test_level2_no_modulo_still_fails_every_draw(tmp_path):
    codec = patched_codec(tmp_path, HOST_MUTANT_2, 2)
    exe = test_suite.compile_producer(tmp_path, codec, 2)
    for i, rng in enumerate(draws(HOST_MUTANT_2, 2)):
        assert test_suite.run_suite_cases(exe, suite.cases(rng, 2)), (HOST_MUTANT_2, i)