#!/usr/bin/env python3
"""tc07 item 6: the seeds of 1..1000 on which the model's level 3 reference has its worst completion
over deadline."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "model"))
import cage  # noqa: E402

got = []
for seed in range(1, 1001):
    plan = cage.draw(seed, 3)
    got.append((cage.evaluate(cage.simulate(plan), plan)[1]["deadline_ratio"], seed))
for ratio, seed in sorted(got, reverse=True)[:3]:
    print(f"seed {seed} completion/deadline {ratio:.4f}")
