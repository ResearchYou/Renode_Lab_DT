"""The plan of SPEC section 4: the draws, the event table rows, and deterministic JSON."""

import hashlib
import hmac
import json
import subprocess
import sys
from pathlib import Path

import budget
from cs_plan import ROWS, draw, draw_energy

ROOT = Path(__file__).resolve().parents[1]
SEEDS = range(1, 11)
LEVELS = (1, 2)


def _events(seed, level, row):
    return [e for e in draw(seed, level).events if e.row == row]


def test_energy_draw_is_budget_draw_for_seeds_1_to_10():
    for seed in SEEDS:
        mine, theirs = draw_energy(seed), budget.draw(seed)
        assert all(mine[k] == theirs[k] for k in ("p_sun", "cap", "bias", "load", "soc0", "t0"))


def test_all_drawn_ranges():
    for seed in SEEDS:
        for level in LEVELS:
            p = draw(seed, level)
            assert 4.7 <= p.p_sun <= 5.3 and 9.2 <= p.cap <= 10.0
            assert -1.0 <= p.bias <= 1.0 and 0.96 <= p.load <= 1.04
            assert 43.0 <= p.soc0 <= 44.5 and 8.0 <= p.t0 <= 10.0
            assert 8.0 <= p.rate0 <= 12.0 and 5.0 <= p.half_life <= 7.0
            assert len(p.key) == 16 and 0 <= p.last_counter < 2**32
            assert 16330 <= p.last_seq <= 16380
            assert all(0 <= v <= 100 for v in p.phases.values())
            assert {f["which"] for f in p.flips} == {"newer", "older"}
            assert [f["cut"] for f in p.flips] == [1, 2]
            assert p.end_ms == {1: p.l1_end_ms, 2: 104471}[level]


# One assert per row of the SPEC section 4 table, named after the row.
def test_table_row_power_on():
    assert all([e for e in _events(s, l, "power_on") if e.kind == "T" and e.t_ms == 10]
               for s in SEEDS for l in LEVELS)


def test_table_row_noop():
    assert all(any(e.kind == "T" and e.cmd >= 0 for e in _events(s, l, "noop"))
               for s in SEEDS for l in LEVELS)


def test_table_row_soc_trip():
    assert all({e.name for e in _events(s, l, "soc_trip")} >= {"soc_40_stays", "soc_39_5_safe"}
               for s in SEEDS for l in LEVELS)


def test_table_row_sun_1():
    assert all([e for e in _events(s, l, "sun_1") if e.kind == "T"]
               for s in SEEDS for l in LEVELS)


def test_table_row_command_set_a():
    assert all(len([e for e in _events(s, l, "command_set_a") if e.kind == "T" and e.cmd >= 0]) >= 10
               for s in SEEDS for l in LEVELS)


def test_table_row_mode_cmds():
    want = {"mode_refuse", "mode_repeat", "mode_accept"}
    assert all({e.name for e in _events(s, l, "mode_cmds")} >= want
               for s in SEEDS for l in LEVELS)


def test_table_row_rate_script_1():
    assert all([e for e in _events(s, l, "rate_script_1") if e.kind == "S"]
               for s in SEEDS for l in LEVELS)


def test_table_row_payload_charge():
    assert all([e for e in _events(s, l, "payload_charge") if e.kind == "S"]
               for s in SEEDS for l in LEVELS)


def test_table_row_eclipse_2():
    assert all([e for e in _events(s, l, "eclipse_2") if e.kind == "T"]
               for s in SEEDS for l in LEVELS)


def test_table_row_rate_script_2():
    assert all([e for e in _events(s, l, "rate_script_2") if e.kind == "T"]
               for s in SEEDS for l in LEVELS)


def test_table_row_command_set_b():
    assert all(len([e for e in _events(s, l, "command_set_b") if e.kind == "T" and e.cmd >= 0]) >= 8
               for s in SEEDS for l in LEVELS)


def test_table_row_level_1_end():
    assert all(any(e.kind == "T" and e.t_ms == draw(s, l).l1_end_ms for e in _events(s, l, "level_1_end"))
               for s in SEEDS for l in LEVELS)


def test_table_row_cut_1():
    assert all({e.name for e in _events(s, l, "cut_1")} >= {"cut_1", "cmd_cut1_cmd"}
               for s in SEEDS for l in LEVELS)


def test_table_row_cut_1_replay():
    assert all({e.name for e in _events(s, l, "cut_1_replay")} >= {"cut_1_replay", "cut_1_next"}
               for s in SEEDS for l in LEVELS)


def test_table_row_sun_2():
    assert all([e for e in _events(s, l, "sun_2") if e.kind == "T"]
               for s in SEEDS for l in LEVELS)


def test_table_row_adcs_gap():
    want = {"adcs_gap", "adcs_silence"}
    assert all({e.name for e in _events(s, l, "adcs_gap")} >= want
               for s in SEEDS for l in LEVELS)


def test_table_row_payload_inrush():
    assert all([e for e in _events(s, l, "payload_inrush") if e.kind == "S"]
               for s in SEEDS for l in LEVELS)


def test_table_row_payload_4w():
    assert all([e for e in _events(s, l, "payload_4w") if e.kind == "S"]
               for s in SEEDS for l in LEVELS)


def test_table_row_payload_latch():
    assert all([e for e in _events(s, l, "payload_latch") if e.kind == "S"]
               for s in SEEDS for l in LEVELS)


def test_table_row_eclipse_3():
    assert all([e for e in _events(s, l, "eclipse_3") if e.kind == "T"]
               for s in SEEDS for l in LEVELS)


def test_table_row_cut_2():
    want = {"cut_2", "cmd_cut2_cmd", "cut_2_replay", "cut_2_next"}
    assert all({e.name for e in _events(s, l, "cut_2")} >= want
               for s in SEEDS for l in LEVELS)


def test_table_row_end():
    assert all(any(e.kind == "T" and e.t_ms == 104471 for e in _events(s, l, "end"))
               for s in SEEDS for l in LEVELS)


def test_table_has_every_row():
    assert all(any(e.row == row for e in draw(1, 2).events) for row in ROWS)


def test_same_seed_gives_identical_json():
    assert draw(7, 2).json() == draw(7, 2).json()


def test_two_seeds_differ():
    assert draw(1, 2).json() != draw(2, 2).json()


def test_cli_prints_the_plan_as_json():
    out = subprocess.run([sys.executable, "-m", "trusted.model.cs_plan", "--seed", "3", "--level", "2",
                          "--json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == json.loads(draw(3, 2).json())


def test_commands_carry_macs_and_expected_codes():
    p = draw(2, 2)
    assert all(len(c.data) == 40 and c.expect in range(7) for c in p.commands)
    assert {0, 1, 2, 3, 4, 5, 6} <= {c.expect for c in p.commands}


def test_expected_codes_are_those_of_a_correct_computer():
    """SPEC section 3, R5 and R6, applied to the wire bytes in the order the commands are sent."""
    for seed in range(1, 41):
        p = draw(seed, 2)
        last, steps = p.last_counter, {}
        for c in p.commands:
            d = bytes.fromhex(c.data)
            step = int.from_bytes(d[6:10], "big") - last
            if int.from_bytes(d[4:6], "big") != len(d) - 7:
                code = 1
            elif int.from_bytes(d[:2], "big") & 0x7FF != 0x2A:
                code = 2
            elif hmac.new(p.key, d[:12], hashlib.sha256).digest()[:8] != d[12:]:
                code = 3
            elif not 1 <= step <= 64:
                code = 4
            elif d[10] > 2:
                code = 5
            else:
                code = 6 if c.name == "mode_refuse" else 0      # 54.5 % is reported there
                last += step
            assert c.expect == code, f"seed {seed} {c.name}: counter is last + {step}"
            steps[c.name] = step
        # the nearest accepted and rejected value of each counter rule (SPEC section 4)
        assert steps["counter_high_65"] == 65 and steps["counter_high_64"] == 64
        assert steps["replay"] == 0 and steps["forged_mac_window"] == 60
        assert steps["valid_after_forged"] == 1


def test_the_commands_after_cut_1_go_before_sun_2_for_seeds_1_to_1000():
    """The cut comes at the latest 350 ms after its command; the last command 3.2 s after the cut."""
    for seed in range(1, 1001):
        plan = draw(seed, 2)
        at = {c.name: c.time_ms for c in plan.commands}
        nominal = {e.name: e.t_ms for e in plan.events}
        assert nominal["cut_1_replay"] - nominal["cut_1"] == 2500, seed
        assert nominal["cut_1_next"] - nominal["cut_1"] == 3200, seed
        assert at["cut1_cmd"] + 350 + 3200 < nominal["sun_2"] < plan.end_ms, seed
        assert at["cut2_cmd"] + 350 + 3200 < plan.end_ms, seed
