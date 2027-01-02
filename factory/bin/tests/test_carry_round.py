"""carry_round.py: when a persona round on one image counts for another."""
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import carry_round as cr  # noqa: E402

SOURCE = {"image": "demo", "personas": "demo", "replay": {"seed": "DEMO_SEED"}}
HOST_RED = [{"id": "native-tests", "passed": False}, {"id": "answers", "passed": False, "detail": "not run: the host suite failed"}]
TWIN_RED = [{"id": "native-tests", "passed": True}, {"id": "answers", "passed": False, "detail": "5 of 9"}]
GREEN = [{"id": "native-tests", "passed": True}, {"id": "answers", "passed": True}]


def surface(root: Path, tag: str, statement: str = "read this") -> Path:
    for name, text in (("problem/problem.md", statement), ("firmware/src/main.c", "int main;"), (".extracted", tag)):
        path = root / f"demo-{tag}" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root / f"demo-{tag}"


def session(tmp_path: Path, persona: str, runs: list[tuple[list[dict], dict]], mode: str = "solve", **summary: object) -> None:
    name = f"d1--{persona}--20260101T000000Z"
    folder = tmp_path / "sessions" / name / "private"
    doc = {"image": "renode-lab/demo:d1", "persona": {"id": persona, "mode": mode},
           "runs": [{"passed": all(c["passed"] for c in checks)} for checks, _ in runs], **summary}
    for place in (folder, tmp_path / "results/personas/demo" / name):
        place.mkdir(parents=True)
        (place / "summary.json").write_text(json.dumps(doc))
    for n, (checks, run) in enumerate(runs, 1):
        out = folder / f"runs/r{n:02d}"
        (out / "output/output").mkdir(parents=True)
        (out / "output/output/results.json").write_text(json.dumps(
            {"checks": checks, "passed": all(c["passed"] for c in checks), "run": run}))
        (out / "main.c").write_text(f"{persona} {n}")
        with tarfile.open(out / "firmware.tgz", "w:gz") as archive:
            archive.add(out / "main.c", "src/main.c")


@pytest.fixture
def world(tmp_path):
    session(tmp_path, "ana", [(HOST_RED, {}), (TWIN_RED, {"seed": 7}), (GREEN, {"seed": 8})])
    session(tmp_path, "bob", [(GREEN, {"seeds": [3, 4]})])
    session(tmp_path, "eve", [(GREEN, {"seed": 9})], mode="red-team")
    surface(tmp_path, "d1")
    surface(tmp_path, "d2")
    return tmp_path


def pack(world: Path, new: str = "d2") -> list[dict]:
    return cr.pack(world / "out", "demo", SOURCE, "d1", new, world / "sessions", world / "results",
                   (world / "demo-d1", world / f"demo-{new}"))


def fly(world: Path, rows: dict[str, tuple[str, str]]) -> dict:
    table = world / "out/runs/p1/table.tsv"
    table.parent.mkdir(parents=True)
    table.write_text("label\texit\tverdict\tfailed\n" + "".join(f"{k}\t0\t{v}\t{f}\n" for k, (v, f) in rows.items()))
    return cr.report(world / "out")


SAME = {"ana-r01@any": ("fail", "native-tests"), "ana-r02@s7": ("fail", "answers"), "ana-r03@s8": ("pass", "-"),
        "bob-r01@s3": ("pass", "-"), "bob-r01@s4": ("pass", "-")}


def test_one_row_per_judged_run_and_seed(world):
    assert len(pack(world)) == 4  # the red-team session is not the round
    rows = (world / "out/ROWS.tsv").read_text().splitlines()[1:]
    assert rows == ["ana-r01@any\tana-r01\t", "ana-r02@s7\tana-r02\tDEMO_SEED=7", "ana-r03@s8\tana-r03\tDEMO_SEED=8",
                    "bob-r01@s3\tbob-r01\tDEMO_SEED=3", "bob-r01@s4\tbob-r01\tDEMO_SEED=4"]
    assert (world / "out/ana-r02/src/main.c").read_text() == "ana 2"


def test_the_switch_a_seed_needs_stands_beside_it(world):
    named = SOURCE | {"replay": {"seed": "DEMO_SEED", "seed_with": "DEMO_MATRIX=1"}}
    cr.pack(world / "out", "demo", named, "d1", "d2", world / "sessions", world / "results", (world / "demo-d1", world / "demo-d2"))
    rows = (world / "out/ROWS.tsv").read_text().splitlines()[1:]
    assert rows[:2] == ["ana-r01@any\tana-r01\t", "ana-r02@s7\tana-r02\tDEMO_SEED=7 DEMO_MATRIX=1"]


def test_a_seed_under_another_name_is_flown_again_and_never_dropped(tmp_path):
    session(tmp_path, "ana", [(GREEN, {"demo_seed": 1220987686, "demo_phase_us": 7686})])
    surface(tmp_path, "d1")
    surface(tmp_path, "d2")
    with pytest.raises(cr.CarryError, match="demo_seed and no seed"):
        pack(tmp_path)
    named = SOURCE | {"replay": {"seed": "DEMO_SEED", "seed_key": "demo_seed"}}
    cr.pack(tmp_path / "again", "demo", named, "d1", "d2", tmp_path / "sessions", tmp_path / "results",
            (tmp_path / "demo-d1", tmp_path / "demo-d2"))
    assert (tmp_path / "again/ROWS.tsv").read_text().splitlines()[1:] == ["ana-r01@s1220987686\tana-r01\tDEMO_SEED=1220987686"]


def test_a_submission_of_sources_only_gets_the_empty_build_file_lab_batch_asks_for(world):
    rows = pack(world)
    assert rows and all((world / "out" / row["label"] / "CMakeLists.txt").read_text() == "" for row in rows)


def test_another_statement_is_refused(world):
    surface(world, "d3", "read this instead")
    with pytest.raises(cr.CarryError, match="sees something else on the new image: problem/problem.md"):
        pack(world, "d3")
    assert not (world / "out").exists()


def test_a_missing_surface_is_an_error(world):
    with pytest.raises(cr.CarryError, match="extract it"):
        pack(world, "d9")


def test_a_run_missing_on_disk_is_an_error(world):
    (world / "sessions/d1--ana--20260101T000000Z/private/runs/r02/firmware.tgz").unlink()
    with pytest.raises(cr.CarryError, match="r02: no results.json or no firmware.tgz"):
        pack(world)


def test_a_round_whose_runs_all_repeat_is_carried(world):
    pack(world)
    doc = fly(world, SAME)
    assert (doc["carried"], doc["same"], doc["judged_runs"], doc["differs"]) == (True, 4, 4, [])


@pytest.mark.parametrize("change, now", [
    ({"ana-r03@s8": ("fail", "answers")}, "fail"),            # a pass that fails now
    ({"ana-r02@s7": ("fail", "answers,native-tests")}, "fail"),  # another reason
    ({"bob-r01@s4": ("fail", "answers")}, "fail"),            # one seed of two
    ({"bob-r01@s4": ("void", "-")}, "void"),
])
def test_one_run_that_does_not_repeat_stops_it(world, change, now):
    pack(world)
    doc = fly(world, SAME | change)
    assert (doc["carried"], doc["same"], [d["now"] for d in doc["differs"]]) == (False, 3, [now])


TWIN_GREEN = {"ana-r02@s7": ("pass", "-")}  # the check `answers` had refused a right submission


def test_a_repaired_check_ends_the_session_where_its_run_passes_now(world):
    pack(world)
    flown = {k: v for k, v in (SAME | TWIN_GREEN).items() if not k.startswith("ana-r03")}  # what followed was never written
    assert not fly(world, flown)["carried"]
    doc = cr.report(world / "out", {"answers": "1 ms at the edge"})
    assert (doc["carried"], doc["same"], doc["judged_runs"], doc["left_out"], doc["differs"]) == (True, 2, 3, 1, [])
    assert doc["ended_sooner"] == [{"session": "d1--ana--20260101T000000Z", "run": "ana-r02", "failed_then": ["answers"]}]
    assert doc["repaired"] == {"answers": "1 ms at the edge"}


@pytest.mark.parametrize("change, repaired", [
    (TWIN_GREEN, {"native-tests": "why"}),                       # it had failed in a check nobody repaired
    ({"ana-r02@s7": ("fail", "native-tests")}, {"answers": "why"}),  # it fails still, for something else
    (TWIN_GREEN | {"bob-r01@s3": ("fail", "answers")}, {"answers": "why"}),  # a pass that fails now
    (TWIN_GREEN | {"ana-r01@any": ("fail", "answers")}, {"answers": "why"}),  # the session went another way before
])
def test_a_repaired_check_excuses_nothing_else(world, change, repaired):
    pack(world)
    fly(world, SAME | change)
    assert not cr.report(world / "out", repaired)["carried"]


def test_a_repair_needs_its_reason(world, capsys):
    pack(world)
    fly(world, SAME | TWIN_GREEN)
    command = ["--results", str(world / "results"), "report", str(world / "out"), "--repaired"]
    assert cr.main([*command, "answers"]) == 2 and "needs CHECK=REASON" in capsys.readouterr().err
    assert cr.main([*command, "answers=1 ms at the edge"]) == 0
    assert "ana-r02: fail ['answers'] -> pass, the session ends there" in capsys.readouterr().out


def test_a_row_that_did_not_fly_stops_it(world):
    pack(world)
    doc = fly(world, {k: v for k, v in SAME.items() if k != "bob-r01@s4"})
    assert not doc["carried"] and doc["differs"][0]["now"] == "not flown"


def test_a_changed_surface_gives_a_regression_run_and_no_carried_round(world, capsys):
    surface(world, "d3", "read this instead")
    args = (world / "out", "demo", SOURCE, "d1", "d3", world / "sessions", world / "results", (world / "demo-d1", world / "demo-d3"))
    assert len(cr.pack(*args, changed=True)) == 4
    doc = fly(world, SAME)
    assert (doc["schema"], doc["carried"], doc["same"]) == ("persona.regression/1", False, 4)
    assert cr.main(["--results", str(world / "results"), "report", str(world / "out")]) == 0
    assert "4 of 4 judged runs repeat; regression only" in capsys.readouterr().out
    assert (world / "out/REGRESSION.json").is_file()
    assert not list((world / "results").rglob("carried-*.json"))


def test_a_reworded_statement_is_carried_with_its_reason(world, capsys):
    surface(world, "d3", "read this instead")
    args = (world / "out", "demo", SOURCE, "d1", "d3", world / "sessions", world / "results", (world / "demo-d1", world / "demo-d3"))
    assert len(cr.pack(*args, reason="how a run ends")) == 4
    doc = fly(world, SAME)
    assert (doc["schema"], doc["carried"]) == ("persona.carried/1", True)
    assert doc["reworded"] == {"files": ["problem/problem.md"], "lines": 2, "reason": "how a run ends"}
    assert cr.main(["--results", str(world / "results"), "report", str(world / "out")]) == 0
    assert list((world / "results").rglob("carried-d3.json")) and not (world / "out/REGRESSION.json").exists()


def test_the_note_on_the_run_may_repeat_the_new_budget(world):
    surface(world, "d3", "read this instead")
    for tag, budget in (("d1", 1200), ("d3", 860)):
        (world / f"demo-{tag}/renode").mkdir(exist_ok=True)
        (world / f"demo-{tag}/renode/README.md").write_text(f"a processor budget of {budget} s\n")
    args = (world / "out", "demo", SOURCE, "d1", "d3", world / "sessions", world / "results", (world / "demo-d1", world / "demo-d3"))
    assert len(cr.pack(*args, reason="the budget of a run")) == 4
    assert fly(world, SAME)["reworded"] == {"files": ["problem/problem.md", "renode/README.md"], "lines": 4, "reason": "the budget of a run"}


@pytest.mark.parametrize("statement, code, reason, why", [
    ("read this", "int main2;", "words", "more than the statement's words differs: firmware/src/main.c"),
    ("\n".join(map(str, range(41))), "int main;", "words", "42 lines of the statement differ"),
    ("read that", "int main;", " ", "needs the reason"),
])
def test_what_is_not_only_words_is_refused(world, statement, code, reason, why):
    surface(world, "d3", statement)
    (world / "demo-d3/firmware/src/main.c").write_text(code)
    with pytest.raises(cr.CarryError, match=why):
        cr.pack(world / "out", "demo", SOURCE, "d1", "d3", world / "sessions", world / "results",
                (world / "demo-d1", world / "demo-d3"), reason=reason)


def test_changed_on_equal_surfaces_is_refused(world):
    with pytest.raises(cr.CarryError, match="without --changed"):
        cr.pack(world / "out", "demo", SOURCE, "d1", "d2", world / "sessions", world / "results",
                (world / "demo-d1", world / "demo-d2"), changed=True)
