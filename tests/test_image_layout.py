"""The image definition: base tag, one ARG LEVEL, the harness root-only, no answers in the image."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "docker" / "Dockerfile").read_text(encoding="ascii")
IGNORE = (ROOT / ".dockerignore").read_text(encoding="ascii")
ENTRY = (ROOT / "docker" / "scripts" / "entrypoint.sh").read_text(encoding="ascii")
STAFF_TOOLS = ("stage.sh", "run_cluster.sh", "typed_lines.py", "flown_margins.py")
PARTICIPANT = ("rl_pure.c", "rl_pure.h", "raillock.c")


def test_base_image_and_one_level_argument():
    assert DOCKERFILE.splitlines()[0] == "FROM 10.0.0.1:5000/renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.14.0"
    assert "ARG LEVEL=1" in DOCKERFILE and "ARG LEVEL=2" not in DOCKERFILE


def test_only_the_chosen_level_is_copied_and_seeded():
    assert "COPY levels/${LEVEL}/ harness/level/" in DOCKERFILE
    assert "COPY levels/ " not in DOCKERFILE
    # Level 2's starter is an overlay of the harness-owned tree, and its statement replaces the seed.
    assert "if [ -d harness/level/firmware ]; then cp -r harness/level/firmware/. firmware_seed/" in DOCKERFILE
    assert "if [ -d harness/level/problem ]; then rm -rf problem_seed" in DOCKERFILE
    assert "cp -r firmware_seed/. firmware/" in DOCKERFILE
    assert "chmod -R go-rwx harness" in DOCKERFILE and "chown -R root:root harness" in DOCKERFILE


def test_the_harness_tree_is_the_trusted_one_and_given_lacks_the_participants_files():
    for part in ("tools", "model", "native", "renode"):
        assert f"COPY trusted/{part}/ harness/{part}/" in DOCKERFILE
    assert "COPY firmware/ harness/given/" in DOCKERFILE
    for student in PARTICIPANT:
        assert f"harness/given/src/{student}" in DOCKERFILE
    assert "rm -rf harness/given/tests" in DOCKERFILE


def test_no_reference_other_levels_tools_or_credentials_in_the_image():
    for line in DOCKERFILE.splitlines():
        if line.startswith("COPY "):
            for name in ("reference", "trusted/smoke", "tests/", "docs/", ".git-credentials"):
                assert name not in line
    entries = set(IGNORE.split())
    assert {"reference/", "tests/", "docs/", "trusted/smoke/", ".git-credentials",
            "output/", ".git/", ".claude/", "**/__pycache__/"} <= entries
    # Kept out of the build context, so no layer holds them; the rm in the Dockerfile is the second fence.
    for tool in STAFF_TOOLS:
        assert f"trusted/tools/{tool}" in entries and f"harness/tools/{tool}" in DOCKERFILE


def test_the_yard_is_compiled_once_in_the_build():
    load = DOCKERFILE.index("LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl")
    plant = DOCKERFILE.index("Miscellaneous.InterlockingPlant")
    assert load < plant  # the plant wants a processor
    assert "harness/renode/InterlockingPlant.cs" in DOCKERFILE and "RAILPLANT-OK" in DOCKERFILE
    assert "grep -qiE 'error|exception'" in DOCKERFILE


def test_entrypoint_runs_the_grader_from_root():
    assert ENTRY.splitlines()[0] == "#!/usr/bin/env bash"
    lines = [line for line in ENTRY.splitlines() if line.strip() and not line.startswith("#")]
    assert "set -uo pipefail" in ENTRY and "umask 022" in ENTRY and "cd /" in ENTRY
    assert lines[-1] == "exec python3 -P /workspace/harness/tools/grade.py"


def test_the_blueprints_board_is_gone():
    # run.sh stays: it starts compose for the IDE and push-platform-images.sh builds with it
    assert sorted(p.name for p in (ROOT / "docker" / "scripts").iterdir()) == ["entrypoint.sh", "start_ide.sh"]
    assert sorted(p.name for p in (ROOT / "renode").iterdir()) == ["README.md"]
    readme = (ROOT / "renode" / "README.md").read_text(encoding="ascii")
    assert "RP2040" not in readme and "InterlockingPlant" in readme and "rail.log" in readme
    assert "0x50000000" in readme and "LOCKS" in readme


def test_level_starters_are_what_the_images_must_seed():
    for name in PARTICIPANT:
        assert (ROOT / "firmware" / "src" / name).is_file()
        assert (ROOT / "levels" / "2" / "firmware" / "src" / name).is_file()
    assert "TODO(level 2)" in (ROOT / "levels/2/firmware/src/raillock.c").read_text(encoding="ascii")
    assert not any("TODO(level 2)" in p.read_text(encoding="ascii")
                   for p in (ROOT / "firmware").rglob("*") if p.is_file())
    for level in (1, 2):
        assert (ROOT / "levels" / str(level) / "LEVEL").read_text(encoding="ascii").strip() == str(level)
    for statement in (ROOT / "ide/problem/problem.md", ROOT / "levels/2/problem/problem.md"):
        assert statement.read_text(encoding="ascii").strip()


def test_the_ide_serves_the_level_it_is_built_for():
    """The level 2 starter solves level 1: only the pick stage may see it, and compose names the level twice."""
    pick, final = (ROOT / "docker/Dockerfile.ide").read_text().split("FROM codercom/code-server:4.95.3\n")
    assert "ARG LEVEL=1" in pick and "COPY levels/ /tmp/pick/levels/" in pick
    assert "COPY levels" not in final
    assert "--from=pick /level/ /opt/challenge-seed/firmware/" in final
    assert "--from=pick /statement/ /opt/challenge-seed/problem/" in final
    compose = (ROOT / "docker-compose.yml").read_text()
    assert compose.count("LEVEL: ${LEVEL:-1}") == 2 and "metrics" not in compose
