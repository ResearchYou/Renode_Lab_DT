"""The seed of a run: the same stimulus in C and Python, inside its ranges, unknown to n0, and a
recorded run is worth nothing for the next one."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_faults import native
from test_phase import load_gen_resc
from test_physics_checks import Sim
from test_sandbox import run as run_bms
from test_void import assert_void, copy, judge

REPO = Path(__file__).resolve().parents[3]
TRUSTED = REPO / "trusted"
sys.path[:0] = [str(TRUSTED / "tools"), str(TRUSTED / "common")]

import pack_ref  # noqa: E402
import stimulus  # noqa: E402

NODE_FAULT_TIMES = re.compile(r"\bF(4_START|4_END|5_AFTER|8_AFTER|9_AFTER)_US\b|\bF(7|10)_START_TICK\b|pack_default_params")


@pytest.fixture(scope="module")
def node(tmp_path_factory: pytest.TempPathFactory):
    exe = native(tmp_path_factory.mktemp("stim"), "test_stimulus")

    def read(words: list[int]) -> tuple[bool, list[int], list[tuple[float, float]]]:
        out = subprocess.run([exe, *map(str, words)], check=True, capture_output=True, text=True).stdout.splitlines()
        taken, *used = map(int, out[0].split())
        return bool(taken), used, [(float.fromhex(a), float.fromhex(b)) for a, b in map(str.split, out[1:])]

    return read


@pytest.mark.parametrize("seed", [0, 1, 7, stimulus.MAX_SEED])
def test_the_nodes_and_the_replay_use_the_same_numbers(node, seed: int) -> None:
    drawn = stimulus.draw(seed)
    taken, used, cells = node(drawn.words())
    assert taken and used == drawn.words()
    params = drawn.pack_params()
    assert cells == list(zip(params.cap_ah, params.soc0))


def test_without_good_words_a_node_keeps_the_fixed_stimulus(node) -> None:
    fixed = stimulus.draw(0)
    assert fixed.pack_params() == pack_ref.pack_default_params()
    broken = stimulus.draw(5).words()
    broken[3] += 1
    for words in ([], broken):
        taken, used, _cells = node(words)
        assert not taken and used == fixed.words()


def test_every_seed_stays_inside_the_ranges_of_the_statement() -> None:
    draws = [stimulus.draw(seed) for seed in range(1, 1001)]
    for s in draws:
        rated = [10_000 if i == pack_ref.PACK_AGED_CELL else 20_000 for i in range(16)]
        assert all(abs(mah - full) <= 0.03 * full for mah, full in zip(s.cap_mah, rated))
        ordinary = {e4 for i, e4 in enumerate(s.soc0_e4) if i not in (stimulus.HOT, stimulus.AGED, stimulus.UNEVEN)}
        assert s.soc0_e4[stimulus.UNEVEN] == min(ordinary) + 110
        assert s.f7_tick < s.plateau_tick and s.plateau_tick + pack_ref.PACK_PLATEAU_TICKS <= 3_455  # before the derating
        assert len(ordinary) == 1 and 6_900 <= min(ordinary) <= 7_000
        assert 1_700 <= s.soc0_e4[stimulus.HOT] - min(ordinary) <= 2_000
        assert 0 <= s.phase_us <= 99_900 and s.phase_us % 100 == 0
        # one fault at a time, and none in the rest or across a change of the demand it needs
        times = [s.f5_after_us, s.f8_after_us, s.f9_after_us, s.f4_start_us, s.f4_end_us,
                 s.f10_tick * 10_000, (s.f10_tick + 260) * 10_000, s.f7_start_us]
        assert all(b - a >= 150_000 for a, b in zip(times, times[1:]))
        assert s.f8_after_us <= 12_500_000 and 18_000_000 <= s.f9_after_us <= 19_300_000
    assert len({(s.f4_start_us, s.f5_after_us, s.f7_tick, *s.cap_mah) for s in draws}) == len(draws)


def test_the_node_sources_take_every_moved_value_from_the_seed() -> None:
    for path in [*(TRUSTED / "cmu/src").glob("*.[ch]"), TRUSTED / "pdu/src/main.c", TRUSTED / "tools/host_twin/twin.c"]:
        assert not NODE_FAULT_TIMES.search(path.read_text()), path


def test_the_participants_node_never_gets_the_seed() -> None:
    gen_resc = load_gen_resc()
    text = gen_resc.build_script(Path("cmu.elf"), Path("pdu.elf"), Path("bmu.elf"), True, False, 41.0,
                                 Path("/tmp/vc-seed-test"), 0, 77).text()
    machines = {m[1]: m[2] for m in re.finditer(r'mach create "(n\d)"(.*?)(?=mach create|\Z)', text, re.S)}
    for name, body in machines.items():
        words = [int(v) for v in re.findall(r"WriteDoubleWord 0x080FC0(?!00)[0-9A-F]{2} (\d+)", body)]
        assert words == ([] if name == "n0" else stimulus.draw(77).words()), name


def test_the_seed_is_drawn_after_the_build(tmp_path: Path) -> None:
    seeds = set()
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        code, _calls, work = run_bms(tmp_path / name)
        seed = int((work / "seed").read_text())
        assert code == 0 and seed > 0 and int((work / "phase").read_text()) == stimulus.draw(seed).phase_us
        seeds.add(seed)
    assert len(seeds) == 2
    (tmp_path / "red").mkdir()
    assert not (run_bms(tmp_path / "red", BUILD_EXIT="1")[2] / "seed").exists()


@pytest.mark.parametrize("env, seed, phase", [
    ({"BMS_SEED": "9"}, 9, None), ({"BMS_PHASE_US": "300"}, 0, 300), ({"BMS_SEED": "9", "BMS_PHASE_US": "0"}, 9, 0),
    ({"BMS_SEED": "0"}, 0, 0),
])
def test_a_run_can_be_repeated(tmp_path: Path, env: dict[str, str], seed: int, phase: int | None) -> None:
    _code, _calls, work = run_bms(tmp_path, **env)
    want = stimulus.draw(seed).phase_us if phase is None else phase
    assert (int((work / "seed").read_text()), int((work / "phase").read_text())) == (seed, want)


@pytest.fixture(scope="module")
def whole_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("whole")
    Sim("good").write(directory)
    return directory


def stamped(run: Path, to: Path, lines: dict[str, str]) -> Path:
    return copy(run, to, lambda name, text: lines.get(name, lines["*"]) + "\n" + text)


@pytest.mark.parametrize("odd, reason", [
    ({}, None),
    ({"n3.log": "STIM seed=4 sum=00000000"}, "do not agree"),
    ({"n5.log": ""}, "do not agree"),
    ({"*": "STIM seed=0 sum=00000000"}, "did not use the stimulus"),
    ({"*": f"STIM seed=6 sum={stimulus.draw(6).words()[-1]:08x}"}, "did not use seed 0 of this run"),
])
def test_a_node_with_another_stimulus_makes_the_run_void(whole_run, tmp_path, monkeypatch, odd, reason) -> None:
    from test_phase import renode_run

    good = {"*": f"STIM seed=0 sum={stimulus.draw(0).words()[-1]:08x}"}
    dump = stamped(whole_run, tmp_path / "dump", good | odd)
    code, doc = judge(tmp_path, monkeypatch, dump, "--renode-run", renode_run(tmp_path), "--phase-us", "0", "--seed", "0")
    if reason is None:
        assert code == 1 and doc["void"] is False and doc["run"]["seed"] == 0
    else:
        assert_void(code, doc, reason)


def twin(tree: str, seed: int, mutant: str = "") -> set[str]:
    env = dict(os.environ, TWIN_SEED=str(seed), PYTHONDONTWRITEBYTECODE="1")
    if mutant:
        env["TWIN_PATCH"] = str(TRUSTED / f"mutations/{mutant}.patch")
    done = subprocess.run(["sh", TRUSTED / "tools/host_twin/twin.sh", REPO / tree], env=env,
                          capture_output=True, text=True, check=False)
    assert len(re.findall(r"^[a-z-]+: (?:PASS|FAIL)", done.stdout, re.M)) == 17, done.stdout + done.stderr
    return set(re.findall(r"^([a-z-]+): FAIL", done.stdout, re.M))


@pytest.mark.skipif(shutil.which("cc") is None, reason="needs a native C compiler")
@pytest.mark.parametrize("seed", [9, 22])  # the largest and the smallest SoC error of seeds 1 to 40
def test_the_reference_passes_any_seed_and_a_recording_only_its_own(seed: int) -> None:
    assert twin("reference/firmware", seed) == set()
    assert "limits-table" in twin("redteam/replay_table", seed)


@pytest.mark.skipif(shutil.which("patch") is None or shutil.which("cc") is None, reason="needs patch and a C compiler")
@pytest.mark.parametrize("mutant, check", [("near_balance_5mv", "balancing"), ("near_open_current_52a", "contactor-under-load")])
def test_a_drawn_seed_offers_the_value_next_to_the_rule(mutant: str, check: str) -> None:
    assert check not in twin("reference/firmware", 0, mutant)  # seed 0 has neither value
    assert check in twin("reference/firmware", 7, mutant)
