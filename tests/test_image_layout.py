"""The image definition: base tag, one ARG LEVEL, the harness root-only, no answers in the image."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "docker" / "Dockerfile").read_text(encoding="ascii")
IGNORE = (ROOT / ".dockerignore").read_text(encoding="ascii")
ENTRY = (ROOT / "docker" / "scripts" / "entrypoint.sh").read_text(encoding="ascii")


def test_base_image_and_one_level_argument():
    first = DOCKERFILE.splitlines()[0]
    assert first == "FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0"
    assert "ARG LEVEL=1" in DOCKERFILE
    assert "ARG LEVEL=2" not in DOCKERFILE


def test_only_the_chosen_level_is_copied_and_seeded():
    assert "COPY levels/${LEVEL}/ harness/level/" in DOCKERFILE
    assert "COPY levels/ " not in DOCKERFILE and "COPY levels/levels" not in DOCKERFILE
    # Level 2's starter is an overlay of the harness-owned tree, and its statement replaces the seed.
    assert "if [ -d harness/level/firmware ]; then cp -r harness/level/firmware/. firmware_seed/" in DOCKERFILE
    assert "if [ -d harness/level/problem ]; then rm -rf problem_seed" in DOCKERFILE
    assert "cp -r firmware_seed/. firmware/" in DOCKERFILE
    assert "chmod -R go-rwx harness" in DOCKERFILE


def test_no_reference_other_levels_tools_or_credentials_in_the_image():
    for line in DOCKERFILE.splitlines():
        if line.startswith("COPY "):
            assert "reference/" not in line
            assert "trusted/smoke" not in line
            assert not line.startswith("COPY tests") and " tests/" not in line
            assert "docs/" not in line
            assert ".git-credentials" not in line
    assert "COPY trusted/tools/ harness/tools/" in DOCKERFILE
    assert "COPY trusted/model/ harness/model/" in DOCKERFILE
    assert "COPY trusted/native/ harness/native/" in DOCKERFILE
    assert "COPY trusted/renode/ harness/renode/" in DOCKERFILE
    assert "COPY firmware/ harness/given/" in DOCKERFILE
    for tool in ("stage.sh", "run_cluster.sh", "typed_lines.py", "flown_margins.py"):
        assert f"harness/tools/{tool}" in DOCKERFILE
    for student in ("ss_pure.c", "ss_pure.h", "slidestage.c"):
        assert f"harness/given/src/{student}" in DOCKERFILE
    assert "rm -rf harness/given/tests" in DOCKERFILE


def test_dockerignore_keeps_answers_credentials_and_build_junk_out():
    entries = set(IGNORE.split())
    assert {"reference/", "tests/", "docs/", "trusted/smoke/", ".git-credentials",
            "output/", ".git/", ".claude/"} <= entries
    assert "**/__pycache__/" in entries


def test_bench_is_compiled_once_in_the_build():
    assert "STAGEPLANT-OK" in DOCKERFILE
    assert "harness/renode/StagePlant.cs" in DOCKERFILE
    assert "grep -qiE 'error|exception'" in DOCKERFILE


def test_entrypoint_runs_the_grader_from_root():
    assert ENTRY.splitlines()[0] == "#!/usr/bin/env bash"
    lines = [line for line in ENTRY.splitlines() if line.strip() and not line.startswith("#")]
    assert "set -uo pipefail" in ENTRY and "umask 022" in ENTRY and "cd /" in ENTRY
    assert lines[-1] == "exec python3 -P /workspace/harness/tools/grade.py"


def test_participant_surface_is_the_new_harness_not_the_old_blueprint():
    assert not (ROOT / "run.sh").exists()
    assert sorted(p.name for p in (ROOT / "renode").iterdir()) == ["README.md"]
    readme = (ROOT / "renode" / "README.md").read_text(encoding="ascii")
    assert "RP2040" not in readme and "StagePlant" in readme and "stage.log" in readme
    assert "0x50000000" in readme and "STEP" in readme
    for level, path in ((1, ROOT / "ide" / "problem" / "problem.md"),
                        (2, ROOT / "levels" / "2" / "problem" / "problem.md")):
        statement = path.read_text(encoding="ascii")
        assert statement.strip() != "statement: next build step"
        assert statement.startswith(f"# SlideStage, level {level}:")
        assert "statement is the standard" in statement


def test_level_starters_are_what_the_images_must_seed():
    stub = (ROOT / "firmware" / "src" / "ss_pure.c").read_text(encoding="ascii")
    assert stub.startswith("/* SlideStage: the pure functions. Yours to write; this stub builds and returns zeros. */")
    l2 = (ROOT / "levels" / "2" / "firmware" / "src" / "slidestage.c").read_text(encoding="ascii")
    assert "TODO(level 2)" in l2
    # Level 1's starter has none of level 2's TODO lines.
    assert not any("TODO(level 2)" in p.read_text(encoding="ascii")
                   for p in (ROOT / "firmware").rglob("*") if p.is_file())
    assert (ROOT / "levels" / "1" / "LEVEL").read_text(encoding="ascii").strip() == "1"
    assert (ROOT / "levels" / "2" / "LEVEL").read_text(encoding="ascii").strip() == "2"


def test_the_ide_serves_the_level_it_is_built_for():
    """The level 2 starter solves level 1: only the pick stage may see it, and compose names the level twice."""
    pick, final = (ROOT / "docker/Dockerfile.ide").read_text().split("FROM codercom/code-server:4.95.3\n")
    assert "ARG LEVEL=1" in pick and "COPY levels/ /tmp/pick/levels/" in pick
    assert "COPY levels" not in final and "firmware/ /opt" not in final.replace("/level/ /opt/challenge-seed/firmware/", "")
    assert "--from=pick /level/ /opt/challenge-seed/firmware/" in final
    assert "--from=pick /statement/ /opt/challenge-seed/problem/" in final
    assert (ROOT / "docker-compose.yml").read_text().count("LEVEL: ${LEVEL:-1}") == 2
