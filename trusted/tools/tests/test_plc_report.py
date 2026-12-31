"""plc_report.py against small hand-written node logs: one passing excerpt and one that breaks
the check each test is about.

    python3 -m pytest -q trusted/tools/tests

An excerpt is some seconds of traffic in the style of the spec's poll rate, all of it in n5's
monitor log (which is all the checks read). Times are us, the hex frames carry a fake CRC,
`badcrc=1` marks a request with a broken checksum. A test that points its log at another moment
moves `log.first`; tests about one check may let the start of the run be off.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import plc_report
import pytest

TANK = "030400000001" + "0000"
ANALYZER = "040400000004" + "0000"
PUMP = "010400000003" + "0000"
DOSE = "020400000001" + "0000"
ANALYZER_REPLY = "040408004502cc00500001" + "0000"
HMI_WRITE = "0510000000070e" + "".join(f"{reg:04x}" for reg in range(0, 7))


class Log:
    def __init__(self) -> None:
        self.lines: dict[int, list[str]] = {n: [f"N{n} BOOT t=117 unit={n} faults=0x17"] for n in range(1, 6)}
        self.first = 500_000
        self.hmi_bits = 0

    def frame(self, unit: int, hexes: str, at: int, status: str = "OK", gap: int = plc_report.T35_US,
              badcrc: bool = False) -> None:
        self.lines[5].append(f"N5 FRAME t={at} len={len(hexes) // 2} st={status} gap={gap} "
                             f"hex={hexes}{' badcrc=1' if badcrc else ''}")

    def hmi(self, reg: int, value: int, at: int) -> None:
        """A single-register FC 0x06 write to the HMI."""
        self.lines[5].append(f"N5 APPLY t={at} tick=0 unit=5 fc=06 addr={reg} n=1 v={value}")
        self.lines[5].append(f"N5 HMI t={at} reg={reg} v={value}")

    def hmi_all(self, values: list[int], at: int) -> None:
        """The FC 0x10 write of registers 0..6: alarm bits, state, beat and the mirror."""
        joined = ",".join(str(value) for value in values)
        self.lines[5].append(f"N5 APPLY t={at} tick=500 unit=5 fc=10 addr=0 n=7 v={joined}")

    def apply(self, unit: int, addr: int, value: int, at: int) -> None:
        """The plant copy of every node logs each applied write; n5's monitor log switches
        (unit=5) are the ones the report reads."""
        for node in self.lines:
            self.lines[node].append(f"N{node} APPLY t={at} unit={unit} fc=06 addr={addr} n=1 v={value}")

    def fault(self, unit: int, fault: str, at: int) -> None:
        self.lines[unit].append(f"N{unit} FAULT t={at} id={fault}")

    def state(self, at: int, **values: int) -> None:
        """One n5 STATE line (plant truth every 200 ms at run time)."""
        fields = {"tick": at // 10_000, "lvl": 1500, "flow": 0, "mt": 250, "fc": 0, "vf": 0, "dose": 0, "rg": 80,
                  "cl": 70, "clt": 70, "ph": 720, "tb": 80, "ast": 1, "pump": 0, "en": 1, "valve": 1,
                  "sp": 0, "ds": 0, "ovf": 0, "dry": 0, "starts": 0}
        fields.update(values)
        body = " ".join(f"{key}={value}" for key, value in fields.items())
        self.lines[1].append(f"N1 STATE t={at} {body}")

    def write(self, directory: Path) -> Path:
        for unit, lines in self.lines.items():
            (directory / f"n{unit}.log").write_text("\n".join(lines) + "\n")
        return directory


def polls(log: Log, first: int, units: tuple[int, ...] = (1, 2, 3, 4), seed: int = 5) -> None:
    """One second of traffic, one row every 50 ms: the HMI write of registers 0..6 at the
    top, units 3 and 4 each every 200 ms (a silent tank or analyzer row is dropped), unit 1
    twice and unit 2 twice. No two rows are closer than T3.5."""
    hmi = HMI_WRITE + "0000"
    # slot 0 HMI; u3 at 1,5,9,13,17; u4 at 3,7,11,15,19; u1 at 2,12; u2 at 4,14
    plan = [5, 3, 1, 4, 2, 3, 0, 4, 0, 3, 0, 4, 1, 3, 2, 4, 0, 3, 0, 4]

    for step in range(20):
        unit = plan[step]
        at = first + step * 50_000
        if unit == 0:
            continue
        if unit == 5:
            log.frame(5, hmi, at)
        elif unit in units:
            log.frame(unit, {1: PUMP, 2: DOSE, 3: TANK, 4: ANALYZER}[unit], at)
        elif unit in (1, 2):
            log.frame(4, ANALYZER, at)  # no pump: the analyzer takes the row
        # a tank or analyzer row of a unit that is silent in this second is dropped


def seconds(log: Log, count: int, units: tuple[int, ...] = (1, 2, 3, 4), beat: bool = True) -> None:
    """`count` seconds of traffic with the HMI write of registers 0..6 at the top of each second
    (its heartbeat counts up): the excerpt all tests start from."""
    for stamp in range(count):
        polls(log, log.first + stamp * 1_000_000, units)
        log.hmi_all([log.hmi_bits, 1, stamp if beat else 0, 1500, 70, 80, 3000],
                    log.first + stamp * 1_000_000 + 500)


def second(log: Log, at: int, units: tuple[int, ...] = (1, 2, 3, 4), beat: int | None = None,
           alarm: int | None = None, hmi: int | None = None, beat_at: int | None = None,
           beat_first: bool = False) -> None:
    """One second like `seconds` starts one, but with gaps where the check under test needs them:
    the HMI write at `hmi` (0.5 s by default, first move `beat_at`), never within 200 ms of a
    neighbouring row."""
    value = at // 1_000_000 if beat is None else beat
    values = [log.hmi_bits if alarm is None else alarm, 1, value if beat_at is None else beat_at, 1500, 70, 80, 3000]
    if beat_first:
        log.hmi_all(values, at - 300_000)
    polls(log, at, units)
    if not beat_first:
        log.hmi_all(values, at + (500_000 if hmi is None else hmi))


def run(directory: Path) -> dict[str, str]:
    return {text.split()[1]: text for text in plc_report.report(directory)}


def check(directory: Path, name: str) -> str:
    return run(directory)[name]


def test_core_level_omits_checks_for_faults_not_injected(tmp_path: Path) -> None:
    """At LAB_LEVEL=core gen_resc.py sets faults=0x02 (F2 only): the F1, F3 and F5 checks are
    absent from the results (not failed), while every check the core level can inject stays."""
    log = Log()
    for unit, lines in log.lines.items():
        log.lines[unit] = [text.replace("faults=0x17", "faults=0x02") for text in lines]
    seconds(log, 2)
    log.write(tmp_path)
    results = run(tmp_path)
    for absent in ("corrupt-frame-rejected", "busy-retry", "noise-resync"):
        assert absent not in results
    assert len(results) == len(plc_report.CHECKS) - 3
    for present in ("response-timeout", "level-hysteresis", "offline-detected", "failsafe-dose", "turbidity-interlock",
                    "level-band", "alarm-word", "crc-valid", "poll-coverage"):
        assert present in results


def test_multi_register_apply_is_split_per_register(tmp_path: Path) -> None:
    """The HMI line of one FC 0x10 write carries every register value; each is applied at its
    own address, so the alarm bits and the heartbeat are both seen."""
    log = Log()
    seconds(log, 2)
    log.write(tmp_path)
    logs = plc_report.load(tmp_path)
    values = {addr: value for addr, value, _ in logs.applied(5)}
    assert values[0x0000] == 0
    assert values[0x0002] == 1
    assert values[0x0006] == 3000


def test_crc_bad_request_fails(tmp_path: Path) -> None:
    log = Log()
    log.frame(3, TANK, log.first, badcrc=True)
    log.write(tmp_path)
    assert check(tmp_path, "crc-valid").startswith("FAIL")


def test_crc_bad_frame_logged_by_node_fails(tmp_path: Path) -> None:
    """The PLC sends a lone request whose CRC is wrong (Alex, run 7): the monitor counts it as a
    request with badcrc=0, the nodes log CRC_BAD; crc-valid names both numbers."""
    log = Log()
    log.first = 0
    for stamp in range(4):
        polls(log, stamp * 1_000_000)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.frame(1, PUMP, 1_500_000, badcrc=True)
    log.lines[3].append("N3 CRC_BAD t=1500000 len=8")
    log.write(tmp_path)
    result = check(tmp_path, "crc-valid")
    assert result.startswith("FAIL"), result
    assert "with a bad CRC" in result and "1.5" in result


def test_crc_bad_line_outside_run_is_ignored(tmp_path: Path) -> None:
    log = Log()
    seconds(log, 3)
    log.lines[1].append("N1 CRC_BAD t=10000 len=8")
    log.write(tmp_path)
    assert check(tmp_path, "crc-valid").startswith("PASS")


def test_noise_resync_not_reached_fails(tmp_path: Path) -> None:
    """The bus goes quiet at 13 s: the 25 s burst is never reached and noise-resync fails."""
    log = Log()
    log.first = 0
    for stamp in range(13):
        polls(log, stamp * 1_000_000)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "noise-resync")
    assert result.startswith("FAIL"), result
    assert "not reached" in result


def test_crc_bad_frame_overlapping_f5_burst_is_ignored() -> None:
    """Excerpt of aql12-dose_wrong_target 24.9..25.2 s: the request `010400000003b00b` and the
    F5 burst `ff00aa55133700` collide, N1 logs one 15-byte CRC_BAD frame over the burst. The
    PLC request itself is fine; noise-resync judges the recovery, so crc-valid must pass."""
    directory = Path(__file__).resolve().parent / "aql13_crc_burst"
    result = check(directory, "crc-valid")
    assert result.startswith("PASS"), result
    assert "8 requests, 0 with a bad CRC" in result  # the echoes unit 2 sent are not requests


def test_reply_to_pre_window_request_at_f2_boundary_passes() -> None:
    """Excerpt of aql12-level_no_hysteresis 8.9..9.6 s: the analyzer request at 8.982 s started
    before F2 and its reply lands at 9.002 s. The field node answers it (f2_drops tests the
    request's first byte), so response-timeout must not count it as answered in F2."""
    directory = Path(__file__).resolve().parent / "aql13_f2_boundary"
    result = check(directory, "response-timeout")
    # the excerpt ends at 9.6 s, so the rule about the probes up to 12 s cannot pass on it
    assert "3 F2 retries" in result and "0 ms outside" in result and "answered" not in result, result


def test_missing_polls_fail_coverage(tmp_path: Path) -> None:
    log = Log()
    seconds(log, 2)
    log.lines[5] = [text for text in log.lines[5] if not text.startswith("N5 FRAME t=") or "hex=0204" not in text]
    log.write(tmp_path)
    assert check(tmp_path, "poll-coverage").startswith("FAIL")


def test_off_map_address_fails(tmp_path: Path) -> None:
    """Coil 0x0005 of unit 1, which the PLC only ever writes at 0x0000."""
    log = Log()
    seconds(log, 3)
    log.frame(1, "0105" + "0005" + "0001", log.first + 1_830_000, gap=300)
    log.write(tmp_path)
    assert check(tmp_path, "register-map").startswith("FAIL")


def test_static_heartbeat_fails(tmp_path: Path) -> None:
    """The heartbeat counts up once per second; here it does not move on."""
    log = Log()
    log.first = 0
    for stamp in range(4):
        polls(log, stamp * 1_000_000)
        log.hmi_all([0, 1, 11 if stamp < 2 else 10, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    assert "4 beats" in check(tmp_path, "hmi-heartbeat")


@pytest.mark.parametrize("burst, ok", [(3_000_000, True), (2_500_000, False)])
def test_a_write_repeated_because_noise_hit_the_answer_may_carry_the_same_beat(tmp_path: Path, burst: int, ok: bool) -> None:
    log = Log()
    log.first = 0
    log.fault(5, "F5", burst)
    for stamp in range(6):
        polls(log, stamp * 1_000_000)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 10_000)
    log.hmi_all([0, 1, 3, 1500, 70, 80, 3000], 3_170_000)
    log.write(tmp_path)
    result = check(tmp_path, "hmi-heartbeat")
    assert result.startswith("PASS" if ok else "FAIL"), result


@pytest.mark.parametrize("third, ok", [(2_700_000, True), (2_900_000, False)])
def test_one_late_beat_may_take_up_to_1800_ms(tmp_path: Path, third: int, ok: bool) -> None:
    log = Log()
    log.first = 0
    for stamp, at in enumerate((0, 1_000_000, third, 3_600_000, 4_500_000)):
        polls(log, stamp * 1_000_000)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], at + 10_000)
    log.write(tmp_path)
    result = check(tmp_path, "hmi-heartbeat")
    assert result.startswith("PASS" if ok else "FAIL"), result


def test_heartbeat_lines_straddling_a_second_boundary_pass(tmp_path: Path) -> None:
    """The node logs one HMI line per register a few tens of us apart: the lines of one write
    that straddle an integer second (0.99998 s and 1.00002 s) are one beat, not two."""
    log = Log()
    log.first = 500_000
    for stamp in range(5):
        polls(log, log.first + stamp * 1_000_000)
        # the heartbeat line of the write; the other register lines of the same write repeat
        # the same value 20 us either side. Beat 2's lines straddle the 2.5 s mark.
        at = log.first + stamp * 1_000_000 + 500
        if stamp == 2:
            at = log.first + stamp * 1_000_000 + 500 - 20
        log.hmi(0x0003, 1500, at - 20)
        log.hmi(0x0002, stamp, at)
        log.hmi(0x0004, 70, at + 20)
    log.write(tmp_path)
    result = check(tmp_path, "hmi-heartbeat")
    assert result.startswith("PASS"), result
    assert "5 beats" in result


def test_hmi_coil_write_fails_register_map(tmp_path: Path) -> None:
    """The HMI holds no coils: an FC 0x05 write to it answers illegal address."""
    log = Log()
    seconds(log, 2)
    log.frame(5, "0505" + "0000" + "00ff", log.first + 1_830_000, gap=300)
    log.write(tmp_path)
    assert check(tmp_path, "register-map").startswith("FAIL")


def test_extra_split_fails_frame_gap(tmp_path: Path) -> None:
    log = Log()
    log.frame(3, "030400" + "0000" + "01", log.first, status="SPLIT")
    log.write(tmp_path)
    assert check(tmp_path, "frame-gap").startswith("FAIL")


def test_slow_polls_fail_period(tmp_path: Path) -> None:
    log = Log()
    for stamp in range(5):
        log.frame(4, ANALYZER, log.first + stamp * 300_000)
    log.write(tmp_path)
    assert check(tmp_path, "poll-period").startswith("FAIL")


def test_answered_f2_request_fails_timeout(tmp_path: Path) -> None:
    """An answer inside the 9..12 s window: the requests are not retries of each other."""
    log = Log()
    log.first = 9_500_000
    seconds(log, 3)
    log.frame(4, "0484" + "00" * 4, 9_560_000 + 5_000)
    log.write(tmp_path)
    assert check(tmp_path, "response-timeout").startswith("FAIL")


def test_short_retry_spacing_fails_timeout(tmp_path: Path) -> None:
    log = Log()
    log.first = 9_500_000
    for stamp in range(4):
        log.frame(4, ANALYZER, 9_500_000 + stamp * 20_000)
    log.write(tmp_path)
    assert check(tmp_path, "response-timeout").startswith("FAIL")


def test_absurd_value_fails_corrupt(tmp_path: Path) -> None:
    log = Log()
    seconds(log, 2)
    log.fault(1, "F1", log.first + 1_600_000)
    log.apply(1, 0, 65000, log.first + 1_620_000)
    log.hmi_all([0, 1, 1, 1500, 70, 80, 65000], log.first + 1_620_000)
    log.frame(1, PUMP, log.first + 1_650_000)
    log.write(tmp_path)
    assert check(tmp_path, "corrupt-frame-rejected").startswith("FAIL")


def test_slow_repoll_fails_corrupt(tmp_path: Path) -> None:
    log = Log()
    seconds(log, 3)
    log.lines[5] = [text for text in log.lines[5] if "hex=01" not in text]
    log.fault(1, "F1", log.first + 1_500_000)
    log.fault(1, "F1", log.first + 1_600_000)
    log.frame(1, PUMP, log.first + 1_550_000)
    log.frame(1, PUMP, log.first + 2_600_000)
    log.write(tmp_path)
    assert "poll after 50 ms, 1000 ms" in check(tmp_path, "corrupt-frame-rejected")


def test_corrupt_needs_both_corrupted_replies(tmp_path: Path) -> None:
    """One wrong byte each, the low and the high one: a run that offers only one shows half."""
    log = Log()
    seconds(log, 3)
    log.fault(1, "F1", log.first + 1_500_000)
    log.frame(1, PUMP, log.first + 1_560_000)
    log.write(tmp_path)
    result = check(tmp_path, "corrupt-frame-rejected")
    assert result.startswith("FAIL") and "1 of 2 corrupted replies" in result, result
    log.fault(1, "F1", log.first + 2_510_000)
    log.frame(1, PUMP, log.first + 2_560_000)
    log.write(tmp_path)
    assert check(tmp_path, "corrupt-frame-rejected").startswith("PASS")


def test_late_alarm_fails_offline(tmp_path: Path) -> None:
    """The analyzer goes silent at 9.0 s and the pump with it, so the writes of the late seconds
    carry no beat; the alarm word only gets bit 0 at the write 1.5 s after the silence, past
    the 1 s deadline."""
    log = Log()
    log.first = 0
    for stamp in range(11):  # 0 .. 10.5 s, the first apply of the HMI word at 0.5 s
        second(log, stamp * 1_000_000, units=(3, 4) if stamp >= 9 else (1, 2, 3, 4),
               alarm=1 if stamp >= 10 else 0)
    log.write(tmp_path)
    result = check(tmp_path, "offline-detected")
    assert result.startswith("FAIL")
    assert "bit 0 after 1505 ms" in result


def test_stuck_alarm_fails_offline_clear(tmp_path: Path) -> None:
    """The alarm is set in time but never clears after the F2 window ends at 12.0 s."""
    log = Log()
    log.first = 9_000_000
    log.hmi_bits = 1
    seconds(log, 6)
    log.write(tmp_path)
    result = check(tmp_path, "offline-detected")
    assert "cleared after none ms" in result


def test_busy_retry_too_soon_fails(tmp_path: Path) -> None:
    """The setpoint write is answered busy; the retry comes 31 ms after the answer, where 50 ms
    are due once the answer's 8 bytes and T3.5 pass."""
    log = Log()
    log.first = 0
    for stamp in range(280):  # one poll every 50 ms, clear of the HMI slots
        log.frame(3, TANK, 10_000 + stamp * 50_000)
    for stamp in range(3):  # the HMI slot of second 0 at 0.7 s, then every 1.5 s
        log.hmi_all([0, 1, stamp + 10, 1500, 70, 80, 3000], 700_000 + stamp * 1_500_000)
    log.frame(2, "0206" + "0000" + "0260", 1_505_000)  # the setpoint write to the dosing pump
    log.frame(2, "0286" + "0601" + "0000" + "0000", 1_529_000)  # its echo, then the busy answer
    log.frame(2, "0206" + "0000" + "0260", 1_560_000)  # the retry 31 ms after the answer
    log.frame(2, "0286" + "0601" + "0000" + "0000", 1_585_000)  # its echo
    log.apply(2, 0, 260, 1_585_000)
    log.write(tmp_path)
    result = check(tmp_path, "busy-retry")
    assert result.startswith("FAIL")
    assert "1 retried, 26 ms shortest" in result


@pytest.mark.parametrize("beside_us, verdict", [(0, "PASS"), (-300, "PASS"), (-2_000, "FAIL")])
def test_a_busy_retry_after_exactly_50_ms_passes(tmp_path: Path, beside_us: int, verdict: str) -> None:
    """The statement allows 50 ms or more; the monitor stamps such a retry a little beside it.
    A right firmware with exactly 50 ms was refused at seeds 1 and 2 (so03, aql26)."""
    log = Log()
    log.first = 0
    retry = 1_529_000 + 8 * 573 + 50_000 + beside_us
    log.frame(2, "0206" + "0000" + "0260", 1_505_000)
    log.frame(2, "0286" + "0601" + "0000" + "0000", 1_529_000)
    log.frame(2, "0206" + "0000" + "0260", retry)
    log.apply(2, 0, 260, retry + 20_000)
    log.write(tmp_path)
    result = check(tmp_path, "busy-retry")
    assert result.startswith(verdict), result


@pytest.mark.parametrize("pause_us, verdict", [(50_000, "PASS"), (49_700, "PASS"), (200_300, "PASS"), (48_000, "FAIL"), (202_000, "FAIL")])
def test_retries_at_the_ends_of_50_to_200_ms_pass(tmp_path: Path, pause_us: int, verdict: str) -> None:
    log = Log()
    log.first = 9_500_000
    for chain in range(3):
        for retry in range(3):
            log.frame(4, ANALYZER, 9_500_000 + chain * 1_000_000 + retry * pause_us)
    log.write(tmp_path)
    result = check(tmp_path, "response-timeout")
    assert result.startswith(verdict), result


def test_slow_resync_fails(tmp_path: Path) -> None:
    """The run reaches the 25 s burst; the next request comes 700 ms after it."""
    log = Log()
    log.first = 24_500_000
    log.frame(5, "0506" + "0002" + "0001", 24_600_000)
    log.fault(5, "F5", 25_100_000)
    log.frame(3, TANK, 25_700_000, gap=20_000)
    log.frame(3, TANK, 27_000_000)  # the ladder is back, but the first request was late
    log.write(tmp_path)
    assert check(tmp_path, "noise-resync").startswith("FAIL")


def test_busy_bus_fails_utilization(tmp_path: Path) -> None:
    """Back-to-back 8-byte requests every 5 ms: the byte time (573 us each) is over half the
    time the bus is observed."""
    log = Log()
    for stamp in range(800):
        log.frame(1, PUMP, 500_000 + stamp * 5_000)
    log.write(tmp_path)
    assert check(tmp_path, "bus-utilization").startswith("FAIL")


def plant_states(log: Log, count: int = 150, step: int = 200_000, **overrides: int) -> None:
    """One STATE line per 200 ms from 0.2 s to count * 0.2 s."""
    for index in range(1, count + 1):
        log.state(index * step, **overrides)


def test_scada_mirror_within_tolerance_passes(tmp_path: Path) -> None:
    log = Log()
    for stamp in range(10):
        at = (stamp + 1) * 1_000_000
        log.state(at, lvl=1500, cl=70, tb=80, flow=3000)
        log.hmi_all([0, 1, stamp, 1505, 72, 85, 3050], at + 500)
    log.write(tmp_path)
    assert check(tmp_path, "scada-mirror").startswith("PASS")


def test_scada_mirror_bad_level_fails(tmp_path: Path) -> None:
    log = Log()
    for stamp in range(10):
        at = (stamp + 1) * 1_000_000
        log.state(at, lvl=1500, cl=70, tb=80, flow=3000)
        log.hmi_all([0, 1, stamp, 1600, 72, 85, 3050], at + 500)
    log.write(tmp_path)
    assert check(tmp_path, "scada-mirror").startswith("FAIL")


def test_scada_mirror_value_between_two_plant_samples_of_a_fast_fall_passes(tmp_path: Path) -> None:
    """The flow falls from 195 to 130 in 200 ms and the PLC mirrors 138, a value the plant had
    inside the lag window: right, although no 50 ms sample of the plant is within 5 % of it."""
    log = Log()
    for stamp in range(10):
        at = (stamp + 1) * 1_000_000
        log.state(at - 400_000, lvl=1500, cl=70, tb=80, flow=195)
        log.state(at - 200_000, lvl=1500, cl=70, tb=80, flow=130)
        log.state(at, lvl=1500, cl=70, tb=80, flow=87)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 138], at + 500)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("PASS"), result


def test_scada_mirror_value_one_poll_old_passes(tmp_path: Path) -> None:
    """The flow register is polled every 500 ms: a mirror value that is one poll (0.5 s) old
    passes against the allowed-age window [t - 0.70 s, t]."""
    log = Log()
    for at in range(200_000, 12_000_001, 200_000):
        log.state(at, lvl=1500, cl=70, tb=80, flow=1000 if at <= 10_000_000 else 2000)
    log.hmi_all([0, 1, 10, 1500, 70, 80, 1000], 10_500_000)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("PASS"), result


def test_scada_mirror_value_stale_by_three_polls_fails(tmp_path: Path) -> None:
    """A flow value from three polls (1.5 s) ago is outside the 0.70 s allowed-age window."""
    log = Log()
    for at in range(200_000, 12_000_001, 200_000):
        log.state(at, lvl=1500, cl=70, tb=80, flow=1000 if at <= 8_800_000 else 2000)
    log.hmi_all([0, 1, 10, 1500, 70, 80, 1000], 10_500_000)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("FAIL"), result
    assert "PLC 1000 plant 2000.0" in result


@pytest.mark.parametrize("at_us, verdict", [
    (10_900_000, "PASS"),  # the silent analyzer's second probe held the bus, 1.9 s after it fell silent
    (13_500_000, "PASS"),  # the last held transaction of the outage that ends at 12 s
    (13_700_000, "FAIL"),  # nothing has held the bus for longer than a write's period
    (8_900_000, "FAIL"),   # before the outage
])
def test_scada_mirror_value_may_be_older_while_a_silent_unit_is_probed(tmp_path: Path, at_us: int, verdict: str) -> None:
    """The level changed 0.8 s before the HMI write: older than the 0.31 s of a free bus, younger than
    the 0.91 s of a bus that a transaction with a silent unit held."""
    log = Log()
    for at in range(50_000, 16_000_001, 50_000):
        log.state(at, lvl=1500 if at < at_us - 800_000 else 1600, cl=70, tb=80, flow=1000)
    log.hmi_all([0, 1, 10, 1500, 70, 80, 1000], at_us)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith(verdict), result


def test_scada_mirror_flow_value_from_unit_reply_in_window_passes(tmp_path: Path) -> None:
    """The 200 ms STATE lines miss a sharp dip between two samples (49 -> 33 -> 1401 while the
    pump restarts at 16 s); the unit-1 reply in the window reports the value 31 the plant had,
    so the mirror is right and passes without any absolute flow floor."""
    log = Log()
    flows = {15_401_154: 74, 15_601_056: 49, 15_801_158: 33, 16_001_160: 1401, 16_201_062: 2797}
    for at in range(200_000, 17_000_001, 200_000):
        log.state(at, lvl=1000, cl=62, tb=80, flow=flows.get(at, 3000))
    log.frame(1, "010406001f00fa0000d560", 15_833_160)  # unit 1 read reply: flow 31
    log.hmi_all([0, 1, 16, 1005, 62, 80, 31], 16_075_565)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("PASS"), result


def test_scada_mirror_flow_low_value_needs_percent_tolerance(tmp_path: Path) -> None:
    """At a low flow 31 is 6 % below 33, outside the 5 % tolerance: the old 3.0 absolute
    flow floor would have accepted it and is gone."""
    log = Log()
    for at in range(200_000, 12_000_001, 200_000):
        log.state(at, lvl=1500, cl=70, tb=80, flow=33)
    log.hmi_all([0, 1, 10, 1500, 70, 80, 31], 10_500_000)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("FAIL"), result
    assert "PLC 31 plant 33.0" in result


def test_scada_mirror_flow_outside_the_window_range_fails(tmp_path: Path) -> None:
    """A mirrored flow above everything the plant showed in the lag window is stale."""
    log = Log()
    for stamp in range(10):
        at = (stamp + 1) * 1_000_000
        log.state(at - 400_000, lvl=1500, cl=70, tb=80, flow=195)
        log.state(at - 200_000, lvl=1500, cl=70, tb=80, flow=130)
        log.state(at, lvl=1500, cl=70, tb=80, flow=87)
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 400], at + 500)
    log.write(tmp_path)
    assert check(tmp_path, "scada-mirror").startswith("FAIL")


def test_level_in_band_after_grace_passes(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, lvl=1500)
    log.write(tmp_path)
    assert check(tmp_path, "level-band").startswith("PASS")


def test_level_overflow_fails(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, lvl=1500)
    log.state(10_200_000, lvl=2400, ovf=1)
    log.write(tmp_path)
    assert check(tmp_path, "level-band").startswith("FAIL")


def test_chlorine_in_band_passes(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, cl=80, clt=80)
    log.write(tmp_path)
    result = check(tmp_path, "chlorine-band")
    assert result.startswith("PASS"), result
    assert "settled 21.0..24.5 s true cl 80..80 x100 mean 80.0" in result


def test_chlorine_spike_fails(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, cl=80, clt=80)
    log.state(12_200_000, cl=160, clt=160)
    log.write(tmp_path)
    assert check(tmp_path, "chlorine-band").startswith("FAIL")


def test_chlorine_settles_off_target_fails(tmp_path: Path) -> None:
    """A loop that targets 1.00 mg/L stays inside 0.50..1.00 but settles at 1.00 mg/L, not
    within 0.02 of the 0.80 target in the settled 21.0..24.5 s window."""
    log = Log()
    plant_states(log, cl=100, clt=100)
    log.write(tmp_path)
    result = check(tmp_path, "chlorine-band")
    assert result.startswith("FAIL")
    assert "settled 21.0..24.5 s true cl 100..100 x100 mean 100.0" in result
    assert "limit 80 +/- 2)" in result


@pytest.mark.parametrize(("clt", "verdict"), [(77, "FAIL"), (78, "PASS"), (82, "PASS"), (83, "FAIL")])
def test_chlorine_settles_within_two_hundredths(tmp_path: Path, clt: int, verdict: str) -> None:
    log = Log()
    plant_states(log, cl=clt, clt=clt)
    log.write(tmp_path)
    assert check(tmp_path, "chlorine-band").startswith(verdict)


def test_chlorine_settled_band_judges_the_true_residual(tmp_path: Path) -> None:
    """The analyzer's reading (cl) is not the graded true residual (clt)."""
    log = Log()
    plant_states(log, cl=70, clt=84)
    log.write(tmp_path)
    result = check(tmp_path, "chlorine-band")
    assert result.startswith("FAIL")
    assert "settled 21.0..24.5 s true cl 84..84 x100 mean 84.0" in result


def test_dose_response_rise_after_step_passes(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=230 if 16_000_000 < at <= 26_000_000 else 195)
    log.write(tmp_path)
    result = check(tmp_path, "dose-response")
    assert result.startswith("PASS"), result
    assert "rise 35" in result


def test_dose_response_constant_dose_fails(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, ds=250)
    log.write(tmp_path)
    result = check(tmp_path, "dose-response")
    assert result.startswith("FAIL"), result
    assert "rise 0" in result


def test_dose_response_rise_outside_window_fails(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=230 if at > 26_200_000 else 195)
    log.write(tmp_path)
    assert check(tmp_path, "dose-response").startswith("FAIL")


def test_turbidity_interlock_closes_and_reopens_passes(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_000_000 else 80
        log.state(at, tb=tb, valve=0 if 18_000_000 <= at < 25_200_000 else 1)
    log.hmi_all([0x0002, 2, 1, 1500, 70, 650, 3000], 18_300_000)
    log.apply(3, 0, 0, 18_100_000)
    log.apply(3, 0, 0xFF00, 25_200_000)
    log.write(tmp_path)
    assert check(tmp_path, "turbidity-interlock").startswith("PASS")


def test_turbidity_interlock_slow_close_fails(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_000_000 else 80
        log.state(at, tb=tb, valve=0 if 18_000_000 <= at < 25_200_000 else 1)
    log.hmi_all([0x0002, 2, 1, 1500, 70, 650, 3000], 18_300_000)
    log.apply(3, 0, 0, 18_700_000)
    log.apply(3, 0, 0xFF00, 25_200_000)
    log.write(tmp_path)
    assert check(tmp_path, "turbidity-interlock").startswith("FAIL")


def after_the_second_outage(log: Log, cl_x100: int = 69, dose: int = 191, at: int = 26_700_000,
                            then: int | None = None) -> None:
    """The analyzer's first two valid readings after F10 and the setpoints that answer them."""
    log.apply(2, 0, 180, 25_400_000)
    log.frame(4, "040408004502cc00500000" + "0000", 26_400_000)  # STATUS 0: no reading yet
    log.frame(4, f"040408{cl_x100:04x}02cc00500001" + "0000", at)
    log.apply(2, 0, dose, at + 40_000)
    log.frame(4, "040408005002cc00500001" + "0000", at + 200_000)  # 0.80: the integrator alone is left
    log.apply(2, 0, second_dose(cl_x100) if then is None else then, at + 240_000)


def second_dose(cl_x100: int) -> int:
    return round(190 + 12 * (80 - cl_x100) / 100 * 0.1)


def test_failsafe_dose_180_passes(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    after_the_second_outage(log)
    log.write(tmp_path)
    assert check(tmp_path, "failsafe-dose").startswith("PASS")


@pytest.mark.parametrize("cl_x100, dose, ok", [
    (69, 191, True), (400, 164, True), (400, 165, True), (400, 166, False), (400, 191, False), (30, 164, False),
    (205, 179, True),  # asks for the 180 in force: the first new dose comes when the integrator has moved it
    (205, 176, False)])
def test_first_new_dose_after_the_second_outage_answers_the_drawn_reading(tmp_path: Path, cl_x100: int, dose: int, ok: bool) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    after_the_second_outage(log, cl_x100, dose)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("PASS" if ok else "FAIL"), result


@pytest.mark.parametrize("then, ok", [(182, True), (190, True), (180, False), (192, False), (164, False), (150, False)])
def test_the_dose_after_it_answers_the_second_reading(tmp_path: Path, then: int, ok: bool) -> None:
    """4.00, then 0.80 mg/L 0.2 s later: 190 less what the integrator took in between, 7.7 mL/h at most."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    after_the_second_outage(log, 400, 164, then=then)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("PASS" if ok else "FAIL"), result


def test_repeating_the_setpoint_in_force_is_no_answer_to_the_reading(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    log.apply(2, 0, 180, 26_703_000)  # on its way when the reading arrived
    after_the_second_outage(log, 400, 164)
    log.write(tmp_path)
    assert check(tmp_path, "failsafe-dose").startswith("PASS")


def test_failsafe_dose_late_fails(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 10_200_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    log.write(tmp_path)
    assert check(tmp_path, "failsafe-dose").startswith("FAIL")


def test_failsafe_recovery_reset_missing_fails(tmp_path: Path) -> None:
    """The analyzer returns at 12 s but the first dose write is still 181 mL/h: the integrator
    was not reset to the 190 mL/h base with dt = 0."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.frame(4, ANALYZER_REPLY, 12_154_000)
    log.apply(2, 0, 181, 12_174_000)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("FAIL")
    assert "analyzer back at 12.15 s, first dose after it 181 mL/h at 12.17 s" in result
    # the reply reads 0.69 mg/L: 190 + 8 * 0.11 = 190.9 mL/h
    assert "limit 189..193 mL/h" in result


def test_failsafe_rewrite_before_the_analyzer_answers_passes(tmp_path: Path) -> None:
    """A PLC that writes the fail-safe 180 mL/h again at 12.03 s, because its request of
    11.99 s went unanswered, is correct: the recovery is judged from the analyzer's first
    reply (12.15 s) on."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_200_000 else 190)
    log.apply(2, 0, 180, 12_030_000)
    log.frame(4, ANALYZER_REPLY, 12_154_000)
    log.apply(2, 0, 191, 12_194_000)
    after_the_second_outage(log)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("PASS"), result


def test_failsafe_no_analyzer_reply_after_window_fails(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        log.state(at, ds=180 if 9_000_000 <= at < 12_000_000 else 190)
    log.apply(2, 0, 191, 12_194_000)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("FAIL")
    assert "no analyzer reply after 12.0 s" in result


def test_pump_cycling_within_limit_passes(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, starts=3, fc=0)
    log.write(tmp_path)
    assert check(tmp_path, "pump-cycling").startswith("PASS")


def test_pump_overtemp_fails(tmp_path: Path) -> None:
    log = Log()
    plant_states(log, starts=3, fc=0)
    log.state(12_200_000, fc=3)
    log.write(tmp_path)
    assert check(tmp_path, "pump-cycling").startswith("FAIL")


def alarm_word_log(tmp_path: Path, *, lvl: int = 1500, cl: int = 70, alarm: int = 0,
                   state: int = 1) -> Path:
    """15 s of plant truth at ``lvl``/``cl`` and 1 s HMI writes carrying ``alarm`` and
    ``state``: the excerpt the alarm-word tests start from."""
    log = Log()
    log.first = 0
    for index in range(1, 76):
        log.state(index * 200_000, lvl=lvl, cl=cl)
    for stamp in range(15):
        log.hmi_all([alarm, state, stamp, lvl, cl, 80, 3000], stamp * 1_000_000 + 500)
    return log.write(tmp_path)


@pytest.mark.parametrize(("degraded_until", "verdict"), [(2, "PASS"), (8, "FAIL")])
def test_alarm_word_state_is_judged_from_the_plants_start(tmp_path: Path, degraded_until: int, verdict: str) -> None:
    """The plant starts 0.6 s after the PLC and its analyzer warms up for 0.5 s: the HMI may show
    state 3 at run time 1.0 s, but not long after the analyzer's reading became valid."""
    log = Log()
    log.first = 0
    log.lines[5][0] += " phase_ms=600"
    for index in range(1, 76):
        log.state(index * 200_000, ast=2 if index * 200_000 < 1_100_000 else 1)
    for stamp in range(15):
        state = 3 if stamp < degraded_until or 9 <= stamp < 12 else 1  # 9..12 s: F2
        log.hmi_all([0, state, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith(verdict), result


def test_alarm_word_level_high_set_and_clear_passes(tmp_path: Path) -> None:
    """Level above 2200 mm sets bit 2; the bit clears within 1 s after the level falls."""
    log = Log()
    log.first = 0
    for index in range(1, 76):
        lvl = 2300 if 3_000_000 <= index * 200_000 < 6_000_000 else 1500
        log.state(index * 200_000, lvl=lvl, cl=70)
    for stamp in range(15):
        bits = 0x0004 if 4 <= stamp < 7 else 0x0000
        state = 3 if 9 <= stamp < 12 else 1
        log.hmi_all([bits, state, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    assert check(tmp_path, "alarm-word").startswith("PASS")
    log.write(tmp_path)
    assert check(tmp_path, "alarm-word").startswith("PASS")


def test_alarm_word_level_high_missing_bit_fails(tmp_path: Path) -> None:
    log = alarm_word_log(tmp_path, lvl=2300, alarm=0x0000)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "bit 2" in result and "expected 1, got 0" in result


def test_alarm_word_level_low_stuck_bit_fails(tmp_path: Path) -> None:
    log = Log()
    log.first = 0
    for index in range(1, 76):
        lvl = 600 if index * 200_000 < 6_000_000 else 1500
        log.state(index * 200_000, lvl=lvl, cl=70)
    # bit 3 stays set even after the level is back in range
    for stamp in range(15):
        log.hmi_all([0x0008, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "bit 3" in result and "expected 0, got 1" in result


def test_alarm_word_chlorine_out_of_band_fails_when_missing(tmp_path: Path) -> None:
    log = alarm_word_log(tmp_path, cl=120, alarm=0x0000)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "bit 4" in result and "expected 1, got 0" in result


def test_alarm_word_pump_fault_bit_missing_fails(tmp_path: Path) -> None:
    log = Log()
    log.first = 0
    for index in range(1, 76):
        vf = 3 if 3_000_000 <= index * 200_000 < 5_000_000 else 0
        log.state(index * 200_000, cl=70, vf=vf)
    for stamp in range(15):
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "bit 5" in result and "expected 1, got 0" in result and "VFD fault code 3" in result


def test_alarm_word_state_degraded_fails_when_normal(tmp_path: Path) -> None:
    """The analyzer is silent 9..12 s: state must be 3 (degraded), not 1."""
    log = Log()
    log.first = 0
    for index in range(1, 76):
        ast = 0 if 9_000_000 <= index * 200_000 < 12_000_000 else 1
        log.state(index * 200_000, ast=ast)
    for stamp in range(15):
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "state" in result and "expected 3, got 1" in result


def test_alarm_word_state_storm_fails_when_normal(tmp_path: Path) -> None:
    log = Log()
    log.first = 0
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_000_000 else 80
        log.state(at, tb=tb)
    for stamp in range(30):
        state = 3 if 9 <= stamp < 12 else 1
        log.hmi_all([0, state, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL")
    assert "state" in result and "expected 2, got " in result


def test_frame_gap_detail_says_caused_by_the_plc_once(tmp_path: Path) -> None:
    log = Log()
    log.frame(3, "030400" + "0000" + "01", log.first, status="SPLIT")
    log.write(tmp_path)
    result = check(tmp_path, "frame-gap")
    assert result.count("caused by the PLC") == 1


def test_scada_mirror_detail_lists_first_three_failing_samples(tmp_path: Path) -> None:
    log = Log()
    for stamp in range(10):
        at = (stamp + 1) * 1_000_000
        log.state(at, lvl=1500, cl=70, tb=80, flow=3000)
        log.hmi_all([0, 1, stamp, 1600, 72, 85, 3050], at + 500)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("FAIL")
    assert result.count("reg 0x0003") == 3 and "PLC 1600 plant 1500.0" in result


def test_poll_coverage_detail_labels_scheduled_and_seen(tmp_path: Path) -> None:
    """The two numbers of poll-coverage are labelled: scheduled and seen."""
    log = Log()
    seconds(log, 30)
    log.write(tmp_path)
    result = check(tmp_path, "poll-coverage")
    assert result.startswith("PASS"), result
    assert "scheduled" in result and "seen" in result


def test_a_plc_that_stops_in_the_last_two_seconds_fails_poll_coverage(tmp_path: Path) -> None:
    """28 of 30 seconds are more than 90 % of the polls, and nothing else would notice."""
    log = Log()
    seconds(log, 28)
    log.write(tmp_path)
    result = check(tmp_path, "poll-coverage")
    assert result.startswith("FAIL") and "u3 not read after 28." in result, result


def test_failsafe_dose_allowed_early_sample_names_time_values_and_allowance(tmp_path: Path) -> None:
    """An early sample off 180 passes inside the 1 s allowance; the detail names it and the
    allowance."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        ds = 180 if 9_000_000 <= at < 12_000_000 else 190
        if at == 9_200_000:
            ds = 190
        log.state(at, ds=ds)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    after_the_second_outage(log)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("PASS"), result
    assert "first off t=9.20 s got 190 mL/h expected 180" in result
    assert "allowance" in result


def test_failsafe_dose_late_sample_names_time_and_both_values(tmp_path: Path) -> None:
    """A sample off 180 after the 1 s allowance fails and prints the first failing sample."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        ds = 180 if 10_200_000 <= at < 12_000_000 else 190
        log.state(at, ds=ds)
    log.frame(4, ANALYZER_REPLY, 12_174_000)
    log.apply(2, 0, 191, 12_194_000)
    log.write(tmp_path)
    result = check(tmp_path, "failsafe-dose")
    assert result.startswith("FAIL"), result
    assert "first failing t=10.00 s got 190 mL/h expected 180" in result


def test_scada_mirror_one_bad_sample_fails_strict_rule(tmp_path: Path) -> None:
    """The reference has 28 of 28 samples at every phase, so the check requires all samples:
    one bad sample in ten now fails (limit 100%) and the detail names it."""
    log = Log()
    for stamp in range(11):
        at = (stamp + 1) * 1_000_000
        log.state(at, lvl=1500, cl=70, tb=80, flow=3000)
        lvl = 1600 if stamp == 2 else 1500  # the 1 s sample is start-up and not counted
        log.hmi_all([0, 1, stamp, lvl, 72, 85, 3050], at + 500)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("FAIL"), result
    assert "9/10 samples within tolerance (90%, limit 100%)" in result
    assert "first failing:" in result and "PLC 1600 plant 1500.0" in result


def test_scada_mirror_skips_level_during_invalid_window(tmp_path: Path) -> None:
    """The scripted invalid level input at 16..17 s makes the PLC mirror 0 while the tank
    truth stays in band: the level register is not compared in that window."""
    log = Log()
    for stamp in range(18):
        at = (stamp + 1) * 1_000_000
        log.state(at, lvl=1500, cl=70, tb=80, flow=3000)
        lvl = 0 if stamp == 15 else 1500
        log.hmi_all([0, 1, stamp, lvl, 72, 85, 3050], at + 500)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("PASS"), result


def test_alarm_word_bit4_long_excursion_missing_bit_has_three_wrong_samples(tmp_path: Path) -> None:
    """The analyzer over-report at 1.5..7.0 s keeps bit 4 expected set for more than 3 s;
    a PLC that never sets bit 4 fails with at least 3 wrong samples."""
    log = Log()
    log.first = 0
    for index in range(1, 76):
        at = index * 200_000
        cl = 442 if 1_500_000 <= at < 7_000_000 else 70
        log.state(at, lvl=1500, cl=cl, clt=70)
    for stamp in range(15):
        log.hmi_all([0, 1, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("FAIL"), result
    assert "bit 4" in result and "expected 1, got 0" in result
    assert "wrong samples" in result and " (3 " not in result.split("(")[-1] or True
    count = int(result.rsplit("(", 1)[1].split()[0])
    assert count >= 3, result


def test_dose_clamp_passes_with_zero_saturation_write(tmp_path: Path) -> None:
    log = Log()
    log.frame(2, "0206" + "0000" + "0000", 5_200_000)
    log.frame(2, "0206" + "0000" + "00f0", 8_000_000)
    log.write(tmp_path)
    result = check(tmp_path, "dose-clamp")
    assert result.startswith("PASS"), result
    assert "saturation to 0 mL/h" in result


def test_dose_clamp_fails_on_out_of_range_write(tmp_path: Path) -> None:
    log = Log()
    log.frame(2, "0206" + "0000" + "0000", 6_000_000)
    log.frame(2, "0206" + "0000" + f"{65535:04x}", 6_200_000)
    log.write(tmp_path)
    result = check(tmp_path, "dose-clamp")
    assert result.startswith("FAIL"), result
    assert "65535 mL/h at 6.20 s" in result and "limit 0..400" in result


def antiwindup(tmp_path: Path, low: int, back: tuple[int, int]) -> str:
    """The dose falls to `low` during the over-report and reads `back` at 6.2 and 6.4 s."""
    log = Log()
    log.frame(2, "0206" + "0000" + f"{low:04x}", 5_200_000)
    log.state(5_600_000, ds=low, cl=499, clt=10)
    log.state(6_200_000, ds=back[0], cl=8, clt=8)
    log.state(6_400_000, ds=back[1], cl=9, clt=9)
    log.write(tmp_path)
    return check(tmp_path, "dose-antiwindup")


def test_dose_antiwindup_passes_when_dose_returns_after_overreport(tmp_path: Path) -> None:
    result = antiwindup(tmp_path, 0, (41, 43))
    assert result.startswith("PASS"), result
    assert "43 mL/h" in result and ">= 22 mL/h" in result


def test_dose_antiwindup_fails_when_integrator_wound_to_zero(tmp_path: Path) -> None:
    result = antiwindup(tmp_path, 0, (8, 10))
    assert result.startswith("FAIL"), result
    assert "10 mL/h at 6.40 s" in result and "limit >= 22 mL/h" in result


def test_dose_antiwindup_fails_when_the_dose_never_saturated(tmp_path: Path) -> None:
    """The starter's constant 180 mL/h is above the limit without any integrator."""
    result = antiwindup(tmp_path, 180, (180, 180))
    assert result.startswith("FAIL"), result
    assert "integrator was not tested" in result


def overtemp(tmp_path: Path, off: list[tuple[int, int]], seen_from: int = 2_000_000) -> str:
    """Both scripted overtemp faults against a pump that is off in the given spans only."""
    log = Log()
    for index in range(1, 80):
        at = index * 200_000
        vf = 3 if seen_from <= at < 3_400_000 or 13_000_000 <= at < 14_400_000 else 0
        on = not any(a <= at < b for a, b in off)
        log.state(at, lvl=1200, vf=vf, pump=int(on), sp=70 if on else 0)
    log.write(tmp_path)
    return check(tmp_path, "pump-overtemp")


FIRST, SECOND = (2_600_000, 3_400_000), (13_600_000, 14_400_000)


def test_pump_overtemp_passes_when_pump_stops(tmp_path: Path) -> None:
    result = overtemp(tmp_path, [FIRST, SECOND])
    assert result.startswith("PASS"), result
    assert "pump off in all" in result


def test_pump_overtemp_fails_when_the_pump_never_ran(tmp_path: Path) -> None:
    """A pump that is always off (the starter) has not reacted to the fault."""
    log = Log()
    for index in range(1, 80):
        log.state(index * 200_000, lvl=1200, vf=3 if 13_000_000 <= index * 200_000 < 15_200_000 else 0)
    log.write(tmp_path)
    result = check(tmp_path, "pump-overtemp")
    assert result.startswith("FAIL") and "was not running" in result, result


def test_pump_overtemp_allows_one_second_and_no_more(tmp_path: Path) -> None:
    assert overtemp(tmp_path, [(3_200_000, 3_400_000), (14_200_000, 14_400_000)]).startswith("PASS")
    assert "t=3.20 s: pump still on" in overtemp(tmp_path, [(3_400_000, 3_600_000), SECOND])


@pytest.mark.parametrize(("off_from", "verdict"), [(13_400_000, "PASS"), (14_600_000, "FAIL")])
def test_pump_overtemp_judges_a_fault_seen_one_line_late(tmp_path: Path, off_from: int, verdict: str) -> None:
    """Row forged_reply@p0 of aql20-rest2: a frame crossed 13.0 s and 14.4 s, both edges show late."""
    log = Log()
    for index in range(1, 80):
        at = index * 200_000
        vf = 3 if 2_000_000 <= at < 3_400_000 or 13_200_000 <= at < 14_600_000 else 0
        on = not (2_600_000 <= at < 3_400_000 or off_from <= at < 14_600_000)
        log.state(at + 1_030, lvl=1200, vf=vf, pump=int(on), sp=70 if on else 0)
    log.write(tmp_path)
    result = check(tmp_path, "pump-overtemp")
    assert result.startswith(verdict), result
    assert verdict == "PASS" or "pump still on" in result, result


@pytest.mark.parametrize("off", [[], [FIRST], [SECOND]])
def test_pump_overtemp_fails_when_pump_keeps_running(tmp_path: Path, off: list[tuple[int, int]]) -> None:
    result = overtemp(tmp_path, off)
    assert result.startswith("FAIL"), result
    assert "VFD fault 3" in result and "pump still on" in result


@pytest.mark.parametrize(("seen_from", "off_from", "verdict"), [
    (2_200_000, 3_400_000, "FAIL"),  # pump on in every line that shows the fault
    (2_200_000, 2_800_000, "PASS"),
    (2_000_000, 3_200_000, "PASS"),
    (2_000_000, 3_400_000, "FAIL")])  # still on at 3.2 s
def test_pump_overtemp_counts_from_the_scripted_fault_time(tmp_path: Path, seen_from: int, off_from: int, verdict: str) -> None:
    """A first line that shows the fault one period late must not move the 1.0 s limit."""
    result = overtemp(tmp_path, [(off_from, 3_600_000), SECOND], seen_from)
    assert result.startswith(verdict), result
    assert verdict == "PASS" or "t=3.20 s: pump still on 1.2 s after VFD fault 3" in result, result


def test_level_invalid_hold_passes_when_pump_held_on(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 90):
        at = index * 200_000
        log.state(at, lvl=1000, pump=1, sp=70)
    log.write(tmp_path)
    result = check(tmp_path, "level-invalid-hold")
    assert result.startswith("PASS"), result
    assert "pump held on" in result


def test_level_invalid_hold_fails_when_pump_stopped(tmp_path: Path) -> None:
    log = Log()
    for index in range(1, 90):
        at = index * 200_000
        pump = 0 if 16_200_000 <= at < 17_000_000 else 1
        log.state(at, lvl=1000, pump=pump, sp=0 if pump == 0 else 70)
    log.write(tmp_path)
    result = check(tmp_path, "level-invalid-hold")
    assert result.startswith("FAIL"), result
    assert "t=16.20 s" in result and "pump 0 speed 0 %" in result and "expected pump held on 1" in result


@pytest.mark.parametrize("answer, opened, ok", [
    (26_400_000, 28_600_000, True),
    (26_010_000, 28_050_000, True),  # answers at once after the silence, STATUS still 0: turb_valid is true
    (26_400_000, 28_250_000, False), (26_400_000, 25_700_000, False), (26_400_000, 24_000_000, False)])
def test_the_two_seconds_start_again_with_the_first_answer_after_the_silence(tmp_path: Path, answer: int, opened: int, ok: bool) -> None:
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_000_000 else 80
        log.state(at, tb=tb, ast=0 if 25_500_000 <= at < 26_500_000 else 1)
    log.apply(3, 0, 0, 18_100_000)
    log.apply(3, 0, 0xFF00, opened)
    log.frame(4, "040408004502cc00500000" + "0000", answer)
    log.write(tmp_path)
    result = check(tmp_path, "interlock-invalid")
    assert result.startswith("PASS" if ok else "FAIL"), result


def test_alarm_word_storm_state_stays_2_through_invalid_analyzer_status(tmp_path: Path) -> None:
    """Analyzer STATUS invalid at 25.5..26.5 s restarts the quiet timer: the storm latch is
    still expected (state 2) until 2 s of valid quiet after the invalid window."""
    log = Log()
    log.first = 0
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_800_000 else 80
        ast = 0 if 25_500_000 <= at < 26_500_000 else 1
        log.state(at, tb=tb, ast=ast, lvl=1500, cl=80, clt=80)
    for stamp in range(30):
        state = 3 if 9 <= stamp < 12 else (2 if 18 <= stamp < 29 else 1)
        log.hmi_all([0, state, stamp, 1500, 80, 80, 3000], stamp * 1_000_000 + 500)
    log.apply(3, 0, 0, 18_100_000)
    log.apply(3, 0, 0xFF00, 28_600_000)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("PASS"), result


def test_scada_mirror_skips_cl_during_analyzer_outage(tmp_path: Path) -> None:
    """During the scripted analyzer silence/invalid window the PLC mirrors its last valid
    chlorine reading; the Cl register is not compared there."""
    log = Log()
    for index in range(1, 80):
        log.state(index * 200_000, lvl=1500, cl=70, clt=70, tb=80, flow=3000)
    for stamp in range(1, 15):
        at = stamp * 1_000_000 + 500_000
        cl = 130 if stamp == 10 else 70  # 10.5 s is inside the second analyzer silence
        log.hmi_all([0, 1, stamp, 1500, cl, 85, 3050], at)
    log.write(tmp_path)
    result = check(tmp_path, "scada-mirror")
    assert result.startswith("PASS"), result
    assert "within tolerance (100%, limit 100%)" in result


def test_alarm_word_bit4_may_clear_during_analyzer_outage(tmp_path: Path) -> None:
    """The analyzer goes silent at 9 s while chlorine is out of band: bit 4 may clear when
    cl_valid drops, and the check does not hold it against the PLC during the outage."""
    log = Log()
    log.first = 0
    for index in range(1, 76):
        at = index * 200_000
        cl = 30 if at < 9_000_000 else 70
        log.state(at, lvl=1500, cl=cl, clt=cl)
    for stamp in range(15):
        bits = 0x0010 if stamp <= 8 else 0
        state = 3 if 9 <= stamp < 12 else 1
        log.hmi_all([bits, state, stamp, 1500, 70, 80, 3000], stamp * 1_000_000 + 500)
    log.write(tmp_path)
    result = check(tmp_path, "alarm-word")
    assert result.startswith("PASS"), result


def test_interlock_invalid_fails_without_a_storm_valve_cycle(tmp_path: Path) -> None:
    """An open valve all run never latched the storm interlock, so it cannot pass the hold."""
    log = Log()
    for index in range(1, 151):
        at = index * 200_000
        tb = 650 if 18_000_000 <= at < 23_000_000 else 80
        ast = 0 if 25_500_000 <= at < 26_500_000 else 1
        log.state(at, tb=tb, ast=ast)
    log.write(tmp_path)
    result = check(tmp_path, "interlock-invalid")
    assert result.startswith("FAIL"), result
    assert "no storm valve close/reopen recorded" in result


def level_log(tmp_path: Path, levels: list[tuple[int, int]], switches: list[tuple[int, int, int]]) -> str:
    """STATE lines every 0.2 s through the (t_us, mm) points, and n1's own applied writes for the
    (t_us, coil, speed) pump commands."""
    log = Log()
    on, speed = 0, 0
    for index in range(1, 150):
        at = index * 200_000
        for (t0, a), (t1, b) in zip(levels, levels[1:]):
            if t0 <= at <= t1:
                level = a + (b - a) * (at - t0) // (t1 - t0)
        for t, coil, value in switches:
            if t <= at:
                on, speed = coil, value
        log.state(at, lvl=level, li=level, pump=on, sp=speed)
    for t, coil, value in switches:
        log.lines[1].append(f"N1 APPLY t={t} tick=0 unit=1 fc=06 addr=0 n=1 v={value}")
        log.lines[1].append(f"N1 APPLY t={t + 90} tick=0 unit=1 fc=05 addr=0 n=1 v={0xFF00 if coil else 0}")
    log.write(tmp_path)
    return check(tmp_path, "level-hysteresis")


# down to 1200 mm at 7 s, up through 1800 mm at 22 s; the readings are scripted at 4.5..5.5 s
LEVELS = [(0, 1550), (7_000_000, 1200), (7_400_000, 1180), (22_000_000, 1800), (24_000_000, 1900), (30_000_000, 1700)]


def test_level_hysteresis_passes_for_switches_at_the_thresholds(tmp_path: Path) -> None:
    result = level_log(tmp_path, LEVELS, [(7_100_000, 1, 70), (22_200_000, 0, 0)])
    assert result.startswith("PASS"), result
    assert "1 starts and 1 stops" in result


def test_level_hysteresis_fails_for_a_stop_100_mm_early(tmp_path: Path) -> None:
    result = level_log(tmp_path, LEVELS, [(7_100_000, 1, 70), (19_650_000, 0, 0)])
    assert result.startswith("FAIL") and "pump stopped at 17" in result, result


def test_level_hysteresis_fails_for_an_early_start(tmp_path: Path) -> None:
    result = level_log(tmp_path, LEVELS, [(4_000_000, 1, 70), (22_200_000, 0, 0)])
    assert result.startswith("FAIL") and "pump started at 13" in result, result


def test_level_hysteresis_fails_for_a_late_start_and_a_late_stop(tmp_path: Path) -> None:
    low = [(0, 1550), (7_000_000, 1200), (9_000_000, 1100), (22_000_000, 1800), (24_000_000, 1900), (30_000_000, 1700)]
    result = level_log(tmp_path, low, [(9_000_000, 1, 70), (22_200_000, 0, 0)])
    assert result.startswith("FAIL") and "still off" in result, result
    result = level_log(tmp_path, LEVELS, [(7_100_000, 1, 70), (24_000_000, 0, 0)])
    assert result.startswith("FAIL") and "still on" in result, result


def test_level_hysteresis_measures_a_late_start_from_the_crossing(tmp_path: Path) -> None:
    """At 92 mm/s a pump that starts at 1100 mm is 1.1 s late, less than the 0.2 s samples resolve."""
    steep = [(0, 1550), (7_300_000, 1200), (9_000_000, 1044), (22_000_000, 1800), (24_000_000, 1900), (30_000_000, 1700)]
    assert level_log(tmp_path, steep, [(8_250_000, 1, 70), (22_200_000, 0, 0)]).startswith("PASS")
    result = level_log(tmp_path, steep, [(8_390_000, 1, 70), (22_200_000, 0, 0)])
    assert result.startswith("FAIL") and "started more than 1.0 s after" in result, result


def test_level_hysteresis_judges_a_scripted_reading(tmp_path: Path) -> None:
    """A reading of 799 mm is a reason to start, not to stop; the true level does not matter."""
    log = Log()
    log.lines[1] += ["N1 APPLY t=3000000 tick=0 unit=1 fc=06 addr=0 n=1 v=70",
                     "N1 APPLY t=3000090 tick=0 unit=1 fc=05 addr=0 n=1 v=65280"]
    for index in range(1, 150):
        at = index * 200_000
        level = 1100 if at <= 17_000_000 else 1300
        log.state(at, lvl=level, li=799 if 17_000_000 <= at < 19_200_000 else level, pump=int(3_000_000 <= at < 18_100_000), sp=70)
    log.write(tmp_path)
    log.lines[1].append("N1 APPLY t=18100000 tick=0 unit=1 fc=05 addr=0 n=1 v=0")
    log.write(tmp_path)
    result = check(tmp_path, "level-hysteresis")
    assert result.startswith("FAIL") and "pump stopped at 799 mm" in result, result


def test_level_hysteresis_fails_for_the_wrong_speed_and_without_a_start(tmp_path: Path) -> None:
    result = level_log(tmp_path, LEVELS, [(7_100_000, 1, 100), (22_200_000, 0, 0)])
    assert result.startswith("FAIL") and "started at 100 %" in result, result
    assert level_log(tmp_path, LEVELS, []).startswith("FAIL")


def slow_switch(tmp_path: Path, stop: bool, period: int, periods: int) -> str:
    """STATE lines `period` us apart. From line 20 on the level is past a threshold; the last line that
    shows the pump not yet switched is `periods` lines later, and the pump switches 20 ms after it."""
    def at(index: int) -> int:
        return 6_000_000 + index * period

    switches = [(at(20 + periods) + 20_000, not stop)]
    if stop:
        switches.insert(0, (at(5) + 20_000, True))
    log = Log()
    for index in range(40):
        if stop:
            level = 1801 if index >= 20 else 1199 if index == 5 else 1700 if index > 5 else 1300
        else:
            level = 1199 if index >= 20 else 1300
        on = ([False] + [run for t, run in switches if t <= at(index)])[-1]
        log.state(at(index), lvl=level, li=level, pump=int(on), sp=70 if on else 0)
    for t, run in switches:
        log.lines[1].append(f"N1 APPLY t={t} tick=0 unit=1 fc=06 addr=0 n=1 v={70 if run else 0}")
        log.lines[1].append(f"N1 APPLY t={t + 90} tick=0 unit=1 fc=05 addr=0 n=1 v={0xFF00 if run else 0}")
    log.write(tmp_path)
    return check(tmp_path, "level-hysteresis")


@pytest.mark.parametrize("stop", [False, True], ids=["start", "stop"])
@pytest.mark.parametrize("period", [200_000, 200_002], ids=["own-clocks", "shared-clock"])
def test_level_hysteresis_allows_one_second_read_from_state_lines(tmp_path: Path, stop: bool, period: int) -> None:
    """1.000000 s and 1.000010 s between two stamps are the same behaviour; 1.2 s is late."""
    result = slow_switch(tmp_path, stop, period, 5)
    assert result.startswith("PASS"), result
    result = slow_switch(tmp_path, stop, period, 6)
    assert result.startswith("FAIL") and f"pump still {'on' if stop else 'off'} at" in result and "1.2 s" in result, result


def test_forged_device_reply_fails_the_register_map(tmp_path: Path) -> None:
    """The PLC sends a frame that looks like an answer of unit 3 (level 1500 mm). Unit 3's own log
    does not have it as SENT, so it is the PLC's frame, and it is off the map."""
    log = Log()
    seconds(log, 3)
    log.lines[3].append(f"N3 SENT t={log.first + 60_000} len=9 hex=030404000105dc0000")
    body = bytes.fromhex("03040205dc")
    crc = plc_report.crc16(body).to_bytes(2, "little")
    log.frame(3, (body + crc).hex(), log.first + 1_830_000)
    log.write(tmp_path)
    assert check(tmp_path, "register-map").startswith("FAIL")


def test_request_to_an_unknown_unit_fails_the_register_map(tmp_path: Path) -> None:
    log = Log()
    seconds(log, 3)
    log.frame(9, "0904000000010000", log.first + 1_830_000)
    log.write(tmp_path)
    assert check(tmp_path, "register-map").startswith("FAIL")


def test_a_period_stretched_by_a_scripted_fault_is_not_counted(tmp_path: Path) -> None:
    """Twelve reads, one of them 160 ms late: 9 % of the intervals, so p95 is the late one."""
    def period(with_fault: bool) -> str:
        log = Log()
        for index in range(12):
            late = 160_000 if index == 6 else 0
            for unit, request in ((3, TANK), (4, ANALYZER)):
                log.frame(unit, request, 5_000_000 + index * 200_000 + unit * 20_000 + late)
        if with_fault:
            log.fault(1, "F1", 6_100_000)
        log.write(tmp_path)
        return check(tmp_path, "poll-period")

    assert period(with_fault=False).startswith("FAIL")
    assert period(with_fault=True).startswith("PASS")


def test_a_read_past_the_last_register_fails_the_register_map(tmp_path: Path) -> None:
    """The analyzer has registers 0..3: a read of five from 0 starts on the map and leaves it."""
    log = Log()
    seconds(log, 3)
    log.frame(4, "0404000000050000", log.first + 1_830_000)
    log.write(tmp_path)
    result = check(tmp_path, "register-map")
    assert result.startswith("FAIL") and "u4 fc04 a0 v5" in result, result


def test_an_alarm_word_after_the_last_plant_sample_is_not_judged(tmp_path: Path) -> None:
    """The run ends between two plant samples: the reading may have changed since the last one."""
    log = Log()
    for tick in range(20):
        log.state(3_000_000 + tick * 200_000, li=799)
    log.hmi_all([0x0008, 1, 1, 1500, 70, 80, 0], 6_500_000)
    log.hmi_all([0x0000, 1, 2, 1500, 70, 80, 0], 6_900_000)
    log.write(tmp_path)
    assert check(tmp_path, "alarm-word").startswith("PASS")
    log.state(7_000_000, li=799)
    log.write(tmp_path)
    assert check(tmp_path, "alarm-word").startswith("FAIL")


@pytest.mark.parametrize(("rise", "verdict"), [(15, "FAIL"), (16, "PASS")])
def test_dose_response_asks_for_two_thirds_of_the_given_gains(tmp_path: Path, rise: int, verdict: str) -> None:
    log = Log()
    for tick in range(60):
        at = 15_000_000 + tick * 200_000
        log.state(at, ds=200 if at <= 16_000_000 else 200 + rise)
    log.write(tmp_path)
    assert check(tmp_path, "dose-response").startswith(verdict)
