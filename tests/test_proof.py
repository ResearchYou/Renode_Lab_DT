"""tm04 proof: reference margins, variant sweep against EXPECTED, void cuts, saved smoke runs."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from labkit.matrix import parse_expected

import checks
import flight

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


@pytest.fixture(scope="session")
def reference_proof(tmp_path_factory):
    base = tmp_path_factory.mktemp("reference-proof")
    runs = {1: [], 2: []}
    dirs = {}
    for level in (1, 2):
        for seed in range(1, 41):
            out = base / f"l{level}-s{seed}"
            findings, code = flight.run_variant("reference", seed, level, out, quiet=True)
            runs[level].append((seed, findings, code))
            dirs[(level, seed)] = out
    return runs, dirs


@pytest.fixture(scope="session")
def sweep_proof(tmp_path_factory):
    base = tmp_path_factory.mktemp("variant-sweep")
    rows = {}
    for level, names in ((1, L1_RUN + ["starter_l1", "accepted_wait_10ms"]),
                         (2, L2_RUN + ["starter_l2", "accepted_fifo_level",
                                       "accepted_drain_level4_poll"])):
        for name in names:
            per_seed = {}
            codes = {}
            for seed in range(1, 21):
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


def test_reference_fault_draw_counts_over_40_seeds():
    bad1 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 1)["prom_bad"])
    bad2 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 2)["prom_bad"])
    ff1 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 1)["ff_ms"] > 0)
    ff2 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 2)["ff_ms"] > 0)
    bo1 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 1)["brownout_us"] is not None)
    bo2 = sum(1 for s in range(1, 41) if flight.tm_plan.draw(s, 2)["brownout_us"] is not None)
    assert (bad1, ff1, bo1) == (11, 0, 0)
    assert (bad2, ff2, bo2) == (11, 40, 40)


def test_variants_match_expected_no_survivors_and_accepted_pass(sweep_proof):
    text = EXPECTED.read_text(encoding="utf-8")
    survivors = []
    mismatches = []
    for level, run_names in ((1, L1_RUN), (2, L2_RUN)):
        exp = parse_expected(text, str(level))
        controls = ["starter_l1", "accepted_wait_10ms"] if level == 1 else [
            "starter_l2", "accepted_fifo_level", "accepted_drain_level4_poll"]
        for name in run_names + controls:
            per_seed, codes = sweep_proof[(level, name)]
            failed_sets = [set(v) for v in per_seed.values()]
            actual_always = set.intersection(*failed_sets) if failed_sets else set()
            actual_sometimes = (set.union(*failed_sets) if failed_sets else set()) - actual_always
            row = exp.mutants[name]
            if row.declared == "solution":
                assert all(not s for s in failed_sets), (level, name, per_seed)
                assert all(c == 0 for c in codes.values()), (level, name, codes)
                continue
            want_always, want_sometimes = set(row.always), set(row.sometimes)
            lacking = want_always - actual_always
            extra = (actual_always | actual_sometimes) - want_always - want_sometimes
            never = want_sometimes - actual_sometimes
            if lacking or extra or never:
                mismatches.append((level, name, sorted(lacking), sorted(extra), sorted(never)))
            if name in run_names:
                if not (actual_always | actual_sometimes):
                    survivors.append((level, name))
                # every sometimes= row must note why, and every row must fail at least once
                assert actual_always | actual_sometimes, (level, name)
                if row.sometimes:
                    assert row.note, (level, name)
        for name in run_names:
            row = exp.mutants[name]
            assert row.always | row.sometimes, (level, name)
            assert row.declared == "", (level, name, row.declared)
    assert mismatches == []
    assert survivors == []


def test_cut_logs_are_void_never_pass_or_fail(reference_proof, tmp_path):
    _, dirs = reference_proof
    for level in (1, 2):
        src = dirs[(level, 2)]
        original = (src / "tm24.log").read_text(encoding="utf-8").splitlines()
        for frac in (0.3, 0.6, 0.9):
            dst = tmp_path / f"l{level}-cut{int(frac*100)}"
            shutil.copytree(src, dst)
            keep = max(1, int(len(original) * frac))
            (dst / "tm24.log").write_text("\n".join(original[:keep]) + "\n", encoding="utf-8")
            findings, code = flight.judge_dir(dst, level, quiet=True)
            assert code == 3, (level, frac, code)
            assert findings and all(f.status == "void" for f in findings), (
                level, frac, [(f.id, f.status, f.detail) for f in findings])
        dst = tmp_path / f"l{level}-no-last"
        shutil.copytree(src, dst)
        (dst / "tm24.log").write_text("\n".join(original[:-1]) + "\n", encoding="utf-8")
        findings, code = flight.judge_dir(dst, level, quiet=True)
        assert code == 3, (level, "no-last", code)
        assert findings and all(f.status == "void" for f in findings), (
            level, "no-last", [(f.id, f.status, f.detail) for f in findings])


# Saved step-1 smoke runs: the smoke prints SMOKE lines, not the reference T= lines or
# FAULT lines, so the checks that need those text lines fail; every failing detail says so.
SMOKE_EXPECTED = {
    "l1-s1": ({"reset-timing", "identity", "busy-read", "raw-one-frame", "protocol"},
              {"prom-crc", "line-period", "line-values"}),
    "l1-s2": ({"reset-timing", "identity", "prom-crc", "busy-read", "raw-one-frame", "protocol"},
              {"line-period", "line-values"}),
    "l1-s3": ({"reset-timing", "identity", "prom-crc", "busy-read", "raw-one-frame", "protocol"},
              {"line-period", "line-values"}),
    "l2-s1": ({"reset-timing", "identity", "protocol", "fifo-config", "fifo-drain", "fifo-overrun"},
              {"prom-crc", "fifo-samples", "por-recovery", "boot-retry"}),
    "l2-s1-again": ({"reset-timing", "identity", "protocol", "fifo-config", "fifo-drain", "fifo-overrun"},
                    {"prom-crc", "fifo-samples", "por-recovery", "boot-retry"}),
    "l2-s2": ({"reset-timing", "identity", "prom-crc", "protocol", "fifo-config", "fifo-drain",
               "fifo-overrun"},
              {"fifo-samples", "por-recovery", "boot-retry"}),
    "l2-s3": ({"reset-timing", "identity", "prom-crc", "protocol", "fifo-config", "fifo-drain",
               "fifo-overrun"},
              {"fifo-samples", "por-recovery", "boot-retry"}),
    "fault-brownout": ({"reset-timing", "identity", "prom-crc", "protocol", "fifo-config",
                        "fifo-drain", "fifo-overrun"},
                       {"fifo-samples", "por-recovery", "boot-retry"}),
    "fault-ff": ({"reset-timing", "identity", "prom-crc", "protocol", "fifo-config", "fifo-drain",
                  "fifo-overrun", "por-recovery"},
                 {"fifo-samples", "boot-retry"}),
    "fault-prom": ({"reset-timing", "identity", "protocol", "fifo-config", "fifo-drain",
                    "fifo-overrun", "por-recovery"},
                   {"prom-crc", "fifo-samples", "boot-retry"}),
}

SMOKE_REASON = {
    "prom-crc": "no FAULT PROM",
    "por-recovery": "no FAULT POR",
    "line-period": "0 data lines",
    "line-values": "has no UART line",
    "fifo-samples": "has no UART line",
    "boot-retry": "no data line",
}


def test_saved_smoke_runs_through_the_same_checks():
    if not RUNS.is_dir():
        pytest.skip(f"step-1 saved runs not present at {RUNS}")
    seen = {}
    for name, (want_pass, want_fail) in SMOKE_EXPECTED.items():
        findings, code = flight.judge_dir(RUNS / name, quiet=True)
        assert code == 1, (name, code)
        assert all(f.status != "void" for f in findings), name
        passed = {f.id for f in findings if f.status == "pass"}
        failed = {f.id: f.detail for f in findings if f.status == "fail"}
        assert passed == want_pass, (name, sorted(passed), sorted(want_pass))
        assert set(failed) == want_fail, (name, sorted(failed), sorted(want_fail))
        for cid, detail in failed.items():
            assert SMOKE_REASON[cid] in detail, (name, cid, detail)
        seen[name] = (passed, failed)
    assert seen["l2-s1"] == seen["l2-s1-again"]