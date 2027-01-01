"""EXPECTED, the check table and the variant registry (tm04)."""
from __future__ import annotations

from pathlib import Path

import pytest

from labkit.matrix import parse_expected

import checks
import flight
import variants

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "trusted" / "mutations" / "EXPECTED"

L1_PURE = ["comp32", "comp_no_temp2", "comp_no_ptemp", "comp_no_cross", "comp_swap_pt",
           "comp_raw_unsigned", "comp_cal_unsigned", "comp_temp_tenths", "comp_identity",
           "crc_span20", "crc_include_crc", "crc_init0", "crc_reflected", "crc_byte_sum"]
L1_RUN = ["no_soft_reset", "reset_nowait", "no_id_check", "no_wait", "t_at_busy_done",
          "sleep_after_work", "two_frames", "hardcoded_cal", "prom_crc_unchecked",
          "reserved_write", "frame_oversize", "wrong_period_110ms"]
L2_PURE = L1_PURE[:14] + ["fifo_times_reverse", "fifo_times_period9",
                          "fifo_times_all_now", "fifo_times_shift2"]
L2_RUN = ["fifo_per_sample", "overrun_ignored", "drain_delayed_6ms", "fifo_out_of_order",
          "fifo_drop_one", "fifo_dup_last", "por_not_checked", "por_print_always",
          "por_resume_slow", "prom_crc_unchecked", "bad_prom_no_fault", "no_retry",
          "start_delayed_150ms", "irq_not_used", "retry_hangs"]
# Both levels, no row number in SPEC section 6: the drivers run-completes is there for (tm11).
LIMIT = ["spin_spi", "uart_flood"]
# Both levels, C patches: the jump to nowhere (tm14, labkit 1.8.0) and the yielding polling loop.
PATCH_LIMIT = ["jump_to_nowhere", "poll_yield", "loop_late", "reset_loop_late"]
# Right on the host, wrong on the board: an __arm__ branch no Python variant can stand for.
L1_TARGET, L2_TARGET = ["comp32_on_target"], ["fifo_times_on_target"]
# Pure rows that no run check fails on the image (docs/tm10-mismatches.md).
HOST_ONLY = {1: set(), 2: {"fifo_times_shift2"}}


def _expected(level):
    return parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level))


def test_expected_has_both_levels_and_the_spec_counts():
    for level, pure, run, target in ((1, L1_PURE, L1_RUN, L1_TARGET),
                                     (2, L2_PURE, L2_RUN, L2_TARGET)):
        exp = _expected(level)
        mutants = {n: e for n, e in exp.mutants.items() if e.declared not in ("solution", "red-team")}
        assert set(mutants) == set(pure) | set(run) | set(target) | set(LIMIT) | set(PATCH_LIMIT), level
        assert len(pure) == (14 if level == 1 else 18)
        assert len(run) == (12 if level == 1 else 15)
        assert len(mutants) == (33 if level == 1 else 40)
        for name in PATCH_LIMIT:
            assert mutants[name].declared == "" and mutants[name].always == {"run-completes"}
            assert not mutants[name].sometimes and mutants[name].note
        for name in pure:
            assert "host-tests" in mutants[name].always, name
            if name in HOST_ONLY[level]:
                assert mutants[name].declared == "host-only", name
                assert mutants[name].always == {"host-tests"}, name
            else:
                assert mutants[name].declared == "", name
                assert mutants[name].always - {"host-tests"}, name
            assert mutants[name].note.startswith("pure, host suite"), name
        for name in run + target + LIMIT:
            assert mutants[name].declared == "", name
            assert mutants[name].always, (name, "empty always=")
            assert not mutants[name].sometimes, (name, "PROM-dependent sometimes=")
            assert "host-tests" not in mutants[name].always, name
    assert _expected(1).host_suite == frozenset({"host-tests"})
    assert _expected(2).host_suite == frozenset({"host-tests"})


def test_accepted_alternatives_are_pass_rows_and_starters_are_controls():
    e1, e2 = _expected(1), _expected(2)
    assert e1.mutants["accepted_wait_10ms"].declared == "solution"
    assert e1.mutants["accepted_pipelined"].declared == "solution"
    assert e2.mutants["accepted_drain_level4_poll"].declared == "solution"
    for exp, starter in ((e1, "starter_l1"), (e2, "starter_l2")):
        row = exp.mutants[starter]
        assert row.declared == "red-team"
        assert row.always and not row.sometimes


def test_starter_rows_say_what_each_flight_shows():
    """Graded as a participant is: host-tests and no run check.  Run anyway: the run checks too."""
    for level in (1, 2):
        rows = _expected(level).mutants
        assert rows[f"starter_l{level}"].always == {"host-tests"}
        assert rows[f"starter_l{level}_anyway"].declared == "red-team"
        assert "host-tests" in rows[f"starter_l{level}_anyway"].always
    assert set(_expected(2).mutants["starter_l2_anyway"].always) == {
        "host-tests", "identity", "prom-crc", "fifo-config", "fifo-drain", "fifo-overrun",
        "fifo-samples", "por-recovery", "boot-retry"}


@pytest.mark.parametrize("seed", [1, 2])
def test_starter_l2_flight_reads_the_id_once_and_stops(tmp_path, seed):
    findings, code = flight.run_variant("starter_l2", seed, 2, tmp_path, quiet=True)
    uart = [line.split(" ", 1)[1] for line in (tmp_path / "a/uart.log").read_text().splitlines()]
    assert uart == ["FAULT ID"] and code == 1
    assert {f.id for f in findings if f.status == "fail"} == {
        "identity", "prom-crc", "fifo-config", "fifo-drain", "fifo-overrun", "fifo-samples",
        "por-recovery", "boot-retry"}


def test_every_run_only_row_has_a_variant_of_its_level_and_row_number():
    for level, names in ((1, L1_RUN), (2, L2_RUN)):
        for name in names:
            vlevel, cls = variants.get_variant(name, level)
            assert vlevel == level, name
            assert issubclass(cls, variants.tm24.RefDriver), name
            doc = cls.__doc__ or ""
            row = names.index(name) + (15 if level == 1 else 19)
            assert f"L{level} row {row}" in doc, (name, doc)
    # pure rows are host-suite functions, not driver variants
    for name in ("comp32", "crc_init0", "fifo_times_reverse"):
        assert name not in variants.VARIANTS


def test_the_run_completes_rows_have_a_variant_at_both_levels():
    for level in (1, 2):
        for name in LIMIT:
            assert _expected(level).mutants[name].always == {"run-completes"}
            assert variants.get_variant(name, level)[0] == level


def test_variants_include_starters_and_accepted_alternatives():
    for name in ("starter_l1", "accepted_wait_10ms", "accepted_pipelined"):
        assert variants.get_variant(name, 1)[0] == 1
    for name in ("starter_l2", "accepted_drain_level4_poll"):
        assert variants.get_variant(name, 2)[0] == 2
    assert len(L1_RUN) == 12 and len(L2_RUN) == 15


def test_every_check_is_the_first_check_of_at_least_one_row():
    firsts = set()
    for line in EXPECTED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("[") or line.startswith("host-suite:"):
            continue
        name, _, rest = line.partition(":")
        if rest.strip().startswith("pass"):
            continue
        first = []
        for field in rest.split():
            if field.startswith("always=") or field.startswith("sometimes="):
                ids = [x for x in field.split("=", 1)[1].split(",") if x and x != "-"]
                if ids:
                    first.extend(ids)
                    break
        if first:
            firsts.add(first[0])
    all_checks = set(checks.RUN_CHECKS_L1) | set(checks.RUN_CHECKS_L2)
    missing = all_checks - firsts
    assert missing == set(), f"checks with no mutant aimed at them: {sorted(missing)}"
    assert len(all_checks) == 14


def test_limits_are_the_spec_section_3_numbers():
    assert checks.RESET_QUIET_MIN_US == 2800
    assert checks.BUSY_WAIT_MIN_US == 4100
    assert checks.CONV_PERIOD_US == 100000 and checks.PERIOD_TOL_US == 5000
    assert checks.T_TOL_US == 1500
    assert checks.DRAIN_DEADLINE_US == 5000
    assert checks.POR_NOTICE_MAX_US == 50000 and checks.POR_RESUME_MAX_US == 100000
    assert checks.BOOT_FIRST_DATA_MAX_US == 100000
    assert checks.MAX_FRAME_BYTES == 97
    assert checks.PROM_DATA_BYTES == 24
    assert checks.WATERMARK == 4 and checks.FIFO_CAP == 16


def test_trusted_md_documents_each_check_void_condition():
    text = (ROOT / "docs" / "TRUSTED.md").read_text(encoding="utf-8")
    assert "## Checks" in text
    section = text.split("## Checks", 1)[1]
    for cid in set(checks.RUN_CHECKS_L1) | set(checks.RUN_CHECKS_L2):
        assert f"| `{cid}` |" in section, cid
    assert "Every check is the first check" in section


def test_identity_failure_report_names_the_value_and_the_checks_not_reached(tmp_path):
    findings, code = flight.run_variant("starter_l2", 1, 2, tmp_path, quiet=True)
    ident = next(f for f in findings if f.id == "identity")
    assert ident.status == "fail"
    assert "rx=0xff, which the chip answers while it is not ready" in ident.detail
    assert "datasheet section 10" in ident.detail
    assert "the other checks found nothing to judge because of this one" in ident.detail
    assert checks._not_ready(0x00) == ""        # another wrong value has no such reason
