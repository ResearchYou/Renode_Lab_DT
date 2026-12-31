"""grade.py from the emulated run on, with the host twin in the place of Renode."""

import json
import tempfile
from pathlib import Path

import labkit
import checks
import grade
import host_twin
import pytest
from labkit import Results
from vault_plan import Plan

ROOT = Path(__file__).resolve().parents[1]
SEED = 21
KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))


@pytest.fixture
def run(tmp_path, monkeypatch):
    for name in ("work", "out", "lib"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(grade, "WORK", tmp_path / "work")
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.setattr(grade, "HARNESS", ROOT / "trusted")

    def go(tree, spoil=lambda log: log, **ending):
        library = host_twin.build(tree, Path(tempfile.mkdtemp(dir=tmp_path / "lib")))

        def renode(script, log, **limits):
            assert (tmp_path / "work/script.txt").read_text() == Plan(SEED).text()
            assert limits["busy_limit"] == grade.BUSY_LIMIT == 0.6
            assert limits["cpu_budget_s"] == grade.CPU_BUDGET_S[1] and limits["timeout_s"] == grade.WALL_LIMIT_S
            (tmp_path / "work/front.log").write_text("\n".join(spoil(host_twin.log(library, Plan(SEED)))) + "\n")
            (tmp_path / "work/uart.log").write_text("PASS everything\n")
            Path(log).write_text("")
            return {"exit_code": 0, "end_reached": True, "planned_seconds": Plan(SEED).end / 1e6 + 0.05, "wall_seconds": 1.0, "cpu_seconds": 1.0, "timed_out": False,
                    "cpu_exceeded": False, "cpu_budget_seconds": grade.CPU_BUDGET_S[1], "busy": {}, "busy_last": {}, "busy_limit": grade.BUSY_LIMIT, **ending}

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


def cut_front(share: float):
    """The front's trusted log cut at a share of the plan."""
    return lambda log: [line for line in log if int(line.split()[1]) < share * Plan(SEED).end * 1e3]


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
    # labkit 1.6.1: the budget ran out after the end marker and the trusted END line, so the run
    # is complete and judged as a normal run.
    code, doc = run(reference, cpu_exceeded=True, exit_code=152)
    if KIT_VERSION >= (1, 6, 1):
        assert code == 0 and doc["passed"]
    else:
        assert code == 1 and verdicts(doc)["run-completes"] is False
    code, doc = run(reference, spoil=lambda log: [*log[:90], "FLOOD 5", log[-1]])
    assert code == 1 and verdicts(doc)["run-completes"] is False
    with pytest.raises(checks.EvidenceError):
        run(reference, spoil=lambda log: [line for line in log if not line.startswith("ENTRY") or " 7 " not in line])


def test_a_processor_budget_stop_at_0_3_of_the_plan_fails_the_firmware(run):
    """The front's log is cut at 0.3 of the plan: its last own-clock line says the run had not
    come half of its plan, so the processor budget stop is the firmware's (exit 1)."""
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=cut_front(0.3), cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert f"the limit is {grade.CPU_BUDGET_S[1]:.0f} s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_0_7_of_the_plan_is_void(run):
    """The front's log is cut at 0.7 of the plan: it had come more than half of its plan, so the
    processor budget stop is the platform's (void, exit 3), and nothing beyond the host checks is
    judged."""
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=cut_front(0.7), cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 3
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_a_missing_end_line_without_a_budget_stop_is_void(run):
    """The front's log without its END line and no budget stop: the front's own last timestamp is
    more than within_s before the plan, so the run is void (exit 3) even though end_reached is true."""
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=lambda log: log[:-1])
    assert code == 3
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_a_firmware_cannot_move_the_reached_time(run):
    """Lines that only answer the firmware (RESULT, BOLT, NV) at 0.9 of the plan do not move the
    reached time: only the front's own scheduled lines do, and they were cut at 0.3."""
    reference = ROOT / "reference/firmware-l1"

    def spoil(log):
        late = int(0.9 * Plan(SEED).end * 1e3)
        return [*cut_front(0.3)(log), f"RESULT {late} 1 1 -1 -1", f"BOLT {late + 1} 1", f"NV {late + 2} 22 00000000"]

    code, doc = run(reference, spoil=spoil, cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert f"the limit is {grade.CPU_BUDGET_S[1]:.0f} s" in row["detail"]


def test_a_processor_budget_stop_with_shares_under_the_limit_voids(run):
    """Marks were read and every share is at or under 60 %: the firmware slept, so the budget stop is the platform's (void)."""
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=cut_front(0.3), cpu_exceeded=True, exit_code=152, end_reached=False,
                    busy={"lock": 0.012}, busy_last={"lock": 0.012})
    assert code == 3
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None
    assert "at the pace marks was at or under 60 %" in row["detail"] and "run it again" in row["detail"]


def test_a_firmware_over_the_busy_limit_fails_the_run(run):
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=cut_front(0.1), exit_code=155, end_reached=False,
                    busy={"lock": 1.0}, busy_exceeded={"machine": "lock", "share": 1.0, "at": 23.3})
    assert code == 1
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is False
    assert "kept the processor of lock busy 100 % of the time, the limit is 60 %" in row["detail"]
    assert "stopped at 23.3 s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


def test_a_flood_stopped_by_the_busy_limit_fails_on_the_busy_limit(run):
    """A tight write loop is over 60 % busy: the busy stop is judged first; the FLOOD line is not reached."""
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=lambda log: [*log[:90], "FLOOD 5", log[-1]], exit_code=155, end_reached=False,
                    busy={"lock": 1.0}, busy_exceeded={"machine": "lock", "share": 1.0, "at": 7.0})
    assert code == 1
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is False and "kept the processor of lock busy" in row["detail"]
    assert "wrote to the hub without end" not in row["detail"]


def test_a_jump_to_nowhere_fails_the_run_and_names_the_address(run):
    reference = ROOT / "reference/firmware-l1"
    code, doc = run(reference, spoil=cut_front(0.02), exit_code=154, end_reached=False,
                    cpu_abort={"machine": "", "pc": "0x60000001", "line": "[ERROR] cpu: CPU abort [PC=0x60000001]"})
    assert code == 1
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is False and "0x60000001" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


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
