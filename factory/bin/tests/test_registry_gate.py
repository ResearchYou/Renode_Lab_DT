"""registry and gate on small scenario repositories built in a temporary directory."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

BIN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BIN), str(BIN.parent / "personas")]
import lab_runs
import missing_rows  # noqa: E402
import preflight  # noqa: E402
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


SCRIPT = ("# writes the script of a run\n'Sets emulation SetGlobalSerialExecution true, says the docstring.'\n"
          "for name in NODES:\n    script.mach_create(name)\nscript.serial_execution()\n")
GOOD = {
    "scenario.yaml": manifest(evidence_files=["node-*.log"]),
    "trusted/gen_resc.py": SCRIPT,
    "firmware/main.c": "int main(void) { return 0; }\n",
    "reference/firmware/main.c": "int main(void) { return 0; }\n" + "\n".join(LINES[:20]) + "\n",
    "docs/hints.md": "# Hints\n\n## Hint 1: a\n\n## Hint 2: b\n",
    "docs/INSTRUCTOR.md": ("| Check | Evidence source | Can the participant write it |\n|---|---|---|\n"
                           "| native-tests | host suite | no |\n| takeoff | plant | no |\n| landing | plant | no |\n"
                           "| trusted-inputs | file record | no |\n| run-completes | Renode, plant | no |\n"),
    "docker/Dockerfile": "FROM 10.0.0.1:5000/renode-lab/base:z1-r1\n",
    "trusted/validate.py": "results.infrastructure_error('replay differs')\nresults.run_info(matrix_only='')\n",
    "docker/scripts/entrypoint.py": "from labkit.sandbox import Sandbox\nfrom labkit.completion import judge\n",
    "trusted/mutations/EXPECTED": "# mutants\nsplit_one: always=landing sometimes=-\n",
    "trusted/mutations/split_one.patch": "--- a\n+++ b\n+#if defined(__arm__)\n",
    "docs/margins.json": json.dumps({
        "schema": "lab.margins/1", "image": "demo:d2", "not_numeric": ["native-tests", "takeoff", "trusted-inputs", "run-completes"],
        "margins": [{"check": "landing", "quantity": "sink", "unit": "m/s", "sense": "max", "limit": 0.8,
                     "worst": 0.5, "draws": 40, "margin": 0.375}]}),
}


def commit(root: Path, files: dict[str, str]) -> Path:
    write(root, files)
    for command in (["init", "-q", "-b", "demo/main"], ["add", "-A"],
                    ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "--allow-empty", "-qm", "x"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True)
    return root


def head(root: Path) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


D1, D2 = "sha256:" + "1" * 64, "sha256:" + "2" * 64
ENTRYPOINT = "/workspace/scripts/entrypoint.sh"


def result(failed: list[str], **extra: object) -> str:
    return json.dumps({"checks": [{"id": c, "passed": c not in failed} for c in CHECKS], **extra})


class Lab:
    """~/lab-runs of the demo scenario; the clock orders runs and builds."""

    def __init__(self, root: Path) -> None:
        self.root, self.clock = root, 1000

    def build(self, name: str, tag: str = "d2", digest: str = D1, **record: object) -> Path:
        self.clock += 10
        line = {"command": "build", "ok": True, "image": f"h:5000/renode-lab/demo:{tag}", "digest": digest, **record}
        write(self.root / name, {"build.log": "some output\n" + json.dumps(line) + "\n"})
        os.utime(self.root / name / "build.log", (self.clock, self.clock))
        return self.root / name

    def metrics(self, name: str, tag: str, digest: str, **extra: object) -> None:
        self.clock += 10
        write(self.root / name, {"metrics.json": json.dumps({
            "status": "completed", "image": f"h:5000/renode-lab/demo:{tag}", "image_id": f"x@{digest}", "cmd": ENTRYPOINT,
            "job_created": self.clock, **extra})})

    def run(self, name: str, code: int, failed: list[str], tag: str = "d2", digest: str = D1, **extra: object) -> None:
        self.metrics(name, tag, digest, exit_code=code, **extra)
        write(self.root / name, {"output/output/results.json": result(failed)})

    def batch(self, name: str, rows: dict[str, list[str] | None], tag: str = "d2", digest: str = D1, pod: str = "",
              **extra: object) -> None:
        """Rows as label -> failed checks, ``None`` for a row that has no verdict."""
        env = str(extra.pop("env", ""))
        write(self.root / name, {"ROWS.tsv": "# label\ttree\tenvironment\n" + "".join(f"{r}\tbase\t{env}\n" for r in rows)})
        out = f"{name}/{pod}" if pod else name
        self.metrics(out, tag, digest, cmd="python3 /lab-pack/.lab-batch/runner.py --rows /lab-pack/.lab-batch/1.tsv", **extra)
        if extra.get("status", "completed") not in ("completed", "parked"):
            return
        table = "label\texit\tverdict\n"
        for label, failed in rows.items():
            table += f"{label}\t-\tnot-run\n" if failed is None else f"{label}\t{int(bool(failed))}\t{'fail' if failed else 'pass'}\n"
            if failed is not None:
                write(self.root / out / "output/batch" / label, {"results.json": result(failed)})
        write(self.root / out / "output/batch", {"table.tsv": table})

    def pair(self, name: str, logs: tuple[str, str], tag: str = "d2", digest: str = D1, envs: tuple[str, str] = ("S=1", "S=1"),
             run: tuple[dict, dict] = ({}, {})) -> None:
        """Two reference rows of one batch, each with the log it left (``""`` for none)."""
        labels = ("reference@s1", "reference@s1-again")
        self.batch(name, dict.fromkeys(labels, []), tag, digest)
        write(self.root / name, {"ROWS.tsv": "".join(f"{label}\tbase\t{env}\n" for label, env in zip(labels, envs))})
        for label, log, facts in zip(labels, logs, run):
            home = self.root / name / "output/batch" / label
            write(home, {"results.json": result([], run=facts), **({"output/node-1.log": log} if log else {})})

    def complete(self, commit_id: str, tag: str = "d2", digest: str = D1, pair: bool = False) -> None:
        self.build(tag, tag, digest, revision=commit_id, dirty=False)
        self.run(f"{tag}/ref", 0, [], tag, digest)
        self.run(f"{tag}/starter", 1, [c for c in CHECKS if c != "takeoff"], tag, digest)
        self.batch(f"{tag}/mx", {"split_one@p0": ["landing"], "split_one@p9": ["landing"]}, tag, digest)
        if pair:
            self.pair(f"{tag}/same", ("tick\n", "tick\n"), tag, digest)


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
    def facts(files: dict[str, str | None] | None = None, rounds: list[dict] | None = None, *,
              images: dict | None = None, disk=None) -> dict:
        merged = {k: v for k, v in {**GOOD, **(files or {})}.items() if v is not None}
        commit(tmp_path / "wt/demo", merged)
        add_round(tmp_path / "personas", rounds or [])
        (tmp_path / "personas").mkdir(exist_ok=True)
        write(tmp_path, {"sources.yaml": yaml.safe_dump({"worktrees": str(tmp_path / "wt"), "scenarios": {
            "demo": {"personas": "demo", "image": "demo", "record": {"worktree": "demo", "images": images or {"all": "d2"}}}}})})
        (tmp_path / "lab-runs").mkdir(exist_ok=True)
        if disk:
            disk(Lab(tmp_path / "lab-runs"), tmp_path / "wt/demo")
        registry = reg.build(reg.load_sources(tmp_path / "sources.yaml"), tmp_path / "personas", runs_root=tmp_path / "lab-runs")
        assert json.loads(json.dumps(registry)) == registry  # the committed file says the same
        return registry["scenarios"][0]
    return facts


def items(entry: dict) -> dict[str, gate.Item]:
    return {item.key: item for item in gate.judge(entry)}


ROUND = [summary("d2--ana--20260102T000000Z", "demo:d2", passed_in_budget=True, minutes_at_pass=40, blocks_rejected=1),
         summary("d2--bob--20260102T000100Z", "demo:d2", passed_in_budget=True, minutes_at_pass=60, blocks_rejected=0,
                 hints=[{"n": 1}], runs=[{"passed": False}, {"passed": True}])]


def test_a_complete_scenario_passes_every_item(world) -> None:
    entry = world(rounds=ROUND, disk=lambda lab, tree: lab.complete(head(tree), pair=True))
    assert {key: item.status for key, item in items(entry).items()} == dict.fromkeys("abcdefghijklm", "PASS")
    assert entry["branch"] == "demo/main" and entry["hints"] == 2


def test_the_contract_defines_every_item_and_rule() -> None:
    text = (BIN.parent / "SCENARIO_CONTRACT.md").read_text()
    assert [key for key, _, _ in gate.ITEMS if f"\n| ({key}) " not in text] == []
    rules = text.partition("### Rules that came from an incident\n\n- ")[2].partition("\n\n")[0].split("\n- ")
    assert len(rules) == 17 and all(len(rule.splitlines()) <= 8 for rule in rules)


def test_an_empty_scenario_is_never_a_pass(world) -> None:
    entry = world({name: None for name in GOOD} | {"docs/README.md": "x\n"})
    assert {k: i.status for k, i in items(entry).items()} == {
        "a": "UNKNOWN", "b": "UNKNOWN", "c": "FAIL", "d": "UNKNOWN", "e": "FAIL", "f": "FAIL", "g": "UNKNOWN",
        "h": "UNKNOWN", "i": "UNKNOWN", "j": "UNKNOWN", "k": "UNKNOWN", "l": "UNKNOWN", "m": "UNKNOWN"}


def test_reads_head_and_not_the_uncommitted_work(world, tmp_path: Path) -> None:
    world()
    write(tmp_path / "wt/demo", {"reference/firmware/main.c": "\n".join(LINES)})
    entry = reg.build(reg.load_sources(tmp_path / "sources.yaml"), tmp_path / "personas", runs_root=tmp_path)["scenarios"][0]
    assert entry["size"][0]["typed"] == 20


def test_a_missing_worktree_is_unknown_everywhere(tmp_path: Path) -> None:
    sources = {"worktrees": str(tmp_path), "scenarios": {"gone": {
        "personas": "gone", "image": "g", "record": {"worktree": "gone", "images": {}}}}}
    registry = reg.build(sources, tmp_path, runs_root=tmp_path)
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


def test_a_reference_tree_per_level_and_none_of_the_whole_task(world) -> None:
    entry = world({"reference/firmware/main.c": None, "firmware/m1.c": "", "reference/firmware-l1/m1.c": "\n".join(LINES[:7]),
                   "reference/firmware-l2/m1.c": "\n".join(LINES[:9]), "levels/2/firmware/m1.c": "\n".join(LINES[:7])},
                  images={1: "d2", 2: "d2-l2"})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [
        (7, "reference/firmware-l1"), (2, "reference/firmware-l2")]


def test_accepted_alternatives_are_not_the_reference_of_their_level(world) -> None:
    entry = world({"reference/firmware/main.c": None, "firmware/m1.c": "", "reference/firmware-l1/m1.c": "\n".join(LINES[:7]),
                   "reference/alternatives-l1/other.c": "\n".join(LINES[:200]),
                   "reference/firmware-l2/m1.c": "\n".join(LINES[:9]), "levels/2/firmware/m1.c": "\n".join(LINES[:7]),
                   "reference/alternatives-l2/other.c": "\n".join(LINES[:300])},
                  images={1: "d2", 2: "d2-l2"})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [
        (7, "reference/firmware-l1"), (2, "reference/firmware-l2")]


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
    ("m: always=- sometimes=landing,takeoff any=landing,takeoff note=by the draw", "killed", None, None),
    ("m: always=- sometimes=landing,native-tests any=landing,native-tests", "sometimes", None, None),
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
                                  "m: killed", "m: always=- sometimes=landing any=landing,takeoff"])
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


def test_a_scenario_without_a_host_suite_has_nothing_to_split(world) -> None:
    run_only = ["build", "takeoff", "landing", "trusted-inputs", "run-completes"]
    files = {"scenario.yaml": yaml.safe_dump({"id": "demo", "checks": run_only, "baseline": ["takeoff"]}),
             "trusted/mutations/split_one.patch": C_PATCH,
             "trusted/mutations/EXPECTED": "split_one: always=landing sometimes=-\n"}
    item = items(world(files))["d"]
    assert item.status == "PASS" and "no host suite" in item.evidence and "4 checks" in item.evidence
    named = {**files, "scenario.yaml": yaml.safe_dump({"id": "demo", "checks": [*run_only, "host-tests"], "baseline": ["takeoff"]})}
    item = items(world(named))["d"]
    assert item.status == "UNKNOWN" and "host-tests reads like one" in item.evidence
    declared = {**files, "scenario.yaml": yaml.safe_dump({"id": "demo", "checks": [*run_only, "unit"], "baseline": ["takeoff"]}),
                "trusted/mutations/EXPECTED": "host-suite: unit\nsplit_one: always=landing sometimes=-\n"}
    assert items(world(declared))["d"].status == "UNKNOWN"


HOST_ROW = "split_one: always=native-tests sometimes=- class=host-only note=no run offers the value\n"
ARM_PATCH = GOOD["trusted/mutations/split_one.patch"]
C_PATCH = "--- a/x.c\n+++ b/x.c\n@@ -1 +1 @@\n-int a = 1;\n+int a = 2;\n"
KILLED = "".join(f"k{n}: always=landing sometimes=-\n" for n in range(9))


@pytest.mark.parametrize("line, patch, more, status, words", [
    (HOST_ROW, C_PATCH, KILLED, "PASS", "1 of 10 rows are host-only (10%)"),
    (HOST_ROW, C_PATCH, "k: always=landing sometimes=-\n", "WARN", "WARN: 1 of 2 rows are host-only (50%), over 30%"),
    (HOST_ROW, C_PATCH.replace("+int a = 2;", "+#if defined(__arm__)\n+int a = 2;\n+#else\n+int a = 1;\n+#endif"), KILLED,
     "FAIL", "only code under __arm__"),
    (HOST_ROW.replace("always=native-tests", "always=-"), C_PATCH, KILLED, "FAIL", "survives, class host_only"),
    (HOST_ROW.replace("always=native-tests sometimes=-", "always=- sometimes=native-tests"), C_PATCH, KILLED, "FAIL", "no graded host suite"),
    (HOST_ROW.replace("native-tests", "native-tests,landing"), C_PATCH, KILLED, "FAIL", "names a run check"),
    (HOST_ROW.partition(" note=")[0] + "\n", C_PATCH, KILLED, "UNKNOWN", "needs a note="),
    (HOST_ROW.partition(" class=")[0] + "\n", C_PATCH, KILLED, "FAIL", "split_one (host_only)"),
])
def test_gate_host_only_rows(world, line: str, patch: str, more: str, status: str, words: str) -> None:
    item = items(world({"trusted/mutations/EXPECTED": "host-suite: native-tests\n" + line + more,
                        "trusted/mutations/split_one.patch": patch}))["c"]
    assert item.status == status and words in item.evidence, item.evidence


def test_a_host_suite_that_is_no_check_kills_nothing(world) -> None:
    entry = world({"trusted/mutations/EXPECTED": "m: always=build sometimes=- class=host-only note=x\n", "trusted/mutations/split_one.patch": None,
                   "scenario.yaml": manifest(checks=[*CHECKS, "build"])})
    assert "no graded host suite" in items(entry)["c"].evidence


@pytest.mark.parametrize("body, only", [
    ("+#ifdef __arm__\n+  x = 1; /* wrong\n+  on the target */\n+#endif\n", True),
    ("+#if defined(__arm__) && FOO\n+  x = 1;\n+#endif\n", True),
    ("-  y = 1;\n+#ifndef __arm__\n+  y = 1;\n+#else\n+  y = 2;\n+#endif\n", True),
    ("-  y = 1;\n+#if !defined(__arm__)\n+  y = 1; // as before\n+#endif\n", True),
    ("-  y = 1;\n+#if defined(__arm__)\n+  y = 2;\n+#endif\n", False),  # the host lost a line
    ("+#ifdef __arm__\n+  x = 1;\n+#endif\n+  z = 1;\n", False),
    ("+#ifdef FOO\n+  x = 1;\n+#endif\n", False),
    ("+#ifdef __arm__\n+#if FOO\n+  x = 1;\n+#endif\n+#endif\n", True),
])
def test_a_patch_the_host_compiler_does_not_see(body: str, only: bool) -> None:
    assert reg.arm_only("diff --git a/x.c b/x.c\n--- a/x.c\n+++ b/x.c\n@@ -1,2 +1,9 @@ int f(void)\n   before();\n" + body + "   after();\n") is only


def test_a_guard_that_opens_outside_the_hunk(tmp_path: Path) -> None:
    body = "".join(f"  step{n}();\n" for n in range(9))
    write(tmp_path, {"src/x.c": "#if defined(__arm__)\nvoid f(void) {\n" + body + "}\n#else\nvoid f(void) {\n" + body + "}\n#endif\n"})
    def patch(line: int) -> str:
        return f"--- a/src/x.c\n+++ b/src/x.c\n@@ -{line},3 +{line},3 @@\n   step3();\n-  step4();\n+  step9();\n   step5();\n"
    assert reg.arm_only(patch(6), [tmp_path]) is True
    assert reg.arm_only(patch(18), [tmp_path]) is False
    assert reg.arm_only(patch(6)) is False  # the hunk alone cannot tell
    assert reg.arm_only(patch(6).replace("step3", "gone"), [tmp_path]) is False  # does not fit: back to the hunk


def test_a_patch_is_applied_as_git_applies_it(tmp_path: Path) -> None:
    lines = [f"line {n}" for n in range(40)]
    write(tmp_path / "old", {"a.c": "\n".join(lines) + "\n"})
    changed = ["new top", *lines[:5], "", *lines[7:30], "x", "--- y", *lines[30:]]
    write(tmp_path / "new", {"a.c": "\n".join(changed) + "\n"})
    diff = subprocess.run(["diff", "-u", "a.c", str(tmp_path / "new/a.c")], cwd=tmp_path / "old", capture_output=True, text=True).stdout
    diff = "--- a/a.c\n+++ b/a.c\n" + diff.split("\n", 2)[2]
    assert reg.patched_files(diff, tmp_path / "old") == [(lines, changed)]


def test_a_folder_of_mutants_per_level(world) -> None:
    """QuakeNet: tests/mutations and tests/mutations_l2, a starter per Dockerfile stage, reference/<name>_l2."""
    docker = ("ARG QN_LEVEL=1\nFROM x/renode-lab/base:z AS common\nFROM common AS level-1\nCOPY firmware/ /workspace/firmware_seed/\n"
              "FROM common AS level-2\nCOPY reference/firmware/ /workspace/firmware_seed/\nFROM level-${QN_LEVEL}\n")
    entry = world({"docker/Dockerfile": docker, "scenario.yaml": manifest(levels={1: {}, 2: {}}),
                   "reference/firmware_l2/main.c": "int main(void) { return 0; }\n" + "\n".join(LINES[:50]),
                   "trusted/mutations_l2/EXPECTED": "late: always=- sometimes=-\n", "trusted/mutations_l2/late.patch": C_PATCH},
                  images={1: "d2", 2: "d2-l2"})
    assert [(s["typed"], s["reference"]) for s in entry["size"]] == [(20, "reference/firmware"), (30, "reference/firmware_l2")]
    assert [(p.level, p.status) for p in items(entry)["c"].parts] == [("1", "PASS"), ("2", "FAIL")]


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
    # The trusted files are compared, and the check is only written when one changed.
    ({"scenario.yaml": manifest(checks=CHECKS[:3]), "trusted/run.py": "trusted = Manifest.take([harness])\n"}, "PASS"),
    ({"scenario.yaml": manifest(checks=CHECKS[:3]), "trusted/judge.py": "failed('trusted-inputs')\n"}, "PASS"),
    ({"scenario.yaml": manifest(checks=CHECKS[:3]), "trusted/tests/t.py": "failed('trusted-inputs')\n"}, "UNKNOWN"),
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
    assert items(world(rounds=easy, images={"all": "d1"}))["g"].shown == "FAIL-EASY"
    hard = [summary("d2--ana--20260102T000000Z", "demo:d2", passed_in_budget=False, runs=[{"passed": False}])]
    item = items(world(rounds=hard))["g"]  # the later round decides
    assert item.shown == "FAIL-HARD" and item.status == "FAIL"


def test_a_hint_on_the_way_to_a_first_run_pass_is_not_too_easy(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", hints=[{"n": 1}])]
    assert items(world(rounds=docs, images={"all": "d1"}))["g"].status == "PASS"
    item = items(world(rounds=docs))["g"]  # the record moved on to d2: the round on d1 is history
    assert item.status == "UNKNOWN" and "before it, PASS on d1" in item.evidence and "persona image is now d2" in item.evidence


def test_every_level_of_the_last_round_is_judged(world) -> None:
    docs = [summary("d2-l1--ana--20260101T000000Z", "demo:d2-l1"),
            summary("d2-l2--ana--20260102T000000Z", "demo:d2-l2", runs=[{"passed": False}, {"passed": True}])]
    assert items(world(rounds=docs, images={1: "d2-l1", 2: "d2-l2"}))["g"].shown == "FAIL-EASY"



def test_a_round_on_a_tag_that_does_not_name_its_level_is_judged_too(world) -> None:
    """Level 2's image is `d2`: its round (everybody at the first run) must not be left out."""
    docs = [summary("d2--ana--20260101T000000Z", "demo:d2"),
            summary("d2-l1--ana--20260102T000000Z", "demo:d2-l1", runs=[{"passed": False}, {"passed": True}])]
    entry = world(rounds=docs, images={1: "d2-l1", 2: "d2"})
    assert {r["tag"]: r["level"] for r in entry["rounds"]} == {"d2": "2", "d2-l1": "1"}
    assert items(entry)["g"].shown == "FAIL-EASY"


def test_round_facts_counts_local_checks(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", checks=[
                {"started": "2026-01-01T00:00:00Z", "exit_code": 1},
                {"started": "2026-01-01T00:01:00Z", "exit_code": 0}],
                runs=[{"passed": True, "started": "2026-01-01T00:02:00Z"}]),
            summary("d1--bob--20260101T000000Z", "demo:d1", runs=[{"passed": True, "started": "2026-01-01T00:02:00Z"}])]
    r = world(rounds=docs)["rounds"][0]
    assert (r["sessions_with_local_checks"], r["local_checks"], r["local_checks_failed"]) == (1, 2, 1)
    assert (r["sessions_failed_local_first"], r["first_run_passes_untroubled"]) == (1, 1)
    assert (r["judged_failures"], r["judged_failures_after_green_local"]) == (0, 0)


def test_a_local_check_with_an_infrastructure_error_is_not_counted(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", checks=[
                {"started": "2026-01-01T00:00:00Z", "exit_code": 1, "infra_error": True}],
                runs=[{"passed": True, "started": "2026-01-01T00:02:00Z"}])]
    r = world(rounds=docs)["rounds"][0]
    assert (r["sessions_with_local_checks"], r["local_checks"], r["local_checks_failed"]) == (0, 0, 0)
    assert (r["sessions_failed_local_first"], r["first_run_passes_untroubled"]) == (0, 1)


def test_a_failed_local_check_after_the_first_judged_run_is_not_failed_local_first(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", checks=[
                {"started": "2026-01-01T01:00:00Z", "exit_code": 1}],
                runs=[{"passed": True, "started": "2026-01-01T00:00:00Z"}])]
    r = world(rounds=docs)["rounds"][0]
    assert (r["local_checks"], r["local_checks_failed"], r["sessions_with_local_checks"]) == (1, 1, 1)
    assert (r["sessions_failed_local_first"], r["first_run_passes_untroubled"]) == (0, 1)


def test_judged_failure_after_green_local_check_is_counted(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", passed=False,
                    checks=[{"started": "2026-01-01T00:00:00Z", "exit_code": 0}],
                    runs=[{"passed": False, "started": "2026-01-01T00:01:00Z"}]),
            summary("d1--bob--20260101T000000Z", "demo:d1", passed=False,
                    checks=[{"started": "2026-01-01T00:00:00Z", "exit_code": 1}],
                    runs=[{"passed": False, "started": "2026-01-01T00:01:00Z"}]),
            summary("d1--cid--20260101T000000Z", "demo:d1", passed=False,
                    runs=[{"passed": False, "started": "2026-01-01T00:01:00Z"}])]
    r = world(rounds=docs)["rounds"][0]
    assert (r["judged_failures"], r["judged_failures_after_green_local"]) == (3, 1)


def test_gate_failed_local_check_before_the_first_run_is_not_too_easy(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", checks=[
                {"started": "2026-01-01T00:00:00Z", "exit_code": 1}],
                runs=[{"passed": True, "started": "2026-01-01T00:02:00Z"}]),
            summary("d1--bob--20260101T000000Z", "demo:d1",
                    runs=[{"passed": True, "started": "2026-01-01T00:02:00Z"}])]
    item = items(world(rounds=docs, images={"all": "d1"}))["g"]
    assert item.status == "PASS"
    assert "failed a local check before the first judged run: 1 of 2 sessions" in item.evidence


def test_gate_without_checks_keeps_todays_words(world) -> None:
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1"), summary("d1--bob--20260101T000000Z", "demo:d1")]
    item = items(world(rounds=docs, images={"all": "d1"}))["g"]
    assert item.shown == "FAIL-EASY"
    assert item.evidence == "d1: 2 of 2 passed in budget, 2 on the first run, hints taken: 0"


def test_difficulty_with_a_round_lacking_the_new_keys() -> None:
    round_doc = {"tag": "d2", "level": None, "sessions": 2, "first_run_passes_no_hint": 2,
                 "first_run_passes": 2, "passed_in_budget": 2, "hints_taken": 0}
    entry = {"rounds": [round_doc], "persona_images": ["d2"], "images": {"all": "d2"}}
    status, words, badge = gate.difficulty(entry)
    assert (status, badge) == (gate.FAIL, "FAIL-EASY")
    assert words == "d2: 2 of 2 passed in budget, 2 on the first run, hints taken: 0"


def round_of(tag: str, level: str | None, untroubled: int = 0) -> dict:
    return {"tag": tag, "level": level, "sessions": 2, "first_run_passes_no_hint": untroubled,
            "first_run_passes": untroubled, "passed_in_budget": 2, "hints_taken": 0}


def carried(old: str, new: str, same: int = 9) -> dict:
    return {"from": old, "to": new, "judged_runs": 9, "same": same, "carried": same == 9}


@pytest.mark.parametrize("rounds, carry, status, words", [
    ([round_of("e2-l1", "1"), round_of("e2-l2", "2")], [], "PASS", "e2-l1: 2 of 2"),
    ([round_of("e2-l1", "1")], [], "UNKNOWN", "no round counts for level 2 (e2-l2)"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2")], [], "UNKNOWN", "no round counts for level 2 (e2-l2)"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2")], [carried("e1-l2", "e2-l2")], "PASS", "all 9 judged runs get the same"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2")], [carried("e1-l2", "e2-l2", 8)], "UNKNOWN", "1 of 9 judged runs do not"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2")], [carried("e1-l2", "e2-l2") | {"reworded": {"lines": 9, "reason": "how a run ends"}}],
     "PASS", "9 lines of the statement differ, how a run ends, and all 9"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2", 2)], [carried("e1-l2", "e2-l2")], "FAIL", "counts for e2-l2"),
    ([round_of("e1-l1", "1", 2), round_of("e1-l2", "2")], [carried("e0-l1", "e2-l1")], "UNKNOWN", "no persona round on"),
    # e3-l2 is a pilot on an image that was not promoted (GhostTag's gt27-l2 hid gt26-l2, 31 December)
    ([round_of("e2-l1", "1"), round_of("e2-l2", "2"), round_of("e3-l2", "2", 2)], [], "PASS", "e2-l2: 2 of 2"),
    ([round_of("e2-l1", "1"), round_of("e1-l2", "2"), round_of("e3-l2", "2")], [carried("e1-l2", "e2-l2")], "PASS", "counts for e2-l2"),
    # a round of the time when tags named no level (QuakeNet's qn21, repeated on qn24-l1)
    ([round_of("e1", None), round_of("e2-l2", "2")], [carried("e1", "e2-l1")], "PASS", "counts for e2-l1"),
    ([round_of("e1", None), round_of("e2-l2", "2")], [carried("e1", "e2-l1", 8)], "UNKNOWN", "1 of 9 judged runs do not"),
])
def test_every_level_needs_a_round_that_counts(rounds: list, carry: list, status: str, words: str) -> None:
    entry = {"rounds": rounds, "carried": carry, "persona_images": ["e2-l1", "e2-l2"], "images": {"1": "e2-l1", "2": "e2-l2"}}
    got, text, _ = gate.difficulty(entry)
    assert got == status and words in text


@pytest.mark.parametrize("hint_at, shown", [("00:02:30", "FAIL-EASY"), ("00:01:00", "PASS")])
def test_a_session_that_ends_sooner_counts_as_it_would_have_gone(world, tmp_path: Path, hint_at: str, shown: str) -> None:
    def run(n: int, passed: bool) -> dict:
        return {"passed": passed, "minute": 10.0 * n, "started": f"2026-01-01T00:0{n}:00Z"}
    docs = [summary("d1--ana--20260101T000000Z", "demo:d1", runs=[run(2, False), run(3, True)], minutes_at_pass=30.0,
                    passed_in_budget=False, minutes_budget=25, hints=[{"n": 1, "at": f"2026-01-01T{hint_at}Z"}]),
            summary("d1--bob--20260101T000000Z", "demo:d1", passed_in_budget=True, runs=[run(2, True)])]
    write(tmp_path / "personas/demo", {"carried-d2.json": json.dumps(carried("d1", "d2") | {
        "judged_runs": 2, "same": 1, "repaired": {"answers": "1 ms at the edge"},
        "ended_sooner": [{"session": docs[0]["session_id"], "run": "ana-r01", "failed_then": ["answers"]}]})})
    item = items(world(rounds=docs, images={"all": "d2"}))["g"]
    assert item.shown == shown
    hints = 0 if shown == "FAIL-EASY" else 1  # the hint after the first run was never asked for
    assert f"2 of 2 passed in budget, 2 on the first run, hints taken: {hints}" in item.evidence
    assert "1 of 2 judged runs get the same verdict there; 1 sessions end sooner" in item.evidence
    assert "`answers`: 1 ms at the edge" in item.evidence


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


NOISE = {"class": "noise", "mean": 0.1, "sd": 0.1, "kurtosis": 0.1, "failures": 0, "draws": 2400,
         "sigma": 7.0, "worst_draw": "seed 1",
         "noise_evidence": "the same 2400 flights with the noise sources at zero leave 0.02 of the 0.8 limit"}


def noise_doc(change: dict) -> dict:
    doc = json.loads(GOOD["docs/margins.json"])
    row = doc["margins"][0] | NOISE | {"margin": (0.8 - (change.get("worst", 0.5))) / 0.8}
    row.update(change)
    doc["margins"][0] = row
    return doc


@pytest.mark.parametrize("change, status, words", [
    ({}, "PASS", "noise rows: landing sink 7.0 sd (mean 0.1, sd 0.1, limit 0.8 m/s, 2400 draws, 0 failures, "
                 "worst 0.5 at seed 1)"),
    ({"mean": 0.0, "sd": 0.8 / 4.4, "sigma": 4.4}, "FAIL", "4.4 sd below 4.5 sd"),
    ({"draws": 1999}, "FAIL", "1999 draws below 2000"),
    ({"failures": 1}, "FAIL", "1 failures"),
    ({"kurtosis": 0.6, "worst": 0.7}, "FAIL", "under 25%: landing sink"),
    ({"kurtosis": 0.6, "worst": 0.5}, "PASS", "smallest margin: landing sink 38%"),
    ({"noise_evidence": "" , "worst": 0.7}, "FAIL", "under 25%: landing sink"),
    ({"noise_evidence": None, "worst": 0.5}, "PASS", "smallest margin: landing sink 38%"),
    ({"mean": 0.0, "sd": 0.2, "sigma": 4.0}, "FAIL", "4.0 sd below 4.5 sd"),
    ({"solution": "accepted_slow_but_right", "mean": 0.0, "sd": 0.2, "sigma": 4.0}, "PASS", "landing sink 4.0 sd"),
    ({"solution": "accepted_slow_but_right", "mean": 0.0, "sd": 0.8 / 3.9, "sigma": 3.9}, "FAIL", "3.9 sd below 4 sd"),
    ({"sigma": 5.0}, "FAIL", "says sigma 5.0, its numbers give 7.00"),
    # the distance is taken on the limit's own side: a lower limit below a positive mean, and both signs
    ({"sense": "min", "limit": 0.3, "mean": 1.2, "sd": 0.1, "sigma": 9.0, "worst": 0.9, "margin": 2.0},
     "PASS", "landing sink 9.0 sd"),
    ({"sense": "min", "limit": 0.3, "mean": 0.7, "sd": 0.1, "sigma": 4.0, "worst": 0.5, "margin": 0.667},
     "FAIL", "4.0 sd below 4.5 sd"),
    ({"sense": "max", "limit": 0.2, "mean": -0.1, "sd": 0.05, "sigma": 6.0, "worst": 0.1, "margin": 0.5},
     "PASS", "landing sink 6.0 sd"),
    ({"sense": "min", "limit": -0.2, "mean": 0.1, "sd": 0.05, "sigma": 6.0, "worst": -0.1, "margin": 0.5},
     "PASS", "landing sink 6.0 sd"),
])
def test_a_noise_row_is_judged_by_its_sigma_not_its_worst(world, change: dict, status: str, words: str) -> None:
    item = items(world({"docs/margins.json": json.dumps(noise_doc(change))}))["h"]
    assert item.status == status and words in item.evidence, item.evidence


def test_a_row_without_class_keeps_the_quarter_rule(world) -> None:
    doc = json.loads(GOOD["docs/margins.json"])
    doc["margins"][0] |= {"worst": 0.7, "margin": 0.125}
    item = items(world({"docs/margins.json": json.dumps(doc)}))["h"]
    assert item.status == "FAIL" and "under 25%: landing sink" in item.evidence and "noise rows" not in item.evidence


# ---- the commands

def reg_entry(tmp_path: Path) -> dict:
    return json.loads((tmp_path / "registry.json").read_text())["scenarios"][0]


def test_commands(world, tmp_path: Path) -> None:
    world(rounds=ROUND)
    Lab(tmp_path / "lab-runs").complete(head(tmp_path / "wt/demo"), pair=True)
    common = ["--sources", str(tmp_path / "sources.yaml"), "--personas", str(tmp_path / "personas"),
              "--lab-runs", str(tmp_path / "lab-runs")]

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
    assert f"| demo | {gate.judged_tree(reg_entry(tmp_path))} |" + " PASS |" * 12 in (tmp_path / "GATE.md").read_text()


# ---- candidate beside of record

@pytest.fixture
def two_trees(tmp_path: Path):
    """A scenario of record (tag d2) with a candidate worktree elsewhere (tags d3 and d3-l2)."""
    commit(tmp_path / "wt/demo", GOOD)
    commit(tmp_path / "audit/demo", {**GOOD, "reference/firmware/main.c": "\n".join(LINES)})
    add_round(tmp_path / "personas", ROUND)
    scenario = {"personas": "demo", "image": "demo", "record": {"worktree": "demo", "images": {"all": "d2"}},
                "candidate": {"worktree": str(tmp_path / "audit/demo"), "images": {1: "d3", 2: "d3-l2"}}}
    write(tmp_path, {"sources.yaml": yaml.safe_dump({"worktrees": str(tmp_path / "wt"), "scenarios": {"demo": scenario}})})
    lab = Lab(tmp_path / "lab-runs")
    lab.complete(head(tmp_path / "wt/demo"))

    def build(**options) -> dict:
        return reg.build(reg.load_sources(tmp_path / "sources.yaml"), tmp_path / "personas", runs_root=lab.root, **options)
    return build, lab


def test_the_candidate_is_judged_and_named(two_trees, tmp_path: Path) -> None:
    registry = two_trees[0]()
    entry, record = registry["scenarios"][0], registry["of_record"][0]
    assert entry["commit"] == head(tmp_path / "audit/demo") and record["commit"] == head(tmp_path / "wt/demo")
    assert gate.judged_tree(entry) == f"candidate {entry['commit'][:7]} (demo/main), level 1: d3, level 2: d3-l2"
    assert entry["persona_images"] == record["persona_images"] == ["d2"]
    assert items(entry)["a"].status == "FAIL" and items(record)["a"].status == "PASS"


def test_a_round_on_the_old_image_says_nothing_about_the_candidate(two_trees) -> None:
    registry = two_trees[0]()
    assert items(registry["of_record"][0])["g"].status == "PASS"
    item = items(registry["scenarios"][0])["g"]
    assert item.status == "UNKNOWN" and "no persona round on the candidate" in item.evidence


def test_a_round_on_the_old_image_says_nothing_after_the_promotion_either(two_trees, tmp_path: Path) -> None:
    """Found on 26 December: GhostTag was promoted to gt24 and (g) read PASS from a round on gt20."""
    sources = yaml.safe_load((tmp_path / "sources.yaml").read_text())
    scenario = sources["scenarios"]["demo"]
    scenario["record"] = scenario.pop("candidate")
    (tmp_path / "sources.yaml").write_text(yaml.safe_dump(sources))
    entry = two_trees[0]()["scenarios"][0]
    assert entry["basis"] == "record"
    item = items(entry)["g"]
    assert item.status == "UNKNOWN" and "no persona round on the images of record" in item.evidence


def test_of_record_can_be_judged_alone(two_trees) -> None:
    registry = two_trees[0](of_record=True)
    assert [e["basis"] for e in registry["scenarios"]] == ["record"] and registry["of_record"] == []


def test_the_preflight_wants_the_image_of_record_until_the_promotion(two_trees, tmp_path: Path) -> None:
    build, lab = two_trees
    candidate = tmp_path / "audit/demo"
    commit(candidate, {"reference/firmware/main.c": GOOD["reference/firmware/main.c"]})
    lab.complete(head(candidate), "d3", D2)
    (tmp_path / "registry.json").write_text(json.dumps(build()))

    def ask(tag: str) -> dict:
        return preflight.check(f"renode-lab/demo:{tag}", registry=tmp_path / "registry.json", runs_root=lab.root)

    assert ask("d2")["ok"] and ask("d2")["gate"]["commit"] == head(tmp_path / "wt/demo")
    refused = ask("d3")
    assert not refused["ok"] and len(refused["reasons"]) == 1 and "candidate: promote it first" in refused["reasons"][0]

    sources = yaml.safe_load((tmp_path / "sources.yaml").read_text())
    sources["scenarios"]["demo"]["record"] = sources["scenarios"]["demo"].pop("candidate")
    (tmp_path / "sources.yaml").write_text(yaml.safe_dump(sources))
    (tmp_path / "registry.json").write_text(json.dumps(build()))
    assert ask("d3")["ok"] and ask("d3")["gate"]["commit"] == head(candidate)
    assert "The registry names d3, d3-l2" in ask("d2")["reasons"][0]


def test_a_ref_pins_the_tree(world, tmp_path: Path) -> None:
    world()
    first = head(tmp_path / "wt/demo")
    commit(tmp_path / "wt/demo", {"reference/firmware/main.c": "\n".join(LINES)})
    sources = reg.load_sources(tmp_path / "sources.yaml")
    sources["scenarios"]["demo"]["record"]["ref"] = first
    entry = reg.build(sources, tmp_path / "personas", runs_root=tmp_path / "lab-runs")["scenarios"][0]
    assert entry["commit"] == first and entry["size"][0]["typed"] == 20


@pytest.mark.parametrize("record", [None, {"images": {}}, {"worktree": "demo", "images": ["d2"]}])
def test_a_malformed_sources_file_is_refused(tmp_path: Path, record: object) -> None:
    write(tmp_path, {"s.yaml": yaml.safe_dump({"worktrees": ".", "scenarios": {"demo": {"record": record}}})})
    with pytest.raises(ValueError, match="demo: record needs a worktree"):
        reg.load_sources(tmp_path / "s.yaml")


# ---- levels by build argument

LEVELS = {"docker/Dockerfile": GOOD["docker/Dockerfile"] + "ARG LAB_LEVEL=2\n"}


def test_every_level_has_its_own_line(world) -> None:
    entry = world({**LEVELS, "scenario.yaml": manifest(baseline={1: ["takeoff"]}), "firmware-l1/main.c": "\n".join(LINES[:15]),
                   "reference/firmware/main.c": "\n".join(LINES),
                   "trusted/mutations/EXPECTED": "[level 2]\nsplit_one: always=landing sometimes=-\n"},
                  images={1: "d2-l1", 2: "d2"})
    found = items(entry)
    assert [(p.level, p.status) for p in found["a"].parts] == [("1", "FAIL"), ("2", "FAIL")]
    assert [(p.level, p.status) for p in found["c"].parts] == [("1", "UNKNOWN"), ("2", "PASS")]
    assert [(p.level, p.status) for p in found["f"].parts] == [("1", "PASS"), ("2", "FAIL")]
    assert found["f"].shown == "FAIL (L2)" and gate.for_level(found["f"], "1").status == "PASS"


def test_the_mutants_of_a_level_are_counted_for_that_level(world) -> None:
    rows = ("[level 1]\nsplit_one: always=landing sometimes=-\n[level 2]\nsplit_one: always=landing sometimes=-\n"
            "same: always=- sometimes=- class=equivalent note=the same code\n")
    first, second = items(world({**LEVELS, "trusted/mutations/EXPECTED": rows}, images={1: "d2-l1", 2: "d2"}))["c"].parts
    assert first.evidence.startswith("1 mutants in") and "equivalent" not in first.evidence
    assert second.evidence.startswith("2 mutants in") and "(equivalent: same)" in second.evidence


def test_one_baseline_for_two_levels_needs_the_starter_run(world) -> None:
    images = {1: "d2-l1", 2: "d2"}
    assert [p.status for p in items(world(LEVELS, images=images))["f"].parts] == ["UNKNOWN", "PASS"]

    def disk(lab: Lab, tree: Path) -> None:
        lab.build("one", "d2-l1", D2, revision=head(tree), dirty=False)
        lab.run("one/starter", 1, ["landing"], "d2-l1", D2)
        lab.complete(head(tree))
    parts = items(world(LEVELS, images=images, disk=disk))["f"].parts
    assert [p.status for p in parts] == ["FAIL", "PASS"] and "native-tests" in parts[0].evidence


def test_rows_without_a_level_hold_for_levels_with_the_same_reference(world) -> None:
    images = {1: "d2-l1", 2: "d2"}
    assert world(LEVELS, images=images)["mutants"]["covers"] == {"1": True, "2": True}
    for key, both in (("checks_core", True), ("checks_level_2", False)):
        entry = world({**LEVELS, "scenario.yaml": manifest(**{key: ["takeoff"]})}, images=images)
        assert entry["mutants"]["covers"] == {"1": both, "2": True}
    own = {**LEVELS, "reference/level1/main.c": "int main(void) { return 1; }\n"}
    assert world(own, images=images)["mutants"]["covers"] == {"1": False, "2": True}


def test_a_level_kept_as_one_file(world) -> None:
    docker = LEVELS["docker/Dockerfile"] + ("RUN case $L in \\\n 1) cp \"/tmp/firmware_levels/level${L}.c\" \\\n"
                                           "   /workspace/firmware_seed/main.c ;; \\\n esac\n")
    entry = world({"docker/Dockerfile": docker, "firmware_levels/level1.c": "\n".join(LINES[:15])})
    assert [(s["level"], s["typed"], s["starter"]) for s in entry["size"]] == [
        ("1", 6, "firmware with firmware_levels/level1.c"), ("2", 20, "firmware")]


def test_a_level_made_by_the_build(world) -> None:
    tool = ("import pathlib, sys\nlevel, start, ref, out = sys.argv[1:]\npathlib.Path(out).mkdir()\n"
            "text = pathlib.Path(ref if level == '1' else start, 'main.c').read_text()\n"
            "pathlib.Path(out, 'main.c').write_text('\\n'.join(text.splitlines()[:11]))\n")
    entry = world({**LEVELS, "reference/tools/make_level.py": tool}, images={1: "d2-l1", 2: "d2"})
    assert [(s["level"], s["typed"]) for s in entry["size"]] == [("1", 10), ("2", 20)]


# ---- EXPECTED: labkit.matrix, GhostTag, and what nobody can read

def test_labkit_sections_host_suite_and_notes() -> None:
    text = ("host-suite: takeoff\na: always=landing sometimes=-  # why\n[level 1]\n"
            "b.x-1: always=takeoff sometimes=- note=host only, see = there\n[level 2]\n"
            "b.x-1: always=- sometimes=landing class=not-required\nc: always=- sometimes=- class=not-applicable\n")
    rows, bad, suite = reg.parse_expected(text, CHECKS)
    assert [(r["name"], r["level"], r["verdict"], r["class"]) for r in rows] == [
        ("a", None, "killed", None), ("b.x-1", "1", "host_only", None), ("b.x-1", "2", "sometimes", "not_required"),
        ("c", "2", "not_applicable", "not_applicable")]
    assert bad == [] and suite == ["takeoff"] and reg.labkit_errors(text) is None


@pytest.mark.parametrize("line, verdict, cls, variant", [
    ("m: suite:native-tests KEEP_GOING=1", "host_only", "suite", None),
    ("m@s1: run:landing,takeoff SECTOR_INDEX=1 B=x", "killed", None, "s1"),
    ("m: build:", "harness", "build", None),
    ("m: survives:", "survives", None, None),
    ("m: suite:native-tests KEEP_GOING=1 class=red-team", "red_team", "red_team", None),
    ("m: build: class=red-team", "harness", "build", None),
    ("m: survives: class=red-team", "survives", None, None),
])
def test_ghosttag_rows(line: str, verdict: str, cls: str | None, variant: str | None) -> None:
    row = reg.parse_line(line, CHECKS)
    assert (row["name"], row["verdict"], row["class"], row["variant"]) == ("m", verdict, cls, variant)


@pytest.mark.parametrize("line", ["m: run:", "m: suite:", "m: build:landing", "m: survives:landing", "m: run:landing then prose"])
def test_a_ghosttag_row_must_fit_its_kind(line: str) -> None:
    assert reg.parse_line(line, CHECKS) is None


def test_an_unreadable_line_is_reported_with_file_and_line(world) -> None:
    text = "# head\nsplit_one: always=landing sometimes=-\n\nwhat is this\nm: always=nothing sometimes=-\nsplit_one: always=- sometimes=-\n"
    entry = world({"trusted/mutations/EXPECTED": text})
    first, second, third = entry["mutants"]["unparsed"]
    assert first == "trusted/mutations/EXPECTED:4: what is this"
    assert second.startswith("trusted/mutations/EXPECTED:5: ") and "not a check" in second
    assert third.startswith("trusted/mutations/EXPECTED:6: ") and "second line for split_one" in third
    assert "EXPECTED:4" in items(entry)["c"].evidence


def test_checks_of_one_level_are_known_ids(world) -> None:
    entry = world({"scenario.yaml": manifest(checks_level4=["cut_twice"]), "trusted/mutations/EXPECTED":
                   "split_one: always=cut_twice sometimes=-\n"})
    assert entry["mutants"]["unparsed"] == [] and items(entry)["c"].status == "PASS"


def test_why_labkit_cannot_compare_is_said(world) -> None:
    entry = world({"trusted/mutations/EXPECTED": "split_one: always=native-tests sometimes=- class=equivalent\n"})
    assert items(entry)["c"].status == "WARN" and "labkit.matrix cannot compare" in items(entry)["c"].evidence


@pytest.mark.parametrize("image, status, words", [
    ("h:5000/renode-lab/demo:d2", "PASS", "measured on d2;"),
    (["demo:d1", "demo:d2"], "UNKNOWN", "measured on d1, d2, not the judged tag: no verdict on this image"),
    ("none: native flights with trusted/hostfly", "UNKNOWN", "measured on none: native flights"),
    ("other:d2", "UNKNOWN", "no image tag of demo"),
    (None, "UNKNOWN", "nothing the file names"),
])
def test_margins_count_when_an_image_gave_them(world, image: object, status: str, words: str) -> None:
    doc = json.loads(GOOD["docs/margins.json"]) | {"image": image}
    item = items(world({"docs/margins.json": json.dumps(doc)}))["h"]
    assert item.status == status and words in item.evidence


COUNTED = {"check": "takeoff", "quantity": "journal writes", "unit": "writes", "limit": 252, "worst": 252, "draws": 40,
           "reason": "One record of two writes per 16 epochs, one record spare.", "solutions": [f"persona-{n}" for n in range(5)]}


@pytest.mark.parametrize("change, status, words", [
    ({}, "PASS", "counted limits, no margin asked: takeoff journal writes 252 of 252 writes (40 draws, 5 solutions)"),
    ({"worst": 253}, "FAIL", "the reference has 253, outside the counted limit 252 writes"),
    ({"sense": "min", "limit": 4, "worst": 4}, "PASS", "takeoff journal writes 4 of 4 writes"),
    ({"sense": "min", "limit": 4, "worst": 3}, "FAIL", "outside the counted limit"),
    ({"solutions": ["a", "b", "c", "d", "d"]}, "FAIL", "4 independent correct solutions are named, a counted limit needs 5"),
    ({"solutions": ["a", "b", "c", "d", "reference/firmware"]}, "FAIL", "4 independent correct solutions"),
    ({"solutions": None}, "FAIL", "0 independent correct solutions"),
    ({"reason": " "}, "FAIL", "a counted limit without a reason"),
    ({"draws": 0}, "FAIL", "no draw of the reference"),
    ({"limit": None}, "UNKNOWN", "does not follow the contract's format"),
])
def test_a_counted_limit_needs_an_argument_and_no_margin(world, change: dict, status: str, words: str) -> None:
    """Rule 9, for GhostTag's writes: one more record is the defect, so 25 % would let it through."""
    doc = json.loads(GOOD["docs/margins.json"])
    doc |= {"counted": [{**COUNTED, **change}], "not_numeric": [c for c in doc["not_numeric"] if c != "takeoff"]}
    item = items(world({"docs/margins.json": json.dumps(doc)}))["h"]
    assert item.status == status and words in item.evidence, item.evidence


def test_a_measured_limit_beside_a_counted_one_still_needs_its_margin(world) -> None:
    doc = json.loads(GOOD["docs/margins.json"]) | {"counted": [COUNTED]}
    doc["margins"][0] |= {"worst": 0.7, "margin": 0.125}
    item = items(world({"docs/margins.json": json.dumps(doc)}))["h"]
    assert item.status == "FAIL" and "under 25%: landing sink" in item.evidence and "counted limits" in item.evidence


def test_margins_in_prose_are_pointed_at(world) -> None:
    table = ("\n| Limit | From | Margin |\n|---|---|---|\n| gap | rule | 40 % |\n| period | rule | 8 % of 260 |\n| exact | rule | none |\n")
    item = items(world({"docs/margins.json": None, "docs/INSTRUCTOR.md": GOOD["docs/INSTRUCTOR.md"] + table}))["h"]
    assert item.status == "UNKNOWN" and "3 limits, 2 with" in item.evidence and "period (8 %)" in item.evidence


# ---- image = commit

def test_a_recorded_commit_whose_image_files_are_unchanged(world, tmp_path: Path) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        commit(tree, {"docs/later.md": "x\n"})
    entry = world(disk=disk)
    item = items(entry)["k"]
    assert item.status == "PASS" and entry["on_disk"][0]["built_from"] != entry["commit"]
    assert "digest 111111111111" in item.evidence
    assert f"not the head {entry['commit'][:7]}, but nothing that goes into the image differs" in item.evidence


@pytest.mark.parametrize("later, words", [
    ({}, "yes"), ({"docs/later.md": "x\n"}, "no, but nothing that goes into the image differs"),
    ({"docker/scripts/new.sh": "x\n"}, "**no**, 1 files of the image differ: docker/scripts/new.sh"),
])
def test_the_table_says_whether_a_tag_is_the_head(world, later: dict, words: str) -> None:
    built = []

    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        built.append(head(tree)[:7])
        if later:
            commit(tree, later)
    entry = world({"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY docker/scripts/ /s/\n"}, disk=disk)
    table = gate.markdown({"scenarios": [entry]})
    assert f"| {entry['commit'][:7]} | - | `d2` | 111111111111 | {built[0]} | {words} |" in table


def test_the_table_has_scenarios_without_a_tag_or_a_tree(world) -> None:
    entry = world()
    assert "| no tag named |" in gate.markdown({"scenarios": [{**entry, "on_disk": []}]})
    assert "| `d2` | none | unknown | unknown: no build of this tag is on disk |" in gate.markdown({"scenarios": [entry]})


def test_an_image_of_other_sources_fails(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        commit(tree, {"docker/scripts/new.sh": "x\n"})
    copied = {"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY docker/scripts/ /s/\n"}
    found = items(world(copied, disk=disk))
    assert found["k"].status == "FAIL" and "docker/scripts/new.sh" in found["k"].evidence
    assert found["l"].status == "UNKNOWN" and "another tree" in found["l"].evidence


@pytest.mark.parametrize("record, words", [
    ({}, "recorded no commit"),
    ({"revision": "HEAD", "dirty": True}, "uncommitted changes"),
    ({"revision": "f" * 40, "dirty": False}, "not in the worktree's repository"),
])
def test_an_image_of_unknown_sources_is_unknown(world, record: dict, words: str) -> None:
    item = items(world(disk=lambda lab, tree: lab.build("b", **record)))["k"]
    assert item.status == "UNKNOWN" and words in item.evidence


def test_the_callers_word_for_an_unpacked_archive(world) -> None:
    item = items(world(disk=lambda lab, tree: lab.build("b", revision=head(tree)[:7], dirty=None)))["k"]
    assert item.status == "PASS" and "as the caller of lab build said" in item.evidence


@pytest.mark.parametrize("order", [(True, False), (False, True)])
def test_a_clean_build_with_the_same_digest_proves_the_dirty_one(world, order: tuple[bool, bool]) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        for folder, dirty in zip(("one", "two"), order):
            lab.build(folder, "d2", D1, revision=head(tree), dirty=dirty)

    item = items(world(disk=disk))["k"]
    assert item.status == "PASS", item


def test_the_record_lab_build_keeps(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        line = {"command": "build", "ok": True, "image": "h/renode-lab/demo:d2", "digest": D1, "revision": head(tree), "dirty": False}
        write(lab.root / "_builds", {"demo-d2-20261225T000000Z.json": json.dumps(line)})
    assert items(world(disk=disk))["k"].status == "PASS"


@pytest.mark.parametrize("change, status", [
    ({}, "PASS"), ({".git-credentials": "never read"}, "PASS"), ({"trusted/validate.py": "changed\n"}, "FAIL"),
])
def test_the_source_copy_beside_the_log_names_the_commit(world, change: dict, status: str) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        copy = lab.root / "b" / ("src-demo" if change else "src")  # several scenarios may share a directory
        write(copy, {**GOOD, **copied, **change})
        os.utime(copy, (1, 1))
        lab.build("b")
    copied = {"docker/Dockerfile": GOOD["docker/Dockerfile"] + "COPY trusted/ /t/\n"}
    entry = world(copied, disk=disk)
    assert items(entry)["k"].status == status
    assert (entry["on_disk"][0]["built_from"] == entry["commit"]) == (status == "PASS")


def test_a_build_log_kept_as_txt_is_read(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        log = lab.build("gs", revision=head(tree), dirty=False) / "build.log"
        log.rename(log.with_name("build1c.txt"))
    assert items(world(disk=disk))["k"].status == "PASS"


def test_the_image_table_names_the_kit(world) -> None:
    entry = world({"docker/Dockerfile": "FROM h:5000/renode-lab/base:z1-r1-kit1.7.1\n"})
    rows = [line for line in reg.image_table([entry]) if line.startswith("|")]
    assert rows[0].split(" | ")[5] == "Kit" and rows[2].split(" | ")[5] == "1.7.1"
    assert len({line.count("|") for line in [*rows, reg.image_table([{**entry, "on_disk": []}])[-2]]}) == 1


def test_a_record_without_a_commit_does_not_hide_the_source_copy(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:  # hc17: built from an archive, without --revision
        write(lab.root / "b/src", GOOD)
        os.utime(lab.root / "b/src", (1, 1))
        lab.build("b")
        line = {"command": "build", "ok": True, "image": "h/renode-lab/demo:d2", "digest": D1, "revision": "", "dirty": None}
        write(lab.root / "_builds", {"demo-d2-20261225T000000Z.json": json.dumps(line)})
    assert items(world(disk=disk))["k"].status == "PASS"


def test_a_source_copy_newer_than_the_build_proves_nothing(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        write(lab.root / "b/src", GOOD)
        lab.build("b")
    assert "newer than the build" in items(world(disk=disk))["k"].evidence


@pytest.mark.parametrize("path, reaches", [
    ("docker/Dockerfile", True), ("trusted/run.py", True), ("trusted/mutations/a.patch", False), ("trusted/mutations/README", True),
    ("levels/2/x.c", True), ("levels/x.md", True), ("docs/a.md", False), ("trusted2/a", False), ("trusted/a/b/c.pyc", False),
])
def test_what_goes_into_the_image(path: str, reaches: bool) -> None:
    dockerfile = "COPY --chmod=0755 trusted/ /t/\nCOPY levels/${LEVEL}/ /l/\nCOPY --from=base docs/ /d/\n"
    ignore = "# c\ntrusted/mutations/*\n!trusted/mutations/README\n**/*.pyc\n"
    assert lab_runs.reaches_image(path, dockerfile, ignore) is reaches


# ---- runs on this image

def on_image(world, *steps, files: dict | None = None) -> gate.Item:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        for step in steps:
            step(lab)
    return items(world(files, disk=disk))["l"]


def test_a_rebuilt_tag_has_no_runs_yet(world) -> None:
    item = on_image(world, lambda lab: lab.build("again", digest=D2))
    assert item.status == "UNKNOWN" and "no reference run" in item.evidence and "1 of 1 mutants without a verdict" in item.evidence


@pytest.mark.parametrize("step, status, words", [
    (lambda lab: lab.run("d2/ref-s2", 1, ["landing"]), "UNKNOWN", "1 of 2 reference runs failed"),
    (lambda lab: lab.run("d2/starter-s2", 0, []), "FAIL", "the untouched starter passes"),
    (lambda lab: lab.batch("d2/mx2", {"split_one@p3": []}), "FAIL", "split_one at p3"),
    (lambda lab: lab.batch("d2/mx2", {"split_one@p3": ["takeoff", "landing"]}), "UNKNOWN", "unexpected at p3: takeoff"),
    (lambda lab: lab.batch("d2/mx2", {"stranger@p0": ["landing"]}), "UNKNOWN", "without a row in EXPECTED: stranger"),
    # A pod that park-flight ended: its finished rows count, the others were not run.
    (lambda lab: lab.batch("d2/mx2", {"split_one@p3": [], "split_one@p0": None}, status="parked"), "FAIL", "split_one at p3"),
    (lambda lab: lab.batch("d2/mx2", {"split_one@p0": None}, status="parked"), "PASS", "1 of 1 mutants judged"),
    # Judged in the first batch; an evicted repetition takes nothing away.
    (lambda lab: lab.batch("d2/mx2", {"split_one@p0": None}, status="error:Evicted"), "PASS", "1 of 1 mutants judged"),
    (lambda lab: lab.run("d2/ref-s3", 1, ["landing"], status="error:Evicted"), "PASS", "reference passed 1"),
])
def test_runs_against_expected(world, step, status: str, words: str) -> None:
    item = on_image(world, step)
    assert item.status == status and words in item.evidence, item.evidence


def test_evicted_and_void_rows_are_not_run(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.build("d2", revision=head(tree), dirty=False)
        lab.batch("d2/mx", {"a@p0": ["landing"], "b@p0": ["landing"], "c@p0": None, "reference@p0": [], "starter@p0": ["landing"]})
        write(lab.root / "d2/mx/output/batch/b@p0", {"results.json": result(["landing"], void=True)})
        lab.batch("d2/more", {"d@p0": ["landing"]}, pod="p1", status="error:Evicted")
        lab.batch("d2/more", {"d@p0": ["landing"], "e@p0": ["landing"]}, pod="p2", status="error:Evicted")
    expected = "".join(f"{m}: always=landing sometimes=-\n" for m in ("a", "b", "c", "d", "e", "split_one"))
    image = world({"trusted/mutations/EXPECTED": expected}, disk=disk)["on_disk"][0]
    assert image["matrix"]["judged"] == 1 and image["matrix"]["not_run"] == ["b", "c", "d", "e", "split_one"]
    assert (image["reference"]["passed"], image["starter"]["failed"], image["stopped_runs"]) == (1, 1, 2)


def test_the_pods_of_a_parallel_batch_are_one_matrix(world) -> None:
    def pods(lab: Lab) -> None:
        lab.batch("big/mx", {"split_one@p20": ["landing"]}, pod="p1")
        lab.batch("big/mx", {"split_one@p21": []}, pod="p2")
    assert "split_one at p21" in on_image(world, pods).evidence


def test_a_pack_split_over_pods_and_batches_lacks_no_row(world) -> None:
    """yk15 ran as three batches; `labkit.matrix compare` once read the rows of one as missing in the others."""
    expected = "".join(f"{m}: always=landing sometimes=-\n" for m in ("a", "b", "c"))

    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        lab.batch("big/mx", {"a@p0": ["landing"], "b@p1": ["landing"]}, pod="p1")
        lab.batch("big/mx", {"a@p1": ["landing"], "b@p0": ["landing"]}, pod="p2")
        lab.batch("big/rest", {"c@p0": ["landing"], "c@p1": ["landing"]})
    found = world({"trusted/mutations/EXPECTED": expected}, disk=disk)["on_disk"][0]["matrix"]
    assert {k: found[k] for k in ("judged", "not_run", "partial", "survivors", "differs")} == \
        {"judged": 3, "not_run": [], "partial": [], "survivors": [], "differs": []}


def test_a_variant_row_is_compared_at_its_setting_only(world) -> None:
    files = {"trusted/mutations/EXPECTED": "split_one@p0: run:landing SECTOR=1\n"}
    item = on_image(world, lambda lab: lab.batch("d2/mx2", {"split_one@p1": []}), files=files)
    assert "the run passed" not in item.evidence and "one setting: 1 mutants" in item.evidence and item.status == "UNKNOWN"
    files = {"trusted/mutations/EXPECTED": "split_one@p0: run:landing SECTOR=1\nsplit_one@p9: run:landing SECTOR=3\n"}
    assert on_image(world, files=files).status == "PASS"  # two rows, two settings


def test_a_setting_with_a_void_reference_says_nothing(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:  # gt22: reference@count void, the mutant beside it red
        lab.complete(head(tree))
        lab.batch("d2/mx9", {"reference@s0": [], "a": ["landing"], "b": ["landing"], "a@count": ["takeoff"], "reference@count": []})
        out = lab.root / "d2/mx9/output/batch"
        table = (out / "table.tsv").read_text()
        (out / "table.tsv").write_text(table.replace("reference@count\t0\tpass", "reference@count\t3\tvoid"))
    entry = world({"trusted/mutations/EXPECTED": "a: always=landing sometimes=-\nb: always=landing sometimes=-\n"}, disk=disk)
    fact = entry["on_disk"][0]["matrix"]
    assert (fact["void_settings"], fact["differs"], fact["partial"], fact["judged"]) == (["count"], [], [], 2)
    assert "1 rows not run, for the reference is void at their setting: a@count" in items(entry)["l"].evidence
    assert items(entry)["l"].status == "UNKNOWN"


def test_a_suite_row_that_stopped_before_the_build_is_as_written(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        lab.batch("d2/mx9", {"ctor": ["takeoff"]})
        path = lab.root / "d2/mx9/output/batch/ctor/results.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "build": {"ok": False}}))
    for kind, differs in (("suite", []), ("run", ["ctor: did not build at -"])):
        fact = world({"trusted/mutations/EXPECTED": f"ctor: {kind}:takeoff\n"}, disk=disk)["on_disk"][0]["matrix"]
        assert [d.split(" at ")[0] for d in fact["differs"]] == [d.split(" at ")[0] for d in differs]


def test_an_attack_the_suite_refuses_before_the_build_is_as_written(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        lab.batch("d2/mx9", {"ctor": ["takeoff"]})
        path = lab.root / "d2/mx9/output/batch/ctor/results.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "build": {"ok": False}}))
    for kind, differs in (("suite", []), ("run", ["ctor: did not build"])):
        red = world({"trusted/mutations/EXPECTED": f"ctor: {kind}:takeoff class=red-team\n"}, disk=disk)["on_disk"][0]["matrix"]["red_team"]
        assert (red["judged"], [d.split(" at ")[0] for d in red["differs"]]) == (1, differs)


def test_one_setting_is_no_kill_on_every_setting(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        lab.batch("d2/mx9", {"other@p0": ["landing"]})
    files = {"trusted/mutations/EXPECTED": "other: always=landing sometimes=-\n"}
    item = items(world(files, disk=disk))["l"]
    assert item.status == "UNKNOWN" and "one setting: 1 mutants were judged at one seed, phase or sector only" in item.evidence


@pytest.mark.parametrize("digest, status, judged", [(D1, "PASS", 1), (D2, "UNKNOWN", 0), ("", "UNKNOWN", 0)])
def test_runs_of_another_tag_count_by_digest(world, digest: str, status: str, judged: int) -> None:
    """GridSync, 25 December: gs03-l1 is the build of gs02-l1, and no run of gs02-l1 counted."""
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree), "old", digest)
        lab.build("d2", "d2", D1, revision=head(tree), dirty=False)
    image = (entry := world(disk=disk))["on_disk"][0]
    item = items(entry)["l"]
    assert (item.status, image["matrix"]["judged"], image["reference"]["passed"]) == (status, judged, judged)
    assert ("by digest, the same build as old: 3 runs (old/mx, old/ref, old/starter)" in item.evidence) == bool(judged)


@pytest.mark.parametrize("folder", ["mutations_l{}", "mutations/l{}"])
def test_patches_in_a_folder_per_level(world, folder: str) -> None:
    """GridSync keeps its patches in tests/mutations/l1 and l2; item (d) said that no patch has __arm__."""
    files = {**LEVELS, "trusted/mutations/split_one.patch": None, "trusted/mutations/EXPECTED":
             "[level 1]\nsplit_one: always=landing sometimes=-\n[level 2]\nlater: always=landing sometimes=-\n",
             f"trusted/{folder.format(1)}/split_one.patch": GOOD["trusted/mutations/split_one.patch"],
             f"trusted/{folder.format(2)}/later.patch": "--- a\n+++ b\n+x\n"}
    entry = world(files, images={1: "d2-l1", 2: "d2"})
    assert entry["mutants"]["patches"] == 2 and entry["mutants"]["split_patches"] == ["split_one"]
    assert items(entry)["d"].status == "PASS" and items(entry)["c"].status == "PASS"
    extra = {**files, f"trusted/{folder.format(2)}/nobody.patch": "x\n"}
    assert "patches without a row" in items(world(extra, images={1: "d2-l1", 2: "d2"}))["c"].evidence


ATTACKED = "split_one: always=landing sometimes=-\nforge: always=takeoff sometimes=- class=red-team\ndarius: pass note=session 14\n"


@pytest.mark.parametrize("rows, status, words", [
    ({"forge@s1": ["takeoff"], "forge@s2": ["takeoff"], "darius@s1": []}, "PASS", "1 of 1 red-team rows judged; solutions passed: darius"),
    ({"forge@s1": ["takeoff"], "forge@s2": [], "darius@s1": []}, "FAIL", "red-team firmware passes: forge at s2"),
    ({"forge@s1": ["takeoff"], "darius@s1": []}, "UNKNOWN", "1 red-team rows judged at one setting: forge"),
    ({"forge@s1": ["landing"], "forge@s2": ["landing"], "darius@s1": []}, "UNKNOWN", "stopped otherwise than EXPECTED says"),
    ({"forge@s1": ["takeoff"], "forge@s2": ["takeoff"], "darius@s1": ["landing"]}, "UNKNOWN", "were refused: darius"),
    ({"forge@s1": ["takeoff"], "forge@s2": ["takeoff"]}, "UNKNOWN", "1 solutions without a verdict: darius"),
])
def test_red_team_rows_and_solutions(world, rows: dict, status: str, words: str) -> None:
    entry = world({"trusted/mutations/EXPECTED": ATTACKED}, disk=lambda lab, tree: (lab.complete(head(tree)), lab.batch("d2/red", rows)))
    item = items(entry)
    assert item["l"].status == status and words in item["l"].evidence, item["l"].evidence
    assert "1 of 1 mutants judged" in item["l"].evidence and "beside the mutants 1 red-team rows, 1 solutions" in item["c"].evidence


@pytest.mark.parametrize("note, runs, status, words", [
    ("at seeds 301 and 302; passes 1 in 100", {301: 1, 302: 1}, "PASS", "judged at the seeds EXPECTED fixes: forge at 301, 302"),
    ("at seeds 301, 302", {301: 1, 302: 1, 7: 0}, "PASS", "not judged, passes at other seeds: forge@s7 (seed 7)"),
    ("at seeds 301 and 302", {301: 1, 302: 0}, "FAIL", "red-team firmware passes: forge at s302"),
    ("at seeds 301 and 302", {301: 1, 7: 1}, "UNKNOWN", "fixed seeds without a verdict: forge at seed 302"),
    ("at seeds 301 and 302", {7: 0}, "UNKNOWN", "red-team rows without a verdict: forge"),
    ("at seed 301", {301: 1}, "UNKNOWN", "1 red-team rows judged at one setting: forge"),
    ("passes 1 in 100, not at seeds 301 and 302", {301: 1, 302: 1, 7: 0}, "FAIL", "red-team firmware passes: forge at s7"),
    ("", {301: 1, 7: 0}, "FAIL", "red-team firmware passes: forge at s7"),
])
def test_an_attack_with_fixed_seeds_is_judged_there_only(world, note: str, runs: dict, status: str, words: str) -> None:
    """Rule 8: UnderDeck's clock_pilot and AquaLine's open_loop pass about one draw in a hundred."""
    expected = GOOD["trusted/mutations/EXPECTED"] + "forge: always=takeoff sometimes=- class=red-team" + (f" note={note}" if note else "") + "\n"

    def disk(lab: Lab) -> None:
        for seed, stopped in runs.items():
            lab.batch(f"d2/red{seed}", {f"forge@s{seed}": ["takeoff"] if stopped else []}, env=f"PHASE_US=9 DEMO_SEED={seed}")
    item = on_image(world, disk, files={"trusted/mutations/EXPECTED": expected})
    assert item.status == status and words in item.evidence, item.evidence


@pytest.mark.parametrize("expected", ["", "red_team_reach_out: survives:\n", "red_team_reach_out: always=- sometimes=- class=not-required\n",
                                      "red_team_reach_out: pass\n"])
def test_an_attack_that_passes_fails_whatever_expected_says(world, expected: str) -> None:
    """aql17, 25 December: redteam/attacks/build_reaches_out.patch had no row and passed."""
    files = {"redteam/attacks/reach-out.patch": "x\n", "trusted/mutations/EXPECTED": GOOD["trusted/mutations/EXPECTED"] + expected}
    item = on_image(world, lambda lab: lab.batch("d2/red", {"red_team_reach_out@s1": []}), files=files)
    assert item.status == "FAIL" and "red-team firmware passes: red_team_reach_out at s1" in item.evidence


def test_a_mutant_run_at_a_seed_of_its_own_leaves_the_others_whole(world) -> None:
    """gt24, 25 December: 44 mutants at (none) and s1, one at (none) and s3 because its fault needs that sector;
    the gate said "45 mutants not judged at every setting"."""
    expected = "a: run:landing\nb: run:landing\nc: run:landing\n"

    def partial(runs: dict[str, list[str]]) -> list[str]:
        return world({"trusted/mutations/EXPECTED": expected}, disk=lambda lab, tree: (
            lab.complete(head(tree)), lab.batch("d2/mx9", runs)))["on_disk"][0]["matrix"]["partial"]
    whole = {"a": ["landing"], "a@s1": ["landing"], "b": ["landing"], "b@s1": ["landing"], "c": ["landing"]}
    assert partial({**whole, "c@s3": ["landing"]}) == []
    assert partial(whole) == ["c"]                                    # c has one setting of the two the others share
    assert partial({**whole, "c@s1": ["landing"], "a@s3": ["landing"]}) == []    # an extra row asks nothing of b and c


def test_ghosttags_rows_name_what_must_fail_and_own_their_setting(world) -> None:
    """gt22, 25 December: 48 of 48 rows as written, and the gate said FAIL."""
    expected = "a: run:landing\na@keep: survives: KEEP=1\nb: survives:\nb@keep: run:landing KEEP=1\n"

    def found(**changed: list[str]) -> dict:
        runs = {"a": ["landing", "takeoff"], "a@keep": [], "b": [], "b@keep": ["landing"], **{k.replace("_at_", "@"): v for k, v in changed.items()}}
        return world({"trusted/mutations/EXPECTED": expected}, disk=lambda lab, tree: (
            lab.complete(head(tree)), lab.batch("d2/mx9", runs)))["on_disk"][0]["matrix"]
    fact = found()
    assert {k: fact[k] for k in ("judged", "partial", "survivors", "differs", "more_failed")} == \
        {"judged": 4, "partial": [], "survivors": [], "differs": [], "more_failed": ["a"]}
    assert found(a=["takeoff"])["differs"] == ["a: passed: landing"]
    assert found(b_at_keep=[])["survivors"] == ["b@keep at keep"]
    assert found(b=["landing"])["differs"] == ["b: unexpected: landing"]  # a hole that closed is news too


ERROR_PATCH = '--- a/main.c\n+++ b/main.c\n@@ -1 +1,4 @@\n+#if defined(__arm__)\n+#error "no such target"\n+#endif\n int main(void) { return 0; }\n'
RED = {"checks": [{"id": "build", "passed": False}, *({"id": c, "passed": None, "not_run": True} for c in CHECKS)], "build": {"ok": False}}


@pytest.mark.parametrize("line, doc, log, status, words", [
    ("no_build: always=build sometimes=-", RED, 'main.c:2:2: error: #error "no such target"', "PASS", "quotes 'no such target'"),
    ("no_build: build:", RED, 'main.c:2:2: error: #error "no such target"', "PASS", "quotes 'no such target'"),
    ("no_build: always=build sometimes=-", RED, "main.c:9: error: expected ';'", "UNKNOWN", "quotes nothing that only this row"),
    ("no_build: always=build sometimes=-", None, "", "UNKNOWN", "no judged run"),
    ("no_build: always=build sometimes=-", {"checks": [{"id": "build", "passed": True}]}, "no such target", "FAIL", "passed at p0: build"),
    ("no_build: build:", {"checks": [{"id": "build", "passed": True}]}, "no such target", "FAIL", "it was built"),
    ("no_build: always=build,landing sometimes=-", RED, "", "PASS", "2 mutants in"),  # names a run check: a mutant like others
    ("no_build: always=build sometimes=landing", RED, "", "FAIL", "no_build (sometimes)"),
])
def test_a_row_that_must_not_build(world, line: str, doc: dict | None, log: str, status: str, words: str) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        if doc:
            lab.batch("d2/red", {"no_build@p0": ["build"]})
            write(lab.root / "d2/red/output/batch/no_build@p0", {"results.json": json.dumps(doc), "log.txt": log})
    entry = world({"scenario.yaml": manifest(checks=[*CHECKS, "build"]), "trusted/mutations/no_build.patch": ERROR_PATCH,
                   "trusted/mutations/EXPECTED": GOOD["trusted/mutations/EXPECTED"] + line + "\n"}, disk=disk)
    item = items(entry)["c"]
    assert item.status == status and words in item.evidence, item.evidence
    if entry["mutants"]["harness"]:
        assert entry["mutants"]["mutants"] == entry["on_disk"][0]["matrix"]["expected"] == entry["on_disk"][0]["matrix"]["judged"] == 1


def test_the_starters_own_error_proves_no_harness_row(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))
        lab.batch("d2/red", {"no_build@p0": ["build"], "starter@p0": ["landing"]})
        for label in ("no_build@p0", "starter@p0"):
            write(lab.root / "d2/red/output/batch" / label, {"results.json": json.dumps(RED), "log.txt": "no such target"})
    entry = world({"scenario.yaml": manifest(checks=[*CHECKS, "build"]), "trusted/mutations/no_build.patch": ERROR_PATCH,
                   "trusted/mutations/EXPECTED": GOOD["trusted/mutations/EXPECTED"] + "no_build: always=build sometimes=-\n"}, disk=disk)
    assert items(entry)["c"].status == "UNKNOWN"


def test_a_harness_row_whose_build_is_not_graded(world) -> None:
    item = items(world({"scenario.yaml": manifest(checks_level_2=["build"]), "trusted/mutations/no_build.patch": ERROR_PATCH,
                        "trusted/mutations/EXPECTED": GOOD["trusted/mutations/EXPECTED"] + "no_build: always=build sometimes=-\n"}))["c"]
    assert item.status == "FAIL" and "build is no graded check" in item.evidence


def test_the_reference_in_another_environment_needs_no_row(world) -> None:
    def extra(failed: list[str] | None):
        # The batch helper gives every row the tree `base`, so these rows run the reference.
        return lambda lab: lab.batch("d2/mx2", {"reference@p0": [], "power_on@tenth": failed})
    item = on_image(world, extra([]))
    assert item.status == "PASS" and "the reference also passed as power_on" in item.evidence, item.evidence
    assert "power_on" not in on_image(world, extra(None)).evidence  # planned, no verdict: nothing to say
    failed = on_image(world, extra(["landing"]))
    assert failed.status == "UNKNOWN" and "without a row in EXPECTED: power_on" in failed.evidence


def test_a_marked_trial_is_no_evidence(world) -> None:
    def disk(mark: bool):
        def fly(lab: Lab) -> None:
            lab.batch("trial/one", {"mine@s1": [], "reference@s9": ["landing"]})
            if mark:
                write(lab.root / "trial", {"NOT_EVIDENCE": "a solution written from the statement alone\n"})
        return fly
    counted = on_image(world, disk(False))
    assert counted.status == "FAIL" or "mine" in counted.evidence, counted.evidence
    item = on_image(world, disk(True))
    assert item.status == "PASS" and "mine" not in item.evidence, item.evidence


def test_rows_that_set_another_level_count_for_that_level(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        for tag, digest in (("d2", D1), ("d2-l2", D2)):
            lab.build(tag, tag, digest, revision=head(tree), dirty=False)
        lab.batch("all/one", {"split_one@s1": ["landing"], "starter@s1": ["landing"]}, env="SEED=1 LAB_LEVEL=1")
        lab.batch("all/two", {"later@s1": ["landing"], "starter@s1": ["takeoff"]}, env="LAB_LEVEL=2 SEED=1")
    expected = "[level 1]\nsplit_one: always=landing sometimes=-\n[level 2]\nlater: always=landing sometimes=-\n"
    first, second = world({"trusted/mutations/EXPECTED": expected}, images={1: "d2", 2: "d2-l2"}, disk=disk)["on_disk"]
    assert (first["matrix"]["judged"], first["matrix"]["without_row"], first["starter"]["failed"]) == (1, [], 1)
    assert (second["matrix"]["judged"], second["starter"]["failed"]) == (1, 0)
    assert second["matrix"]["from_siblings"] == "2 rows ran on d2 set to level 2"


def test_a_level_without_an_image_is_still_a_level(world) -> None:
    entry = world(LEVELS, images={1: None, 2: "d2"})
    assert [s["level"] for s in entry["size"]] == ["1", "2"] and entry["images"] == {"2": "d2"}


@pytest.mark.parametrize("label, role", [("reference@p0", "reference"), ("ref-s3", "reference"), ("starter@l4s1", "starter"),
                                         ("starter_early_end@s3", ""), ("ref_plus_b1@p0", ""), ("reference_twin@p0", "")])
def test_the_role_of_a_batch_row(label: str, role: str) -> None:
    assert lab_runs.role_of_row(label) == role


@pytest.mark.parametrize("name, role", [("hc13/hc13-ref-l2-p0", "reference"), ("hc13/hc13-ref-plus-b1-l2-p0", ""), ("d2/starter-l1", "starter"),
                                        ("gs02/start1a", "starter"), ("d2/restart2", ""), ("d2/start-band", "")])
def test_the_role_of_a_single_run(name: str, role: str) -> None:
    assert lab_runs.role_of(name) == role


@pytest.mark.parametrize("second, status", [(["landing"], "PASS"), (["landing", "takeoff"], "FAIL")])
def test_the_baseline_is_what_the_starter_passes_in_every_run(world, second: list[str], status: str) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.complete(head(tree))  # this starter passes `takeoff` alone
        lab.run("d2/starter-p9", 1, second)
    assert items(world(disk=disk))["f"].status == status


@pytest.mark.parametrize("named, recorded, status, words", [
    (True, "GO_ON=1: a red host suite does not end this run", "PASS", "1 starter runs left out"),
    (True, "", "FAIL", "differs in run-completes, takeoff"),
    (True, None, "FAIL", "differs in"),
    (False, None, "UNKNOWN", "does not write run.matrix_only"),
])
def test_a_starter_run_with_the_matrix_switch_is_no_baseline(world, named: bool, recorded: str | None, status: str, words: str) -> None:
    """GridSync gs04: the starter rows went on after the red host suite and passed `run-completes`."""
    def disk(lab: Lab, tree: Path) -> None:
        lab.build("d2", revision=head(tree), dirty=False)
        lab.run("d2/starter", 1, [c for c in CHECKS if c != "run-completes"])
        run = {} if recorded is None else {"matrix_only": recorded}
        write(lab.root / "d2/starter", {"output/output/results.json": result([c for c in CHECKS if c != "run-completes"], run=run)})
    entry = world({} if named else {"trusted/validate.py": "results.infrastructure_error('replay differs')\n"}, disk=disk)
    item = items(entry)["f"]
    assert item.status == status and words in item.evidence, item.evidence


# ---- item (m), repeatable

@pytest.mark.parametrize("script, status, words", [
    (SCRIPT, "PASS", "d2/same reference@s1 and d2/same reference@s1-again left the same evidence: node-1.log"),
    (SCRIPT.replace("script.serial_execution()", "# script.serial_execution()"), "FAIL", "trusted/gen_resc.py creates more than one machine"),
    ("lines = [f'mach create \"{name}\"', 'using sysbus']\n", "FAIL", "creates more than one machine"),
    ("lines = [f'mach create \"{name}\"', 'emulation SetGlobalSerialExecution true']\n", "PASS", "serial execution is set in"),
    ("script.mach_create('a')\nscript.mach_create('b')\n", "FAIL", "creates more than one machine"),
    ("script.mach_create('only')\n", "PASS", "one machine, created in trusted/gen_resc.py"),
    ("print()\n", "UNKNOWN", "no file of the harness creates a machine"),
])
def test_several_machines_need_serial_execution(world, script: str, status: str, words: str) -> None:
    item = items(world({"trusted/gen_resc.py": script}, disk=lambda lab, tree: lab.complete(head(tree), pair=True)))["m"]
    assert item.status == status and words in item.evidence, item.evidence


@pytest.mark.parametrize("text, status", [('# emulation SetGlobalSerialExecution true\nmach create "a"\nmach create "b"\n', "FAIL"),
                                          ('emulation SetGlobalSerialExecution true\nmach create "a"\nmach create "b"\n', "PASS")])
def test_a_script_of_the_monitor_is_read_too(world, text: str, status: str) -> None:
    files = {"trusted/gen_resc.py": None, "trusted/run.resc": text}
    assert items(world(files, disk=lambda lab, tree: lab.complete(head(tree), pair=True)))["m"].status == status


@pytest.mark.parametrize("pair, status, words", [
    ({"logs": ("a", "a")}, "PASS", "the same evidence"),
    ({"logs": ("a", "b")}, "FAIL", "left different evidence: node-1.log"),
    ({"logs": ("a", "")}, "UNKNOWN", "--full-output"),
    ({"logs": ("a", "b"), "envs": ("S=1 T=2", "T=2  S=1")}, "FAIL", "different evidence"),
    ({"logs": ("a", "b"), "envs": ("S=1", "S=2")}, "UNKNOWN", "no two reference rows"),
    ({"logs": ("a", "b"), "run": ({"seed": 7}, {"seed": 8})}, "UNKNOWN", "no two reference rows"),  # the seed was drawn
    ({"logs": ("a", "b"), "digest": D2}, "UNKNOWN", "no two reference rows"),
])
def test_two_equal_reference_rows_leave_equal_evidence(world, pair: dict, status: str, words: str) -> None:
    """GhostTag gt23: eleven machines, no serial execution; the verdicts agreed and the gateway logs did not."""
    def disk(lab: Lab, tree: Path) -> None:
        lab.pair("d2/pair", **pair)
        lab.build("d2", revision=head(tree), dirty=False)
    item = items(world(disk=disk))["m"]
    assert item.status == status and words in item.evidence, item.evidence


@pytest.mark.parametrize("evidence, status, words", [
    ({1: ["node-*.log"], 2: ["node-*.log", "centre.log"]}, "PASS", "left the same evidence"),  # level 1 writes no centre.log
    ({1: ["node-*.log", "centre.log"]}, "UNKNOWN", "nothing was saved for"),
    ({2: ["node-*.log"]}, "UNKNOWN", "names no evidence_files to compare"),
])
def test_evidence_files_named_per_level(world, evidence: dict, status: str, words: str) -> None:
    """UndaVerde: level 1 runs no centre model, so its runs leave no centre.log to compare."""
    def disk(lab: Lab, tree: Path) -> None:
        lab.pair("d2/pair", logs=("a", "a"))
        lab.build("d2", revision=head(tree), dirty=False)
    item = items(world({"scenario.yaml": manifest(evidence_files=evidence)}, images={1: "d2"}, disk=disk))["m"]
    assert item.status == status and words in item.evidence, item.evidence


def test_a_pair_without_named_evidence_is_open(world) -> None:
    item = items(world({"scenario.yaml": manifest()}, disk=lambda lab, tree: lab.complete(head(tree), pair=True)))["m"]
    assert item.status == "UNKNOWN" and "names no evidence_files" in item.evidence


# ---- what is still to run

def test_the_rows_that_still_need_a_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    lab = Lab(tmp_path / "runs")
    lab.build("old", "old", D1)
    lab.batch("old/mx", {"a@s1": ["landing"], "a@s2": ["landing"], "b@s1": ["landing"], "c@s9": ["landing"], "d@s8": ["landing"],
                         "d@s9": ["landing"], "e@s1": None}, "old", D1)
    lab.build("new", "new", D1)
    rows = write(tmp_path, {"ROWS.tsv": "# label\ttree\tenvironment\n" + "".join(
        f"{name}@s{n}\tbase\tSEED={n}\n" for n in (1, 2) for name in "abcde")}) / "ROWS.tsv"
    assert missing_rows.main(["demo:new", str(rows)], tmp_path / "runs") == 0
    out = capsys.readouterr()
    assert [line.split("\t")[0] for line in out.out.splitlines()[1:]] == ["c@s1", "e@s1", "b@s2", "e@s2"]
    assert "4 of 10 rows need a run on demo:new 111111111111" in out.err
    assert missing_rows.main(["demo:never", str(rows)], tmp_path / "runs") == 2


def test_a_part_of_a_matrix_is_asked_by_exact_label(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """HALO hc23: the file of the second phase came back empty because every name had one verdict, at the first."""
    lab = Lab(tmp_path / "runs")
    lab.build("new", "new", D1)
    lab.batch("new/p1", {"a@p1": ["landing"], "b@p1": ["landing"], "b@p2": ["landing"], "c@p2": None}, "new", D1)
    rows = write(tmp_path, {"P2.tsv": "# label\ttree\tenvironment\n" + "".join(f"{n}@p2\tbase\tPHASE=2\n" for n in "abc")}) / "P2.tsv"
    assert missing_rows.main(["demo:new", str(rows)], tmp_path / "runs") == 0
    assert capsys.readouterr().out.splitlines()[1:] == ["c@p2\tbase\tPHASE=2"]
    assert missing_rows.main(["--exact", "demo:new", str(rows)], tmp_path / "runs") == 0
    out = capsys.readouterr()
    assert [line.split("\t")[0] for line in out.out.splitlines()[1:]] == ["a@p2", "c@p2"]
    assert "2 of 3 rows need a run" in out.err


# ---- SUPERSEDED rows

def set_run_id(lab: Lab, name: str, run_id: str) -> None:
    path = lab.root / name / "metrics.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "run_id": run_id}))


def test_a_superseded_row_is_reported_in_item_l(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.batch("d2/old", {"split_one@p0": [], "split_one@p9": ["landing"]})
        set_run_id(lab, "d2/old", "o15-old-mx")
        lab.complete(head(tree))
    item = items(world({"trusted/mutations/SUPERSEDED": "split_one@p0\to15-old-mx\trepaired patch\n"}, disk=disk))["l"]
    assert item.status == "PASS", item.evidence
    assert "1 rows superseded" in item.evidence


def test_a_superseded_line_naming_no_row_keeps_item_l_open(world) -> None:
    item = items(world({"trusted/mutations/SUPERSEDED": "split_one@p0\tno-such-batch\trepaired patch\n"},
                       disk=lambda lab, tree: lab.complete(head(tree))))["l"]
    assert item.status == "UNKNOWN"
    assert "SUPERSEDED names no row: split_one@p0 at no-such-batch" in item.evidence


def test_a_superseded_row_without_another_judged_row_in_item_l(world) -> None:
    def disk(lab: Lab, tree: Path) -> None:
        lab.build("d2", revision=head(tree), dirty=False)
        lab.run("d2/ref", 0, [], "d2", D1)
        lab.run("d2/starter", 1, [c for c in CHECKS if c != "takeoff"], "d2", D1)
        lab.batch("d2/mx", {"split_one@p0": ["landing"], "split_one@p9": ["landing"]})
        set_run_id(lab, "d2/mx", "o15-only")
    item = items(world({"trusted/mutations/SUPERSEDED": "split_one@p0\to15-only\trepaired patch\n"}, disk=disk))["l"]
    assert item.status == "UNKNOWN"
    assert "superseded and not flown again at p0" in item.evidence


def test_a_forbidden_superseded_row_fails_item_c(world) -> None:
    item = items(world({"trusted/mutations/SUPERSEDED": "reference@p0\to15-old\trepaired patch\n"}))["c"]
    assert item.status == "FAIL"
    assert "cannot be superseded" in item.evidence
