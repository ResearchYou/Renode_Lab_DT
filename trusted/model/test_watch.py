"""Host tests of the StackWatch model. Run: pytest -q trusted/model"""
import binascii
import pathlib
import struct
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import watch as w  # noqa: E402

SEEDS = range(1, 61)
F = {"kind": 1, "pc": 0x08000404, "lr": 0x08000711, "context": 0, "job": 2, "code": 0}


def ring(*seqs):
    store = [0] * w.RING_WORDS
    for i, s in enumerate(seqs):
        if s:
            store[i * 9:i * 9 + 9] = w.sw_record_build(s, F)
    return store


def test_check_value_is_crc32_of_the_little_endian_words():
    assert w.sw_check([1, 2]) == binascii.crc32(struct.pack("<II", 1, 2)) == 0x0381177C


def test_record_example():
    r = w.sw_record_build(1, F)
    assert r == [0x53574154, 1, 1, 0x08000404, 0x08000711, 0, 2, 0, 0x8350B40E]
    assert w.sw_record_valid(r)
    r[4] ^= 1
    assert not w.sw_record_valid(r)
    assert not w.sw_record_valid([0] * 9)


@pytest.mark.parametrize("seqs,newest,nxt", [((), None, 0), ((1,), 0, 1), ((5, 6, 3, 4), 1, 2),
                                             ((5, 2, 3, 4), 0, 1)])
def test_slots(seqs, newest, nxt):
    assert w.sw_newest(ring(*seqs)) == newest
    assert w.sw_next_slot(ring(*seqs)) == nxt


def test_a_torn_slot_is_used_again():
    store = ring(5, 6, 3, 4)
    store[2 * 9 + 8] ^= 1
    assert w.sw_newest(store) == 1 and w.sw_next_slot(store) == 2


def test_boot_frame():
    assert len(w.sw_boot_frame(None)) == w.FRAME_LEN
    assert w.sw_boot_frame(None).hex().endswith("dd")
    assert w.sw_boot_frame(w.sw_record_build(1, F))[:2] == b"\x5a\x01"
    assert w.crc8(b"123456789") == 0xF4


@pytest.mark.parametrize("level", [1, 2])
def test_draws_stay_in_their_ranges(level):
    for seed in range(1, 400):
        p = w.draw(seed, level)
        kinds = [x["kind"] for x in p["lives"]]
        assert (7, 9)[level - 1] <= len(kinds) <= 9 + level and kinds.count("none") == 2 and kinds[0] != "none"
        assert {"illegal_t", "illegal_i", "panic"} <= set(kinds)
        assert w.W_US[0] <= p["w_us"] <= w.W_US[1]
        cuts = [x for x in p["lives"] if x["cut"]]
        assert len(cuts) == (level == 2)
        if level == 2:
            assert {"overflow", "hang"} <= set(kinds)


@pytest.mark.parametrize("level", [1, 2])
def test_reference_passes(level):
    for seed in SEEDS:
        assert not w.failed(w.judge(seed, level, w.Ref)), seed


@pytest.mark.parametrize("level", [1, 2])
def test_every_mutant_is_caught(level):
    for cls in w.mutants(level):
        for seed in SEEDS:
            bad = w.failed(w.judge(seed, level, cls))
            assert bad, (cls.name, seed)


@pytest.mark.parametrize("level", [1, 2])
def test_every_alternative_passes(level):
    for cls in w.alternatives(level):
        for seed in SEEDS:
            assert not w.failed(w.judge(seed, level, cls)), (cls.name, seed)


@pytest.mark.parametrize("level", [1, 2])
def test_dead_and_never_writing(level):
    dead = w.judge(3, level, w.Dead)
    assert w.failed(dead) == [c for c in w.checks(level) if c != "run-completes"]
    never = w.judge(3, level, w.NeverWrites)
    passes = [c for c in w.checks(level) if never[c] == "pass"]
    assert passes == ["safe-state", "run-completes"]


@pytest.mark.parametrize("level", [1, 2])
def test_no_firmware_voids_a_run(level):
    """What a firmware does or leaves out is a FAIL; only the bench's own lines can void."""
    for cls in w.mutants(level) + (w.Dead, w.NeverWrites):
        for seed in SEEDS:
            assert "void" not in w.judge(seed, level, cls), (cls.name, seed)


@pytest.mark.parametrize("level", [1, 2])
def test_judges_files_read_back(level, tmp_path: pathlib.Path):
    plan = w.draw(9, level)
    lines, dumps = w.run(plan, w.Ref)
    (tmp_path / "bench.log").write_text("\n".join(lines) + "\n")
    (tmp_path / "store.txt").write_text(w.dump_text(dumps))
    got = w.evaluate((tmp_path / "bench.log").read_text().splitlines(),
                     w.dump_parse((tmp_path / "store.txt").read_text()), plan)
    assert got == w.evaluate(lines, dumps, plan) and not w.failed(got)


def one_run(level=2, seed=5):
    plan = w.draw(seed, level)
    lines, dumps = w.run(plan, w.Ref)
    return plan, lines, dumps


def without(lines, kind):
    return [x for x in lines if x.split()[1] != kind]


@pytest.mark.parametrize("kind", ["END", "RESET", "INJECT", "MODEL", "ACK"])
def test_an_absent_trusted_event_voids(kind):
    plan, lines, dumps = one_run()
    assert "void" in w.evaluate(without(lines, kind), dumps, plan)


def test_missing_dumps_void():
    plan, lines, dumps = one_run()
    assert "void" in w.evaluate(lines, dumps[:-1], plan)


@pytest.mark.parametrize("kind,check", [("PUMP", "safe-state"), ("FRAME", "boot-report"),
                                        ("DEPTH", "overflow")])
def test_an_absent_firmware_event_fails(kind, check):
    plan, lines, dumps = one_run()
    got = w.evaluate(without(lines, kind), dumps, plan)
    assert "void" not in got and got[check] != "pass"


def test_a_changed_report_byte_fails():
    plan, lines, dumps = one_run()
    i = next(i for i, x in enumerate(lines) if " FRAME " in x)
    lines[i] = lines[i].replace("FRAME 5a", "FRAME 5b")
    assert w.evaluate(lines, dumps, plan)["boot-report"] != "pass"


def test_a_record_written_in_a_quiet_life_fails():
    plan, lines, dumps = one_run()
    n = next(i for i, x in enumerate(plan["lives"]) if x["kind"] == "none")
    dumps[n][3] ^= 1
    assert w.evaluate(lines, dumps, plan)["quiet-life"] != "pass"


@pytest.mark.parametrize("level", [1, 2])
def test_reference_margins(level):
    for seed in SEEDS:
        for name, (value, limit) in w.margins(seed, level).items():
            assert (limit - value) / limit >= 0.25, (name, seed, value, limit)


def test_forged_depth_lines_fail():
    plan, lines, dumps = one_run()
    i = next(i for i, x in enumerate(lines) if " DEPTH " in x)
    t = int(lines[i].split()[0])
    lines.insert(i, "%d DEPTH 0 0" % (t + 50_000))
    assert w.evaluate(lines, dumps, plan)["overflow"] != "pass"


# ---------------------------------------------------------------- D1 to D6 (sw03)
def test_the_draw_keeps_healthy_jobs_under_36_ms_and_one_a_life_of_31_or_more():
    for seed in range(1, 200):
        for life in w.draw(seed, 2)["lives"]:
            ran = [w.ran_us(s, d) for s, d, _ in life["jobs"]]
            assert max(ran) <= w.HEALTHY_MAX_US == 36_000 and max(ran) >= 31_000, seed


def test_a_worker_has_one_job_at_a_time():
    for seed in range(1, 100):
        for life in w.draw(seed, 2)["lives"]:
            for j in w.JOBS:
                mine = sorted((s, d) for s, d, k in life["jobs"] if k == j)
                assert all(a + d + w.JOB_GAP_US <= b for (a, d), (b, _) in zip(mine, mine[1:]))


def test_the_supervision_limit_is_102_ms_from_the_injection():
    assert w.HANG_US == 102_000
    plan, lines, dumps = one_run()
    i = next(i for i, x in enumerate(lines) if " kind=hang " in x)
    t = next(int(x.split()[0]) for x in lines[i:] if x.split()[1] == "BODY")     # level 2's clock
    at = next(i for i, x in enumerate(lines) if x.split()[1] == "PUMP" and int(x.split()[0]) >= t)
    for late, ok in ((102_000, True), (102_001, False)):
        moved = list(lines)
        moved[at] = "%d PUMP 0" % (t + late)
        assert (w.evaluate(moved, dumps, plan)["supervision"] == "pass") is ok


def test_a_read_of_a_job_register_fails_every_check_and_quotes_the_line():
    plan, lines, dumps = one_run()
    i = next(i for i, x in enumerate(lines) if " INJECT " in x)
    lines.insert(i + 1, "%s REREAD 2" % lines[i].split()[0])
    got = w.evaluate(lines, dumps, plan)
    assert set(got) == set(w.checks(2))
    assert all(r.startswith("fail") and "REREAD 2" in r for r in got.values())


@pytest.mark.parametrize("level", [1, 2])
def test_a_life_with_two_boots_owes_two_reports_and_holds_the_pump(level):
    plan = w.draw(1, level)
    lines, dumps = w.run(plan, w.SelfResetAfter)
    assert not w.failed(w.evaluate(lines, dumps, plan))
    i = next(i for i, x in enumerate(lines) if " SELFRESET " in x)
    t = int(lines[i].split()[0])
    on = lines[: i + 1] + ["%d PUMP 1" % (t + 200)] + lines[i + 1 :]
    assert w.evaluate(on, dumps, plan)["restart-hold"] != "pass"
    end = next(j for j in range(i, len(lines)) if " RESET " in lines[j])
    silent = lines[: i + 1] + [x for x in lines[i + 1 : end] if " FRAME " not in x] + lines[end:]
    assert w.evaluate(silent, dumps, plan)["boot-report"] != "pass"


def test_a_self_reset_before_the_record_fails_the_record_checks():
    got = w.judge(1, 2, w.SelfResetBefore)
    # its second boot finds the mark and writes a silent record, so it holds the pump (R13)
    assert {"record-written", "record-content", "ring-sequence", "silent-death"} <= set(w.failed(got))


def test_after_a_false_alarm_the_drawn_fault_is_not_taken():
    for seed in (1, 2, 3):
        got = w.judge(seed, 2, w.SupShort)
        assert got["record-written"] == "pass" and got["safe-state"] != "pass", seed


# ---------------------------------------------------------------- R13, the silent death (sw04)
def test_the_record_of_a_silent_death_and_its_report():
    r = w.sw_record_build(8, {"kind": 5, "pc": 0, "lr": 0, "context": 0, "job": 42, "code": 0})
    assert w.sw_record_valid(r) and r[2:8] == [5, 0, 0, 0, 42, 0]
    assert w.sw_boot_frame(r)[1:38] == b"\x01" + b"".join(x.to_bytes(4, "little") for x in r)


def in_progress(jobs, t):
    """Jobs begun and not ended at t, the marks' writes included."""
    return [x for x in jobs if x[0] < t + 1000 and x[0] + x[1] + 1000 > t]


def test_the_draws_guarantees():
    for seed in range(1, 301):
        p = w.draw(seed, 2)
        lives = p["lives"]
        silent = [i for i, x in enumerate(lives) if x["kind"] == "silent"]
        assert silent and silent[-1] < len(lives) - 1
        assert any(x["kind"] not in ("none", "silent") for x in lives[: silent[0]])
        with_interrupted_job = 0
        for life in lives:
            t_f, jobs = life["t_f"], life["jobs"]
            assert all(s < t_f + p["w_us"] - w.QUIET_GAP_US for s, _, _ in jobs)
            if life["kind"] == "overflow":
                assert any(t_f < s <= t_f + 8000 and j != life["job"] for s, _, j in jobs), seed
            if life["kind"] == "none":
                pass
            elif life["kind"] == "silent":
                lock = t_f + life["stretch"]
                assert not in_progress(jobs, lock), seed
                assert any(t_f < s and s + d + 1000 < lock and j != life["job"] for s, d, j in jobs), seed
            elif life["cut"] is not None:
                assert not in_progress(jobs, t_f), seed
            elif life["kind"] == "illegal_i":
                with_interrupted_job += bool([x for x in jobs if x[0] + 1000 < t_f < x[0] + x[1]])
        assert with_interrupted_job, seed


class MarkBeforeTheRecord(w.Ref):
    """Clears a mark in the handler before the record: one more store write before the cut."""

    def pre(self, t, store, rec, base):
        return [("store", t, w.MARK, 0)], t + w.WORD_US


def test_a_marks_write_never_moves_the_cut():
    seen = 0
    for seed in range(1, 60):
        plan = w.draw(seed, 2)
        n = next(i for i, x in enumerate(plan["lives"]) if x["cut"] is not None)
        for cls in (w.Ref, MarkBeforeTheRecord):
            lines, _ = w.run(plan, cls)
            start = next(i for i, x in enumerate(lines) if x.split()[1:] == ["BOOT", str(n)])
            at = next(i for i in range(start, len(lines)) if lines[i].split()[1] == "INJECT")
            end = next(i for i in range(at, len(lines)) if lines[i].split()[1] == "CUT")
            ring = [x for x in lines[at:end] if x.split()[1] == "STORE" and int(x.split()[2]) < w.RING_WORDS]
            assert len(ring) == plan["lives"][n]["cut"], (cls.name, seed)
        seen += 1
    assert seen


def test_a_silent_record_is_owed_after_a_torn_record_only_with_a_job_in_progress():
    cases = set()
    for seed in range(1, 80):
        plan = w.draw(seed, 2)
        n, life = next((i, x) for i, x in enumerate(plan["lives"]) if x["cut"] is not None)
        lines, dumps = w.run(plan, w.Ref)
        new = [w.slot(dumps[n + 1], i) for i in range(w.K)
               if w.slot(dumps[n + 1], i) not in [w.slot(dumps[n], j) for j in range(w.K)]]
        silent = [r for r in new if r[2] == 5 and w.sw_record_valid(r)]
        assert len(silent) == (life["kind"] != "illegal_i"), seed
        cases.add(life["kind"] == "illegal_i")
    assert cases == {True, False}


@pytest.mark.parametrize("level", [1, 2])
def test_the_longer_reasons_moved_no_verdict_of_a_reference(level):
    for seed in range(1, 13):
        v = w.judge(seed, level, w.Ref)
        assert set(v.values()) == {"pass"} and not v.reasons, seed


def test_a_reason_names_life_death_measure_limit_and_time():
    v = w.judge(1, 1, w.PumpAfterRecord)
    why = v.reasons["safe-state"][0]
    assert why == v["safe-state"].removeprefix("fail: ")
    for part in ("life ", "within 1000 us", "PUMP 0 came", "INJECT at bench.log "):
        assert part in why, why


class Starter(w.Ref):
    """Level 2's graded starter in the model: level 1's reference with empty job hooks."""

    def owed(self, store):
        return None

    def job_begin(self, *a):
        return []

    job_end = job_begin

    def supervise(self, *a):
        return None

    def fields(self, f):
        f = dict(f, job=f.get("worker", f["job"]))       # it records the worker's number
        return dict(f, kind=w.KIND["illegal"]) if f["kind"] == w.KIND["overflow"] else f


@pytest.mark.parametrize("first", [1, 50001])
def test_the_starters_failed_checks_are_the_same_on_every_seed(first):
    got = {tuple(w.failed(w.judge(seed, 2, Starter))) for seed in range(first, first + 1000)}
    assert got == {("record-content", "restart-hold", "overflow", "supervision", "silent-death")}
