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
APP3 = ROOT / "reference/firmware-l3"
CASES2 = suite.cases(random.Random(1), 2)
CASES3 = suite.cases(random.Random(1), 3)
# the given files: the same in both trees; the student's files grow from level to level
HARNESS = ["CMakeLists.txt", "prj.conf", "boards/undaverde.overlay", "include/cfg.h", "include/corridor.h",
           "src/main.c", "src/rs485.c", "tests/run.sh"]


def test_the_given_files_of_levels_2_and_3_are_byte_equal():
    listed = {p.relative_to(APP2).as_posix() for p in APP2.rglob("*") if p.is_file()}
    assert listed == {p.relative_to(APP3).as_posix() for p in APP3.rglob("*") if p.is_file()}
    assert listed - set(HARNESS) == {"src/seq.c", "src/plan.c", "src/frame.c", "src/control.c", "tests/test_pure.c"}
    for name in HARNESS:
        assert (APP2 / name).read_bytes() == (APP3 / name).read_bytes(), name
    # the quick check of level 3 is level 2's with a plan_decode case, which level 2 does not link
    two, three = [(app / "tests/test_pure.c").read_text().splitlines() for app in (APP2, APP3)]
    added = [line for line in three if line not in two]
    assert [line for line in two if line not in three] == [] and any("plan_decode" in line for line in added)


@pytest.mark.parametrize("app,cases", [(APP2, CASES2), (APP3, CASES3), (APP3, CASES2)],
                         ids=["l2", "l3", "l3-on-l2s-cases"])
def test_reference_passes_its_levels_cases(tmp_path, app, cases):
    level = 3 if cases is CASES3 else 2
    got = suite.run_local(suite.build(app, tmp_path, level), cases)
    assert [k for k, ok in got.items() if not ok] == []
    assert len(got) == len(cases)


def test_level_2_has_nothing_of_level_3():
    ids = {c.id for c in CASES2}
    assert not any(i.startswith("plan_decode") for i in ids) and "parse_preempt" not in ids
    text = "".join((APP2 / "src" / f).read_text() for f in ("control.c", "frame.c", "plan.c"))
    for word in ("plan_decode", "FRAME_TYPE_PLAN", "FRAME_TYPE_PREEMPT", "FRAME_TYPE_RELEASE", "preempt"):
        assert word not in text.replace("preempt_group", "").replace(", preemption", ""), word


@pytest.mark.parametrize("app,level,cases", [(APP2, 2, CASES2), (APP3, 3, CASES3)], ids=["l2", "l3"])
def test_frame_stubs_fail(tmp_path, app, level, cases):
    copy = tmp_path / "app"
    shutil.copytree(app, copy)
    (copy / "src/frame.c").write_text(
        '#include "corridor.h"\n'
        "int crc16_ccitt_false(const uint8_t *b, size_t n) { (void)b; (void)n; return 0; }\n"
        "int frame_parse(const uint8_t *b, size_t n, struct frame *o) { (void)b; (void)n; (void)o; return -1; }\n"
        "int plan_decode(const struct frame *f, struct plan *p) { (void)f; (void)p; return -1; }\n")
    got = suite.run_local(suite.build(copy, tmp_path, level), cases)
    assert got["parse_sync"] is False and got["crc_vector"] is False
    assert level == 2 or got["plan_decode"] is False


def test_slew_cases_accept_a_softer_gain(tmp_path):
    app = tmp_path / "app"
    shutil.copytree(APP2, app)
    text = (app / "src/plan.c").read_text()
    (app / "src/plan.c").write_text(text.replace("SLEW_PPM_PER_MS 200", "SLEW_PPM_PER_MS 50"))
    got = suite.run_local(suite.build(app, tmp_path, 2), CASES2)
    assert [k for k, ok in got.items() if not ok] == []


PATCHES = [p for level in (2, 3) for p in sorted((ROOT / f"trusted/mutations/l{level}").glob("*.patch"))]


@pytest.mark.parametrize("patch", PATCHES, ids=lambda p: p.stem)
def test_each_level_2_and_3_patch_applies_and_compiles(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(ROOT / f"reference/firmware-{patch.parent.name}", app)
    subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True)
    kernel = tmp_path / "kernel/zephyr/kernel.h"  # poll_yield calls k_yield(); the host has no Zephyr
    kernel.parent.mkdir(parents=True)
    kernel.write_text("void k_yield(void);\n")
    for name in ("src/control.c", "src/frame.c"):
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", f"-I{app / 'include'}", f"-I{tmp_path / 'kernel'}", "-c",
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
            if ("always=" in line or ": pass " in line) and not line.startswith("#")}


@pytest.mark.parametrize("patch", sorted((ROOT / "trusted/mutations/l1").glob("*.patch")), ids=lambda p: p.stem)
def test_each_patch_has_a_row_and_the_host_suite_does_what_the_row_says(tmp_path, patch):
    app = tmp_path / "app"
    shutil.copytree(APP, app)
    subprocess.run(["git", "apply", "-p1", str(patch)], cwd=app, check=True)
    got = suite.run_local(suite.build(app, tmp_path), CASES)
    row = EXPECTED[patch.stem]
    failing = row.split("always=")[1].split()[0].split(",") if "always=" in row else []
    assert (not all(got.values())) == ("host-tests" in failing), row
