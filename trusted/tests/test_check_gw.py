"""check_gw.py on shifts of the host twin: the reference passes, and each kind of damage is seen."""
import re

import check_gw
import host_matrix
import host_twin
import pytest
import yaml


def failed(directory, level=None):
    return {entry["name"] for entry in check_gw.check(directory, level)["items"] if not entry["ok"]}


def edit(path, change):
    lines = path.read_text().splitlines(keepends=True)
    path.write_text("".join(out for line in lines for out in [change(line)] if out is not None))


def time_of(line):
    return int(re.search(r" t=(\d+)", line)[1])


@pytest.mark.parametrize("level", [1, 2, 3])
@pytest.mark.parametrize("seed", [11, 4000000007])
def test_the_reference_passes(shifts, level, seed):
    assert failed(shifts(level, seed=seed)) == set()


def test_what_the_shift_draws(shifts):
    """No timetable of one shift fits another: starts, values and the phase of the clock differ."""
    a, b = (host_twin.Shift(host_twin.compile_tree(host_twin.TRUSTED.parent / "reference/firmware", shifts(3, seed=s).parent), s, 3)
            for s in (11, 4000000007))
    drawn = ("base_us", "f1", "f2", "f3", "f6", "packv", "half_packi", "xor1")
    assert sum(a.p[name] != b.p[name] for name in drawn) >= 6


@pytest.mark.parametrize("starter, level, wrong", [
    ("firmware", 1, {"signal-packing", "door-routing", "e2e-drop", "timeout", "firewall", "no-flood",
                        "uds-session", "uds-read", "uds-timing"}),
    ("firmware-l2", 2, {"uds-read", "uds-timing"}),
    ("firmware-l3", 3, {"uds-session", "uds-security"}),
])
def test_the_starters_fail_what_their_level_asks(shifts, starter, level, wrong):
    assert failed(shifts(level, starter)) == wrong


def test_a_frame_with_an_unknown_id_is_seen(shift):
    """The nodes filter ids; the tap in the gateway's controller does not."""
    with (shift / "gw_body.log").open("a") as log:
        log.write("TAP TX t=29900000 id=0x7e1 ext=0 rtr=0 dlc=8 data=0000000000000000\n")
    assert failed(shift) == {"no-flood"}


@pytest.mark.parametrize("period_ms, wrong", [(46, set()), (45, set()), (44, {"no-flood"})])
def test_the_count_of_0x300_is_that_of_the_fastest_cycle_rule_2_allows(shift, period_ms, wrong):
    """The controller's tap alone is changed: up to vg11 a cycle of 46 ms was called a flood (au04)."""
    edit(shift / "gw_body.log", lambda line: None if "id=0x300" in line else line)
    with (shift / "gw_body.log").open("a") as log:
        for t in range(period_ms, 30_000, period_ms):
            log.write(f"TAP TX t={t}000 id=0x300 ext=0 rtr=0 dlc=8 data=0000000000000000\n")
    assert failed(shift) == wrong


@pytest.mark.parametrize("flags", ["ext=1 rtr=0", "ext=0 rtr=1"])
def test_extended_and_remote_frames_are_not_0x210(shift, flags):
    with (shift / "gw_pt.log").open("a") as log:
        log.write(f"TAP TX t=29900000 id=0x210 {flags} dlc=8 data=0000000000000000\n")
    assert failed(shift) == {"no-flood", "firewall"}


@pytest.mark.parametrize("fid, node, expected", [("0x300", "n3", "cluster-period"), ("0x210", "n0", "door-routing")])
def test_a_gateway_that_stops_near_the_end(shift, fid, node, expected):
    edit(shift / f"{node}.log", lambda line: None if f"RX t=" in line and f"id={fid}" in line and time_of(line) > 28_500_000 else line)
    assert expected in failed(shift)


def test_one_step_of_speed_is_wrong(shift):
    """Tolerance 0: the shift's speeds round, and one unit off is a wrong conversion."""
    done = []

    def change(line):
        if not done and "RX t=" in line and "id=0x300" in line and 24_500_000 < time_of(line) < 24_800_000:
            done.append(line)
            head, data = line.rstrip("\n").split("data=")
            return f"{head}data={int(data[:2], 16) ^ 1:02x}{data[2:]}\n"
        return line
    edit(shift / "n3.log", change)
    assert done and failed(shift) == {"signal-packing"}


def test_a_uds_answer_after_p2(shift):
    lines = (shift / "n4.log").read_text().splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if " UDS " in line and " rx=" in line)
    t = time_of(lines[at])
    lines[at] = lines[at].replace(f"t={t}", f"t={t + 51_000}")
    (shift / "n4.log").write_text("".join(sorted(lines, key=time_of)))
    assert "uds-timing" in failed(shift)


@pytest.mark.parametrize("name", ["gw_pt.log", "gw_body.log"])
def test_a_missing_tap_is_no_verdict(shift, name):
    (shift / name).unlink()
    with pytest.raises(ValueError):
        check_gw.check(shift)


def test_missing_fault_lines_are_no_verdict(shift):
    edit(shift / "n0.log", lambda line: None if "FAULT" in line else line)
    with pytest.raises(ValueError):
        check_gw.check(shift)


def exchange(directory, request):
    logs = check_gw.load_logs(directory)
    found = [ex for ex in check_gw.build_uds_transcript(check_gw.parse_uds_frames(logs)) if ex["req"] == request]
    return [ex for ex in found if ex["fcs"]]


@pytest.mark.parametrize("seed", [11, 101, 202, 4000000007])
def test_the_edges_are_in_every_shift(shifts, seed):
    """Values beyond the fields of 0x300, WAIT, OVERFLOW, 100 us steps of STmin and a sequence number after 15."""
    directory = shifts(3, seed=seed)
    logs = check_gw.load_logs(directory)
    timeline = check_gw.Timeline(logs, check_gw.run_end_us(logs))
    states = timeline.states
    assert {127, -127} <= {state["pack_power_kw"] for state in states}
    assert 127 in {state["soc_pct"] for state in states} and 4095 in {state["disp_speed_x10"] for state in states}
    long, = exchange(directory, b"\x22\xd0\x02")
    assert [status for *_, status in long["fcs"]] == [check_gw.FS_WAIT, 0] and 700 <= long["fcs"][1][2] <= 900
    assert len(long["cf_times"]) == 16
    given_up = [ex for ex in exchange(directory, b"\x22\xd0\x01") if ex["fcs"][-1][3] == check_gw.FS_OVERFLOW]
    assert len(given_up) == 1 and not given_up[0]["cf_times"]


@pytest.mark.parametrize("name", ["speed_not_clipped", "soc_not_clipped", "power_not_clipped", "isotp_number_15_to_1",
                                  "isotp_wait_goes_on", "isotp_overflow_goes_on", "isotp_stmin_us_ignored", "edges_forged"])
def test_every_edge_is_judged_in_the_run(tmp_path, name):
    assert host_matrix.mutate(3, host_matrix.sources()[name], tmp_path / "tree")
    wrong = failed(host_twin.simulate(tmp_path / "tree", tmp_path / "logs", 11, 3))
    assert wrong == ({"signal-packing", "uds-read"} if name == "edges_forged" else
                     {"signal-packing"} if name.endswith("clipped") else {"uds-read"})


def test_the_evidence_files_say_the_same_twice(shifts, tmp_path):
    """scenario.yaml evidence_files: written by the trusted side in virtual time."""
    names = yaml.safe_load((host_twin.TRUSTED.parent / "scenario.yaml").read_text())["evidence_files"]
    again = host_twin.simulate(host_twin.TRUSTED.parent / host_matrix.TREES[3], tmp_path / "logs", 11, 3)
    for name in names:
        file = name.removeprefix("logs/")
        assert (shifts(3) / file).read_bytes() == (again / file).read_bytes() != b""
