"""pack-check on a tiny scenario repository built in a temporary directory."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BIN)]
import pack_check  # noqa: E402

MAIN = "int main(void)\n{\n    return 0;\n}\n"
PATCH_A = """--- a/main.c
+++ b/main.c
@@ -1,4 +1,4 @@
 int main(void)
 {
-    return 0;
+    return 10;
 }
"""
PATCH_B = PATCH_A.replace("return 10;", "return 20;")

GEN = """import shutil, subprocess, sys
from pathlib import Path
out, root = Path(sys.argv[1]), Path(__file__).resolve().parents[1]
shutil.copytree(root / "reference", out / "base")
for name in ("starter", "mut_a", "mut_b"):
    src = root / "starter" if name == "starter" else root / "reference"
    shutil.copytree(src, out / "overlay" / name)
    if name != "starter":
        subprocess.run(["patch", "-s", "-p1", "-i", str(root / "patches" / f"{name}.patch")], cwd=out / "overlay" / name, check=True)
(out / "overlay/mut_b/extra.txt").unlink()
(out / "overlay/mut_b/.lab-delete").write_text("extra.txt\\n")
rows = [(n, "base" if n == "reference" else f"base=base overlay=overlay/{n}") for n in ("reference", "starter", "mut_a", "mut_b")]
lines = ["# label\\ttree\\tenvironment"]
for n, t in rows:
    if n == "reference":
        lines += [f"reference@s1\\t{t}\\tSEED=1", f"reference@s1-again\\t{t}\\tSEED=1",
                  f"reference@s2\\t{t}\\tSEED=2"]
    else:
        lines += [f"{n}@s{s}\\t{t}\\tSEED={s}" for s in (1, 2)]
(out / "ROWS.tsv").write_text("\\n".join(lines) + "\\n")
"""

GEN_WHOLE = """import shutil, sys
from pathlib import Path
out = Path(sys.argv[1])
root = Path(__file__).resolve().parents[1]
out.mkdir(parents=True, exist_ok=True)
shutil.copytree(root / "reference", out / "reference")
shutil.copytree(root / "starter", out / "starter")
shutil.copytree(root / "reference", out / "mut_a")
(out / "mut_a/main.c").write_text("int main(void)\\n{\\n    return 10;\\n}\\n")
rows = ["# label\\ttree\\tenvironment"]
for name in ("reference", "starter", "mut_a"):
    for seed in (1, 2):
        rows.append(f"{name}@s{seed}\\t{name}\\tSEED={seed}")
rows.append("reference@s1-again\\treference\\tSEED=1")
(out / "ROWS.tsv").write_text("\\n".join(rows) + "\\n")
"""

FAIL = """import sys
for number in range(1, 31):
    print(f"out-{number:02d}")
sys.exit(3)
"""


def write(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "scenario"
    write(root, {
        "reference/main.c": MAIN,
        "reference/extra.txt": "removed by mut_b\n",
        "reference/given.h": "int given(void);\n",
        "starter/main.c": "int main(void)\n{\n    return 1;\n}\n",
        "starter/tests/check.c": "int check(void) { return 0; }\n",
        "patches/mut_a.patch": PATCH_A,
        "patches/mut_b.patch": PATCH_B,
        "tools/gen.py": GEN,
        "tools/gen_whole.py": GEN_WHOLE,
        "tools/fail.py": FAIL,
        "docker/Dockerfile": "FROM scratch\nCOPY . /app/\n",
        ".dockerignore": "docs/\n",
    })
    for command in (["init", "-q", "-b", "demo/main"], ["add", "-A"],
                    ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(root), *command], check=True, capture_output=True)
    return root


def generate(repo: Path, pack: Path, script: str = "tools/gen.py") -> None:
    subprocess.run([sys.executable, script, str(pack), "1"], cwd=repo, check=True)


def command(script: str = "tools/gen.py") -> str:
    return f"{sys.executable} {script} {{out}} {{level}}"


def run(capsys: pytest.CaptureFixture[str], args: list[str], runs_root: Path | None = None) -> tuple[int, str]:
    code = pack_check.main(args, runs_root=runs_root)
    out = capsys.readouterr()
    return code, out.out + out.err


def base_args(repo: Path, pack: Path, rows: Path | None = None) -> list[str]:
    return ["--worktree", str(repo), "--commit", "HEAD", "--level", "1", "--pack", str(pack),
            "--rows", str(rows or pack / "ROWS.tsv")]


def test_all_equal(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """No defect: the generator's own pack must be reported equal, and stale trees only warned about."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command()])
    assert code == 0, out
    for label in ("reference", "starter", "mut_a", "mut_b"):
        assert f"EQUAL {label}" in out
    assert "labels 4: equal 4, differs 0, unknown 0; expected: missing 0, unknown 0, settings 0" in out


def test_reference_another_tree_coldgate(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Stands for ColdGate's pack: the row named reference ran an accepted solution, not the reference tree."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "base/main.c").write_text("int main(void) { return 99; }\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command()])
    assert code == 1
    assert "DIFFERS reference: main.c" in out


def test_starter_missing_overlay_file_ghosttag(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Stands for GhostTag rows-packs: the starter overlay dropped tests/test_protocol.c."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "overlay/starter/tests/check.c").unlink()
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command()])
    assert code == 1
    assert "DIFFERS starter: tests/check.c" in out
    assert "missing in pack" in out


def test_overlay_stale_extra_file(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An overlay carries a file the generator does not produce: the student tree is not the one regenerated."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "overlay/mut_a/stale.c").write_text("stale\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command()])
    assert code == 1
    assert "DIFFERS mut_a: stale.c" in out
    assert "extra in pack" in out


def test_overlay_lab_delete(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An overlay's .lab-delete must be applied: without it the shipped mut_b keeps base's extra.txt."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "overlay/mut_b/.lab-delete").unlink()
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command()])
    assert code == 1
    assert "DIFFERS mut_b: extra.txt" in out
    assert "extra in pack" in out


def test_stale_tree_warning(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An overlay tree no rows file names is a STALE warning, not a failure."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "overlay/orphan").mkdir()
    (pack / "overlay/orphan/x.c").write_text("x\n")
    rows = tmp_path / "rows.tsv"
    rows.write_text((pack / "ROWS.tsv").read_text())
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command()])
    assert code == 0, out
    assert "STALE overlay/orphan" in out


def test_label_generator_does_not_know(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The pack's rows file flies a label the scenario's generator has no tree for."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text((pack / "ROWS.tsv").read_text() + "mystery@s1\tbase\tSEED=1\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command()])
    assert code == 1
    assert "UNKNOWN mystery" in out


def test_whole_tree_pack(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Stands for UnderDeck's whole-tree packs: tree specs are directory names, with no base/overlay."""
    pack = tmp_path / "pack"
    generate(repo, pack, "tools/gen_whole.py")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command("tools/gen_whole.py")])
    assert code == 0, out
    assert "labels 3: equal 3, differs 0, unknown 0" in out
    (pack / "starter/main.c").write_text("int main(void) { return 77; }\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command("tools/gen_whole.py")])
    assert code == 1
    assert "DIFFERS starter: main.c" in out


def test_given_file_differs_not_failing(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A given file the grader replaces differs: listed as given: differs, but the verdict is EQUAL."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "base/given.h").write_text("int other_given(void);\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--given", "given.h"])
    assert code == 0, out
    assert "EQUAL reference" in out
    assert "given: differs given.h" in out
    assert "DIFFERS" not in out


def test_expected_missing_and_unknown(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """EXPECTED names a row no rows file flies and does not know a label that is flown."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    expected = tmp_path / "EXPECTED"
    expected.write_text("[level 1]\nreference: pass\nstarter: always=x sometimes=-\n"
                        "mut_a: always=x sometimes=-\nmissing_one: always=x sometimes=-\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--expected", str(expected)])
    assert code == 1
    assert "missing 1, unknown 1, settings 0" in out
    assert "missing_one" in out
    assert "mut_b" in out


def test_label_flown_at_other_settings(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Stands for GhostTag's arch_rollover_page_one and refembed: one label is not flown at the settings of its class."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text("\n".join(line for line in (pack / "ROWS.tsv").read_text().splitlines()
                              if not line.startswith("mut_a@s2")) + "\n")
    expected = tmp_path / "EXPECTED"
    expected.write_text("[level 1]\nreference: pass\nstarter: always=x sometimes=-\n"
                        "mut_a: always=x sometimes=-\nmut_b: always=x sometimes=-\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command(), "--expected", str(expected)])
    assert code == 1
    assert "missing 0, unknown 0, settings 1" in out
    assert "mut_a" in out


def test_a_row_may_fly_at_more_settings_than_its_class(tmp_path: Path) -> None:
    """AquaLine flies a design a check used to fail also at the seed it failed at: stricter, not a problem. A row
    with fewer settings than the others stays one, also in a class of two."""
    def problems(seeds: dict[str, str], note: str = "") -> list[str]:
        expected = tmp_path / "EXPECTED"
        expected.write_text("[level 1]\n" + "".join(f"{name}: pass{note}\n" for name in seeds))
        settings = {name: {frozenset({("SEED", seed)}) for seed in given} or {frozenset()} for name, given in seeds.items()}
        return [one["label"] for one in pack_check.expected_facts([expected], 1, set(seeds), settings)["settings"]]

    assert problems({"a": "12", "b": "12", "c": "129"}) == []
    assert problems({"a": "12", "b": "12", "c": "19"}) == ["c"]
    assert problems({"a": "1", "b": "12"}) == ["a"]
    # UndaVerde and StackWatch fly one row with no variable at all, as the platform does; the note has to say so
    assert problems({"a": "12", "b": "12", "c": ""}) == ["c"]
    assert problems({"a": "12", "b": "12", "c": ""}, " note=the reference graded as a participant is") == []
    assert problems({"a": "12", "b": "12", "c": "1"}, " note=the reference graded as a participant is") == ["c"]


def test_a_setting_named_in_the_older_format_is_the_rows_own(tmp_path: Path) -> None:
    """GhostTag's arch_rollover_page_one flies at sector 1, where its defect lies, and not at its class's sector 0; refembed
    flies once, because the build refuses it."""
    expected = tmp_path / "EXPECTED"
    expected.write_text("[level 1]\na: run:x\nb: run:x\nc: run:y SECTOR_INDEX=1\n"
                        "d: build: Permission denied\n")

    def problems(c: str) -> list[str]:
        settings = {name: {frozenset({("SECTOR_INDEX", at)}) for at in given}
                    for name, given in {"a": "02", "b": "02", "c": c, "d": "0"}.items()}
        return [one["label"] for one in pack_check.expected_facts([expected], 1, set("abcd"), settings)["settings"]]

    assert problems("13") == []
    assert problems("02") == ["c"]


@pytest.mark.parametrize("note, problems", [("at seeds 1 and 2 only, where it fails", 0), ("at seeds 1 and 7", 1)])
def test_a_row_with_fixed_seeds_is_held_to_its_note(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                                    note: str, problems: int) -> None:
    """AquaLine's open_loop flies at two seeds while the attacks beside it fly at two start phases."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text((pack / "ROWS.tsv").read_text())
    expected = tmp_path / "EXPECTED"
    expected.write_text("[level 1]\nreference: pass\nstarter: always=x sometimes=-\n"
                        f"mut_a: always=x sometimes=- note={note}\nmut_b: always=x sometimes=-\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command(), "--expected", str(expected)])
    assert (code, f"settings {problems}" in out) == (min(problems, 1), True), out


def test_build_record_other_commit(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The newest build record of the image tag names another commit than the one checked."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    runs = tmp_path / "runs"
    write(runs, {"_builds/demo-1.json": json.dumps({
        "command": "build", "ok": True, "image": "h:5000/renode-lab/demo:d2",
        "digest": "sha256:" + "1" * 64, "revision": "0" * 40}) + "\n"})
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--image", "renode-lab/demo:d2"],
                    runs_root=runs)
    assert code == 1
    assert f"image built from {'0' * 40}" in out


def test_build_record_matches(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A build record naming the checked commit passes."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    runs = tmp_path / "runs"
    write(runs, {"_builds/demo-1.json": json.dumps({
        "command": "build", "ok": True, "image": "h:5000/renode-lab/demo:d2",
        "digest": "sha256:" + "1" * 64, "revision": head}) + "\n"})
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--image", "renode-lab/demo:d2"],
                    runs_root=runs)
    assert code == 0, out


def test_json_output(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--json prints one JSON object with the same counts instead of the text lines."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    (pack / "base/main.c").write_text("int main(void) { return 99; }\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--json"])
    assert code == 1
    doc = json.loads(out)
    assert doc["labels"] == 4 and doc["differs"] == 1 and doc["equal"] == 3
    assert any(item["label"] == "reference" and item["status"] == "DIFFERS" for item in doc["results"])


def test_generator_fails(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A generator that exits nonzero ends pack-check with 2 and its last 20 lines."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command("tools/fail.py")])
    assert code == 2
    assert "out-30" in out
    assert "out-11" in out
    assert "out-10" not in out


def test_generator_no_rows(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A generator that succeeds without writing a rows file ends pack-check with 2."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    script = tmp_path / "empty.py"
    script.write_text("import sys\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", f"{sys.executable} {script} {{out}} {{level}}"])
    assert code == 2

def test_label_flown_from_two_trees_has_both_compared(repo: Path, tmp_path: Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    """A second rows file flies `reference` from another tree: the first row being right must not hide it."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    second = pack / "PAIR.tsv"
    second.write_text("reference@s3\tbase=base overlay=overlay/mut_a\tSEED=3\n")
    code, out = run(capsys, base_args(repo, pack) + ["--rows", str(second), "--generate", command()])
    assert code == 1, out
    assert "EQUAL reference [base]" in out
    assert "DIFFERS reference [base + overlay/mut_a]: main.c" in out
    assert "labels 5: equal 4, differs 1" in out


def git_commit(repo: Path, message: str = "change") -> str:
    for command in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", message]):
        subprocess.run(["git", "-C", str(repo), *command], check=True, capture_output=True)
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()


def build_record(runs: Path, revision: str) -> None:
    write(runs, {"_builds/demo-1.json": json.dumps({
        "command": "build", "ok": True, "image": "h:5000/renode-lab/demo:d2",
        "digest": "sha256:" + "1" * 64, "revision": revision}) + "\n"})


def test_image_same_commit(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G1: the image's build record names the checked commit; the image line names the match."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    runs = tmp_path / "runs"
    build_record(runs, head)
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--image", "renode-lab/demo:d2"],
                    runs_root=runs)
    assert code == 0, out
    assert f"image renode-lab/demo:d2: built from {head}" in out


def test_image_other_commit_nothing_in_image_differs(repo: Path, tmp_path: Path,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    """G1: the image was built before a commit that changes only files outside the image (docs/, ignored)."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    built = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                           text=True).stdout.strip()
    (repo / "docs").mkdir()
    (repo / "docs/notes.txt").write_text("notes\n")
    head = git_commit(repo, "docs")
    runs = tmp_path / "runs"
    build_record(runs, built)
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--image", "renode-lab/demo:d2"],
                    runs_root=runs)
    assert code == 0, out
    assert f"image renode-lab/demo:d2: built from {built}, not {head}, but nothing that goes into the image differs" in out


def test_image_other_commit_paths_in_image_differ(repo: Path, tmp_path: Path,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    """G1: the image was built before a commit that changes a file the Dockerfile copies."""
    built = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                           text=True).stdout.strip()
    (repo / "starter/main.c").write_text("int main(void) { return 55; }\n")
    head = git_commit(repo, "code")
    pack = tmp_path / "pack"
    generate(repo, pack)
    runs = tmp_path / "runs"
    build_record(runs, built)
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(), "--image", "renode-lab/demo:d2"],
                    runs_root=runs)
    assert code == 1, out
    assert f"image renode-lab/demo:d2: built from {built}; 1 paths that go into the image differ: starter/main.c" in out


def test_expected_row_only_in_second_file(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G2: a row missing from the first EXPECTED and present in the second counts; both files are level rows."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    first = tmp_path / "EXPECTED"
    second = tmp_path / "EXPECTED.more"
    first.write_text("[level 1]\nreference: pass\nstarter: always=x sometimes=-\nmut_a: always=x sometimes=-\n")
    second.write_text("[level 1]\nmut_b: always=x sometimes=-\n")
    code, out = run(capsys, base_args(repo, pack) + ["--generate", command(),
                                                     "--expected", str(first), "--expected", str(second)])
    assert code == 0, out
    assert "missing 0, unknown 0, settings 0" in out


def test_controls_missing_pair(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G3: rows with a reference and a starter but no reference pair fail CONTROLS-MISSING pair."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text("# label\ttree\tenvironment\nreference@s1\tbase\tSEED=1\n"
                    "starter@s1\tbase=base overlay=overlay/starter\tSEED=1\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command()])
    assert code == 1, out
    assert "CONTROLS-MISSING pair" in out
    assert "CONTROLS-MISSING starter" not in out
    assert "controls: missing 1" in out


def test_controls_missing_starter(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G3: rows with a reference pair but no starter row fail CONTROLS-MISSING starter."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text("# label\ttree\tenvironment\nreference@s1\tbase\tSEED=1\n"
                    "reference@s1-again\tbase\tSEED=1\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command()])
    assert code == 1, out
    assert "CONTROLS-MISSING starter" in out
    assert "CONTROLS-MISSING pair" not in out
    assert "controls: missing 1" in out


def test_controls_pair_environments_differ(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G3: a reference pair whose two rows fly at different environments is no pair."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text("# label\ttree\tenvironment\nreference@s1\tbase\tSEED=1\n"
                    "reference@s1-again\tbase\tSEED=2\n"
                    "starter@s1\tbase=base overlay=overlay/starter\tSEED=1\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command()])
    assert code == 1, out
    assert "CONTROLS-MISSING pair" in out
    assert "controls: missing 1" in out


def test_no_controls_supplementary_pack(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G3: --no-controls passes a supplementary pack that has no pair or starter and says so."""
    pack = tmp_path / "pack"
    generate(repo, pack)
    rows = tmp_path / "rows.tsv"
    rows.write_text("# label\ttree\tenvironment\nreference@s1\tbase\tSEED=1\n")
    code, out = run(capsys, base_args(repo, pack, rows) + ["--generate", command(), "--no-controls"])
    assert code == 0, out
    assert "controls: not asked" in out
    assert "CONTROLS-MISSING" not in out


def test_all_yaml_levels_and_no_command(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """G4: --all runs each level of the yaml, one summary line each, and names a scenario with no command."""
    good = tmp_path / "good"
    bad = tmp_path / "bad"
    generate(repo, good)
    generate(repo, bad)
    (bad / "base/main.c").write_text("int main(void) { return 99; }\n")
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    runs = tmp_path / "runs"
    build_record(runs, head)
    yaml_file = tmp_path / "pack-commands.yaml"
    yaml_file.write_text(
        "scenarios:\n"
        "  Demo:\n"
        f"    worktree: {repo}\n"
        "    commit: HEAD\n"
        f"    generator: '{sys.executable} tools/gen.py {{out}} {{level}}'\n"
        "    note: test scenario\n"
        "    levels:\n"
        "      1:\n"
        f"        pack: {good}\n"
        "        rows: [ROWS.tsv]\n"
        "        given: []\n"
        "        expected: []\n"
        "        image: renode-lab/demo:d2\n"
        "      2:\n"
        f"        pack: {bad}\n"
        "        rows: [ROWS.tsv]\n"
        "        given: []\n"
        "        expected: []\n"
        "        image: renode-lab/demo:d2\n"
        "  NoCmd:\n"
        "    note: no pack command in the repository\n")
    code, out = run(capsys, ["--all", "--file", str(yaml_file)], runs_root=runs)
    assert code == 1, out
    lines = out.splitlines()
    assert "Demo level 1: OK labels 4" in lines
    assert ("Demo level 2: FAIL differs 1, unknown 0, expected missing 0 unknown 0 settings 0, "
            f"controls missing 0, image built from {head}") in lines
    assert "NoCmd: no pack command" in lines


# --- a level with supplementary packs (pc03) -----------------------------------------------

def subset(pack: Path, name: str, keep: set[str]) -> Path:
    """A rows file of one label set copied from the pack's own ROWS.tsv."""
    rows = [line for line in (pack / "ROWS.tsv").read_text().splitlines()
            if line.startswith("#") or line.split("\t")[0].split("@")[0] in keep]
    (pack / name).write_text("\n".join(rows) + "\n")
    return Path(name)


def copy_pack(repo: Path, source: Path, target: Path, script: str = "tools/gen.py") -> Path:
    import shutil
    shutil.copytree(source, target)
    return target


def scenario_yaml(tmp_path: Path, repo: Path, levels: dict[str, dict], supplementary: list[dict],
                  commit: str = "HEAD") -> Path:
    lines = ["scenarios:", "  Demo:", f"    worktree: {repo}", f"    commit: {commit}",
             f"    generator: '{sys.executable} tools/gen.py {{out}} {{level}}'", "    levels:"]
    for key, spec in levels.items():
        lines.append(f"      {key}:")
        for field, value in spec.items():
            if isinstance(value, list):
                shown = ", ".join(repr(str(item)) for item in value)
                lines.append(f"        {field}: [{shown}]")
            else:
                lines.append(f"        {field}: {value}")
    if supplementary:
        lines.append("    supplementary:")
        for extra in supplementary:
            first = True
            for field, value in extra.items():
                if isinstance(value, list):
                    shown = ", ".join(repr(str(item)) for item in value)
                    rendered = f"[{shown}]"
                else:
                    rendered = str(value)
                if first:
                    lines.append(f"      - {field}: {rendered}")
                    first = False
                else:
                    lines.append(f"        {field}: {rendered}")
    path = tmp_path / "pack-commands.yaml"
    path.write_text("\n".join(lines) + "\n")
    return path


def test_supplementary_pack_union_satisfies_controls(repo: Path, tmp_path: Path,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    """The reference pair and starter may be in a supplementary pack of the level."""
    good = tmp_path / "good"
    generate(repo, good)
    main = copy_pack(repo, good, tmp_path / "main")
    extra = copy_pack(repo, good, tmp_path / "extra")
    main_rows = subset(main, "MAIN.tsv", {"reference", "mut_a", "mut_b"})
    extra_rows = subset(extra, "EXTRA.tsv", {"starter"})
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": main, "rows": [str(main_rows)], "given": [], "expected": []}},
                              [{"level": 1, "name": "extra", "pack": extra, "rows": [str(extra_rows)],
                                "given": [], "expected": []}])
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 0, out
    assert out.splitlines() == ["Demo level 1: OK labels 4 (pack 3, extra 1)"]


def test_supplementary_pack_union_satisfies_expected_row(repo: Path, tmp_path: Path,
                                                         capsys: pytest.CaptureFixture[str]) -> None:
    """An EXPECTED row flown by a supplementary pack is not missing from the level."""
    good = tmp_path / "good"
    generate(repo, good)
    main = copy_pack(repo, good, tmp_path / "main")
    extra = copy_pack(repo, good, tmp_path / "extra")
    main_rows = subset(main, "MAIN.tsv", {"reference", "starter", "mut_a"})
    extra_rows = subset(extra, "EXTRA.tsv", {"mut_b"})
    expected = tmp_path / "EXPECTED"
    expected.write_text("[level 1]\nreference: pass\nstarter: always=x sometimes=-\n"
                        "mut_a: always=x sometimes=-\nmut_b: always=x sometimes=-\n")
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": main, "rows": [str(main_rows)], "given": [],
                                     "expected": [str(expected)]}},
                              [{"level": 1, "name": "extra", "pack": extra, "rows": [str(extra_rows)],
                                "given": [], "expected": []}])
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 0, out
    assert out.splitlines() == ["Demo level 1: OK labels 4 (pack 3, extra 1)"]


def test_supplementary_pack_that_differs_fails_the_level(repo: Path, tmp_path: Path,
                                                         capsys: pytest.CaptureFixture[str]) -> None:
    """A supplementary pack whose tree differs from the commit fails the whole level."""
    good = tmp_path / "good"
    generate(repo, good)
    main = copy_pack(repo, good, tmp_path / "main")
    extra = copy_pack(repo, good, tmp_path / "extra")
    main_rows = subset(main, "MAIN.tsv", {"reference", "starter", "mut_a"})
    extra_rows = subset(extra, "EXTRA.tsv", {"mut_b"})
    (extra / "overlay/mut_b/main.c").write_text("int main(void) { return 99; }\n")
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": main, "rows": [str(main_rows)], "given": [], "expected": []}},
                              [{"level": 1, "name": "extra", "pack": extra, "rows": [str(extra_rows)],
                                "given": [], "expected": []}])
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 1, out
    lines = out.splitlines()
    assert len(lines) == 1, out
    assert "Demo level 1: FAIL differs 1," in lines[0]


def test_two_packs_same_label_different_trees_fail(repo: Path, tmp_path: Path,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    """Two packs of one level carrying one label with different trees is a failure."""
    first = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                           capture_output=True, text=True).stdout.strip()
    main = tmp_path / "main"
    generate(repo, main)
    (repo / "patches/mut_a.patch").write_text(PATCH_B)
    second = git_commit(repo, "mut_a two")
    extra = tmp_path / "extra"
    generate(repo, extra)
    extra_rows = subset(extra, "EXTRA.tsv", {"mut_a"})
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": main, "rows": ["ROWS.tsv"], "given": [], "expected": []}},
                              [{"level": 1, "name": "extra", "pack": extra, "rows": [str(extra_rows)],
                                "given": [], "expected": [], "commit": second}], commit=first)
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 1, out
    assert "label mut_a is in two packs with different trees" in out


def test_supplementary_replaces_label_and_uses_its_commit(repo: Path, tmp_path: Path,
                                                          capsys: pytest.CaptureFixture[str]) -> None:
    """A supplementary entry with its own commit and replaces: the old tree is allowed and counted."""
    first = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True,
                           capture_output=True, text=True).stdout.strip()
    main = tmp_path / "main"
    generate(repo, main)
    (repo / "patches/mut_a.patch").write_text(PATCH_B)
    second = git_commit(repo, "mut_a two")
    extra = tmp_path / "extra"
    generate(repo, extra)
    extra_rows = subset(extra, "EXTRA.tsv", {"mut_a"})
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": main, "rows": ["ROWS.tsv"], "given": [], "expected": []}},
                              [{"level": 1, "name": "extra", "pack": extra, "rows": [str(extra_rows)],
                                "given": [], "expected": [], "commit": second,
                                "replaces": ["mut_a"]}], commit=first)
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 0, out
    assert out.splitlines() == ["Demo level 1: OK labels 5 (pack 4, extra 1, replaced 1)"]


def test_level_without_supplementary_pack_prints_as_before(repo: Path, tmp_path: Path,
                                                           capsys: pytest.CaptureFixture[str]) -> None:
    """No supplementary pack: the single line is byte for byte the old one."""
    good = tmp_path / "good"
    generate(repo, good)
    yaml_file = scenario_yaml(tmp_path, repo,
                              {"1": {"pack": good, "rows": ["ROWS.tsv"], "given": [], "expected": []}},
                              [])
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 0, out
    assert out == "Demo level 1: OK labels 4\n"


def test_expected_is_read_at_the_named_commit(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A row written in the worktree for the next image was never flown: expected_commit names the
    commit whose EXPECTED the packs of the image of record are held to."""
    good = tmp_path / "good"
    generate(repo, good)
    (repo / "EXPECTED").write_text("mut_a: always=run sometimes=-\nmut_b: always=run sometimes=-\n")
    subprocess.run(["git", "-C", str(repo), "add", "EXPECTED"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "expected"],
                   check=True)
    with (repo / "EXPECTED").open("a") as expected:
        expected.write("mut_next: always=run sometimes=-\n")
    level = {"1": {"pack": good, "rows": ["ROWS.tsv"], "given": [], "expected": ["EXPECTED"]}}
    yaml_file = scenario_yaml(tmp_path, repo, level, [])
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 1 and "expected missing 1" in out, out
    yaml_file.write_text(yaml_file.read_text().replace("    commit: HEAD\n", "    commit: HEAD\n    expected_commit: HEAD\n"))
    code, out = run(capsys, ["--all", "--file", str(yaml_file)])
    assert code == 0 and out.splitlines() == ["Demo level 1: OK labels 4"], out
