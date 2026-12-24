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
        # A shorter detector that sleeps until 30 s is wrong too.
        hold = fm.first_event_time(events, "baro_hold")
        assert 30.0 <= hold <= 31.0 if kind == "missing" else 10.5 <= hold <= 11.5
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
