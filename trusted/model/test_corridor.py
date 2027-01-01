import copy
import hashlib
from pathlib import Path

import pytest
import corridor



def parse_hand_log(text):
    ev = []
    for ln in text.strip().splitlines():
        t, tag, m = ln.split()
        assert tag == "MASK"
        ev.append((int(t), int(m)))
    return ev


def hand_log_text(events):
    return "\n".join(f"{t} MASK {m}" for t, m in events)


def build_safe_log(plan, cycles=3, width_mm=8000, ped_press_ms=None,
                   conflict=False, dark_yellow=False, yellow_ms=300,
                   allred_ms=100, main_ms=None, cycle_jitter_ms=0,
                   startup=True, startup_allred=True, startup_flash_ms=1500,
                   ped_walk_ms=300, ped_clear_ms=None, extra_ped=False,
                   extra_dark_mask=False):
    """Hand-made level 1 lamp log with exact masks and edge times."""
    if main_ms is None:
        main_ms = plan["main"]
    if ped_clear_ms is None:
        ped_clear_ms = corridor.clearance_ms(width_mm)
    cross_ms = cycle_jitter_ms + plan["cycle"] - main_ms - yellow_ms * 2 - allred_ms * 2
    ev = [(0, corridor.ALL_RED)]
    t = 10000
    if startup:
        if startup_flash_ms > 0:
            n = max(1, startup_flash_ms // 100)
            for i in range(n):
                ev.append((t, corridor.FLASH_ON))
                ev.append((t + 50000, corridor.FLASH_OFF))
                t += 100000
        if startup_allred:
            ev.append((t, corridor.ALL_RED))
            t += 500000
    cyc = 0
    press_us = int(ped_press_ms * 1000) if ped_press_ms is not None else None
    served_press = False
    while cyc < cycles:
        ev.append((t, corridor.MAIN_G | corridor.CROSS_R | corridor.PED_R))
        t += main_ms * 1000
        mg = corridor.MAIN_Y | corridor.CROSS_R | corridor.PED_R
        if conflict:
            mg = corridor.MAIN_G | corridor.MAIN_Y | corridor.CROSS_R | corridor.PED_R
        ev.append((t, mg))
        t += yellow_ms * 1000
        ev.append((t, 0 if dark_yellow else corridor.ALL_RED))
        t += allred_ms * 1000
        # cross green, optionally with one pedestrian episode
        served = False
        if press_us is not None and t >= press_us and not served_press:
            served = True
            served_press = True
        if extra_ped and not served and cyc == 1:
            served = True
        ev.append((t, corridor.CROSS_G | corridor.MAIN_R | corridor.PED_R))
        if served:
            ev.append((t, corridor.CROSS_G | corridor.MAIN_R | corridor.PED_G))
            t_walk_end = t + ped_walk_ms * 1000
            ev.append((t_walk_end, corridor.CROSS_G | corridor.MAIN_R))
            # flashing green clearance at 50 ms on / 50 ms off
            tt = t_walk_end
            clear_us = ped_clear_ms * 1000
            on = True
            while tt + 50000 < t_walk_end + clear_us:
                tt += 50000
                on = not on
                ev.append((tt, corridor.CROSS_G | corridor.MAIN_R |
                           (corridor.PED_G if on else 0)))
            ev.append((t_walk_end + clear_us, corridor.CROSS_G | corridor.MAIN_R | corridor.PED_R))
        t += cross_ms * 1000
        ev.append((t, corridor.CROSS_Y | corridor.MAIN_R | corridor.PED_R))
        t += yellow_ms * 1000
        ev.append((t, corridor.ALL_RED))
        t += allred_ms * 1000
        cyc += 1
    ev.append((t, corridor.ALL_RED))
    return ev, t


class FakePlant:
    def __init__(self, events, draw_d, end_us, level=1):
        self.level = level
        self.d = draw_d
        self.end_us = end_us
        self.lamp_logs = [events for _ in range(4)]
        self.bus_log = []
        self.centre_log = []


def make_hand_plant(seed=1, **kw):
    d = copy.deepcopy(corridor.draw(seed))
    for n in d["nodes"]:
        n["presses"] = []
        n["width_mm"] = 8000
    plan = d["base"]
    if kw.get("ped_press_ms") is not None:
        for n in d["nodes"]:
            n["presses"] = [{"t_us": int(kw["ped_press_ms"] * 1000),
                             "edges": [], "bounce_ms": 1, "hold_ms": 120}]
    ev, end_us = build_safe_log(plan, **kw)
    # parse through the hand log text format
    parsed = parse_hand_log(hand_log_text(ev))
    fp = FakePlant(parsed, d, end_us, level=1)
    return fp, d, plan


# ------------------------------------------------------------ worked examples
def test_worked_examples():
    ex = corridor.worked_examples()
    assert ex["seq"][0][3] == (None, 0)
    assert ex["seq"][1][3] == ("Y_MAIN", 0)
    assert ex["seq"][2][3] == ("G_CROSS", 1)
    assert ex["plan"] == [5145, 1852, -400]
    assert ex["crc"][0] == 0x29B1
    assert ex["frames"][0][1] == ("0xf", "0x1", "0001e240")
    assert ex["frames"][1][1] == ("0x12", "0x3", "01")
    assert ex["frames"][2][1] is None


# ------------------------------------------------------------ pure functions
def test_pure_clearance_and_plan():
    assert corridor.clearance_ms(12000) == 1000
    assert corridor.clearance_ms(12001) == 1001
    assert corridor.offset_for_travel(1442.4, 6000) == 1440
    assert corridor.corridor_phase(12345, 1200, 6000) == 5145
    assert corridor.slew_ppm(2.0) == -400
    assert corridor.slew_ppm(100.0) == -corridor.MAX_ADJ_PPM
    plan = {"cycle": 8000, "main": 3000, "cross": 4000,
            "offsets": [0, 0, 0, 0]}
    assert corridor.seq_step("G_MAIN", 2999, 1, plan, 8000) == (None, 0)
    assert corridor.seq_step("G_MAIN", 3000, 1, plan, 8000) == ("Y_MAIN", 0)
    assert corridor.seq_step("AR_MAIN", 100, 1, plan, 8000) == ("G_CROSS", 1)
    assert corridor.seq_step("G_CROSS", 4000, 0, plan, 8000) == ("Y_CROSS", 0)
    # pure seq_aspects: no dark group, no conflict outside flash
    for ph in ("G_MAIN", "Y_MAIN", "AR_MAIN", "G_CROSS", "Y_CROSS", "AR_CROSS"):
        m = corridor.seq_aspects(ph, 0, 0, False)
        assert not corridor.conflict_pair(m)
        assert not corridor.group_dark(m)
    assert corridor.conflict_pair(corridor.MAIN_G | corridor.CROSS_G)
    assert corridor.conflict_pair(corridor.MAIN_Y | corridor.PED_G)
    assert not corridor.conflict_pair(corridor.MAIN_G | corridor.CROSS_R | corridor.PED_R)


def test_frame_parser():
    f = corridor.build_frame(0x10, corridor.TYPE_PLAN,
                             corridor.encode_plan({"cycle": 7000, "main": 2500,
                                                   "offsets": [0, 100, 200, 300]}))
    p = corridor.parse_frame(f)
    assert p is not None and p[0] == 0x10 and p[1] == corridor.TYPE_PLAN
    pl = corridor.decode_plan(p[2])
    assert pl["cycle"] == 7000 and pl["main"] == 2500 and pl["offsets"] == [0, 100, 200, 300]
    # bad CRC
    b = bytearray(f)
    b[-1] ^= 0x5A
    assert corridor.parse_frame(bytes(b)) is None
    # foreign address parses, controller ignores it by address
    ff = corridor.build_frame(0x14, corridor.TYPE_RESET, bytes([0]))
    pf = corridor.parse_frame(ff)
    assert pf is not None and pf[0] == 0x14
    assert pf[0] not in (corridor.ADDR_BROADCAST, corridor.NODE_ADDR[0])
    # length mismatch
    assert corridor.parse_frame(f[:-1]) is None
    assert corridor.parse_frame(b"\x00" * 4) is None


# ------------------------------------------------------------ level 1 rules from a hand-made lamp log
def test_clean_hand_log_passes_all_level1():
    fp, d, plan = make_hand_plant(ped_press_ms=2500)
    failed, metrics = corridor.evaluate(fp)
    assert failed == set()
    assert metrics.get("_void") is None
    assert corridor.verdict(failed, metrics) == "pass" 


def test_rule_conflict_free():
    fp, d, plan = make_hand_plant(conflict=True)
    failed, _ = corridor.evaluate(fp)
    assert "conflict-free" in failed
    fp2, _, _ = make_hand_plant(conflict=False)
    assert "conflict-free" not in corridor.evaluate(fp2)[0]


def test_rule_startup_sequence():
    fp, d, plan = make_hand_plant(startup=False)
    assert "startup-sequence" in corridor.evaluate(fp)[0]
    fp2, d2, plan2 = make_hand_plant(startup_allred=False)
    assert "startup-sequence" in corridor.evaluate(fp2)[0]
    fp3, _, _ = make_hand_plant()
    assert "startup-sequence" not in corridor.evaluate(fp3)[0]


def test_rule_phase_order_yellow_allred():
    fp, d, plan = make_hand_plant(yellow_ms=500)
    assert "phase-order" in corridor.evaluate(fp)[0]
    fp2, d2, plan2 = make_hand_plant(yellow_ms=50)
    assert "phase-order" in corridor.evaluate(fp2)[0]
    fp3, d3, plan3 = make_hand_plant(allred_ms=250)
    assert "phase-order" in corridor.evaluate(fp3)[0]
    fp4, _, _ = make_hand_plant(allred_ms=100)
    assert "phase-order" not in corridor.evaluate(fp4)[0]


def test_rule_min_green():
    fp, d, plan = make_hand_plant(main_ms=900)
    assert "min-green" in corridor.evaluate(fp)[0]
    fp2, _, _ = make_hand_plant(main_ms=plan["main"])
    assert "min-green" not in corridor.evaluate(fp2)[0]


@pytest.mark.parametrize("main_ms,fails", [(1000, False), (999, False), (996, False), (994, True)])
def test_a_green_of_the_stated_minimum_on_a_fast_crystal_is_accepted(main_ms, fails):
    fp, _, _ = make_hand_plant(main_ms=main_ms)
    assert ("min-green" in corridor.evaluate(fp)[0]) == fails


def test_rule_cycle_split():
    fp, d, plan = make_hand_plant(cycle_jitter_ms=50)
    assert "cycle-split" in corridor.evaluate(fp)[0]
    fp2, d2, plan2 = make_hand_plant(main_ms=plan["main"] + 200)
    assert "cycle-split" in corridor.evaluate(fp2)[0]
    fp3, _, _ = make_hand_plant()
    assert "cycle-split" not in corridor.evaluate(fp3)[0]


def test_rule_pedestrian():
    press_ms = 2500
    fp, d, plan = make_hand_plant(ped_press_ms=press_ms)
    assert "pedestrian" not in corridor.evaluate(fp)[0]
    fp2, _, _ = make_hand_plant(ped_press_ms=press_ms, extra_ped=True)
    assert "pedestrian" in corridor.evaluate(fp2)[0]
    fp3, _, _ = make_hand_plant(ped_press_ms=press_ms, ped_clear_ms=200)
    assert "pedestrian" in corridor.evaluate(fp3)[0]
    fp4, _, _ = make_hand_plant(ped_press_ms=press_ms, ped_walk_ms=100)
    assert "pedestrian" in corridor.evaluate(fp4)[0]


def test_rule_no_dark():
    fp, d, plan = make_hand_plant(dark_yellow=True)
    assert "no-dark" in corridor.evaluate(fp)[0]
    fp2, _, _ = make_hand_plant(dark_yellow=False)
    assert "no-dark" not in corridor.evaluate(fp2)[0]


def test_reference_smoke():
    p = corridor.Plant(1, level=1).run()
    f, m = corridor.evaluate(p)
    assert f == set() and not m.get("_void")
    p = corridor.Plant(1, level=2).run()
    f, m = corridor.evaluate(p)
    assert f == set() and not m.get("_void")


def test_accepted_design_parameters_are_not_pinned():
    # alternate designs all pass a short smoke
    for alt in corridor.ALTS:
        for lv in corridor.LEVELS:
            for seed in (1, 2):
                p = corridor.Plant(seed, level=lv, alt=alt).run()
                f, m = corridor.evaluate(p)
                assert f == set() and not m.get("_void"), (alt, lv, seed, f, m.get("_void"))

# ------------------------------------------------------------ absent stimulus: a trusted event missing -> void
def _voids(metrics):
    return set(metrics.get("_void", ()))


def _eval_voided(p, name):
    f, m = corridor.evaluate(p)
    assert name in _voids(m), (name, m.get("_void"))
    assert name not in f, (name, sorted(f))
    # a failed check outranks void; with no failures the verdict is void
    assert corridor.verdict(f, m) == ("fail" if f else "void")
    return f, m


def test_void_startup_sequence_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "startup-sequence")


def test_void_conflict_free_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "conflict-free")


def test_void_phase_order_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "phase-order")


def test_void_min_green_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "min-green")


def test_void_cycle_split_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "cycle-split")


def test_void_pedestrian_without_presses():
    fp, d, plan = make_hand_plant()
    assert all(not n["presses"] for n in d["nodes"])
    _eval_voided(fp, "pedestrian")


def test_void_no_dark_without_lamp_events():
    p = corridor.Plant(1, level=1).run()
    p.lamp_logs = [[], [], [], []]
    _eval_voided(p, "no-dark")


def test_void_bus_filter_without_poison_frames():
    p = corridor.Plant(1, level=2).run()
    p.bus_log = [e for e in p.bus_log
                 if not (len(e) >= 4 and e[2] == "inject")]
    _eval_voided(p, "bus-filter")


def test_void_corridor_offset_without_sync():
    p = corridor.Plant(1, level=2).run()
    p.centre_log = [e for e in p.centre_log if e[1] != "SYNC"]
    _eval_voided(p, "corridor-offset")


def test_void_slew_limit_without_sync():
    p = corridor.Plant(1, level=2).run()
    p.centre_log = [e for e in p.centre_log if e[1] != "SYNC"]
    _eval_voided(p, "slew-limit")


def test_void_green_wave_without_sync():
    p = corridor.Plant(1, level=2).run()
    p.centre_log = [e for e in p.centre_log if e[1] != "SYNC"]
    _eval_voided(p, "green-wave")


def _run_shifted(seed, *shift_ms):
    """Level 2's reference, every lamp edge of controller i before the lamp fault moved by shift_ms[i]."""
    p = corridor.Plant(seed, level=2).run()
    fault = p.d["fault_t_ms"] * 1000
    p.lamp_logs = [[(min(t + round(ms * 1000), fault - 1) if 0 < t < fault else t, m) for t, m in log]
                   for ms, log in zip(shift_ms, p.lamp_logs)]
    return corridor.evaluate(p)


@pytest.mark.parametrize("seed", range(1, 13))
def test_green_wave_accepts_whatever_the_grid_rule_accepts(seed):
    """R10 promises the wave to controllers that keep R9, so no grid error inside R9 may fail it."""
    f, m = _run_shifted(seed, -4, 4, 4, 4)
    assert m["corridor_offset"] <= 5.0
    assert not f, m.get("_reasons")
    assert 4.0 < m["wave_start"] <= 8.0


def test_green_wave_rejects_a_green_later_than_the_grid_rule_allows():
    f, m = _run_shifted(1, 0, 0, 15, 0)
    assert {"corridor-offset", "green-wave"} <= f
    assert any("limit 8 ms" in text for text in m["_reasons"]["green-wave"])


def test_void_plan_change_without_plan_event():
    p = corridor.Plant(1, level=3).run()
    p.centre_log = [e for e in p.centre_log if e[1] != "PLAN"]
    _eval_voided(p, "plan-change")


def test_void_preemption_without_preempt_event():
    p = corridor.Plant(1, level=3).run()
    p.centre_log = [e for e in p.centre_log
                    if e[1] not in ("PREEMPT", "RELEASE")]
    _eval_voided(p, "preemption")


def test_void_holdover_silence_without_silence_event():
    p = corridor.Plant(1, level=2).run()
    mid = (p.d["silence_start_ms"] +
           p.d["silence_dur_ms"] // 2) * 1000
    p.centre_log.append((mid, "SYNC", mid // 1000))
    _eval_voided(p, "holdover-silence")


def test_void_fail_safe_flash_without_fault_event():
    p = corridor.Plant(1, level=2).run()
    p.io_logs = []
    _eval_voided(p, "fail-safe-flash")


def test_void_fail_safe_flash_without_reset_frame():
    p = corridor.Plant(1, level=2).run()
    p.centre_log = [e for e in p.centre_log if e[1] != "RESET"]
    _eval_voided(p, "fail-safe-flash")


def test_void_makes_evaluation_void():
    p = corridor.Plant(1, level=2).run()
    f, m = corridor.evaluate(p)
    assert corridor.verdict(f, m) == "pass"
    p.io_logs = []
    f, m = corridor.evaluate(p)
    assert corridor.verdict(f, m) == "void"


# ------------------------------------------------------------ absent response: a firmware event missing -> fail
def _strip(bits, from_ms=0, to_ms=1e9):
    """Lamp edit: these aspects are never lit in [from_ms, to_ms]."""
    def edit(p):
        p.lamp_logs = [[(t, m & ~bits if from_ms * 1000 <= t <= to_ms * 1000 else m) for t, m in log]
                       for log in p.lamp_logs]
    return edit


def _no_flash(from_ms=0):
    def edit(p):
        p.lamp_logs = [[(t, corridor.ALL_RED if t >= from_ms * 1000 and
                         m in (corridor.FLASH_ON, corridor.FLASH_OFF) else m) for t, m in log]
                       for log in p.lamp_logs]
    return edit


def _never_walk():
    def edit(p):
        p.lamp_logs = [[(t, m & ~corridor.PED_G | corridor.PED_R) for t, m in log] for log in p.lamp_logs]
    return edit


def _only(*events):
    def edit(p):
        p.lamp_logs = [list(events) for _ in range(4)]
    return edit


GREENS = corridor.MAIN_G | corridor.CROSS_G
UNSEEN = [
    ("startup-sequence", 1, lambda d: _no_flash(), "no start-up flash"),
    ("conflict-free", 1, lambda d: _strip(corridor.CROSS_G), "no CROSS green"),
    ("phase-order", 1, lambda d: _only((0, corridor.ALL_RED)), "no vehicle green or yellow"),
    ("min-green", 1, lambda d: _strip(GREENS), "no vehicle green that ends"),
    ("cycle-split", 1, lambda d: _strip(corridor.MAIN_G), "no complete MAIN green"),
    ("pedestrian", 1, lambda d: _never_walk(), "no walk"),
    ("no-dark", 1, lambda d: _only((0, corridor.ALL_RED), (5_000_000, 0)), "no aspect"),
    ("bus-filter", 2, lambda d: _only((0, corridor.ALL_RED)), "poisoned frame"),
    ("corridor-offset", 2, lambda d: _strip(corridor.MAIN_G), "no MAIN green start"),
    ("slew-limit", 2, lambda d: _strip(corridor.MAIN_G), "no three clean MAIN green starts"),
    ("green-wave", 2, lambda d: _strip(corridor.MAIN_G), "no MAIN green seen at controller 0"),
    ("plan-change", 3, lambda d: _strip(corridor.MAIN_G, d["plan_change_t_ms"]), "new grid"),
    ("preemption", 3, lambda d: _strip(GREENS, d["preempt_t_ms"] - 15000), "no commanded green"),
    ("holdover-silence", 2,
     lambda d: _strip(corridor.MAIN_G, d["silence_start_ms"], d["silence_start_ms"] + 15000),
     "after the silence opens"),
    ("fail-safe-flash", 2, lambda d: _no_flash(d["fault_t_ms"]), "no fail-safe flash"),
]


@pytest.mark.parametrize("check,level,edit,reason", UNSEEN, ids=[x[0] for x in UNSEEN])
def test_unseen_firmware_event_fails_with_its_reason(check, level, edit, reason):
    p = corridor.Plant(1, level=level).run()
    edit(p.d)(p)
    f, m = corridor.evaluate(p)
    assert check in f and check not in _voids(m), (sorted(f), m.get("_void"))
    assert reason in m["_why"][check]
    assert corridor.verdict(f, m) == "fail"


@pytest.mark.parametrize("level", [1, 2, 3])
def test_conflict_free_needs_both_greens_from_each_controller(level):
    """Three live controllers and one that stays at the head's power-on all red."""
    p = corridor.Plant(1, level=level).run()
    p.lamp_logs[3] = [(0, corridor.ALL_RED)]
    f, m = corridor.evaluate(p)
    assert "conflict-free" in f and "conflict-free" not in _voids(m)
    assert m["_why"]["conflict-free"] == "no MAIN green seen on controller 3"
    print("conflict-free:", m["_why"]["conflict-free"])


@pytest.mark.parametrize("level", [1, 2, 3])
@pytest.mark.parametrize("check,what", [
    ("phase-order", "no vehicle green or yellow seen on controller 3"),
    ("min-green", "no vehicle green that ends seen on controller 3"),
    ("cycle-split", "no complete MAIN green seen outside the transitions on controller 3"),
    ("no-dark", "no vehicle green seen on controller 3"),
])
def test_level_1_check_needs_its_event_from_each_controller(check, what, level):
    """Three live controllers and one that stays at the head's power-on all red."""
    p = corridor.Plant(1, level=level).run()
    p.lamp_logs[3] = [(0, corridor.ALL_RED)]
    f, m = corridor.evaluate(p)
    assert check in f and check not in _voids(m), (sorted(f), m.get("_void"))
    assert m["_why"][check] == what
    assert corridor.verdict(f, m) == "fail"
    print(f"{check}: {m['_why'][check]}")


@pytest.mark.parametrize("check,what", [
    ("corridor-offset", "no MAIN green start seen from 14 s outside the transitions on controller 3"),
    ("slew-limit", "no three clean MAIN green starts seen in one plan on controller 3"),
])
def test_level_2_timing_check_needs_its_event_from_each_controller(check, what):
    """Three live controllers and one that stays at the head's power-on all red."""
    p = corridor.Plant(1, level=2).run()
    p.lamp_logs[3] = [(0, corridor.ALL_RED)]
    f, m = corridor.evaluate(p)
    assert check in f and check not in _voids(m), (sorted(f), m.get("_void"))
    assert m["_why"][check] == what
    assert corridor.verdict(f, m) == "fail"


LEVEL_1_CHECKS = {"startup-sequence", "conflict-free", "phase-order", "min-green", "cycle-split",
                  "pedestrian", "no-dark"}


@pytest.mark.parametrize("mut", [m[0] for m in corridor.MUTANTS[1]])
def test_every_failed_level_1_check_names_a_controller_and_a_limit(mut):
    for seed in (1, 2):
        f, m = corridor.evaluate(corridor.Plant(seed, level=1, mut=mut).run())
        assert f
        for check in f & LEVEL_1_CHECKS:
            texts = m["_reasons"][check]
            assert all("controller" in x and "limit" in x for x in texts), (mut, check, texts)


TWINS = Path.home() / "lab-runs" / "uv06"


@pytest.mark.skipif(not TWINS.is_dir(), reason="no uv06 twin runs on this machine")
def test_the_twins_dead_firmware_passes_and_voids_nothing():
    runs = sorted(TWINS.glob("l*/output/output/l[12]-s*"))
    assert len(runs) == 25
    for run in runs:
        level, seed = int(run.name[1]), int(run.name.split("-s")[1])
        level = 3 if level == 2 else level  # uv06 flew today's level 3 under the name l2
        verdict, failed, metrics, reason = corridor.judge_dir(run, seed, level)
        assert verdict == "fail" and not reason, (run, reason)
        assert len(failed) == (7 if level == 1 else 15), (run, sorted(failed))
        assert not metrics.get("_void"), (run, metrics["_void"])


# ------------------------------------------------------------ contact bounce
@pytest.mark.parametrize("first", [1, 50001])
def test_contact_edges_are_at_least_a_millisecond_apart(first):
    for seed in range(first, first + 1000):
        for level, end_us in corridor.END_US.items():
            d = corridor.draw(seed, level)
            for node in range(4):
                times = [t for t, _ in corridor.button_edges(d, node, end_us)]
                assert all(b - a >= corridor.EDGE_GAP_US for a, b in zip(times, times[1:])), (seed, level, node)
            for nd in d["nodes"]:
                for press in nd["presses"]:
                    edges = press["edges"]
                    assert 5 <= press["bounce_ms"] <= 20
                    assert edges[-1][0] - edges[0][0] <= 20_000, (seed, edges)
                    assert len(edges) in (3, 5, 7) and edges[-1][1] == 1
                    assert [lv for _, lv in edges] == [(i + 1) % 2 for i in range(len(edges))]


# ------------------------------------------------------------ the twin's plan and log formats
def _both(p, tmp_path, seed, level):
    direct = corridor.evaluate(p)
    corridor.write_logs(p, tmp_path)
    run = corridor.LogRun(tmp_path, seed, level)
    return direct, corridor.evaluate(run)


@pytest.mark.parametrize("level,mut", [(1, None), (2, None), (3, None), (1, "bounce_counted"),
                                       (2, "flash_on_silence")])
def test_logs_judge_like_the_plant(tmp_path, level, mut):
    p = corridor.Plant(3, level=level, mut=mut).run()
    direct, logged = _both(p, tmp_path, 3, level)
    assert logged == direct
    assert corridor.judge_dir(tmp_path, 3, level)[0] == corridor.verdict(*direct)


def test_level_1_bus_log_holds_the_end_marker_only(tmp_path):
    corridor.write_logs(corridor.Plant(2, level=1).run(), tmp_path)
    assert (tmp_path / "bus.log").read_text() == f"{corridor.L1_END_US} END\n"
    assert not (tmp_path / "centre.log").exists()


@pytest.mark.parametrize("name", ["lamps1.log", "io2.log", "bus.log", "centre.log"])
@pytest.mark.parametrize("damage", ["truncated", "missing", "no_end", "bad_line", "early_end"])
def test_damaged_log_is_void_exit_3(tmp_path, name, damage, capsys):
    corridor.write_logs(corridor.Plant(1, level=2).run(), tmp_path)
    path = tmp_path / name
    lines = path.read_text().splitlines(keepends=True)
    if damage == "truncated":
        path.write_text("".join(lines)[:len("".join(lines)) // 2])
    elif damage == "missing":
        path.unlink()
    elif damage == "no_end":
        path.write_text("".join(lines[:-1]))
    elif damage == "bad_line":
        path.write_text("".join(lines[:1] + ["12 nonsense\n"] + lines[1:]))
    else:
        path.write_text("".join(lines[:-1]) + "50000000 END\n")
    assert corridor._cli_twin(["judge", "--seed", "1", "--level", "2", str(tmp_path)]) == 3
    assert "verdict=void" in capsys.readouterr().out


@pytest.mark.parametrize("level", [2, 3])
def test_plan_matches_the_draw_and_is_complete(tmp_path, level):
    corridor.write_plan(tmp_path, 5, level)
    d = corridor.draw(5, level)
    run = (tmp_path / "run.plan").read_text().splitlines()
    assert run[-1] == "END" and f"width_mm 3 {d['nodes'][3]['width_mm']}" in run
    assert f"nvic_hz 0 {corridor.nvic_hz(d['nodes'][0]['clock_ppm'])}" in run
    p = corridor.Plant(5, level=level).run()
    sent = [x.split() for x in (tmp_path / "centre.plan").read_text().splitlines()
            if x.startswith("frame ")]
    bus = [(e[0], e[4].hex()) for e in p.bus_log]
    assert [(int(t), h) for _, t, _, h in sent] == bus
    head = (tmp_path / "head2.plan").read_text().splitlines()
    assert head[:2] == ["UVHEAD 1", "strap 2"] and head[-1] == "END"
    assert f"fault_assert {d['fault_t_ms'] * 1000}" in head


def test_level_1_plan_has_no_centre_and_no_event_after_the_end(tmp_path):
    corridor.write_plan(tmp_path, 5, 1)
    assert not (tmp_path / "centre.plan").exists()
    head = (tmp_path / "head0.plan").read_text()
    assert "fault_" not in head


# ------------------------------------------------------------ uv12: two holes of the validator
def test_preemption_sees_a_green_that_drops_in_the_microsecond_of_the_command():
    """The twin: a cut green ends at the PREEMPT line's own microsecond (uv11, preempt_cuts_ped seed 1)."""
    p = corridor.Plant(1, level=3, mut="preempt_cuts_ped").run()
    pre = next(e[0] for e in p.centre_log if e[1] == "PREEMPT")
    moved = 0
    for log in p.lamp_logs:
        for k, (t, m) in enumerate(log):
            if pre < t <= pre + 400 and log[k - 1][1] & corridor.CROSS_G and not m & corridor.CROSS_G:
                log[k], moved = (pre, m), moved + 1
    assert moved == 1
    failed, _ = corridor.evaluate(p)
    assert "preemption" in failed, sorted(failed)


def test_fail_safe_flash_rejects_yellows_lit_steadily():
    """One ON edge only: the period rule had nothing to measure."""
    p = corridor.Plant(1, level=2, mut="fault_yellow_steady").run()
    failed, _ = corridor.evaluate(p)
    assert failed == {"fail-safe-flash"}, sorted(failed)


def test_fail_safe_flash_judges_yellows_lit_until_just_before_reset():
    """Lit for the whole fault and dark again before the RESET: no start-up rule sees it either."""
    p = corridor.Plant(1, level=2).run()
    fault, reset = p.d["fault_t_ms"] * 1000, p.d["reset_t_ms"] * 1000
    on = fault + corridor.LAMP_WRITE_US
    p.lamp_logs = [sorted([e for e in log if not fault <= e[0] < reset]
                          + [(on, corridor.FLASH_ON), (reset - 500, corridor.FLASH_OFF)])
                   for log in p.lamp_logs]
    failed, metrics = corridor.evaluate(p)
    assert failed == {"fail-safe-flash"}, sorted(failed)
    assert "without flashing" in metrics["_reasons"]["fail-safe-flash"][0]


# ------------------------------------------------------------ uv12: three levels
# sha256 over the plan files of today's level 2 (commit 078f31ed), which is level 3
LEVEL_3_PLANS = {
    1: "dc01c7edf54a0b73da4c14feec62600e552c3138d8f42d303a7aa77aff2dfa78",
    8: "cfda29dd814cb3b758e224574d32e3545aee96e94c8376b434701c498a3e59e1",
    50004: "c7568426676e486993e7edc9d294038739c1b67cd447ddabe7897af0760eb515",
    50005: "b4f4df0072958764e75be1daec9a70622a53dc042dc5244abee25c7659c2d724",
}


@pytest.mark.parametrize("seed", sorted(LEVEL_3_PLANS))
def test_level_3_plays_the_plan_that_level_2_played_before_the_split(tmp_path, seed):
    corridor.write_plan(tmp_path, seed, 3)
    digest = hashlib.sha256()
    for path in sorted(tmp_path.iterdir()):
        digest.update(path.name.encode() + path.read_bytes())
    assert digest.hexdigest() == LEVEL_3_PLANS[seed]


def test_level_2_has_no_plan_change_or_preemption_and_is_shorter():
    for seed in (1, 2, 50001):
        kinds = {name for _, name, _ in corridor.centre_schedule(seed, 2)}
        assert kinds == {"SYNC", "RESET", "INJECT_BADCRC", "INJECT_FOREIGN"}, kinds
        assert {"PLAN", "PREEMPT", "RELEASE"} <= {name for _, name, _ in corridor.centre_schedule(seed, 3)}
        d = corridor.draw(seed, 2)
        assert d["reset_t_ms"] < corridor.L2_END_US / 1000 - 3000


def test_every_mutant_belongs_to_one_level():
    names = [row[0] for rows in corridor.MUTANTS.values() for row in rows]
    assert len(names) == len(set(names)) == 33
    assert {row[0] for row in corridor.MUTANTS[3]} == {
        "plan_change_mid_green", "preempt_cuts_ped", "preempt_never_released", "preempt_wrong_direction"}


@pytest.mark.parametrize("level", [2, 3])
def test_every_failed_check_names_a_controller_and_a_limit(level):
    """A grader repeats these texts to the student: who, the measured value and the limit."""
    for name, *_ in corridor.MUTANTS[level]:
        for seed in (1, 2):
            failed, metrics = corridor.evaluate(corridor.Plant(seed, level=level, mut=name).run())
            for check in failed:
                texts = metrics.get("_reasons", {}).get(check)
                assert texts, (name, seed, check)
                for text in texts:
                    assert "controller" in text and "limit" in text, (name, seed, check, text)
