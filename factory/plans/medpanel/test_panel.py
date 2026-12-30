"""Tests of the host model of MedPanel."""
import pytest

import panel

SEEDS = tuple(range(1, 21))

# What a row names beside its named check: the checks that fail on every one of SEEDS.
# `key_poll_nodeb` is a `sometimes` row (a 10 ms poll without key debounce), tested separately.
ROWS1 = {
    "decode_reversed": "encoder",
    "decode_half": "encoder",
    "decode_detent_only": "encoder",
    "edge_a_rising": "encoder",
    "poll_120ms": "encoder",
    "rate_step_4": "encoder",
    "ignores_turn_in_alarm": "encoder",
    "rate_zero": "encoder",
    "push_ignored": "encoder step",
    "key_edge_nodeb": "encoder step",
    "loop_800ms": "encoder step status alarm priority",
    "flow_stuck": "status",
    "alarm_none": "alarm priority",
    "alarm_sticky": "alarm",
    "alarm_name_swap": "alarm priority",
    "priority_lowest": "priority",
}
ROWS2 = {
    "decode_reversed": "encoder",
    "decode_half": "encoder",
    "decode_detent_only": "encoder",
    "edge_a_rising": "encoder",
    "poll_120ms": "encoder",
    "rate_step_4": "encoder",
    "ignores_turn_in_alarm": "encoder",
    "rate_zero": "encoder",
    "push_ignored": "encoder step",
    "key_edge_nodeb": "encoder step",
    "flow_stuck": "status",
    "alarm_none": "onset ack hysteresis lamp latch priority resound silence",
    "no_hysteresis": "hysteresis ack buzzer priority",
    "threshold_at_clear": "hysteresis spike onset buzzer",
    "no_min_duration": "spike hysteresis onset buzzer",
    "min_duration_20": "spike hysteresis onset buzzer",
    "no_latch": "latch",
    "latch_never_cleared": "latch ack buzzer hysteresis onset priority silence",
    "ack_ignored": "ack buzzer hysteresis latch onset priority silence",
    "ack_drops_active": "ack buzzer hysteresis priority silence",
    "priority_lowest": "priority ack buzzer hysteresis onset",
    "silence_ignored": "silence",
    "silence_never_resounds": "resound ack buzzer onset",
    "silence_short": "silence",
    "silence_hides_alarm": "silence ack hysteresis lamp onset priority",
    "silence_when_quiet": "onset buzzer",
    "ack_ends_silence": "silence",
    "ack_mutes": "ack buzzer resound",
    "buzzer_never": "onset ack buzzer latch resound",
    "buzzer_steady": "buzzer",
    "buzzer_same_period": "buzzer",
    "lamp_never": "lamp silence",
    "lamp_follows_buzzer": "lamp silence",
    "loop_800ms": "encoder step status onset priority hysteresis spike latch ack silence buzzer",
}
SOMETIMES = {
    "key_poll_nodeb": (("encoder", "step"), ("encoder", "step")),
}


def judged(level, seed, name="reference"):
    plan = panel.draw(level, seed)
    result, meas, verdict = panel.evaluate(panel.fly(plan, name), plan)
    return {c for c, why in result.items() if why}, result, meas, verdict


def decode_edges(edges):
    """A full signed transition table fed every edge, no debounce. States are (A, B)."""
    pos, total = 0, 0
    for a, b in edges:
        cur = a | (b << 1)
        total += panel.decode_step(pos, cur)
        pos = cur
    return total


def rising_a(edges):
    """Rising edge of A only, B as direction, no debounce."""
    prev_a, total = 0, 0
    for a, b in edges:
        if prev_a == 0 and a == 1:
            total += 1 if b == 1 else -1
        prev_a = a
    return total


# ---- known answers, computed outside the code under test ----------------------------------------
def test_quadrature_known_answers_by_hand():
    # A = bit 0, B = bit 1. Clockwise in (A,B): 00 -> 01 -> 11 -> 10 -> 00, i.e. states
    # 0 -> 2 -> 3 -> 1 -> 0. Each of the 16 quarter steps of a 4-detent turn moves one line,
    # so hand-written table entries are +1:
    #   0->2 (B rises) +1, 2->3 (A rises) +1, 3->1 (B falls) +1, 1->0 (A falls) +1.
    cw = [(0, 2), (2, 3), (3, 1), (1, 0)]
    assert [panel.decode_step(a, b) for a, b in cw] == [1, 1, 1, 1]
    # reversed: 0->1 (A rises), 1->3 (B rises), 3->2 (A falls), 2->0 (B falls): -1
    assert [panel.decode_step(b, a) for a, b in cw] == [-1, -1, -1, -1]
    # no change is 0; both lines changing in one sample is stated as 0 and adopts the pair
    assert panel.decode_step(0, 0) == 0 and panel.decode_step(3, 3) == 0
    for a, b in ((0, 3), (3, 0), (2, 1), (1, 2)):
        assert panel.decode_step(a, b) == 0


def test_physical_bounce_known_answers_by_hand():
    # A 4-detent clockwise turn is 16 quarter steps, states 0 -> 2 -> 3 -> 1 -> 0 repeated
    # four times, i.e. in (A,B) the no-bounce edge list after each edge is:
    #   (0,1),(1,1),(1,0),(0,0)  four times.
    no_bounce = [(0, 1), (1, 1), (1, 0), (0, 0)] * 4
    assert decode_edges(no_bounce) == 16
    assert decode_edges([(b, a) for a, b in no_bounce]) == -16
    assert rising_a(no_bounce) == 4

    # The same 16 gross transitions with physical single-line bounce, written by hand.
    # One detent's edges, starting at state 0, with B rises/falls bouncing old->new->old->new
    # and A rises bouncing with two returns (new,old,new,old,new) and A falls with one return:
    #   B rise 0->2: states 2,0,2          (A=0,B=1 -> (0,1),(0,0),(0,1))
    #   A rise 2->3: states 3,2,3,2,3      ((1,1),(0,1),(1,1),(0,1),(1,1))
    #   B fall 3->1: states 1,3,1          ((1,0),(1,1),(1,0))
    #   A fall 1->0: states 0,1,0          ((0,0),(1,0),(0,0))
    # That 14-edge pattern repeated four times is 56 edges. Full-table signed decode counts
    # every bounce return with the opposite sign, so each gross transition is +1 and the
    # turn ends at +16. Rising-edge-of-A counts three rises at B=1 on each A rise (+3) and
    # one spurious rise at B=0 on each A fall (-1): 4*(3-1) = +8, not its no-bounce +4.
    one_detent = [(0, 1), (0, 0), (0, 1),
                  (1, 1), (0, 1), (1, 1), (0, 1), (1, 1),
                  (1, 0), (1, 1), (1, 0),
                  (0, 0), (1, 0), (0, 0)]
    bounced = one_detent * 4
    assert decode_edges(bounced) == 16
    assert rising_a(bounced) == 8
    assert rising_a(bounced) != rising_a(no_bounce)


def test_physical_bounce_is_one_line_and_never_simultaneous():
    for level in (1, 2):
        for seed in range(1, 60):
            plan = panel.draw(level, seed)
            times = {}
            for t, bit, val in plan["edges"]:
                assert t not in times, (seed, t)
                times[t] = bit
            # every encoder gross transition toggles only the one line that changes, inside a
            # 5..20 ms drawn window, and settles at the new pair at the window's end
            state = 0
            seq = (0, 2, 3, 1)
            for tu in plan["turns"]:
                for k, g in enumerate(tu["gross"]):
                    nxt = seq[(seq.index(state) + (1 if tu["dir"] > 0 else -1)) % 4]
                    bit = 0 if (state ^ nxt) & 1 else 1
                    win = [e for e in plan["edges"] if g <= e[0] <= g + 20_000]
                    assert len(win) >= 3, (seed, g)
                    assert all(e[1] == bit for e in win)
                    assert 5_000 <= win[-1][0] - g <= 20_000
                    # settle at new: apply all win edges to state
                    st = state
                    for t, b, v in win:
                        assert b == bit
                        st = (st & ~(1 << bit)) | (v << bit)
                    assert st == nxt, (seed, g, st, nxt)
                    state = nxt


def test_debounce_known_answers():
    d = panel.Debounce(0, panel.DEBOUNCE)
    assert not d.step(0, 0)
    # a 5 ms glitch is rejected; the value stays 0 through and after it
    for i in range(1, 6):
        assert not d.step(1, i * 1000)
        assert d.stable == 0
    assert not d.step(0, 6000)
    for i in range(7, 60):
        d.step(0, i * 1000)
        assert d.stable == 0
    # a settled change is accepted once it has held 30 ms
    assert not d.step(1, 100_000)
    assert not d.step(1, 129_999)
    assert d.step(1, 130_000) and d.stable == 1
    # a fresh edge restarts the window; an already stable value is not reported again
    d2 = panel.Debounce(0, panel.DEBOUNCE)
    assert not d2.step(1, 10_000)
    assert not d2.step(0, 15_000)
    assert not d2.step(1, 20_000)
    assert not d2.step(1, 49_999)
    assert d2.step(1, 50_000) and d2.stable == 1
    assert not d2.step(1, 80_000)


def test_alarm_truth_table_and_priority_known_answers():
    safe = {"pressure": 200, "air": 10, "res": 300, "batt": 90}
    assert not any(panel.alarm_raw(c, safe) for c in panel.CONDS)
    for c, bad in (("OCCL", 450), ("AIR", 70), ("RES", 30), ("BAT", 15)):
        p = dict(safe)
        p[panel.FIELD[c]] = bad
        assert panel.alarm_raw(c, p)
        assert not panel.alarm_raw(c, {**p, panel.FIELD[c]: bad + (1 if panel.DIRN[c] == "low" else -1)})
    # priority index: highest rank wins; a single condition maps to itself
    for i, c in enumerate(panel.CONDS):
        flags = [False] * 4
        flags[i] = True
        assert panel.priority_idx(flags) == i
    assert panel.priority_idx([True, True, False, False]) == 0      # OCCL before AIR (tie)
    assert panel.priority_idx([True, False, True, True]) == 0      # H over M over L
    assert panel.priority_idx([False, False, True, True]) == 2     # M over L
    assert panel.priority_idx([False] * 4) == -1


def test_display_formats_by_hand():
    assert panel.row0(60, 58, 1) == "RATE= 60 FLOW= 58 S= 1".ljust(24)
    assert panel.row0(180, 120, 10) == "RATE=180 FLOW=120 S=10".ljust(24)
    assert panel.row1(-1).rstrip() == "ALARM NONE"
    assert panel.row1(0).rstrip() == "ALARM H OCCLUSION"
    assert panel.row1(2).rstrip() == "ALARM M RESERVOIR"
    assert panel.row1(3).rstrip() == "ALARM L BATTERY"
    assert len(panel.row1(0)) == 24


# ---- the draw -----------------------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_draw_is_repeatable_and_has_its_guarantees(level):
    for seed in range(1, 150):
        plan = panel.draw(level, seed)
        assert plan == panel.draw(level, seed)
        c = panel.facts(plan)
        assert c["turns cw"] >= 1 and c["turns ccw"] >= 1
        assert c["bounces"] > 0 and c["fastest edge gap"] >= 100_000
        assert c["spikes"] == 4 and c["hovers off"] == 4 and c["hovers on"] == 4
        assert c["keys ack"] == 4 and c["keys silence"] == 2 and c["keys push"] == 2
        assert c["push even extra closures"] == 1 and c["push odd extra closures"] == 1
        # every push press has a turn after it
        pushes = sorted((k for k in plan["keys"] if k["name"] == "push"), key=lambda k: k["press"])
        for kp in pushes:
            assert any(t["first"] > kp["press"] for t in plan["turns"])
        # key bounce windows are 5..20 ms: every press settles pressed at t+b (within 20 ms)
        for k in plan["keys"]:
            b = [e for e in plan["edges"] if e[1] in (2, 3, 4) and k["press"] <= e[0] <= k["press"] + 20_000]
            assert b and b[-1][0] <= k["press"] + 20_000
        assert len({s["cond"] for s in plan["spikes"]}) == 4
        assert len({h["cond"] for h in plan["hovers"] if h["mode"] == "off"}) == 4
        assert len({h["cond"] for h in plan["hovers"] if h["mode"] == "on"}) == 4
        # every condition reaches its trip threshold and returns (checked through the log)
        log = panel.fly(plan, "reference")
        S = panel.parse(log, plan)[0]
        for cond in panel.CONDS:
            raw = panel._intervals(S, plan["end"], cond, "raw")
            assert raw, (seed, cond)


def test_weights_of_the_levels():
    one = sum(panel.WEIGHT[c] for c in ("build", "host-tests", *panel.CHECKS1))
    two = sum(panel.WEIGHT[c] for c in ("build", "host-tests", *panel.CHECKS2))
    assert one == 16 and two == 35


# ---- reference, mutants, alternatives, silent ---------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_reference_passes(level):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed)
        assert verdict == "pass" and not failed, (seed, {k: v for k, v in result.items() if v})


def test_every_mutant_has_a_row():
    assert set(ROWS1) | set(SOMETIMES) == set(panel.MUTANTS1)
    assert set(ROWS2) | set(SOMETIMES) == set(panel.MUTANTS2)
    assert len(panel.MUTANTS1) >= 12 and len(panel.MUTANTS2) >= 14


@pytest.mark.parametrize("level,name", [(1, n) for n in ROWS1] + [(2, n) for n in ROWS2])
def test_mutant_fails_the_checks_of_its_row(level, name):
    mutants, rows = (panel.MUTANTS1, ROWS1) if level == 1 else (panel.MUTANTS2, ROWS2)
    row = set(rows[name].split())
    assert mutants[name] in row
    for seed in SEEDS:
        failed, _, _, verdict = judged(level, seed, name)
        assert verdict == "fail" and row <= failed, (seed, sorted(row - failed), sorted(failed))


@pytest.mark.parametrize("level,name", [(1, n) for n in SOMETIMES] + [(2, n) for n in SOMETIMES])
def test_sometimes_mutants_are_caught_on_some_seeds(level, name):
    mutants = panel.MUTANTS1 if level == 1 else panel.MUTANTS2
    named = set(SOMETIMES[name][level - 1])
    assert mutants[name] in named
    caught = 0
    for seed in range(1, 101):
        failed, _, _, verdict = judged(level, seed, name)
        if failed:
            caught += 1
            assert named <= failed, (seed, sorted(named - failed), sorted(failed))
        else:
            assert verdict == "pass"
    assert 5 <= caught <= 95, caught


@pytest.mark.parametrize("level,name", [(1, n) for n in panel.ALTS1] + [(2, n) for n in panel.ALTS2])
def test_alternative_passes(level, name):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed, name)
        assert verdict == "pass", (seed, {k: v for k, v in result.items() if v})


@pytest.mark.parametrize("level", (1, 2))
def test_alternatives_differ_from_the_reference_on_the_wire_or_in_time(level):
    plan = panel.draw(level, 1)
    ref = panel.fly(plan)
    for name in panel.ALTS1 if level == 1 else panel.ALTS2:
        assert panel.fly(plan, name) != ref, name


@pytest.mark.parametrize("level", (1, 2))
def test_a_silent_firmware_passes_only_run_completes(level):
    for seed in SEEDS:
        failed, result, _, verdict = judged(level, seed, "silent")
        assert verdict == "fail" and failed == set(result) - {"run-completes"}


# ---- the validator ------------------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_a_log_without_the_models_own_lines_is_void(level):
    plan = panel.draw(level, 3)
    log = panel.fly(plan)
    for broken in ([x for x in log if " STAMP" not in x],
                   [x for x in log if " EV " not in x],
                   [x for x in log if " S " not in x],
                   [x for x in log if " IN " not in x],
                   [x for x in log if not x.endswith(" END")],
                   log[:len(log) // 2],
                   []):
        with pytest.raises(panel.Void):
            panel.evaluate(broken, plan)


@pytest.mark.parametrize("name", ("reference", "no_hysteresis", "alarm_none"))
def test_judges_a_log_read_back_from_a_file(tmp_path, capsys, name):
    plan = panel.draw(2, 5)
    log = panel.fly(plan, name)
    (tmp_path / "panel.log").write_text("\n".join(log) + "\n")
    code = panel.main(["--judge", str(tmp_path / "panel.log"), "--level", "2", "--seed", "5"])
    assert code == (0 if name == "reference" else 1)
    assert ("verdict pass" if name == "reference" else "verdict fail") in capsys.readouterr().out