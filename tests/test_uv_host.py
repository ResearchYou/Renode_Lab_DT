"""The host suite passes the reference and fails each level 1 mutant that is in a pure function."""
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/native"))
import suite  # noqa: E402

APP = ROOT / "reference/firmware-l1"
CASES = suite.cases(random.Random(1))

# SPEC section 6, level 1: (mutant, file, old, new, the case that must catch it). The others
# (overlap_one_tick, bounce_counted, request_in_clearance_lost, startup_skipped,
# startup_no_allred) are changes of the control loop, not of a pure function.
MUTANTS = [
    ("yellow_street_seconds", "src/seq.c", "YELLOW_MS 300u", "YELLOW_MS 3000u", "y_main_not_long"),
    ("all_red_skipped_no_demand", "src/seq.c", "*consume = *next",
     "if (ph == PH_Y_MAIN && pending == 0) *next = PH_G_CROSS;\n\t*consume = *next",
     "y_main_not_long"),
    ("clearance_constant", "src/seq.c", "return (width_mm + 11u) / 12u;",
     "(void)width_mm;\n\treturn 800u;", "clearance_1"),
    ("walk_without_request", "src/seq.c", "&& pending > 0;", "&& pending >= 0;", "no_request_no_walk"),
    ("green_below_min", "src/seq.c", "want = p->main_ms;", "want = 900u;", "min_green_main"),
    ("split_swapped", "src/seq.c", "want = p->main_ms;", "want = p->cross_ms;", "split_main_after"),
    ("cycle_plus_500", "src/seq.c", "want = p->main_ms;", "want = p->main_ms + 500u;",
     "split_main_after"),
    ("lamp_yellow_off", "src/seq.c", "return LAMP_MAIN_Y | LAMP_CROSS_R | LAMP_PED_R;",
     "return 0u;", "aspects_y_main"),
    ("ped_green_during_main", "src/seq.c", "return LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_R;\n\tcase PH_Y_MAIN",
     "return LAMP_MAIN_G | LAMP_CROSS_R | LAMP_PED_G;\n\tcase PH_Y_MAIN", "aspects_g_main"),
    ("no_all_red", "src/seq.c", "ALL_RED_MS 100u", "ALL_RED_MS 0u", "ar_main_not_short"),
    ("clearance_half", "src/seq.c", "return (width_mm + 11u) / 12u;",
     "return (width_mm + 11u) / 24u;", "clearance_1"),
]


def test_reference_passes_every_case(tmp_path):
    got = suite.run_local(suite.build(APP, tmp_path), CASES)
    assert [k for k, ok in got.items() if not ok] == []
    assert len(got) == len(CASES)


@pytest.mark.parametrize("name,rel,old,new,caught_by", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_pure_function_mutant_fails(tmp_path, name, rel, old, new, caught_by):
    app = tmp_path / "app"
    shutil.copytree(APP, app)
    text = (app / rel).read_text()
    assert text.count(old) == 1, name
    (app / rel).write_text(text.replace(old, new))
    got = suite.run_local(suite.build(app, tmp_path), CASES)
    assert got[caught_by] is False
    print(name, "fails", sorted(k for k, ok in got.items() if not ok))


APP2 = ROOT / "reference/firmware-l2"
CASES2 = suite.cases(random.Random(1), 2)


def test_level2_reference_passes_every_case(tmp_path):
    got = suite.run_local(suite.build(APP2, tmp_path), CASES2)
    assert [k for k, ok in got.items() if not ok] == []
    assert len(got) == len(CASES2)


def test_level2_frame_stubs_fail(tmp_path):
    app = tmp_path / "app"
    shutil.copytree(APP2, app)
    (app / "src/frame.c").write_text(
        '#include "corridor.h"\n'
        "int crc16_ccitt_false(const uint8_t *b, size_t n) { (void)b; (void)n; return 0; }\n"
        "int frame_parse(const uint8_t *b, size_t n, struct frame *o) { (void)b; (void)n; (void)o; return -1; }\n"
        "int plan_decode(const struct frame *f, struct plan *p) { (void)f; (void)p; return -1; }\n")
    got = suite.run_local(suite.build(app, tmp_path), CASES2)
    assert got["parse_sync"] is False and got["crc_vector"] is False and got["plan_decode"] is False


def test_level2_slew_cases_accept_a_softer_gain(tmp_path):
    app = tmp_path / "app"
    shutil.copytree(APP2, app)
    text = (app / "src/plan.c").read_text()
    (app / "src/plan.c").write_text(text.replace("SLEW_PPM_PER_MS 200", "SLEW_PPM_PER_MS 50"))
    got = suite.run_local(suite.build(app, tmp_path), CASES2)
    assert [k for k, ok in got.items() if not ok] == []


@pytest.mark.parametrize("patch", sorted((ROOT / "trusted/mutations/l2").glob("*.patch")), ids=lambda p: p.stem)
def test_each_level_2_patch_applies_and_compiles(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(APP2, app)
    subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True)
    for name in ("src/control.c", "src/frame.c"):
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{app / 'include'}", "-c",
                        str(app / name), "-o", str(tmp_path / "x.o")], check=True)


def test_quick_check_runs():
    out = subprocess.run(["bash", str(APP / "tests/run.sh")], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "0 failed" in out.stdout


def test_the_image_mutant_patches_apply(tmp_path):
    for patch in sorted((ROOT / "trusted/mutations/l1").glob("*.patch")):
        app = tmp_path / patch.stem
        shutil.copytree(APP, app)
        subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True)
        assert any((app / f).read_bytes() != (APP / f).read_bytes() for f in ("src/seq.c", "src/control.c"))


EXPECTED = {line.split(":")[0]: line for line in (ROOT / "trusted/mutations/EXPECTED").read_text().splitlines()
            if "always=" in line and not line.startswith("#")}


@pytest.mark.parametrize("patch", sorted((ROOT / "trusted/mutations/l1").glob("*.patch")), ids=lambda p: p.stem)
def test_each_patch_has_a_row_and_the_host_suite_does_what_the_row_says(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(APP, app)
    subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True)
    got = suite.run_local(suite.build(app, tmp_path), CASES)
    row = EXPECTED[patch.stem]
    assert (not all(got.values())) == ("host-tests" in row.split("always=")[1].split()[0].split(",")), row
