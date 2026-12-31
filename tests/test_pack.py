"""The pack command: every applicable EXPECTED row at its settings, host_twin's trees, the same pack twice."""

from __future__ import annotations

import collections
import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(HERE), str(KIT)]
import pack  # noqa: E402

host_twin = pack.host_twin
LEVELS = (1, 2)
MUTANT = {1: "short_level", 2: "bus_beat_by_two"}


def run_pack(level: int, out: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(KIT), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, str(HERE / "pack.py"), str(level), str(out)],
                          env=env, capture_output=True, text=True)


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    base = tmp_path_factory.mktemp("pack")
    out = {}
    for level in LEVELS:
        out[level] = (base / f"l{level}-a", base / f"l{level}-b")
        for folder in out[level]:
            done = run_pack(level, folder)
            assert done.returncode == 0, done.stdout + done.stderr
    return out


def read_rows(out: Path) -> dict[str, tuple[str, str]]:
    lines = [line.split("\t") for line in (out / "ROWS.tsv").read_text().splitlines() if not line.startswith("#")]
    rows = {label: (tree, env) for label, tree, env in lines}
    assert len(rows) == len(lines)
    return rows


def contents(root: Path) -> dict[str, bytes]:
    return {rel: path.read_bytes() for rel, path in pack.files_of(root).items()}


def materialize(out: Path, label: str) -> dict[str, bytes]:
    spec = read_rows(out)[label][0]
    if "=" not in spec:
        return contents(out / spec)
    parts = dict(item.split("=") for item in spec.split())
    files = contents(out / parts["base"])
    doomed = out / parts["overlay"] / pack.DELETE_LIST
    for name in doomed.read_text().splitlines() if doomed.is_file() else []:
        del files[name]
    return {**files, **contents(out / parts["overlay"])}


@pytest.mark.parametrize("level", LEVELS)
def test_rows_are_expected_at_their_settings(level: int, packs) -> None:
    rows = read_rows(packs[level][0])
    flown: dict[str, set[str]] = collections.defaultdict(set)
    for label in rows:
        name, _, setting = label.partition("@")
        flown[name].add(setting)
    want = {name: row for name, row in pack.expected_rows(level).items() if row.declared != "not-applicable"}
    assert set(flown) == {*want, "reference", "starter"}
    for name in want:
        if name in ("open_loop", "open_loop_skip", "dose_tape"):
            assert flown[name] == {"s1", "s288545019"}, name
        elif name in ("second", "waits_long", "waits_short", "by_the_hints"):
            assert flown[name] == {"p0", "p211", "s288545019"}, name
        elif name == "last_row_first":
            assert flown[name] == {"p0", "p211", "s288545019", "s1716087199"}
        elif name in ("text_alone_a", "text_alone_b", "ends_of_the_pauses"):
            assert flown[name] == {"p0", "p211", "s288545019", "s1", "s2"}, name
        else:
            assert flown[name] == {"p0", "p211"}, name
    assert flown["reference"] == {"p0", "p0-again", "p211", "s288545019"}
    assert flown["starter"] == {"p0", "p211"}
    assert rows["reference@p0"] == rows["reference@p0-again"] == ("base", "AQL_SEED=1 AQL_PHASE_MS=0")
    for label, (_, env) in rows.items():
        setting = label.partition("@")[2].removesuffix("-again")
        key = "AQL_PHASE_MS" if setting.startswith("p") else "AQL_SEED"
        assert f"{key}={setting[1:]}" in env.split(), label


def test_the_tables_name_expected_rows() -> None:
    rows = {**pack.expected_rows(1), **pack.expected_rows(2)}
    assert set(pack.FIXED_SEEDS) == {name for name, row in rows.items() if row.note.startswith("at seeds")}
    for name in pack.FIXED_SEEDS:
        assert rows[name].note.startswith("at seeds 1 and 288545019 only"), name
    for name in pack.SEEDED_SOLUTIONS:
        assert rows[name].declared == rows["darius"].declared, name


def test_a_row_without_a_tree_is_an_error(tmp_path: Path, monkeypatch) -> None:
    text = pack.EXPECTED.read_text().replace("[level 2]", "[level 2]\nnobody_wrote_it: pass")
    (tmp_path / "EXPECTED").write_text(text)
    monkeypatch.setattr(pack, "EXPECTED", tmp_path / "EXPECTED")
    assert pack.main(["2", str(tmp_path / "out")]) == 1
    with pytest.raises(pack.PackError, match="row nobody_wrote_it: no tree"):
        pack.row_tree(2, "nobody_wrote_it", tmp_path / "tree")


def test_out_must_be_empty(tmp_path: Path) -> None:
    (tmp_path / "left").write_text("x")
    assert run_pack(1, tmp_path).returncode == 2


@pytest.mark.parametrize("level", LEVELS)
def test_a_mutant_is_host_twins_own_tree(level: int, packs, tmp_path: Path) -> None:
    name = MUTANT[level]
    bench = host_twin.Bench()
    try:
        plc = bench.plc(host_twin.base_tree(name), [host_twin.MUTATIONS / f"{name}.patch"])
        assert materialize(packs[level][0], f"{name}@p0") == contents(plc.parent / "fw")
    finally:
        bench.close()


def test_the_level_2_starter_and_second_solution_are_host_twins(packs, tmp_path: Path) -> None:
    out = packs[2][0]
    assert materialize(out, "starter@p0") == contents(host_twin.level2_tree(tmp_path / "starter"))
    second = host_twin.level2_tree(tmp_path / "second", host_twin.HERE / "level2_alt")
    assert materialize(out, "second@p0") == contents(second)


@pytest.mark.parametrize("level", LEVELS)
def test_two_runs_give_the_same_pack(level: int, packs) -> None:
    first, second = packs[level]
    done = subprocess.run(["diff", "-r", str(first), str(second)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout
    assert str(ROOT) not in (first / "ROWS.tsv").read_text()
