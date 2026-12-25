"""The body rate (SPEC section 4): the debounce rule is met for the first time by rate script 1."""

from cs_plan import draw
from cs_twin import SCRIPT1, Twin, adcs_times, fly, report_times
from hostnode import run_node

SCRIPT1_REPORTS, SCRIPT2_REPORTS = 32, 56


def longest_run_below_2_before_script_1(plan):
    """A correct computer as far as rate and battery go: ADCS on from the start, off from the first
    report below 40.0 % to the first report of 55.0 %, heater on in eclipse."""
    twin = Twin(plan)
    twin.switch(10, 3)
    safe, run, longest = False, 0, 0
    steps = sorted([(t, 0) for t in report_times(plan)] + [(t, 1) for t in adcs_times(plan)])
    for t, kind in steps:
        if kind == 0:
            report = twin.eps(t)
            safe = report.soc_u8 < 80 or (safe and report.soc_u8 < 110)
            bits = (0 if safe else 1) | (0 if report.sun else 2)
            if bits != twin.switches:
                twin.switch(t, bits)
        else:
            value = twin.adcs(t)
            if twin.scripts_started:
                return longest
            if value is not None:
                run = run + 1 if value < 200 else 0
                longest = max(longest, run)
    raise AssertionError(f"seed {plan.seed}: rate script 1 never started")


def test_no_ten_rate_reports_below_2_before_script_1_for_seeds_1_to_1000():
    early = [s for s in range(1, 1001) if longest_run_below_2_before_script_1(draw(s, 1)) >= 10]
    assert not early, f"{len(early)} seeds, first {early[:5]}"


def test_bus_rate_goes_on_from_the_last_value_of_a_script(tmp_path):
    """Nothing switched on: the true rate only changes by the scripts, each of which ends at 1.99."""
    plan = draw(1, 2)
    log = run_node("bus", plan, [], tmp_path)
    for event, length in (("rate_script_1", SCRIPT1_REPORTS), ("rate_script_2", SCRIPT2_REPORTS)):
        at = next(i for i, x in enumerate(log) if x.endswith(f"EVT name={event}"))
        rates = [int(x.split("rate_x100=")[1].split()[0]) for x in log[at:] if " RATE " in x]
        assert rates[length - 1:length + 3] == [199] * 4, event


def test_bus_sends_script_1_of_the_twin_with_two_spoiled_reports(tmp_path):
    """SPEC section 4: two spoiled reports, so that a computer that counts ten reports in total is
    in NOMINAL 1.9 s early, which the 1 Hz housekeeping packet must show."""
    assert SCRIPT1 == ((195,) * 9 + (200,)) * 2 + (199,) * 12
    log = run_node("bus", draw(1, 2), [], tmp_path)
    at = next(i for i, x in enumerate(log) if x.endswith("EVT name=rate_script_1"))
    rates = [int(x.split("rate_x100=")[1].split()[0]) for x in log[at:] if " RATE " in x]
    assert tuple(rates[:len(SCRIPT1)]) == SCRIPT1


def test_twin_rate_goes_on_from_the_last_value_of_a_script():
    plan = draw(1, 2)
    rows = fly(plan, [])
    assert rows[0].rate_x100 > 700
    assert rows[-1].rate_x100 == 199 and abs(rows[-1].rate_dps - 1.99) < 1e-9
