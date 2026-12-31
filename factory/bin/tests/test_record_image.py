"""A new image of record: two files change in one scenario's lines only."""
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "record-image"
SOURCES = """scenarios:
  demo:
    title: Demo
    # kept
    record:    {{worktree: {tree}, ref: aaaa1111, images: {{1: d01-l1, 2: d01-l2}}}}   # d00 until then
  other:
    title: Other
    record:    {{worktree: /x, ref: bbbb2222, images: {{1: o01-l1}}}}
"""
COMMANDS = """scenarios:
  Demo:
    worktree: {tree}
    commit: 0000
    expected_commit: 1111   # rows of a later commit
    generator: 'python3 tests/pack.py {{level}} {{out}}'
    note: 'old, and
      a second line: with a colon'
    levels:
      1:
        pack: ~/lab-runs/d01/l1
        rows: ['ROWS.tsv']
        image: renode-lab/demo:d01-l1
      2:
        pack: ~/lab-runs/d01/l2
        rows: ['~/lab-runs/d01/pair/ROWS.tsv', 'MATRIX.tsv']
        image: renode-lab/demo:d01-l2
    supplementary:
      - level: 1
        pack: ~/lab-runs/d01/first
        image: renode-lab/demo:d01-l1
  Other:
    commit: 2222
    levels:
      1:
        pack: ~/lab-runs/o01/l1
        image: renode-lab/other:o01-l1
"""


def test_only_the_scenario_changes(tmp_path):
    tree = tmp_path / "tree"
    git = ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / "registry-sources.yaml").write_text(SOURCES.format(tree=tree))
    (tmp_path / "pack-commands.yaml").write_text(COMMANDS.format(tree=tree))

    def run(*args):
        return subprocess.run([sys.executable, str(TOOL), *args, "--packs", "~/lab-runs/d02/pack/", "--results", str(tmp_path)],
                              capture_output=True, text=True)

    before = [(tmp_path / name).read_text() for name in ("registry-sources.yaml", "pack-commands.yaml")]
    assert run("demo", "d02", head[:8], "--commit", "feedfeed").returncode != 0  # no such commit: nothing is written
    assert [(tmp_path / name).read_text() for name in ("registry-sources.yaml", "pack-commands.yaml")] == before
    done = run("demo", "d02", head[:8], "--commit", head[:8], "--note", "the image's two packs")
    assert done.returncode == 0, done.stderr
    new = [(tmp_path / name).read_text() for name in ("registry-sources.yaml", "pack-commands.yaml")]
    changed = [[(a, b) for a, b in zip(o.split("\n"), n.split("\n")) if a != b] for o, n in zip(before, new)]
    assert len(changed[0]) == 1
    assert f"ref: {head[:8]}, images: {{1: d02-l1, 2: d02-l2}}}}   # d01 (aaaa1111) until " in changed[0][0][1]
    demo, other = new[1].split("  Other:")
    assert other == before[1].split("  Other:")[1]
    assert f"commit: {head}\n" in demo and "expected_commit" not in demo and "    note: 'the image''s two packs'\n    levels:\n" in demo
    assert "pack: ~/lab-runs/d02/pack/l2\n" in demo and "image: renode-lab/demo:d02-l2" in demo and "d01" not in demo and "supplementary" not in demo
    assert demo.count("        rows: ['ROWS.tsv']\n") == 2  # the old rows came from other flights; gv08 on 1 January


def test_a_short_worktree_name_lies_under_worktrees(tmp_path):
    tree = tmp_path / "wts" / "demo-scn"
    git = ["git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "init", "-q", str(tree)], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
    head = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    (tmp_path / "registry-sources.yaml").write_text(f"worktrees: {tmp_path}/wts\n" + SOURCES.format(tree="demo-scn"))
    (tmp_path / "pack-commands.yaml").write_text(COMMANDS.format(tree=tree))
    done = subprocess.run([sys.executable, str(TOOL), "demo", "d02", head[:8], "--commit", head[:8], "--packs", "/p",
                           "--results", str(tmp_path)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "{worktree: demo-scn, " in (tmp_path / "registry-sources.yaml").read_text()
