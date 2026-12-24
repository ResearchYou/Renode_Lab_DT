"""registry and gate on small scenario repositories built in a temporary directory."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

BIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BIN))
import scenario_gate as gate  # noqa: E402
import scenario_registry as reg  # noqa: E402

CHECKS = ["native-tests", "takeoff", "landing", "trusted-inputs", "run-completes"]
LINES = [f"int added_line_number_{n} = {n};" for n in range(300)]


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def manifest(**extra: object) -> str:
    return yaml.safe_dump({"id": "demo", "checks": CHECKS, "baseline": ["takeoff"], **extra}, sort_keys=False)


GOOD = {
    "scenario.yaml": manifest(),
    "firmware/main.c": "int main(void) { return 0; }\n",
    "reference/firmware/main.c": "int main(void) { return 0; }\n" + "\n".join(LINES[:20]) + "\n",
    "docs/hints.md": "# Hints\n\n## Hint 1: a\n\n## Hint 2: b\n",
    "docs/INSTRUCTOR.md": ("| Check | Evidence source | Can the participant write it |\n|---|---|---|\n"
                           "| native-tests | host suite | no |\n| takeoff | plant | no |\n| landing | plant | no |\n"
                           "| trusted-inputs | file record | no |\n| run-completes | Renode, plant | no |\n"),
    "docker/Dockerfile": "FROM 10.0.0.1:5000/renode-lab/base:z1-r1\n",
    "trusted/validate.py": "results.infrastructure_error('replay differs')\n",
    "docker/scripts/entrypoint.py": "from labkit.sandbox import Sandbox\nfrom labkit.completion import judge\n",
    "trusted/mutations/EXPECTED": "# mutants\nsplit_one: always=landing sometimes=-\n",
    "trusted/mutations/split_one.patch": "--- a\n+++ b\n+#if defined(__arm__)\n",
    "docs/margins.json": json.dumps({
        "schema": "lab.margins/1", "not_numeric": ["native-tests", "takeoff", "trusted-inputs", "run-completes"],
        "margins": [{"check": "landing", "quantity": "sink", "unit": "m/s", "sense": "max", "limit": 0.8,
                     "worst": 0.5, "draws": 40, "margin": 0.375}]}),
}


def commit(root: Path, files: dict[str, str]) -> Path:
    write(root, files)
    for command in (["init", "-q", "-b", "demo/main"], ["add", "-A"],
                    ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--allow-empty", "-qm", "x"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True)
    return root


def summary(session: str, image: str, **extra: object) -> dict:
    return {"session_id": session, "persona": {"id": session.split("--")[1]}, "image": f"renode-lab/{image}",
            "end_reason": "passed", "passed": True, "hints": [], "sus": 70.0, "blocks": [],
            "runs": [{"passed": True, "infra_error": False}], **extra}


def add_round(personas: Path, docs: list[dict]) -> None:
    for doc in docs:
        write(personas / "demo" / doc["session_id"], {"summary.json": json.dumps(doc)})


@pytest.fixture
def world(tmp_path: Path):
    """facts(files, rounds) -> the registry entry of a scenario with GOOD overridden by files."""
    def facts(files: dict[str, str | None] | None = None, rounds: list[dict] | None = None) -> dict:
        merged = {k: v for k, v in {**GOOD, **(files or {})}.items() if v is not None}
        commit(tmp_path / "wt/demo", merged)
        add_round(tmp_path / "personas", rounds or [])
        (tmp_path / "personas").mkdir(exist_ok=True)
        write(tmp_path, {"sources.yaml": yaml.safe_dump({"worktrees": str(tmp_path / "wt"), "scenarios": {
            "demo": {"worktree": "demo", "personas": "demo", "image": "demo", "persona_images": ["d2"]}}})})
        registry = reg.build(reg.load_sources(tmp_path / "sources.yaml"), tmp_path / "personas")
        assert json.loads(json.dumps(registry)) == registry  # the committed file says the same
        return registry["scenarios"][0]
    return facts


def items(entry: dict) -> dict[str, gate.Item]:
    return {item.key: item for item in gate.judge(entry)}


ROUND = [summary("d2--ana--20260102T000000Z", "demo:d2", passed_in_budget=True, minutes_at_pass=40, blocks_rejected=1),
         summary("d2--bob--20260102T000100Z", "demo:d2", passed_in_budget=True, minutes_at_pass=60, blocks_rejected=0,
                 hints=[{"n": 1}], runs=[{"passed": False}, {"passed": True}])]


def test_a_complete_scenario_passes_every_item(world) -> None:
    entry = world(rounds=ROUND)
    assert {key: item.status for key, item in items(entry).items()} == dict.fromkeys("abcdefghij", "PASS")
    assert entry["branch"] == "demo/main" and entry["hints"] == 2


def test_an_empty_scenario_is_never_a_pass(world) -> None:
    entry = world({name: None for name in GOOD} | {"docs/README.md": "x\n"})
    assert {k: i.status for k, i in items(entry).items()} == {
        "a": "UNKNOWN", "b": "UNKNOWN", "c": "FAIL", "d": "UNKNOWN", "e": "FAIL", "f": "FAIL", "g": "UNKNOWN",
        "h": "UNKNOWN", "i": "UNKNOWN", "j": "UNKNOWN"}


def test_reads_head_and_not_the_uncommitted_work(world, tmp_path: Path) -> None:
    world()
    write(tmp_path / "wt/demo", {"reference/firmware/main.c": "\n".join(LINES)})
    entry = reg.build(reg.load_sources(tmp_path / "sources.yaml"), tmp_path / "personas")["scenarios"][0]
    assert entry["size"][0]["typed"] == 20


def test_a_missing_worktree_is_unknown_everywhere(tmp_path: Path) -> None:
    sources = {"worktrees": str(tmp_path), "scenarios": {"gone": {"worktree": "gone", "personas": "gone", "image": "g"}}}
    registry = reg.build(sources, tmp_path)
    assert {i.status for i in gate.judge(registry["scenarios"][0])} == {"UNKNOWN"}
    assert "worktree not readable" in reg.markdown(registry)
    assert "unreadable" in gate.markdown(registry)


# ---- size

def test_size_boundary_and_tests_directory(world) -> None:
    entry = world({"reference/firmware/main.c": GOOD["firmware/main.c"] + "\n".join(LINES[:250]),
                   "reference/firmware/tests/t.c": "\n".join(LINES[250:])})
    assert (entry["size"][0]["typed"], entry["size"][0]["test_lines"]) == (250, 50)
    assert items(entry)["a"].status == "PASS"


def test_size_over_the_limit_fails_with_the_number(world) -> None:
    item = items(world({"reference/firmware/main.c": GOOD["firmware/main.c"] + "\n".join(LINES[:251])}))["a"]
    assert item.status == "FAIL" and "251 typed lines" in item.evidence


def test_levels_use_their_own_starter_directory(world) -> None:
    entry = world({"scenario.yaml": manifest(levels={1: {}, 2: {}}), "firmware-l1/main.c": "\n".join(LINES[:15])})
    # Level 1 already has 15 of the reference's 20 lines: 5 lines and main() are typed.
    assert [(s["level"], s["typed"]) for s in entry["size"]] == [("1", 6), ("2", 20)]


def test_levels_given_by_the_dockerfile(world) -> None:
    docker = ("FROM x/renode-lab/base:z\nCOPY reference/firmware/given.c /tmp/given/given.c\n"
              "RUN case \"$L\" in \\\n  1) cp /tmp/given/given.c /workspace/firmware/given.c ;; \\\n  2) true ;; \\\n esac\n")
    entry = world({"scenario.yaml": manifest(levels={1: {}, 2: {}}), "docker/Dockerfile": docker,
                   "firmware/given.c": "// stub\n", "reference/firmware/given.c": "\n".join(LINES[100:130])})
    assert [s["typed"] for s in entry["size"]] == [20, 50]
    assert entry["size"][0]["starter"] == "firmware with given.c given"


def steps(*done: int) -> dict[str, str]:
    """Two modules; level N's starter has the modules of ``done`` finished."""
    bodies = {1: "\n".join(LINES[:20]), 2: "\n".join(LINES[100:130])}
    return {f"m{k}.c": bodies[k] if k in done else f"// TODO module {k}\n" for k in bodies}


def tree(root: str, files: dict[str, str]) -> dict[str, str]:
    return {f"{root}/{name}": text for name, text in files.items()}


STEPS = {"scenario.yaml": manifest(levels={1: {}, 2: {}}), "firmware/main.c": None, "reference/firmware/main.c": None,
         **tree("firmware", steps()), **tree("reference/firmware", steps(1, 2))}


def test_a_starter_that_is_the_reference_of_the_level_before(world) -> None:
    entry = world({**STEPS, **tree("firmware_l1", steps()), **tree("firmware_l2", steps(1))})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [(20, "firmware_l2"), (30, "reference/firmware")]
    assert "starter of level 2" in items(entry)["a"].evidence


def test_levels_that_open_different_modules_are_no_steps(world) -> None:
    entry = world({**STEPS, **tree("firmware_l1", steps(1)), **tree("firmware_l2", steps(2))})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [(30, "reference/firmware"), (20, "reference/firmware")]


def test_the_limit_holds_for_each_step_and_not_for_their_sum(world) -> None:
    long = {"firmware_l1/a.c": "int a;\n", "firmware_l2/a.c": "int a;\n" + "\n".join(LINES[:150]),
            "reference/firmware/a.c": "int a;\n" + "\n".join(LINES)}
    entry = world({"scenario.yaml": manifest(levels={1: {}, 2: {}}), "firmware/main.c": None, "firmware/a.c": "int a;\n",
                   "reference/firmware/main.c": None, **long})
    assert [s["typed"] for s in entry["size"]] == [150, 150] and items(entry)["a"].status == "PASS"


def test_a_level_with_a_reference_of_its_own(world) -> None:
    entry = world({**STEPS, "reference/level1/m1.c": "\n".join(LINES[:7]), "reference/level1/m2.c": steps()["m2.c"]})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [
        (7, "reference/firmware with reference/level1"), (50, "reference/firmware")]


def test_a_level_that_replaces_files_of_the_starter(world) -> None:
    entry = world({**STEPS, "levels/2/firmware/m1.c": steps(1)["m1.c"]})
    assert [(s["typed"], s["starter"]) for s in entry["size"]] == [
        (20, "firmware"), (30, "firmware with levels/2/firmware")]


def test_a_template_starter_of_another_task_has_no_size(world) -> None:
    entry = world({"reference/firmware/main.c": None, "reference/station/app/src/app.c": "int x;\n"})
    assert entry["size"][0]["typed"] is None and items(entry)["a"].status == "UNKNOWN"


# ---- mutants: the formats that exist today

@pytest.mark.parametrize("line, verdict, level, cls", [
    ("m: always=landing sometimes=-", "killed", None, None),
    ("m: always=native-tests sometimes=landing", "sometimes", None, None),
    ("m: always=native-tests sometimes=-", "host_only", None, None),
    ("m: always=- sometimes= class=equivalent", "survives", None, "equivalent"),
    ("L2 m: always=landing,takeoff sometimes=-", "killed", "2", None),
    ("L1 m: not-applicable", "not_applicable", "1", "not_applicable"),
    ("m L1: not applicable (level 2 only)", "not_applicable", "1", "not_applicable"),
    ("m L2 FAIL: landing takeoff sometimes: native-tests (why, not)", "killed", "2", None),
    ("m L2 FAIL: none", "survives", "2", None),
    ("m L2 SURVIVES (defect): the store is atomic", "survives", "2", "defect"),
    ("m: recovery:landing", "killed", None, None),
    ("m: suite:native-tests", "host_only", None, "suite"),
    ("m landing,takeoff", "killed", None, None),
    ("m -", "survives", None, None),
])
def test_expected_line_formats(line: str, verdict: str, level: str | None, cls: str | None) -> None:
    row = reg.parse_line(line, CHECKS)
    assert (row["name"], row["verdict"], row["level"], row["class"]) == ("m", verdict, level, cls)


@pytest.mark.parametrize("line", ["m: always=no-such-check sometimes=-", "m L1 FAIL: somehow broken", "prose about m",
                                  "m: killed"])
def test_a_line_that_fits_no_format_is_unparsed(line: str) -> None:
    assert reg.parse_line(line, CHECKS) is None


def test_markdown_matrix_needs_every_setting(world) -> None:
    table = ("| mutant | failed: a | failed: b | verdict: a |\n|---|---|---|---|\n"
             "| `both` | `landing` | `landing`, `takeoff` | KILLED |\n| `one` | `landing` | none | KILLED |\n"
             "| `same` | none | none | SURVIVED (equivalent) |\n| `later` | not run | not run | not run |\n")
    entry = world({"trusted/mutations/EXPECTED": None, "trusted/mutations/split_one.patch": None,
                   "trusted/mutants/EXPECTED.md": table})
    assert entry["mutants"]["counts"] == {"all": {"killed": 1, "sometimes": 1, "survives": 1, "not_run": 1}}
    assert [r["name"] for r in entry["mutants"]["unexcused"]] == ["one", "later"]


@pytest.mark.parametrize("line, status", [
    ("split_one: always=- sometimes=- class=equivalent", "PASS"),
    ("split_one: always=- sometimes=-", "FAIL"),
    ("split_one: always=native-tests sometimes=-", "FAIL"),
    ("split_one: always=landing sometimes=-\nsomething else entirely", "UNKNOWN"),
    ("other: always=landing sometimes=-", "UNKNOWN"),  # split_one.patch has no row
    ("reference L1 FAIL: none", "FAIL"),  # control rows are not mutants
])
def test_gate_mutants(world, line: str, status: str) -> None:
    assert items(world({"trusted/mutations/EXPECTED": line + "\n"}))["c"].status == status


def test_expected_without_suffix_is_the_other_level(world) -> None:
    entry = world({"scenario.yaml": manifest(levels={1: {}, 2: {}}),
                   "trusted/mutations/EXPECTED_L1": "split_one: always=- sometimes=- class=not_applicable\n"})
    assert entry["mutants"]["counts"] == {"2": {"killed": 1}, "1": {"not_applicable": 1}}


def test_a_removed_arm_line_is_no_split_mutant(world) -> None:
    entry = world({"trusted/mutations/split_one.patch": "--- a\n+++ b\n-#if defined(__arm__)\n"})
    assert items(entry)["d"].status == "UNKNOWN"


# ---- evidence table, void runs, baseline

def test_evidence_table_must_name_every_check_and_the_writer(world) -> None:
    table = GOOD["docs/INSTRUCTOR.md"]
    assert "landing" in items(world({"docs/INSTRUCTOR.md": table.replace("| landing ", "| x ")}))["b"].evidence


def test_evidence_without_a_writer_column_is_unknown(world) -> None:
    item = items(world({"docs/INSTRUCTOR.md": "| Check | Evidence |\n|---|---|\n| landing | plant |\n"}))["b"]
    assert item.status == "UNKNOWN" and "no column saying" in item.evidence


@pytest.mark.parametrize("files, status", [
    ({"trusted/validate.py": "pass\n"}, "UNKNOWN"),
    ({"trusted/validate.py": "pass\n", "trusted/labkit/__init__.py": '__version__ = "1.2.0"\n'}, "PASS"),
    ({"trusted/validate.py": "pass\n", "trusted/labkit/__init__.py": '__version__ = "1.1.0"\n'}, "FAIL"),
    ({"trusted/validate.py": "pass\n", "docker/Dockerfile": "FROM ubuntu\n"}, "FAIL"),
    ({"trusted/validate.py": "pass\n", "docker/Dockerfile": "FROM h:5000/renode-lab/base:z1-r1-kit1.4.0\n"}, "PASS"),
    ({"trusted/validate.py": "pass\n", "docker/Dockerfile": "FROM h:5000/renode-lab/base:z1-r1-kit1.1.9\n"}, "FAIL"),
    ({"trusted/validate.py": "pass\n", "docker/Dockerfile": "FROM h:5000/renode-lab/base:z1-r1-kitten\n"}, "UNKNOWN"),
    ({"trusted/validate.py": "pass\n", "docker/Dockerfile": "FROM h:5000/renode-lab/base:z1-r1-kit1.4.0\n",
      "trusted/labkit/__init__.py": '__version__ = "1.1.0"\n'}, "FAIL"),
    ({"trusted/validate.py": "pass\n", "trusted/tests/test_v.py": "r.infrastructure_error('x')\n"}, "UNKNOWN"),
])
def test_gate_void_runs(world, files: dict[str, str], status: str) -> None:
    assert items(world(files))["e"].status == status


BARE = {"docker/scripts/entrypoint.py": None}
BUILD = {"docker/scripts/entrypoint.sh": "west build -p always -b x -d /tmp/b /workspace/firmware\n"}


@pytest.mark.parametrize("files, status", [
    ({"scenario.yaml": manifest(checks=CHECKS[:3])}, "UNKNOWN"),
    ({**BARE, **BUILD}, "FAIL"),
    ({**BARE, "docker/scripts/entrypoint.sh": '"$WEST" build -b x\n'}, "FAIL"),
    ({**BARE, "docker/scripts/entrypoint.sh": "# west build runs elsewhere\n"}, "UNKNOWN"),
    ({**BARE, "docker/scripts/entrypoint.sh": "setpriv --reuid=65534 west build -b x\n"}, "UNKNOWN"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /workspace/harness/\n"}, "FAIL"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY --chmod=0444 . /src/\n"}, "FAIL"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/tools/ /workspace/harness/\n"}, "PASS"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY --from=build trusted/ /x/\n"}, "PASS"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /h/\nRUN rm -rf /h/mutations\n"}, "PASS"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /h/\n", ".dockerignore": "trusted/mutations/\n"}, "PASS"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /h/\n", ".dockerignore": "**/mutations\n"}, "PASS"),
    ({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /h/\n",
      ".dockerignore": "trusted/mutations/EXPECTED\n"}, "FAIL"),
])
def test_gate_sandbox(world, files: dict, status: str) -> None:
    assert items(world(files))["i"].status == status


@pytest.mark.parametrize("files, status", [
    ({"scenario.yaml": manifest(checks=CHECKS[:3])}, "UNKNOWN"),
    (BARE, "UNKNOWN"),
    ({**BARE, "trusted/run.sh": "timeout 900 renode --disable-xwt --console x.resc\n"}, "FAIL"),
    ({**BARE, "trusted/run.py": "info = run_renode(resc, log, timeout_s=3)\n"}, "FAIL"),
    ({**BARE, "trusted/tests/test_v.py": "from labkit.completion import judge\n"}, "UNKNOWN"),
])
def test_gate_end_of_the_run(world, files: dict, status: str) -> None:
    assert items(world(files))["j"].status == status


@pytest.mark.parametrize("extra, status", [
    ({"baseline": None}, "FAIL"),
    ({"baseline": []}, "PASS"),  # a starter that passes nothing, declared
    ({"baseline": ["no-such"]}, "FAIL"),
    ({"levels": {1: {}, 2: {}}, "baseline": {1: ["takeoff"]}}, "FAIL"),
    ({"levels": {1: {}, 2: {}}, "baseline": {1: ["takeoff"], 2: []}}, "PASS"),
])
def test_gate_baseline(world, extra: dict, status: str) -> None:
    assert items(world({"scenario.yaml": manifest(**extra)}))["f"].status == status


# ---- persona rounds

def test_round_numbers(world) -> None:
    r = world(rounds=ROUND)["rounds"][0]
    assert (r["tag"], r["sessions"], r["passed"], r["passed_in_budget"]) == ("d2", 2, 2, 2)
    assert (r["median_minutes_at_pass"], r["mean_sus"], r["hints_taken"], r["blocks_rejected"]) == (50, 70, 1, 1)
    assert r["first_run_passes"] == 1


def test_an_infrastructure_failure_is_not_the_first_run(world) -> None:
    runs = [{"passed": False, "infra_error": True}, {"passed": False, "void": True}, {"passed": True}]
    assert world(rounds=[summary("d2--ana--20260102T000000Z", "demo:d2", runs=runs)])["rounds"][0]["first_run_passes"] == 1


def test_old_summaries_leave_unrecorded_numbers_out(world) -> None:
    r = world(rounds=[summary("d1--ana--20260101T000000Z", "demo:d1")])["rounds"][0]
    assert r["passed_in_budget"] == 1  # round_table's rule for old sessions
    assert r["median_minutes_at_pass"] is None and r["blocks_rejected"] is None


def test_gate_ceiling_and_floor(world) -> None:
    easy = [summary(f"d1--{p}--20260101T000000Z", "demo:d1") for p in ("ana", "bob")]
    assert items(world(rounds=easy))["g"].shown == "FAIL-EASY"
    hard = [summary("d2--ana--20260102T000000Z", "demo:d2", passed_in_budget=False, runs=[{"passed": False}])]
    item = items(world(rounds=hard))["g"]  # the later round decides
    assert item.shown == "FAIL-HARD" and item.status == "FAIL"


def test_a_hint_on_the_way_to_a_first_run_pass_is_not_too_easy(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", hints=[{"n": 1}])]
    item = items(world(rounds=docs))["g"]
    assert item.status == "PASS" and "persona image is now d2" in item.evidence


def test_every_level_of_the_last_round_is_judged(world) -> None:
    docs = [summary("d2-l1--ana--20260101T000000Z", "demo:d2-l1"),
            summary("d2-l2--ana--20260102T000000Z", "demo:d2-l2", runs=[{"passed": False}, {"passed": True}])]
    assert items(world(rounds=docs))["g"].shown == "FAIL-EASY"


# ---- margins

@pytest.mark.parametrize("change, status", [
    ({"worst": 0.6, "margin": 0.25}, "PASS"),
    ({"worst": 0.61, "margin": 0.2375}, "FAIL"),
    ({"margin": 0.9}, "FAIL"),  # the file's number does not follow from its own limit and worst value
    ({"sense": "min", "limit": 0.2, "worst": 0.3, "margin": 0.5}, "PASS"),
    ({"limit": 0, "scale": 1.0, "worst": -0.5, "margin": 0.5}, "PASS"),
    ({"limit": 0}, "UNKNOWN"),
    ({"sense": "about"}, "UNKNOWN"),
])
def test_gate_margins(world, change: dict, status: str) -> None:
    doc = json.loads(GOOD["docs/margins.json"])
    doc["margins"][0].update(change)
    assert items(world({"docs/margins.json": json.dumps(doc)}))["h"].status == status


def test_margins_must_account_for_every_check(world) -> None:
    doc = json.loads(GOOD["docs/margins.json"]) | {"not_numeric": ["native-tests"]}
    item = items(world({"docs/margins.json": json.dumps(doc)}))["h"]
    assert item.status == "UNKNOWN" and "takeoff" in item.evidence


# ---- the commands

def test_commands(world, tmp_path: Path) -> None:
    world(rounds=ROUND)
    common = ["--sources", str(tmp_path / "sources.yaml"), "--personas", str(tmp_path / "personas")]

    def run(tool: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(BIN / tool), *args, *common], capture_output=True, text=True, timeout=60)

    built = run("registry", "--out", str(tmp_path))
    assert built.returncode == 0, built.stderr
    assert "| demo | `d2` (current) | 2 | 2 | 2 | 50 | 70 | 1 | 1 | 1 |" in (tmp_path / "REGISTRY.md").read_text()
    good = run("gate", "demo")
    assert good.returncode == 0 and good.stdout.count("PASS") == len(gate.ITEMS)
    assert run("gate", "nobody").returncode == 2 and run("gate").returncode == 2

    commit(tmp_path / "wt/demo", {"scenario.yaml": "id: demo\n"})
    assert run("gate", "--all").returncode == 1
    # The committed facts still give the committed verdict.
    again = run("gate", "--all", "--registry", str(tmp_path / "registry.json"), "--markdown", str(tmp_path / "GATE.md"))
    assert again.returncode == 0
    assert "| demo |" + " PASS |" * 8 in (tmp_path / "GATE.md").read_text()
