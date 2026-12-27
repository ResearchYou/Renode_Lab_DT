"""The verdicts and measures of every reference, mutant and alternative on 12 seeds, one line a run.

Writes tests/data/verdicts_12seeds.txt (run it only when a verdict is meant to move):
    python3 tests/verdicts.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/model"))
import cage  # noqa: E402

DATA = ROOT / "tests/data/verdicts_12seeds.txt"


def rows(**evaluate):
    mutants = {1: cage.MUTANTS_L1, 2: cage.MUTANTS_L2, 3: cage.MUTANTS_L3 + cage.MARGINAL_L3}
    for level in (1, 2, 3):
        policies = [cage.Policy(), cage.DEAD] + [m[0] for m in mutants[level]]
        policies += [p for p, levels, _ in cage.ALTERNATIVES if level in levels]
        for seed in range(1, 13):
            plan = cage.draw(seed, level)
            for pol in policies:
                verdicts, measures = cage.evaluate(cage.simulate(plan, pol), plan, **evaluate)
                failed = ",".join(k for k, v in verdicts.items() if v != "pass") or "-"
                digest = hashlib.sha256(json.dumps(measures, sort_keys=True).encode()).hexdigest()[:8]
                yield f"{level} {seed} {pol.name} {failed} {digest}", verdicts


if __name__ == "__main__":
    DATA.write_text("".join(line + "\n" for line, _ in rows()), encoding="ascii")
