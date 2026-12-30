"""The three levels: sizes, starters, tables, and what goes into the image."""
import re
import shutil
import subprocess

import host_matrix
import lab_results
import pytest
import run_local
import yaml
from conftest import ROOT

SCENARIO = yaml.safe_load((ROOT / "scenario.yaml").read_text())


def files(tree):
    return {p.relative_to(ROOT / tree) for p in (ROOT / tree).rglob("*") if p.is_file()}


@pytest.mark.parametrize("level", lab_results.LEVELS)
def test_a_level_is_at_most_250_typed_lines(level):
    diff = subprocess.run(["git", "diff", "--no-index", "--numstat", host_matrix.STARTERS[level], host_matrix.TREES[level]],
                          cwd=ROOT, capture_output=True, text=True).stdout
    changed = sum(int(row.split("\t")[0]) + int(row.split("\t")[1]) for row in diff.splitlines())
    assert 60 < changed <= 250


@pytest.mark.parametrize("level", lab_results.LEVELS)
def test_a_starter_holds_the_reference_of_the_level_before(level):
    """And says so: the reference of level N is the starter of level N+1."""
    assert files(host_matrix.STARTERS[level]) == files(host_matrix.TREES[level])
    if level < 3:
        assert host_matrix.TREES[level] == host_matrix.STARTERS[level + 1]


@pytest.mark.parametrize("level", [1, 2])
def test_no_starter_gives_away_a_later_level(level):
    text = "".join((ROOT / host_matrix.STARTERS[level] / f"src/{name}.c").read_text() for name in ("gw_uds", "gw_isotp", "main"))
    assert "gw_seedkey_compute" not in text and "GW_UDS_NRC_EXCEEDED_ATTEMPTS" not in text
    assert "tx->block_size" not in text or level > 2


@pytest.mark.parametrize("level", lab_results.LEVELS)
def test_the_host_suite_takes_the_reference_and_not_the_starter(level):
    assert run_local.run(ROOT / host_matrix.TREES[level], level).ok
    assert not run_local.run(ROOT / host_matrix.STARTERS[level], level).ok


def test_a_transmitter_may_wait_after_its_last_frame(tmp_path):
    """A last frame that also fills its block may leave the waiting flag set: a loop that asks for `done`
    first never sees it. A persona of the round on vg09-l2 wrote it so and was refused."""
    tree = shutil.copytree(ROOT / host_matrix.TREES[2], tmp_path / "tree")
    source = tree / "src/gw_isotp.c"
    text = source.read_text()
    assert text.count("} else if (tx->block_size > 0u") == 1
    source.write_text(text.replace("} else if (tx->block_size > 0u", "}\n        if (tx->block_size > 0u"))
    assert run_local.run(tree, 2).ok
    # The same flag before the last frame is the rule itself.
    source.write_text(text.replace("tx->block_sent >= tx->block_size", "tx->block_sent > tx->block_size"))
    assert not run_local.run(tree, 2).ok


def test_scenario_yaml_says_what_the_grader_does():
    assert list(SCENARIO["levels"]) == list(lab_results.LEVELS)
    assert SCENARIO["checks"] == lab_results.ids(3)
    assert SCENARIO["baseline"] == {level: list(lab_results.STARTER_BASELINE) for level in lab_results.LEVELS}


def test_the_image_has_no_solution_and_no_mutants():
    copied = re.findall(r"^COPY (.*)$", (ROOT / "docker/Dockerfile").read_text(), re.M)
    assert copied and not [line for line in copied if re.search(r"reference|mutations|redteam|twin|tests|trusted/ ", line)]


@pytest.mark.parametrize("level", lab_results.LEVELS)
def test_the_statement_of_a_level(level):
    """The common part and the levels so far; nothing of a later level."""
    assert "@LEVEL@" in (ROOT / "ide/problem/problem.md").read_text()
    text = (ROOT / f"ide/problem/level-{level}.md").read_text()
    assert text.startswith(f"\n## Level {level}: ")
