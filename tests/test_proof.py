"""proof.py over a directory of runs made by the model."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402
import proof  # noqa: E402

meter = gen_plan.meter


def write(root, name, lines, seed):
    (root / name).mkdir()
    (root / name / "plan.txt").write_text(gen_plan.drawn(seed, 1))
    (root / name / "peer.log").write_text("\n".join(lines) + "\n")


def test_proof_counts_passes_and_compares_the_pair(tmp_path, capsys):
    good = meter.simulate(meter.draw(1, 1), meter.reference(1))
    for name in ("s1", "pair_a", "pair_b"):
        write(tmp_path, name, good, 1)
    assert proof.main([str(tmp_path), "--level", "1"]) == 0
    out = capsys.readouterr().out
    assert "1 of 1 runs pass" in out and "pair: peer.log identical" in out
    write(tmp_path, "s2", good[:-1], 2)
    assert proof.main([str(tmp_path), "--level", "1"]) == 1
    assert "seed 2: answers void" in capsys.readouterr().out
