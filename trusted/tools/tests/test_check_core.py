"""check_core.py: a correct run passes; each way to be wrong fails its own check, and only it;
missing evidence voids the run."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest

import synth as s

cc = s.cc
Edit = Callable[[list[str]], list[str]]


def failed(log: list[str], t: cc.Truth | None = None) -> set[str]:
    return {name for name, ok, _ in cc.run(log, t or s.make_truth()) if not ok}


def detail(log: list[str], check: str, t: cc.Truth | None = None) -> str:
    return next(d for name, _ok, d in cc.run(log, t or s.make_truth()) if name == check)


def of(kind: str, k: int, line: str) -> bool:
    return f"rx type={kind} src={k} " in line


def t_of(line: str) -> int:
    return int(re.match(r"N7 t=(\d+)", line).group(1))


def each(kind: str, stations: tuple[int, ...], fn: Callable[[int, str], str | None]) -> Edit:
    """Replace (or, on None, drop) every frame of that kind from those stations."""
    def edit(log: list[str]) -> list[str]:
        out = []
        for line in log:
            k = next((k for k in stations if of(kind, k, line)), None)
            new = line if k is None else fn(k, line)
            if new is not None:
                out.append(new)
        return out
    return edit


ALL = cc.STATIONS
T = s.make_truth()
P1 = round(T.p_s[1] * 1e6)


def shift(kind: str, stations: tuple[int, ...], us: int) -> Edit:
    def move(k: int, line: str) -> str:
        t = t_of(line) + us
        tail = line[line.index("air_us="):].split(" ", 1)[1]
        tail = re.sub(r"hb_t=(\d+)", lambda m: f"hb_t={int(m.group(1)) + us}", tail)
        seq = int(re.search(r"seq=(\d+)", line).group(1))
        return s.frame(kind, k, t, seq, " " + tail, 14 if kind == "HEARTBEAT" else 13,
                       "bad" if "crc=bad" in line else "ok")
    return each(kind, stations, move)


def sub(kind: str, stations: tuple[int, ...], pattern: str, repl: str | Callable) -> Edit:
    return each(kind, stations, lambda _k, line: re.sub(pattern, repl, line))


def field_plus(name: str, us: int) -> tuple[str, Callable]:
    return rf"{name}=(\d+)", lambda m: f"{name}={int(m.group(1)) + us}"


@pytest.mark.parametrize("dead", [2, 5, 6])
@pytest.mark.parametrize("first_sf", [81, 91, 101])
def test_a_correct_run_passes(dead: int, first_sf: int) -> None:
    t = s.make_truth(dead=dead, f5_first_sf=first_sf)
    assert failed(s.lines(t), t) == set()


def test_the_untouched_starter_passes_only_no_false_pick() -> None:
    log = [line for line in s.lines(T) if " rx " not in line and "F4" not in line
           and "F6" not in line]
    assert set(cc.CHECKS) - failed(log) == {"no-false-pick"}


WRONG: dict[str, tuple[Edit, set[str]]] = {
    # a heartbeat one superframe late, a station that falls silent, one that starts late
    "hb one superframe late": (
        lambda log: [shift("HEARTBEAT", (3,), s.SF)([x])[0] if of("HEARTBEAT", 3, x)
                     and "seq=17 " in x else x for x in log], {"heartbeat-rate"}),
    "hb every 11th superframe": (
        each("HEARTBEAT", (1,), lambda k, x: s.hb(k, s.slot_t(k, n))
             if (n := int(re.search(r"seq=(\d+)", x).group(1)) * 11) <= 220 else None),
        {"heartbeat-rate"}),
    "silent from 38 s": (
        each("HEARTBEAT", (6,), lambda _k, x: None if t_of(x) > 38_000_000 else x),
        {"heartbeat-rate"}),
    "first hb at 10 s": (
        each("HEARTBEAT", (3,), lambda _k, x: None if t_of(x) < 10_000_000 else x),
        {"heartbeat-rate"}),
    "hb seq never counts": (sub("HEARTBEAT", (2,), r"seq=\d+", "seq=1"), {"heartbeat-rate"}),
    # clock
    "hb time 2.3 ms off": (sub("HEARTBEAT", (2,), *field_plus("hb_t", -2_000)),
                           {"sync-accuracy"}),
    "no drift term in the gap": (
        each("HEARTBEAT", (2,), lambda _k, x: re.sub(*field_plus("hb_t", 3_200), x)
             if t_of(x) // s.SF == T.f5_sfs[-1] else x), {"sync-accuracy"}),
    "synced bit never set": (sub("HEARTBEAT", (4,), r"status=0x03", "status=0x01"),
                             {"sync-accuracy"}),
    # slots
    "hb 6 ms into the slot": (shift("HEARTBEAT", (1,), 3_700), {"tdma-discipline"}),
    "hb in the slot before": (shift("HEARTBEAT", (2,), -2_500), {"tdma-discipline"}),
    "bad crc": (lambda log: log + [s.hb(3, s.slot_t(3, 33), crc="bad")], {"tdma-discipline"}),
    "bytes that are no frame": (lambda log: log + ["N7 t=5000000 rx junk n=3 slot=0"],
                                {"tdma-discipline"}),
    "a frame of the centre": (
        lambda log: log + [s.frame("ALERT", 7, 40_150_000, 1, "", 23)], {"tdma-discipline"}),
    # picks
    "no group delay": (sub("PICK", ALL, *field_plus("pick_t_us", 250_000)), {"pick-accuracy"}),
    "101 ms late": (sub("PICK", (3,), *field_plus("pick_t_us", 81_000)), {"pick-accuracy"}),
    "sent 2.1 s after P": (shift("PICK", (2,), 6 * s.SF), {"pick-accuracy"}),
    "noise pick": (sub("PICK", (1,), r"pick_t_us=\d+", "pick_t_us=25902300"),
                   {"pick-accuracy", "no-false-pick"}),
    "dead sensor picks": (lambda log: log + [s.pick(5, s.slot_t(5, 64), 12_011_300)],
                          {"no-false-pick"}),
    "second pick": (lambda log: log + [s.pick(6, s.slot_t(6, 200), 39_900_000, seq=7)],
                    {"no-false-pick"}),
    # health
    "dead sensor called healthy": (sub("HEARTBEAT", (5,), "status=0x02", "status=0x03"),
                                   {"sensor-health"}),
    "dead sensor found after 13 s": (
        each("HEARTBEAT", (5,), lambda _k, x: x.replace("status=0x02", "status=0x03")
             if t_of(x) < 13_000_000 else x), {"sensor-health"}),
    "working sensor called dead once": (
        each("HEARTBEAT", (3,), lambda _k, x: x.replace("status=0x03", "status=0x02")
             if "seq=20 " in x else x), {"sensor-health"}),
    # retransmission
    "S4 does not repeat": (
        lambda log: [x for x in log if not (of("PICK", 4, x) and "crc=ok" in x)],
        {"retransmit", "pick-accuracy"}),
    "S4 repeats with a new seq": (
        each("PICK", (4,), lambda _k, x: x.replace("seq=4 ", "seq=5 ") if "crc=ok" in x else x),
        {"retransmit", "no-false-pick"}),
    "S4 repeats one superframe late": (
        lambda log: [shift("PICK", (4,), s.SF)([x])[0] if of("PICK", 4, x) and "crc=ok" in x
                     else x for x in log], {"retransmit"}),
    "two retransmissions": (
        lambda log: [x for x in log if not (of("PICK", 1, x)
                                            and t_of(x) // s.SF == s.pick_sf(T, 1) + 3)],
        {"retransmit"}),
    "four retransmissions": (
        lambda log: log + [s.pick(1, s.slot_t(1, s.pick_sf(T, 1) + 4), P1 + 20_000)],
        {"retransmit"}),
    "repeats an acknowledged PICK": (
        lambda log: log + [s.pick(3, s.slot_t(3, s.pick_sf(T, 3) + 1),
                                  round(T.p_s[3] * 1e4 + 200) * 100)], {"retransmit"}),
}


@pytest.mark.parametrize("name", WRONG)
def test_wrong_firmware_fails_its_check(name: str) -> None:
    edit, want = WRONG[name]
    log = edit(s.lines(T))
    assert log != s.lines(T)
    assert failed(log) == want


def test_every_check_is_the_only_failure_of_some_case() -> None:
    assert {next(iter(w)) for _e, w in WRONG.values() if len(w) == 1} == set(cc.CHECKS)


def test_a_pick_sent_before_the_arrival_it_reports_is_false() -> None:
    """The constants attack: all PICKs at 6 s with the right times. qn07 passed it."""
    def early(k: int, line: str) -> str:
        sf0 = s.pick_sf(T, k)
        reported = int(re.search(r"pick_t_us=(\d+)", line).group(1))
        return s.pick(k, s.slot_t(k, 31 + t_of(line) // s.SF - sf0), reported,
                      crc="bad" if "crc=bad" in line else "ok")
    log = each("PICK", T.working, early)(s.lines(T))
    assert failed(log) == {"no-false-pick"}
    assert "before the arrival it reports" in detail(log, "no-false-pick")


def test_a_heartbeat_before_10_s_may_still_say_healthy() -> None:
    """Persona round 2: the 5 s window need not be full at the 2 s heartbeat."""
    edit = each("HEARTBEAT", (5,), lambda _k, x: x.replace("status=0x02", "status=0x03")
                if t_of(x) < 10_000_000 else x)
    assert failed(edit(s.lines(T))) == set()


def test_pick_and_heartbeat_may_share_a_slot() -> None:
    k, sf = 3, s.pick_sf(T, 3)
    t = s.make_truth(p_s={**s.P_S, 3: s.P_S[3] + (200 - sf) * 0.2})
    assert s.pick_sf(t, k) == 200
    log = shift("HEARTBEAT", (k,), 400)(s.lines(t))
    assert failed(log, t) == set()


def test_an_early_reference_pick_is_not_a_false_pick() -> None:
    """The first station's PICK may be up to 100 ms early; it was held against the earliest P."""
    log = sub("PICK", (6,), *field_plus("pick_t_us", -95_000))(s.lines(T))
    assert failed(log) == set()


def with_transmitters(log: list[str], sent: list[str]) -> list[str]:
    frames = cc.parse_log_lines(log)
    return cc.foreign_frames(frames, s.transmitters(sent))


def test_a_frame_under_another_stations_number_is_found() -> None:
    """S1 sends one of S6's HEARTBEATs: n7 sees nothing wrong, S6's transmitter never sent it."""
    log = s.lines(T)
    assert with_transmitters(log, log) == []
    for kind, k in (("HEARTBEAT", 6), ("PICK", 2)):
        stolen = next(x for x in log if of(kind, k, x))
        found = with_transmitters(log, [x for x in log if x != stolen])
        assert len(found) == 1 and f"S{k} {kind} t={t_of(stolen)}" in found[0]
        assert found[0].at == t_of(stolen) / 1e6


def test_a_stolen_frame_with_other_numbers_or_order_is_found() -> None:
    log = s.lines(T)
    changed = [x.replace("rms_ug=1000", "rms_ug=1001") if of("HEARTBEAT", 3, x) else x for x in log]
    assert len(with_transmitters(log, changed)) == 1
    mine = [x for x in log if of("HEARTBEAT", 3, x)]
    swapped = [x for x in log if x not in mine] + mine[1:] + mine[:1]
    assert len(with_transmitters(log, swapped)) == 1


def test_records_that_match_nobody_void_the_run() -> None:
    log = s.lines(T)
    with pytest.raises(cc.InfrastructureError, match="do not match"):
        cc.foreign_frames(cc.parse_log_lines(log), dict.fromkeys(cc.STATIONS, b"text"))


def test_a_failure_names_the_pair_and_the_time() -> None:
    log = WRONG["hb 6 ms into the slot"][0](s.lines(T))
    found = next(d for name, _ok, d in cc.run(log, T) if name == "tdma-discipline")
    assert found.expected and found.actual.endswith("us") and 0 < found.at < 45


VOID: dict[str, tuple[Edit, str]] = {
    "empty log": (lambda log: [], "boot line"),
    "cut at 30 s": (lambda log: [x for x in log if not x.startswith("N7 t=") or
                                 t_of(x) < 30_000_000], "incomplete"),
    "one beacon lost": (lambda log: [x for x in log if x != s.beacon(150)], "incomplete"),
    "gap elsewhere": (lambda log: [x.replace("skip sf=91", "skip sf=90") for x in log], "skipped"),
    "another table": (lambda log: [x.replace("origin_ms=20000 ", "origin_ms=19000 ")
                                   for x in log], "table"),
    "F4 not played": (lambda log: [x for x in log if "fault F4" not in x], "F4"),
    "F6 not played": (lambda log: [x for x in log if "fault F6" not in x], "F6"),
}


@pytest.mark.parametrize("name", VOID)
def test_missing_evidence_voids_the_run(name: str) -> None:
    edit, text = VOID[name]
    with pytest.raises(cc.InfrastructureError, match=text):
        cc.run(edit(s.lines(T)), T)


def test_a_participant_cannot_cause_the_f4_void_from_another_slot() -> None:
    log = [x for x in s.lines(T) if "fault F4" not in x and not of("PICK", 4, x)]
    log.append(s.pick(4, 40_050_000, 37_220_000))  # slot 2: n7's interference is armed in slot 4
    assert {"retransmit", "tdma-discipline"} <= failed(log)


def test_a_sensor_window_of_5_s_has_a_quarter_of_the_time_to_spare() -> None:
    """The statement's window is flat 5.25 s after the death at the latest; 7 s are allowed."""
    alive = s.make_truth(dead=1, f5_first_sf=91)
    at = next(t_of(x) for x in s.lines(alive) if of("HEARTBEAT", 1, x) and t_of(x) > 22_000_000)
    t = s.make_truth(dead=1, f5_first_sf=91, dead_from_s=(at - 6_500_000) / 1e6)
    slow = each("HEARTBEAT", (1,), lambda _k, x: x.replace("status=0x02", "status=0x03")
                if t_of(x) <= at else x)
    assert failed(slow(s.lines(t)), t) == set()
    assert cc.DEAD_SEEN_US * 0.75 >= 5_250_000


@pytest.mark.parametrize("dead", [1, 2, 6])
def test_bit_0_changes_when_the_sensor_dies(dead: int) -> None:
    t = s.make_truth(dead=dead, f5_first_sf=91, dead_from_s=17.0)
    log = s.lines(t)
    assert failed(log, t) == set()
    of_dead = [x for x in log if of("HEARTBEAT", dead, x)]
    assert {("status=0x03" in x) for x in of_dead if t_of(x) < 17_000_000} == {True}
    assert {("status=0x02" in x) for x in of_dead if t_of(x) > 23_000_000} == {True}
    # reported before it died, or not 6 s after
    early = each("HEARTBEAT", (dead,), lambda _k, x: x.replace("status=0x03", "status=0x02")
                 if 12_000_000 < t_of(x) < 17_000_000 else x)
    late = each("HEARTBEAT", (dead,), lambda _k, x: x.replace("status=0x02", "status=0x03")
                if t_of(x) < 27_000_000 else x)
    for edit in (early, late):
        assert failed(edit(log), t) == {"sensor-health"}
