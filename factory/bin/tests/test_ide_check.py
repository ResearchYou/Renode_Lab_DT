"""`ide-check` on tiny scenario trees: what the IDE image of a level would hold, without docker."""

import subprocess
import sys
from pathlib import Path

CHECK = Path(__file__).resolve().parents[1] / "ide-check"

PICK = """FROM base AS pick
ARG LEVEL=1
COPY firmware/ /tmp/pick/1/
COPY levels/2/firmware/ /tmp/pick/2/
RUN cp -a /tmp/pick/${LEVEL} /level
FROM base
RUN apt-get install anything
COPY --from=pick /level/ /opt/challenge-seed/firmware/
COPY ide/problem/ /opt/challenge-seed/problem/
"""
COMPOSE = """services:
  digital-twin:
    build:
      dockerfile: docker/Dockerfile
      args: {LEVEL: "${LEVEL:-1}"}
  ide:
    build:
      dockerfile: docker/Dockerfile.ide
      args: {LEVEL: "${LEVEL:-1}"}
"""


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def check(tmp_path: Path, level: int, dockerfile: str = PICK, compose: str = COMPOSE) -> tuple[int, str]:
    tree = write(tmp_path / "tree", {
        "docker/Dockerfile": "ARG LEVEL=1\nFROM base\n",
        "docker/Dockerfile.ide": dockerfile,
        "docker-compose.yml": compose,
        "firmware/main.c": "stub\n",
        "firmware/notes.txt": "left out\n",
        "levels/2/firmware/main.c": "solved\n",
        "ide/problem/problem.md": "do it\n",
        ".dockerignore": "**/*.txt\n",
    })
    surfaces = {n: write(tmp_path / f"surface{n}", {"firmware/main.c": text, "problem/problem.md": "do it\n"})
                for n, text in ((1, "stub\n"), (2, "solved\n"))}
    other = 3 - level
    done = subprocess.run([sys.executable, "-B", CHECK, tree, "--level", str(level), "--surface", surfaces[level],
                           "--other", f"{other}={surfaces[other]}"], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def test_a_right_tree_is_green_at_both_levels(tmp_path: Path) -> None:
    assert check(tmp_path / "1", 1) == (0, "ok: level 1\n")
    assert check(tmp_path / "2", 2) == (0, "ok: level 2\n")


def test_compose_without_the_level_argument(tmp_path: Path) -> None:
    code, said = check(tmp_path, 1, compose=COMPOSE.replace('      args: {LEVEL: "${LEVEL:-1}"}\n', "", 1))
    assert code == 1
    assert "compose: service digital-twin does not pass LEVEL" in said
    assert "service ide" not in said


def test_level_1_files_at_level_2(tmp_path: Path) -> None:
    code, said = check(tmp_path, 2, PICK.replace("/tmp/pick/${LEVEL}", "/tmp/pick/1"))
    assert code == 1
    assert "firmware/main.c: differs" in said


def test_a_level_2_starter_deleted_later_is_still_in_a_layer_of_level_1(tmp_path: Path) -> None:
    code, said = check(tmp_path, 1, """FROM base
ARG LEVEL=1
COPY firmware/ /opt/challenge-seed/firmware/
COPY ide/problem/ /opt/challenge-seed/problem/
COPY levels/2/firmware/ /opt/challenge-seed/l2/
RUN rm -rf /opt/challenge-seed/l2
""")
    assert code == 1
    assert "foreign levels/2/firmware/main.c: of level 2" in said
    assert "differs" not in said


def test_a_reference_file_equal_to_level_1s_starter_is_not_foreign_at_level_2(tmp_path: Path) -> None:
    """Level 2 starts from level 1's solution and replaces one of its files: the old bytes stay in a layer."""
    over = ("FROM base\nCOPY reference/station/ /opt/challenge-seed/firmware/\n"
            "COPY levels/2/firmware/ /opt/challenge-seed/firmware/\nCOPY ide/problem/ /opt/challenge-seed/problem/\n")
    for text, code in (("stub\n", 0), ("secret\n", 1)):
        write(tmp_path / text.strip() / "tree", {"reference/station/main.c": text})
        got, said = check(tmp_path / text.strip(), 2, "ARG LEVEL=1\n" + over)
        assert got == code, said
        assert ("reference file not given at this level" in said) == bool(code)


def test_a_command_that_is_not_on_the_list_is_not_guessed(tmp_path: Path) -> None:
    code, said = check(tmp_path, 1, PICK.replace("RUN cp -a", "RUN curl -s x && cp -a"))
    assert code == 2
    assert "command not on the list: curl" in said


def test_all_takes_the_tree_at_the_images_commit_with_todays_ide_files(tmp_path: Path) -> None:
    wrong = PICK.replace("/tmp/pick/${LEVEL}", "/tmp/pick/1")
    check(tmp_path, 1, wrong)       # writes the tree and the surfaces
    tree = tmp_path / "tree"
    git = ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "image"]):
        subprocess.run([*git, *args], check=True)
    ref = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    write(tree, {"ide/problem/problem.md": "do it better\n"})      # after the image
    for n in (1, 2):
        (tmp_path / f"surface{n}").rename(tmp_path / f"tiny-t1-l{n}")
    sources = write(tmp_path, {"sources.yaml": f"""worktrees: {tmp_path}
scenarios:
  tiny: {{image: tiny, record: {{worktree: tree, ref: "{ref}", images: {{1: t1-l1, 2: t1-l2}}}}}}
"""}) / "sources.yaml"

    def run() -> tuple[int, str]:
        done = subprocess.run([sys.executable, "-B", CHECK, "--all", "-v", "--sources", sources, "--surfaces", tmp_path],
                              capture_output=True, text=True, check=False)
        return done.returncode, done.stdout + done.stderr

    code, said = run()
    assert code == 1 and "tiny l2: firmware/main.c: differs" in said and "problem.md" not in said
    write(tree, {"docker/Dockerfile.ide": PICK})
    assert run()[0] == 0
