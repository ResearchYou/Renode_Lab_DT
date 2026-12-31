"""grade.py's ending, with a whole reference run's logs in the place of Renode.

The fixture logs are tests/fixtures/cs09, the reference flight test_validator.py judges; the
fixture replaces run_renode (and gen_resc.generate, which only writes the Renode script), so the
real grade.emulate and completion.judge run without Renode.
"""

import gzip
import json
from pathlib import Path

import pytest

import labkit
import grade
from labkit import Results

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/cs09"
SEED = 1
LEVEL = 2
PLAN_END_MS = 108836
KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))


@pytest.fixture
def run(tmp_path, monkeypatch):
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir()
    out.mkdir()
    monkeypatch.setattr(grade, "WORK", work)
    monkeypatch.setattr(grade, "OUT", out)
    base = {name: gzip.decompress((FIXTURE / f"{name}.gz").read_bytes()).decode("utf-8")
            for name in ("bus.log", "radio.log", "driver.log", "plan.json")}
    plan = json.loads(base["plan.json"])
    assert (plan["seed"], plan["level"]) == (SEED, LEVEL)
    assert plan["end_ms"] == PLAN_END_MS
    planned_s = PLAN_END_MS / 1000.0 + 0.3  # run_for(end_ms / 1000 + EXTRA_S)

    def generate(seed, level, out_dir, **_kw):
        assert (seed, level) == (SEED, LEVEL)
        resc = out_dir / "run.resc"
        resc.write_text("# the test fixture stands in for Renode\n", encoding="utf-8")
        return resc

    def go(spoil=lambda logs: logs, **ending):
        def renode(script, log, **_limits):
            logs = spoil(dict(base))
            for name in ("bus.log", "radio.log", "driver.log", "plan.json"):
                (work / name).write_text(logs[name], encoding="utf-8")
            Path(log).write_text("", encoding="utf-8")
            return {"exit_code": 0, "end_reached": True, "planned_seconds": planned_s,
                    "wall_seconds": 1.0, "cpu_seconds": 1.0, "timed_out": False,
                    "cpu_exceeded": False, "cpu_budget_seconds": 300, **ending}

        monkeypatch.setattr(grade, "run_renode", renode)
        monkeypatch.setattr(grade.gen_resc, "generate", generate)
        results = Results("carpatsat", "CarpatSat", variant=f"level-{LEVEL}")
        for name in ("build", "native-tests", "trusted-inputs"):
            results.check(name, name, True)
        code = grade.emulate(results, LEVEL, SEED)
        code = results.write(out) if code is None else code
        return code, json.loads((out / "results.json").read_text())

    return go


def verdicts(document):
    return {check["id"]: check["passed"] for check in document["checks"]}


def cut(share: float):
    """Every trusted log cut at a share of the plan."""
    def spoil(logs):
        for name in ("bus.log", "radio.log"):
            logs[name] = "\n".join(
                line for line in logs[name].splitlines()
                if int(line.split()[0]) < share * PLAN_END_MS) + "\n"
        return logs
    return spoil


def test_a_whole_reference_run_is_complete(run):
    code, doc = run()
    assert code == 0 and doc["passed"]
    assert verdicts(doc)["run-completes"] is True


def test_a_processor_budget_stop_at_0_3_of_the_plan_fails_the_firmware(run):
    """Every trusted log is cut at 0.3 of the plan: the bus node's own EPS stamps say the run had
    not come half of its plan, so the processor budget stop is the firmware's (exit 1)."""
    code, doc = run(spoil=cut(0.3), cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "the limit is 300 s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_0_7_of_the_plan_is_void(run):
    """Every trusted log is cut at 0.7 of the plan: the bus node's own EPS stamps say the run had
    come more than half of its plan, so the processor budget stop is the platform's (void, exit 3)."""
    code, doc = run(spoil=cut(0.7), cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 3
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_a_bus_log_without_its_end_line_still_fails_without_a_budget_stop(run):
    """The bus log keeps its EPS stamps through the planned end but lost its END line: the end=
    requirement still holds, so the run is the firmware's (exit 1)."""
    def spoil(logs):
        logs["bus.log"] = "\n".join(
            line for line in logs["bus.log"].splitlines() if " END txerr=" not in line) + "\n"
        return logs

    code, doc = run(spoil=spoil)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "the bus log did not log its end" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


def test_an_abort_on_the_obc_fails_run_completes_with_its_address(run):
    code, doc = run(cpu_abort={"machine": "obc", "pc": "0x90000000",
                               "line": "[ERROR] obc/cpu: CPU abort [PC=0x90000000]"})
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "0x90000000" in row["detail"] and "neither RAM nor flash" in row["detail"]
    assert code == 1 and doc["run"]["ended_early_by"] == "firmware"


def test_an_abort_on_a_trusted_machine_is_void(run):
    code, doc = run(cpu_abort={"machine": "bus", "pc": "0x90000000",
                               "line": "[ERROR] bus/cpu: CPU abort [PC=0x90000000]"})
    assert code == 3 and doc["void"] is True and doc["verdict"] == "void"
    assert "bus" in doc["infrastructure_error"]["text"]
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None and "bus" in row["detail"]


def test_participants_names_only_the_obc():
    import re
    assert grade.PARTICIPANTS == "obc"
    assert re.fullmatch(grade.PARTICIPANTS, "obc")
    assert not re.fullmatch(grade.PARTICIPANTS, "bus") and not re.fullmatch(grade.PARTICIPANTS, "radio")
    script = (ROOT / "trusted/tools/gen_resc.py").read_text()
    assert 'for name, elf in (("bus", bus_elf), ("radio", radio_elf), ("obc", obc_elf)):' in script


def test_firmware_caused_lines_do_not_move_the_reached_time(run):
    """Lines the participant's firmware can cause - RX of its 0x200 switch frame in bus.log
    (trusted/node/bus/src/main.c:162 in rx_cb) and RX/TELEM/HK of its telemetry in radio.log
    (trusted/node/radio/src/main.c:137, :275, :297) - appended at 0.9 of the plan after the logs
    were cut at 0.3 do not move the reached time: still exit 1."""
    def spoil(logs):
        logs = cut(0.3)(logs)
        late = int(0.9 * PLAN_END_MS)
        logs["bus.log"] += f"{late} RX id=0x200 dlc=8 data=0100000000000000\n"
        logs["radio.log"] += (
            f"{late} RX id=0x310 dlc=8 data=011104a55a000000\n"
            f"{late} TELEM len=17 data=002ac076000a020290002b03005bd29006\n"
            f"{late} HK mode=2 soc=144 rate=43 sw=3 sun=0 last_counter=1540526086\n")
        return logs

    code, doc = run(spoil=spoil, cpu_exceeded=True, exit_code=152, end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "the limit is 300 s" in row["detail"]