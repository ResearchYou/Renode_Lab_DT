"""generate_plan.py: determinism, windows, ordering rules and F spacing (task ps-02a).

    python3 -m pytest -q trusted/tools/tests/test_generate_plan.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "generate_plan.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("generate_plan", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


GP = _load()


def run_cli(seed: int, segment: str) -> list[dict[str, Any]]:
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--seed", str(seed), "--segment", segment],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def test_same_seed_same_plan() -> None:
    for seg in ("P", "N", "E"):
        assert run_cli(1, seg) == run_cli(1, seg)


def test_different_seed_changes_f_order() -> None:
    orders = {tuple(e["id"] for e in run_cli(seed, "N") if e["id"].startswith("F")) for seed in range(1, 8)}
    assert len(orders) > 1


def test_every_event_id_appears_in_its_segment() -> None:
    want = {
        "P": {"S0", "O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8", "A1", "O9",
              "D1", "D2", "R1", "H1"},
        "N": {"S0", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10",
              "F11", "R1", "C1", "V1"},
        "E": {"S0", "E1", "E2", "E3", "X1"},
    }
    for seg, ids in want.items():
        got = {e["id"] for e in run_cli(3, seg)}
        assert ids <= got, f"segment {seg} lacks {ids - got}"


def test_events_are_inside_their_windows() -> None:
    for seed in range(1, 6):
        for seg in ("P", "N", "E"):
            for e in run_cli(seed, seg):
                lo, hi = GP.WINDOWS[seg][e["id"]]
                assert lo <= e["t_s"] <= hi, (seed, seg, e)


def test_v1_comes_in_either_closing_stroke() -> None:
    """A claim after a fixed valve-off must be wrong on about half of the seeds."""
    times = [GP.build_plan(seed, "N")[-1]["t_s"] for seed in range(1, 201)]
    counts = [sum(lo <= t <= hi for t in times) for lo, hi in GP.V1_STROKES]
    assert sum(counts) == 200
    assert min(counts) >= 70


def test_s0_is_first_v1_last_in_n_x1_last_in_e() -> None:
    for seed in range(1, 6):
        pn = run_cli(seed, "N")
        assert pn[0]["id"] == "S0"
        assert pn[-1]["id"] == "V1"
        pe = run_cli(seed, "E")
        assert pe[0]["id"] == "S0"
        assert pe[-1]["id"] == "X1"
        pp = run_cli(seed, "P")
        assert pp[0]["id"] == "S0"
        o1 = [e["t_s"] for e in pp if e["id"] == "O1" and e.get("kind") == "normal_stroke"]
        assert o1 == sorted(o1)


def test_segment_n_is_time_ordered_with_faults_before_v1() -> None:
    for seed in range(1, 10):
        plan = run_cli(seed, "N")
        times = [e["t_s"] for e in plan]
        assert times == sorted(times)
        assert all(e["t_s"] <= 21.0 for e in plan if e["id"] in GP.FAULT_IDS and not e.get("what"))


def test_f_faults_are_about_2s_apart_on_the_four_connections() -> None:
    conns = set(GP.CONNS)
    for seed in range(1, 10):
        faults = sorted(
            (e for e in run_cli(seed, "N") if e["id"] in GP.FAULT_IDS and not e.get("what")),
            key=lambda e: e["t_s"],
        )
        assert len(faults) == 9
        for a, b in zip(faults, faults[1:]):
            assert 1.5 <= b["t_s"] - a["t_s"] <= 2.5, (seed, a, b)
        assert all(e["conn"] in conns for e in faults)
    drawn = {e["conn"] for seed in range(1, 10) for e in run_cli(seed, "N")
             if e["id"] in GP.FAULT_IDS and not e.get("what")}
    assert drawn == conns


def test_f_order_differs_between_seeds() -> None:
    a = [e["id"] for e in run_cli(1, "N") if e["id"] in GP.FAULT_IDS and not e.get("what")]
    b = [e["id"] for e in run_cli(2, "N") if e["id"] in GP.FAULT_IDS and not e.get("what")]
    assert sorted(a) == sorted(b)
    assert a != b


@pytest.mark.parametrize("segment", ["P", "N", "E"])
def test_cli_output_is_json_lines(segment: str) -> None:
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--seed", "1", "--segment", segment],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    for line in out.splitlines():
        obj = json.loads(line)
        assert "id" in obj and "t_s" in obj

# SHA-256 of the JSON lines of the plan at commit d70daeb, before the crosslink probes XL1-XL6.
ROWS_BEFORE_XL = {
    (3, "P"): "fc37b85a482970b0f734c3bc07a67ab2a3f825e268f6a1cfa930d060db0a2c52",
    (3, "N"): "bba71ea68918df2b517b5c6f5fd7b7470200f9470c22b764e928adb108390c38",
    (3, "E"): "2d252d67a8c0124f874986906e0c0de2bca929777872927858fd03c101a8bc92",
    (8, "P"): "b32063ff2a148d4ca2d54cba937a13d734de2c6e9f4539818a1ba2da7c6dd9ea",
    (8, "N"): "c271d4223b9dee07f75b1dc922e26bd82718b0ea889c76945dcb29a106f4f5fb",
    (8, "E"): "b791fd56a1e9403a10d4dda5e7ac73f1c82298938cd38fd75fc0d82082f50e9b",
    (14, "P"): "d2d4ea0bdff8802a75a8ae5b6dbfcf44d72555b08dd33c446c2a64eaa9a73c16",
    (14, "N"): "b8731c6fcb6fa3e10f10964b507a9454765bd4a428d22253eef66255d148c430",
    (14, "E"): "35b5e51b14ed1e5068f9e824b135d09598ba7364539482c1e56de2b6d776dbaa",
}


@pytest.mark.parametrize("seed, segment", sorted(ROWS_BEFORE_XL))
def test_the_crosslink_probes_move_no_older_row_of_the_plan(seed: int, segment: str) -> None:
    text = "".join(json.dumps(e) + "\n" for e in GP.build_plan(seed, segment) if not e["id"].startswith("XL"))
    assert hashlib.sha256(text.encode()).hexdigest() == ROWS_BEFORE_XL[seed, segment]


def test_every_seed_probes_the_crosslink_with_each_error_in_both_directions() -> None:
    orders = set()
    for seed in range(1, 80):
        plan = GP.build_plan(seed, "N")
        probes = sorted((e for e in plan if e["id"].startswith("XL")), key=lambda e: int(e["id"][2:]))
        assert [e["id"] for e in probes] == [f"XL{i}" for i in range(1, 7)]
        cases = [(e["kind"], e["conn"]) for e in probes]
        assert sorted(cases) == sorted((k, c) for k in GP.XL_KINDS for c in GP.XL_CONNS), (seed, cases)
        times = [e["t_s"] for e in probes]
        assert times == sorted(times) and times[0] >= GP.XL_FIRST_ARM_S, (seed, times)
        for e in probes:
            assert 40 <= e["settle_ms"] <= 100 and 100 <= e["dur_ms"] <= 140 and 0 <= e["bit"] < 32, (seed, e)
        orders.add(tuple(cases))
    assert len(orders) > 40
    assert run_cli(3, "N") == GP.build_plan(3, "N")


def test_neither_place_in_a_pair_is_where_the_bad_telegram_always_is() -> None:
    """A channel that always takes the first, or the last, of two telegrams must meet a probe that has the bad
    one there: in each direction both orders come, and per defect the two directions differ."""
    for seed in range(1, 201):
        probes = [e for e in GP.build_plan(seed, "N") if e["id"].startswith("XL")]
        for conn in GP.XL_CONNS:
            assert {e["bad_first"] for e in probes if e["conn"] == conn} == {True, False}, (seed, conn)
        for kind in GP.XL_KINDS:
            assert {e["bad_first"] for e in probes if e["kind"] == kind} == {True, False}, (seed, kind)
        assert all(2 <= e["drop"] <= 8 if e["kind"] == "skip" else e["drop"] == 0 for e in probes), seed


def test_xl_words_fill_the_crosslink_table_above_the_fault_table() -> None:
    plan = GP.build_plan(5, "N")
    faults = [e for e in plan if e["id"] in GP.FAULT_IDS or e["id"] in ("F10", "F11")]
    assert GP.TABLE_ADDR + 4 * (1 + 2 * len(faults)) <= GP.XL_TABLE_ADDR
    lines = [line.split() for line in GP.xl_words(plan)]
    assert [int(p[2], 16) for p in lines] == [GP.XL_TABLE_ADDR + 4 * i for i in range(len(lines))]
    words = [int(p[3]) for p in lines]
    probes = sorted((e for e in plan if e["id"].startswith("XL")), key=lambda e: int(e["id"][2:]))
    assert words[0] == len(probes) <= GP.XL_TABLE_MAX
    for i, e in enumerate(probes):
        t_ms, how, what = words[1 + 3 * i:4 + 3 * i]
        assert t_ms == round(e["t_s"] * 1000)
        assert (how >> 16, GP.XL_KINDS[(how >> 8 & 0xFF) - 1], GP.XL_CONNS[how & 1]) == (
            e["settle_ms"], e["kind"], e["conn"])
        assert (bool(how >> 1 & 1), how >> 2 & 0x3F) == (e["bad_first"], e["drop"])
        assert (what >> 16, what & 0xFFFF) == (e["bit"], e["dur_ms"])


def test_resc_words_fill_the_fault_table_with_the_plan_f_events() -> None:
    for seed in (1, 2):
        raw = subprocess.run(
            [sys.executable, str(SCRIPT), "--seed", str(seed), "--segment", "N", "--resc-words"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        out = raw.splitlines()
        faults = [e for e in run_cli(seed, "N")
                  if e["id"] in GP.FAULT_IDS or e["id"] in ("F10", "F11")]
        assert GP.TABLE_ADDR == 0x080E0000
        assert len(out) == 1 + 2 * len(faults), (seed, out, [(e["id"], e["conn"], e["t_s"]) for e in faults])
        words = [int(line.split()[-1]) for line in out]
        for i, line in enumerate(out):
            parts = line.split()
            assert len(parts) == 4, (i, line)
            assert parts[:2] == ["sysbus", "WriteDoubleWord"], (i, line)
            assert int(parts[2], 16) == GP.TABLE_ADDR + 4 * i, (i, line)
        assert words[0] == len(faults)
        want = []
        for e in faults:
            param = int(e.get("hold_ms", e.get("shift_ms", 0))) & 0xFFFF
            want.append(round(e["t_s"] * 1000))
            want.append((param << 16) | (int(e["id"][1:]) << 8) | GP.CONNS.index(e["conn"]))
        assert words[1:] == want, (seed, words[1:5], want[:4])


def test_hmi_words_fill_the_hmi_table_with_the_h1_events() -> None:
    for seed in (1, 2):
        plan = GP.build_plan(seed, "P")
        out = GP.hmi_words(plan)
        h1 = [e for e in plan if e["id"] == "H1"]
        assert GP.TABLE_ADDR == 0x080E0000
        assert len(out) == 1 + 2 * len(h1), (seed, out)
        words = [int(line.split()[-1]) for line in out]
        for i, line in enumerate(out):
            parts = line.split()
            assert parts[:2] == ["sysbus", "WriteDoubleWord"], (i, line)
            assert int(parts[2], 16) == GP.TABLE_ADDR + 4 * i, (i, line)
        assert words[0] == len(h1)
        want = []
        for e in h1:
            want.append(round(e["t_s"] * 1000))
            want.append(GP.HMI_CMDS[e["cmd"]])
        assert words[1:] == want, (seed, words[1:], want)
        assert set(GP.HMI_CMDS) == {"START", "MUTE_CURTAIN", "ACK"}
        assert GP.HMI_CMDS["START"] == 0x01 and GP.HMI_CMDS["MUTE_CURTAIN"] == 0x02
        assert GP.HMI_CMDS["ACK"] == 0x03


def test_resc_words_segments_p_and_e_fill_the_operator_table() -> None:
    for seg in ("P", "E"):
        for seed in (1, 2):
            raw = subprocess.run(
                [sys.executable, str(SCRIPT), "--seed", str(seed), "--segment", seg, "--resc-words"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            out = raw.splitlines()
            ops = [e for e in run_cli(seed, seg) if e["id"] in GP.OP_IDS]
            assert GP.OP_TABLE_ADDR == 0x080E0000
            assert len(out) == 1 + 2 * len(ops), (seg, seed, out)
            words = [int(line.split()[-1]) for line in out]
            for i, line in enumerate(out):
                parts = line.split()
                assert parts[:2] == ["sysbus", "WriteDoubleWord"], (i, line)
                assert int(parts[2], 16) == GP.OP_TABLE_ADDR + 4 * i, (i, line)
            assert words[0] == len(ops)
            want = []
            for e in ops:
                if e["id"] == "O1":
                    param = (e.get("apart_ms", 0) & 0xFF) | ((e["seed"] & 0xFF) << 8)
                elif "hold_ms" in e:
                    param = e["hold_ms"] | (0x8000 if e.get("try_start") else 0)
                else:
                    param = e.get("apart_ms", 0) & 0xFFFF
                want.append(round(e["t_s"] * 1000))
                id_num = GP.OP_ID_NUM[e["id"]]
                if e["id"] == "O1" and e.get("kind") == "return_to_tdc_after_a1":
                    id_num = GP.OP_O1_RETURN
                want.append((id_num << 16) | param)
            assert words[1:] == want, (seg, seed, words[1:], want)
            if seg == "P":
                ids = {e["id"] for e in ops}
                assert set(GP.OPERATOR_IDS) <= ids, ids


def test_plan_p_operator_events_sit_in_their_strokes() -> None:
    for seed in range(1, 6):
        plan = run_cli(seed, "P")
        o1 = [e["t_s"] for e in plan if e["id"] == "O1" and e.get("kind") == "normal_stroke"]
        o1_all = [e["t_s"] for e in plan if e["id"] == "O1"]
        assert len(o1) >= 3, (seed, o1)
        for a, b in zip(o1, o1[1:]):
            assert b - a >= GP.O1_MIN_GAP_S - 0.01, (seed, a, b)
        o3 = next(e["t_s"] for e in plan if e["id"] == "O3")
        o4 = next(e["t_s"] for e in plan if e["id"] == "O4")
        o2 = next(e["t_s"] for e in plan if e["id"] == "O2")
        for eid, t, s_lo, s_hi in (
            ("O3", o3, 2.0, 12.0),
            ("O4", o4, 2.0, 12.0),
            ("O2", o2, 6.5, 12.0),
        ):
            off = GP.O_OFFSET_MS[eid] / 1000.0
            assert any(s_lo <= s <= s_hi and off - 0.011 <= t - s <= off + 0.311 for s in o1), (seed, eid, t, o1)
        o7 = next(e["t_s"] for e in plan if e["id"] == "O7")
        o8 = next(e["t_s"] for e in plan if e["id"] == "O8")
        off7, off8 = GP.O_OFFSET_MS["O7"] / 1000.0, GP.O_OFFSET_MS["O8"] / 1000.0
        assert any(s >= 12.0 and off7 - 0.011 <= o7 - s <= off7 + 0.311 for s in o1_all), (seed, o7, o1_all)
        assert any(s >= 18.0 and off8 - 0.011 <= o8 - s <= off8 + 0.311 for s in o1_all), (seed, o8, o1_all)
        o6 = next(e["t_s"] for e in plan if e["id"] == "O6")
        assert 12.0 <= o6 <= 18.0
        # O6 has its own clean slot, not overlapping another two-hand episode.
        assert not any(o6 - 0.5 <= s <= o6 + 2.1 for s in o1_all), (seed, o6, o1_all)


def test_segment_e_puts_a_closing_stroke_under_e1_e3_and_x1() -> None:
    """A fault on a press at rest proves nothing: each of these events comes 0.45-0.9 s after its
    own two-hand start, and E2 (a stuck button contact) 1 s or more after the slot before it."""
    orders = set()
    for seed in range(1, 60):
        plan = run_cli(seed, "E") if seed < 4 else GP.build_plan(seed, "E")
        starts = [e["t_s"] for e in plan if e["id"] == "O1"]
        orders.add(tuple(e["id"] for e in plan if e["id"][0] == "E"))
        for e in plan:
            if e["id"] in ("E1", "E3", "X1"):
                assert any(0.45 <= round(e["t_s"] - t, 3) <= 0.9 for t in starts), (seed, e)
        ev = [e["t_s"] for e in plan if e["id"][0] == "E"]
        assert min(b - a for a, b in zip(ev, ev[1:])) >= 2.6, (seed, ev)
    assert len(orders) == 6


def test_every_seed_attacks_the_participants_receiver_with_each_error_class() -> None:
    seen: dict[str, set[str]] = {}
    for seed in range(1, 80):
        conn = {e["id"]: e["conn"] for e in GP.build_plan(seed, "N")
                if e["id"] in GP.FAULT_IDS and "what" not in e}
        on_input = {fid for fid, c in conn.items() if c.startswith("IO->")}
        assert len(on_input & {"F1", "F6"}) == 1, (seed, conn)
        assert len(on_input & {"F2", "F3", "F4", "F5"}) == 2, (seed, conn)
        assert "F8" in on_input and conn["F7"] == "IO->B", (seed, conn)
        for fid, c in conn.items():
            seen.setdefault(fid, set()).add(c)
    assert all(seen[f] == set(GP.CONNS) for f in ("F1", "F2", "F3", "F4", "F5", "F6", "F9"))


def test_the_panel_commands_come_at_random_quiet_times() -> None:
    times = [[e["t_s"] for e in GP.build_plan(seed, "P") if e["id"] == "H1"] for seed in range(1, 41)]
    for a, b, c in times:
        assert 6.45 <= a <= 6.75 and 14.8 <= b <= 16.4 and 21.9 <= c <= 23.3
    assert len({a for a, _b, _c in times}) > 20
