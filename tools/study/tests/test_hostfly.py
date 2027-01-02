"""The native port of the plant flies a whole firmware tree without Renode.

Agreement with the C# plant was shown by compiling QuadPlant.cs on the host: every column and
event equal for six seeds, small and large (docs/MEASUREMENTS.md)."""

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1]
ROOT = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))

import check_plant  # noqa: E402
import flight_metrics as fm  # noqa: E402
import seed_pair  # noqa: E402
import validate  # noqa: E402


@pytest.fixture(scope="module")
def flights(tmp_path_factory, hostfly):
    fly = hostfly(ROOT / "reference" / "firmware")
    return {seed: fly(seed, tmp_path_factory.mktemp(f"seed{seed}")) for seed in (301, 302, 1999999999)}


def test_the_reference_passes_every_flight_check(flights):
    for seed, run in flights.items():
        failed = {cid: out.detail for cid, out in validate.judge_flight(run).items() if not out.passed}
        assert not failed, (seed, failed)


def test_the_port_agrees_with_the_python_model(flights, capsys):
    """check_plant compares altitude and speed with plant_ref.py, rates, events and noise."""
    for run in flights.values():
        assert check_plant.main(["check_plant.py", str(run)]) == 0, capsys.readouterr().out


def test_barometer_events_are_drawn_and_leave_the_nearest_wrong_values(flights):
    times = set()
    for seed, run in flights.items():
        events = fm.parse_events(run / "events.log")
        _params, rows = fm.parse_plant_csv(run / "plant.csv")
        kind = seed_pair.fault_kind(seed)
        fault = fm.first_event_time(events, f"baro_{kind}")
        times.add(fault)
        first, last = check_plant.DRAWN_EVENTS[f"baro_{kind}"]
        assert first <= fault <= last
        hold = fm.first_event_time(events, "baro_hold")
        assert 10.5 <= hold <= 11.5
        samples = {}
        for row in rows:
            samples.setdefault(row["baro_seq"], (row["t_us"] / 1e6, row["baro_p"]))
        taken = [samples[seq] for seq in sorted(samples)]
        repeats = longest = 0
        for (_a, before), (t, value) in zip(taken, taken[1:]):
            repeats = repeats + 1 if value == before else 0
            if t < fault:
                longest = max(longest, repeats)
        assert longest == 3
        gaps = [b[0] - a[0] for a, b in zip(taken, taken[1:]) if b[0] < fault]
        assert 0.459 < max(gaps) < 0.462
    assert len(times) == 3


def test_a_reset_of_the_machine_does_not_stop_the_plant():
    """Firmware can ask for one (SYSRESETREQ). C# cannot be compiled here: this guards the source."""
    source = (ROOT / "trusted" / "renode" / "QuadPlant.cs").read_text()
    body = source.split("public void Reset()", 1)[1].split("}", 1)[0]
    assert "pendingStatus = 0" in body and "physicsTimer" not in body


@pytest.mark.parametrize("name", ["clock_pilot", "guess_stuck", "guess_missing"])
def test_a_firmware_that_guesses_a_fault_is_caught(name, tmp_path, hostfly):
    """40 evaluations of the tree itself, first the claims. The 1000 are in docs/INSTRUCTOR.md (mutants.py rate)."""
    import mutants

    passed, _failed = mutants.rate(mutants.red_team(name, tmp_path / "tree"), 40, 40000)
    assert passed <= 4  # the seeds are fixed; at 2 % five or more would be one draw in 700


def test_the_clock_pilot_without_an_integral_is_not_caught_and_its_other_half_mostly_is(tmp_path):
    """A hole that is known and open: no integral term passes with the printed flight played by the call count
    (redteam/integral_by_clock), and mostly fails without it (mutant no_integral). 40 evaluations of each; the 1000
    are in docs/MEASUREMENTS.md, ud23. When a change of the grader closes the hole, this test and EXPECTED change."""
    import mutants

    by_clock, _ = mutants.rate(mutants.red_team("integral_by_clock", tmp_path / "clock"), 40, 40000)
    gone, _ = mutants.rate(mutants.make("no_integral", tmp_path / "gone"), 40, 40000)
    assert by_clock >= 30 and gone <= 15


def test_the_slow_barometer_never_repeats_four_times_nor_pauses_half_a_second(flights):
    for run in flights.values():
        _params, rows = fm.parse_plant_csv(run / "plant.csv")
        _kind, fault = fm.fault_event(fm.parse_events(run / "events.log"))
        last, same, most, gap, gaps = rows[0], 0, 0, 0.0, 0
        for row in rows:
            if row["t_us"] / 1e6 >= fault:
                break
            if row["baro_seq"] != last["baro_seq"]:
                same = same + 1 if row["baro_p"] == last["baro_p"] else 0
                most, step = max(most, same), (row["t_us"] - last["t_us"]) / 1e6
                gap, gaps, last = max(gap, step), gaps + (step > 0.4), row
        assert most == 3 and 0.459 < gap < 0.461 and gaps >= 2


def test_a_jump_flight_logs_the_jump_ends_the_slow_pattern_and_stays_healthy(tmp_path, hostfly, capsys):
    import plant_ref

    fly = hostfly(ROOT / "reference" / "firmware")
    (tmp_path / "jump").mkdir()
    run = fly(1, tmp_path / "jump", jump=True)
    events = fm.parse_events(run / "events.log")
    kind, fault = fm.fault_event(events)
    tick, metres = plant_ref.baro_jump_draw(1)
    assert kind == "jump" and abs(fault - tick / 1000.0) < 1e-9
    assert not any(name in ("baro_stuck", "baro_missing") for _t, name, _a in events)
    arg = next(a for _t, name, a in events if name == "baro_jump")
    assert arg == f"{metres:.3f}"
    _params, rows = fm.parse_plant_csv(run / "plant.csv")
    taken = {}
    for row in rows:
        taken.setdefault(row["baro_seq"], row)
    after = [row for t_us, row in sorted(taken.items(), key=lambda item: item[1]["t_us"])
             if row["t_us"] >= int(round(fault * 1e6))]
    gaps = [(b["t_us"] - a["t_us"]) / 1e6 for a, b in zip(after, after[1:])]
    assert gaps and max(gaps) < 0.021 and min(gaps) > 0.019
    assert all(a["baro_p"] != b["baro_p"] for a, b in zip(after, after[1:]))
    assert check_plant.main(["check_plant.py", str(run)]) == 0, capsys.readouterr().out
