"""Level 2: check_core.py's three checks and the evidence behind them, the host suite's cases, and
the files a participant of level 2 gets."""

from __future__ import annotations

import random
import re
import shutil
import sys
from pathlib import Path

import pytest

import synth as s

cc = s.cc
ROOT = s.TOOLS.parents[1]
sys.path.insert(0, str(s.TOOLS.parent / "gen"))
import draw_run  # noqa: E402
import hostsuite2  # noqa: E402
import replay  # noqa: E402

T = s.make_truth_l2()


def failed(log: list[str], t: cc.Truth = T) -> set[str]:
    return {name for name, ok, _ in cc.run(log, t) if not ok}


def sub(log: list[str], who: str, pattern: str, repl: str) -> list[str]:
    assert any(who in line and re.search(pattern, line) for line in log)
    return [re.sub(pattern, repl, line) if who in line else line for line in log]


def drop(log: list[str], who: str, nth: int = 0) -> list[str]:
    at = [i for i, line in enumerate(log) if who in line][nth]
    return log[:at] + log[at + 1:]


S1 = "rx type=PICK src=1 "


# --- the checks -----------------------------------------------------------------------------------

@pytest.mark.parametrize("nacks", [1, 2, 3])
def test_a_correct_run_passes_with_every_number_of_copies(nacks: int) -> None:
    t = s.make_truth_l2(f7_nacks=nacks)
    log = s.lines(t)
    assert sum(S1 in line for line in log) == nacks + 1
    assert not failed(log, t)
    assert [name for name, _ok, _d in cc.run(log, t)] == list(cc.checks_of(2))
    assert not set(cc.CHECKS_L2) & {name for name, _ok, _d in cc.run(s.lines(s.make_truth()),
                                                                    s.make_truth())}


def test_s1_must_send_what_the_beacons_ask_for() -> None:
    log = s.lines(T)
    assert failed(drop(log, S1, 2)) == {"beacon-resync"}  # did not understand the last request
    # blind repetition, right for three nacks: one copy too many
    three = s.lines(s.make_truth_l2(f7_nacks=3))
    boot = next(i for i, line in enumerate(three) if "N7 boot" in line)
    three[boot] = log[boot]  # four copies, where a run with two nacks asks for three
    assert failed(three) == {"beacon-resync"}
    assert failed(sub(log, S1, r"seq=1", "seq=4")) == set()  # any seq, the same in all copies


def test_pd_has_to_be_right_once_in_time_and_for_the_pick() -> None:
    log, amp = s.lines(T), "rx type=AMP src=2 "
    want = T.pd_um[2]
    for pd, ok in ((want * 1.49, True), (want * 1.51, False), (want / 1.49, True),
                   (want / 1.51, False), (0, False)):
        new = sub(log, amp, r"pd_um=\d+", f"pd_um={round(pd)}")
        assert failed(new) == (set() if ok else {"pd-accuracy"}), pd
    assert failed(sub(log, amp, r"amp_t_us=(\d)", r"amp_t_us=9\1")) == {"pd-accuracy"}
    line = next(x for x in log if amp in x)
    assert failed(drop(log, amp)) == {"pd-accuracy"}
    late = int(re.match(r"N7 t=(\d+)", line).group(1))
    for by, fails in ((200_000, set()), (1_800_000, {"pd-accuracy"}), (-600_000, {"pd-accuracy"})):
        moved = line.replace(f"t={late} ", f"t={late + by} ", 1)
        assert failed([x if x != line else moved for x in log]) == fails, by
    twice = [y for x in log for y in ((x, line.replace(f"t={late} ", f"t={late + 200_000} ", 1))
                                      if x == line else (x,))]
    assert failed(twice) == {"pd-accuracy"}
    dead = line.replace("src=2", f"src={T.dead}")
    assert "pd-accuracy" in failed([*log, dead])


def test_a_pick_may_take_3_s_at_level_2_and_2_s_at_level_1() -> None:
    assert (T.pick_latency_us, s.make_truth().pick_latency_us) == (3_000_000, 2_000_000)


def test_an_amp_is_a_wrong_frame_at_level_1() -> None:
    t = s.make_truth()
    log = [*s.lines(t), s.amp(2, 41 * 1_000_000 + 40_000 + 2_300, 36_520_000, 160)]
    assert "tdma-discipline" in failed(log, t)


# --- evidence -------------------------------------------------------------------------------------

@pytest.mark.parametrize("edit", [
    lambda log: sub(log, "fault F7 cut sf=39", "sf=39", "sf=40"),
    lambda log: drop(log, "fault F7 cut"),
    lambda log: drop(log, "fault F7 junk"),
    lambda log: sub(log, "N7 boot", r"flags=0x80[0-9a-f]", "flags=0x801"),
])
def test_without_n7s_part_of_f7_the_run_is_void(edit: object) -> None:
    with pytest.raises(cc.InfrastructureError):
        cc.run(edit(s.lines(T)), T)  # type: ignore[operator]


# --- the drawn run --------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def drawn(tmp_path_factory: pytest.TempPathFactory) -> tuple[draw_run.Draw, Path]:
    out = tmp_path_factory.mktemp("l2")
    d = draw_run.draw(3, level=2)
    draw_run.write(d, out)
    return d, out


def good(out: Path) -> tuple[cc.Truth, list[str]]:
    truth = cc.load_truth(out / "truth.json")

    def peak(k: int, pick_us: int) -> int:
        y = replay.band_passed_mg(replay.station_z_ug(out, k))
        return round(10 * replay.peak(y, round(pick_us / 10_000), 100))

    def rms(k: int, t_us: int) -> int:
        return round(replay.deviation_rms_ug(replay.station_z_ug(out, k), (t_us - 150_000) // 10_000,
                                             cc.RMS_WINDOW))

    return truth, s.lines(truth, s.good_events(truth, rms, peak))


def judged(out: Path, log: list[str], tmp_path: Path) -> list[str]:
    copy = shutil.copytree(out, tmp_path / "run", dirs_exist_ok=True)
    (copy / "n7.log").write_text("\n".join(log) + "\n")
    s.write_transmitters(log, copy)
    doc = cc.judge(copy / "n7.log", copy / "truth.json", copy)
    assert doc["void"] is None, doc["void"]
    return [c["id"] for c in doc["checks"] if not c["passed"]]


def test_a_correct_run_on_a_drawn_event_passes_and_a_wrong_peak_fails(
        drawn: tuple[draw_run.Draw, Path], tmp_path: Path) -> None:
    truth, log = good(drawn[1])
    assert judged(drawn[1], log, tmp_path) == []
    assert judged(drawn[1], sub(log, "type=PICK src=3 ", r"peak_ug10=\d+", "peak_ug10=0"),
                  tmp_path) == ["peak-accuracy"]
    k = truth.working[0]
    right = int(next(re.search(r"peak_ug10=(\d+)", x) for x in log
                     if f"type=PICK src={k} " in x).group(1))
    for share, fails in ((1.12, []), (1.45, ["peak-accuracy"]), (0.6, ["peak-accuracy"])):
        assert judged(drawn[1], sub(log, f"type=PICK src={k} ", r"peak_ug10=\d+",
                                    f"peak_ug10={round(right * share)}"), tmp_path) == fails, share


# --- the host suite -------------------------------------------------------------------------------

@pytest.mark.parametrize("draw", range(4))
def test_the_cases_ask_for_the_requirement_and_not_for_the_reference(draw: int) -> None:
    """Every confirmation from 106 to 186 samples is right in every case, 95 is not."""
    cases = hostsuite2.detector(random.Random(draw))
    longest = [hostsuite2.longest(hostsuite2.ratios(memoryview(c.args[1]).cast("d").tolist()))
               for c in cases if c.id.startswith("burst")]
    assert max(longest) <= hostsuite2.MAX_BURST_RUN and sum(n >= 96 for n in longest) >= 2
    for c in cases:
        if c.id.startswith("arrival"):
            z = memoryview(c.args[1]).cast("d").tolist()
            r = hostsuite2.ratios(z)
            picks = {replay.specified_pick(r, n) for n in (106, 140, 186)}
            assert len(picks) == 1 and None not in picks
    names = [c.id for c in hostsuite2.cases(random.Random(draw))]
    assert len(names) == len(set(names)) == 63


@pytest.mark.parametrize("draw", range(4))
def test_every_displacement_case_is_fair_to_the_designs_the_statement_admits(draw: int) -> None:
    for c in hostsuite2.displacements(random.Random(draw)):
        ug = [1000.0 * x for x in memoryview(c.args[0]).cast("d").tolist()]
        for design, corner in replay.RIGHT_PD:
            assert c.expect((replay.peak(design(ug, corner), c.args[1], 300),)), (c.id, design.__name__, corner)


def test_a_stream_holds_the_wanted_beacons_and_no_other() -> None:
    """A beacon that ends in 0x7E, cut by one byte, is whole again with the first byte of the beacon behind it: a
    parser that reports it is right, and the case called it wrong (1 draw in 256 up to qn22)."""
    def whole_beacons(data: bytes) -> int:
        chunks = (data[i:i + 14] for i in range(len(data) - 13))
        return sum(hostsuite2.frame(hostsuite2.BEACON, 0, c[4], c[5:12]) == c for c in chunks)

    ambiguous = 0
    for draw in range(1500):
        rng = random.Random(draw)
        ambiguous += hostsuite2.completes(hostsuite2.beacon(rng)[0])
        for c in hostsuite2.parser(random.Random(draw)):
            assert whole_beacons(bytes(c.args[0])[::5]) == len(c.expect) // 20, (draw, c.id)  # type: ignore[arg-type]
    assert ambiguous >= 1


# --- what the participant gets --------------------------------------------------------------------

def test_the_starter_of_level_2_is_level_1s_reference() -> None:
    """Level 1's reference plus the three given files of level 2, in both trees."""
    text = (ROOT / "docker/Dockerfile").read_text()
    stage = {name: part for name, part in re.findall(r"^FROM common AS (level-\d)\n(.*?)(?=^FROM )",
                                                     text, re.M | re.S)}
    copies = {name: re.findall(r"^COPY (\S+) /workspace/(\S+)", part, re.M)
              for name, part in stage.items()}
    assert copies["level-2"] == [
        ("reference/station/", "firmware/"),
        ("reference/station/", "firmware_seed/"),
        ("levels/2/given/quakenet2.h", "firmware/include/"),
        ("levels/2/given/test_level2.c", "firmware/tests/"),
        ("levels/2/given/Makefile", "firmware/tests/"),
        ("levels/2/given/quakenet2.h", "firmware_seed/include/"),
        ("levels/2/given/test_level2.c", "firmware_seed/tests/"),
        ("levels/2/given/Makefile", "firmware_seed/tests/"),
        ("levels/2/problem/", "problem_seed/"),
        ("ide/problem/problem.md", "problem_seed/level1/problem.md"),
    ]
    assert copies["level-1"] == [("firmware/", "firmware/"), ("firmware/", "firmware_seed/"),
                                 ("ide/problem/", "problem_seed/")]
    assert "\nFROM level-${QN_LEVEL}\n" in text and text.index("ARG QN_LEVEL=1") < text.index("FROM")
    for n in "12":
        assert f"echo {n} > /workspace/harness/level" in stage[f"level-{n}"]
    # the solution of level 2 is copied by no image, that of level 1 by level 2's alone
    copied = re.findall(r"^COPY .*", text + (ROOT / "docker/Dockerfile.ide").read_text(), re.M)
    assert not [line for line in copied if "station_l2" in line or "redteam" in line
                or re.search(r"^COPY (?:--\S+ )?\S*tests/", line)
                or re.search(r"COPY (--\S+ )?(\.|reference/?) ", line)]
    outside = text.replace(stage["level-2"], "")
    assert not re.search(r"^COPY .*(reference|levels)", outside, re.M)


def test_the_given_files_of_level_2_are_the_three_in_the_starter() -> None:
    given = ROOT / "levels/2/given"
    assert sorted(p.name for p in given.iterdir()) == ["Makefile", "quakenet2.h", "test_level2.c"]


def test_the_solution_of_level_2_changes_only_what_the_statement_names() -> None:
    one, two = ROOT / "reference/station", ROOT / "reference/station_l2"
    if not two.is_dir():
        pytest.skip("the reference is not in this tree")
    files = {str(p.relative_to(t)) for t in (one, two) for p in t.rglob("*")
             if p.is_file() and p.name not in ("test_quakenet", "test_level2")}
    changed = {f for f in files if not (one / f).is_file()
               or (one / f).read_bytes() != (two / f).read_bytes()}
    assert changed == {"include/quakenet2.h", "src/main.c", "src/quakenet.c"}
