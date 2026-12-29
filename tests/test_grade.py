"""grade.py from the emulated run on, with the host twin in the place of Renode."""

import json
import tempfile
from pathlib import Path

import checks
import grade
import host_twin
import pytest
from labkit import Results
from vault_plan import Plan

ROOT = Path(__file__).resolve().parents[1]
SEED = 21


@pytest.fixture
def run(tmp_path, monkeypatch):
    for name in ("work", "out", "lib"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(grade, "WORK", tmp_path / "work")
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.setattr(grade, "HARNESS", ROOT / "trusted")

    def go(tree, spoil=lambda log: log, **ending):
        library = host_twin.build(tree, Path(tempfile.mkdtemp(dir=tmp_path / "lib")))

        def renode(script, log, **_limits):
            assert (tmp_path / "work/script.txt").read_text() == Plan(SEED).text()
            (tmp_path / "work/front.log").write_text("\n".join(spoil(host_twin.log(library, Plan(SEED)))) + "\n")
            (tmp_path / "work/uart.log").write_text("PASS everything\n")
            Path(log).write_text("")
            return {"exit_code": 0, "end_reached": True, "planned_seconds": 230.0, "wall_seconds": 1.0, "cpu_seconds": 1.0, "timed_out": False,
                    "cpu_exceeded": False, "cpu_budget_seconds": 300, **ending}

        monkeypatch.setattr(grade, "run_renode", renode)
        results = Results("pinvault", "t")
        for name in ("build", "native-tests", "trusted-inputs"):
            results.check(name, name, True)
        code = grade.emulate(results, SEED)
        code = results.write(tmp_path / "out") if code is None else code
        return code, json.loads((tmp_path / "out/results.json").read_text())

    return go


def verdicts(document):
    return {c["id"]: c["passed"] for c in document["checks"]}


def test_reference_passes_with_a_report(run):
    code, doc = run(ROOT / "reference/firmware-l1")
    assert code == 0 and doc["passed"] and set(verdicts(doc)) == set(checks.ids(1))
    assert doc["windows"] and doc["series"] and doc["metrics"]


def test_starter_fails_every_check_of_the_run_but_completes(run):
    code, doc = run(ROOT / "firmware")
    got = verdicts(doc)
    assert code == 1 and got["run-completes"] and not any(got[c] for c in checks.RUN_CHECKS)
    assert all(c["expected"] and c["actual"] and c["see"] for c in doc["checks"] if not c["passed"])


def test_what_ends_a_run_early(run):
    reference = ROOT / "reference/firmware-l1"
    assert run(reference, spoil=lambda log: log[:-1])[0] == 3  # the front did not reach its end
    assert run(reference, exit_code=1)[0] == 3
    code, doc = run(reference, cpu_exceeded=True, exit_code=152)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    code, doc = run(reference, spoil=lambda log: [*log[:90], "FLOOD 5", log[-1]])
    assert code == 1 and verdicts(doc)["run-completes"] is False
    with pytest.raises(checks.EvidenceError):
        run(reference, spoil=lambda log: [line for line in log if not line.startswith("ENTRY") or " 7 " not in line])


@pytest.mark.parametrize("setting", ["1", ""])
def test_the_matrix_switch_is_in_the_results(monkeypatch, tmp_path, setting):
    """PV_RUN_ANYWAY goes past a red suite, so whoever reads the results must see that it was set."""
    monkeypatch.setenv("PV_RUN_ANYWAY", setting)
    monkeypatch.setenv("PV_SEED", "5")
    monkeypatch.setattr(grade, "WORK", tmp_path / "work")
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.setattr(grade, "assemble", lambda work: work)
    monkeypatch.setattr(grade, "HARNESS", ROOT / "trusted")
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(grade.Manifest, "take", classmethod(lambda cls, *a, **k: type("M", (), {"check": lambda self, r: True})()))
    monkeypatch.setattr(grade, "participant_steps", lambda results, app, cases, run_anyway: "" if run_anyway else "host suite")
    monkeypatch.setattr(grade, "emulate", lambda results, seed: None)
    monkeypatch.setattr(Results, "firmware", lambda self, path: None)
    grade.main()
    text = (tmp_path / "out/results.json").read_text()
    assert ('"run_anyway": true' in text) == (setting == "1")
    doc = json.loads(text)
    assert doc["run"]["matrix_only"] == (
        "PV_RUN_ANYWAY=1: a red host suite does not end this run" if setting == "1" else "")
