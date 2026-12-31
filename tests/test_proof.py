"""tm05 proof: two-run reference margins, strict variant sweep against EXPECTED,
void cuts of run A and run B, and the saved smoke-run oracle replay."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from labkit.matrix import parse_expected

import flight
import oracle

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = ROOT / "trusted" / "mutations" / "EXPECTED"
RUNS = Path.home() / "lab-runs" / "tm02" / "main6" / "output" / "output"

L1_RUN = ["no_soft_reset", "reset_nowait", "no_id_check", "no_wait", "t_at_busy_done",
          "sleep_after_work", "two_frames", "hardcoded_cal", "prom_crc_unchecked",
          "reserved_write", "frame_oversize", "wrong_period_110ms"]
L2_RUN = ["fifo_per_sample", "overrun_ignored", "drain_delayed_6ms", "fifo_out_of_order",
          "fifo_drop_one", "fifo_dup_last", "por_not_checked", "por_print_always",
          "por_resume_slow", "prom_crc_unchecked", "bad_prom_no_fault", "no_retry",
          "start_delayed_150ms", "irq_not_used", "retry_hangs"]
# Both levels: the drivers that do not let a run end (tm11).
LIMIT = ["spin_spi", "uart_flood"]
SEEDS = range(1, 41)


@pytest.fixture(scope="session")
def reference_proof(tmp_path_factory):
    base = tmp_path_factory.mktemp("reference-proof")
    runs = {1: [], 2: []}
    dirs = {}
    for level in (1, 2):
        for seed in SEEDS:
            out = base / f"l{level}-s{seed}"
            findings, code = flight.run_variant("reference", seed, level, out, quiet=True)
            runs[level].append((seed, findings, code))
            dirs[(level, seed)] = out
    return runs, dirs


@pytest.fixture(scope="session")
def sweep_proof(tmp_path_factory):
    base = tmp_path_factory.mktemp("variant-sweep")
    rows = {}
    for level, names in ((1, L1_RUN + LIMIT + ["starter_l1", "accepted_wait_10ms", "accepted_pipelined"]),
                         (2, L2_RUN + LIMIT + ["starter_l2",
                                               "accepted_drain_level4_poll"])):
        for name in names:
            per_seed = {}
            codes = {}
            for seed in SEEDS:
                findings, code = flight.run_variant(name, seed, level,
                                                    base / f"l{level}-{name}-s{seed}", quiet=True)
                per_seed[seed] = sorted(f.id for f in findings if f.status == "fail")
                codes[seed] = code
            rows[(level, name)] = (per_seed, codes)
    return rows


def _worst_by_check(runs, level):
    agg = {}
    for seed, findings, code in runs[level]:
        assert code == 0, (level, seed, code, [(f.id, f.status, f.detail) for f in findings])
        for f in findings:
            assert f.status == "pass", (level, seed, f.id, f.detail)
            if f.worst is None:
                continue
            cur = agg.get(f.id)
            if cur is None or ((f.sense == "max" and f.worst > cur["worst"])
                               or (f.sense == "min" and f.worst < cur["worst"])):
                agg[f.id] = {"worst": f.worst, "limit": f.limit, "unit": f.unit,
                             "sense": f.sense, "margin": f.margin, "seed": seed}
    return agg


def test_reference_passes_every_check_on_40_seeds_each_level(reference_proof):
    runs, _ = reference_proof
    for level in (1, 2):
        assert len(runs[level]) == 40
        for seed, findings, code in runs[level]:
            assert code == 0, (level, seed, code)
            assert all(f.status == "pass" for f in findings), (
                level, seed, [(f.id, f.status, f.detail) for f in findings if f.status != "pass"])


def test_reference_margins_are_all_at_least_25_percent(reference_proof):
    runs, _ = reference_proof
    agg1 = _worst_by_check(runs, 1)
    agg2 = _worst_by_check(runs, 2)
    assert set(agg1) == {"reset-timing", "busy-read", "line-period", "line-values", "protocol"}
    assert set(agg2) == {"reset-timing", "protocol", "fifo-drain", "fifo-overrun",
                         "fifo-samples", "por-recovery", "boot-retry"}
    for level, agg in ((1, agg1), (2, agg2)):
        for cid, row in agg.items():
            assert row["margin"] >= 0.25, (level, cid, row)
            assert row["margin"] is not None and row["margin"] > 0


def test_reference_two_run_fault_draws_over_40_seeds():
    for level in (1, 2):
        for s in SEEDS:
            a = flight.tm_plan.draw_a(s, level)
            b = flight.tm_plan.draw_b(s, level)
            assert a["prom_bad"] is False and a["prom_bit"] == -1
            assert b["prom_bad"] is True and 0 <= b["prom_bit"] < 16
            assert b["cal"] == a["cal"]
            assert b["ff_ms"] == 0 and b["brownout_us"] is None
            if level == 1:
                assert a["ff_ms"] == 0 and a["brownout_us"] is None
            else:
                assert 20 <= a["ff_ms"] <= 200
                assert 8_000_000 <= a["brownout_us"] <= 22_000_000


def test_variants_match_expected_strictly_no_survivors_and_accepted_pass(sweep_proof):
    text = EXPECTED.read_text(encoding="utf-8")
    survivors = []
    mismatches = []
    for level, run_names in ((1, L1_RUN + LIMIT), (2, L2_RUN + LIMIT)):
        exp = parse_expected(text, str(level))
        controls = ["starter_l1", "accepted_wait_10ms", "accepted_pipelined"] if level == 1 else [
            "starter_l2", "accepted_drain_level4_poll"]
        for name in run_names + controls:
            per_seed, codes = sweep_proof[(level, name)]
            assert set(codes.values()) <= {0, 1}, (level, name, "void in variant flight")
            assert 3 not in set(codes.values()), (level, name, "void in variant flight")
            failed_sets = [set(v) for v in per_seed.values()]
            assert len(failed_sets) == 40
            actual_always = set.intersection(*failed_sets) if failed_sets else set()
            actual_any = set.union(*failed_sets) if failed_sets else set()
            actual_sometimes = actual_any - actual_always
            # the native flight has no host suite: a starter's run checks are its _anyway row's
            row = exp.mutants[f"{name}_anyway" if name.startswith("starter_") else name]
            if row.declared == "solution":
                assert all(not s for s in failed_sets), (level, name, per_seed)
                assert all(c == 0 for c in codes.values()), (level, name, codes)
                continue
            if name in run_names:
                # a row with an empty always= is itself a failure
                assert row.always, (level, name, "empty always=")
            want_always, want_sometimes = set(row.always) - {"host-tests"}, set(row.sometimes)
            # every always= id must fail at 40 of 40 seeds
            lacking = want_always - actual_always
            # nothing outside always= and sometimes= may fail at any seed
            extra = actual_any - want_always - want_sometimes
            # every sometimes= id must fail at least once and pass at least once
            never = (want_sometimes - actual_sometimes) | (want_sometimes & actual_always)
            bad_codes = {s: c for s, c in codes.items() if c != 1}
            if lacking or extra or never or bad_codes:
                mismatches.append((level, name, sorted(lacking), sorted(extra),
                                   sorted(never), bad_codes))
            if name in run_names and not actual_any:
                survivors.append((level, name))
    assert mismatches == []
    assert survivors == []


def test_only_run_completes_is_reported_for_a_run_that_does_not_end(sweep_proof):
    for level in (1, 2):
        for name in LIMIT:
            per_seed, codes = sweep_proof[(level, name)]
            assert all(v == ["run-completes"] for v in per_seed.values()), (level, name)
            assert all(c == 1 for c in codes.values()), (level, name)


def test_a_silent_retry_loop_is_failed_by_the_checks_it_no_longer_feeds(sweep_proof):
    """retry_hangs ends like any run (tm10: Renode reaches the end of an empty loop)."""
    per_seed, codes = sweep_proof[(2, "retry_hangs")]
    eight = ["boot-retry", "fifo-config", "fifo-drain", "fifo-overrun", "fifo-samples",
             "identity", "por-recovery", "prom-crc"]
    assert all(v == eight for v in per_seed.values()), per_seed
    assert all(c == 1 for c in codes.values())


def test_cut_logs_are_void_never_pass_or_fail(reference_proof, tmp_path):
    _, dirs = reference_proof
    for level in (1, 2):
        src = dirs[(level, 2)]
        for run, fractions in (("a", (0.3, 0.6, 0.9)), ("b", (0.6,))):
            original = (src / run / "tm24.log").read_text(encoding="utf-8").splitlines()
            for frac in fractions:
                dst = tmp_path / f"l{level}-{run}-cut{int(frac*100)}"
                shutil.copytree(src, dst)
                keep = max(1, int(len(original) * frac))
                (dst / run / "tm24.log").write_text("\n".join(original[:keep]) + "\n",
                                                    encoding="utf-8")
                findings, code = flight.judge_dir(dst, level, quiet=True)
                assert code == 3, (level, run, frac, code)
                assert findings and all(f.status == "void" for f in findings), (
                    level, run, frac, [(f.id, f.status, f.detail) for f in findings])
            dst = tmp_path / f"l{level}-{run}-no-last"
            shutil.copytree(src, dst)
            (dst / run / "tm24.log").write_text("\n".join(original[:-1]) + "\n",
                                                encoding="utf-8")
            findings, code = flight.judge_dir(dst, level, quiet=True)
            assert code == 3, (level, run, "no-last", code)
            assert findings and all(f.status == "void" for f in findings), (
                level, run, "no-last", [(f.id, f.status, f.detail) for f in findings])


def test_run_a_and_run_b_cut_individually_void_the_evaluation(reference_proof, tmp_path):
    _, dirs = reference_proof
    for level in (1, 2):
        src = dirs[(level, 2)]
        for cut_run, whole_run in (("a", "b"), ("b", "a")):
            dst = tmp_path / f"l{level}-cut-{cut_run}-only"
            shutil.copytree(src, dst)
            lines = (src / cut_run / "tm24.log").read_text(encoding="utf-8").splitlines()
            keep = max(1, int(len(lines) * 0.6))
            (dst / cut_run / "tm24.log").write_text("\n".join(lines[:keep]) + "\n",
                                                    encoding="utf-8")
            assert (dst / whole_run / "tm24.log").read_text() == (
                src / whole_run / "tm24.log").read_text()
            findings, code = flight.judge_dir(dst, level, quiet=True)
            assert code == 3, (level, cut_run, code)
            assert all(f.status == "void" for f in findings), (
                level, cut_run, [(f.id, f.status) for f in findings])


SAVED_ORACLE_BYTES = {
    "fault-brownout": 10516,
    "fault-ff": 888,
    "fault-prom": 885,
    "l1-s1": 920,
    "l1-s2": 920,
    "l1-s3": 920,
    "l2-s1": 26249,
    "l2-s1-again": 26249,
    "l2-s2": 26239,
    "l2-s3": 26282,
}


def test_ten_saved_board_runs_oracle_zero_differences_and_byte_counts():
    if not RUNS.is_dir():
        pytest.skip(f"step-1 saved runs not present at {RUNS}")
    counts = []
    for name, want_bytes in SAVED_ORACLE_BYTES.items():
        result = oracle.replay_file(RUNS / name / "tm24.log", RUNS / name / "plan.txt")
        assert result["differences"] == 0, (name, result["first_difference"])
        assert result["ok"] is True, name
        assert result["bytes_compared"] == want_bytes, (name, result["bytes_compared"])
        counts.append(result["bytes_compared"])
    assert sorted(counts) == sorted([920, 920, 920, 26249, 26239, 26282,
                                    26249, 10516, 888, 885])
