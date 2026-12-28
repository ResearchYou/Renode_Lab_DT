#!/usr/bin/env python3
"""Step 1's measurement plans: no ring, the model waits on the firmware alone.

    gen_measure_plans.py DIR
"""
import sys
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import motor


def motor_line(level=1, seed=1):
    m = motor.draw(level, seed)[0]
    return "motor " + " ".join(f"{m[k]:.7g}" for k in motor.MOTOR_KEYS)


def base(events, end_us, log_us=1000, level=1, seed=1):
    out = [f"# steadycut measure level {level} seed {seed}", "step_us 20", f"log_us {log_us}",
           motor_line(level, seed), f"rated_ma {int(motor.RATED_A * 1000)}",
           f"comp_ma {int(motor.COMP_A * 1000)}"]
    out += events
    out.append(f"end_us {end_us}")
    return "\n".join(out) + "\n"


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "boot.txt").write_text(base([], 50_000), encoding="ascii")
    # raw write / refused duty probe: 1.3 s of direct bridge use, no commands
    (out / "raw.txt").write_text(base([], 2_500_000), encoding="ascii")
    # over-current probe: stalled rotor, 30 mN m load, 2 s
    (out / "oc.txt").write_text(base(["0 load 30", "0 jam"], 2_000_000), encoding="ascii")
    # never-sleeping load and memory probes (short)
    (out / "spin.txt").write_text(base([], 2_000_000), encoding="ascii")
    (out / "spin5.txt").write_text(base([], 5_000_000), encoding="ascii")
    # never-sleeping with the model's S lines off
    (out / "spin5_nos.txt").write_text(base([], 5_000_000, log_us=0), encoding="ascii")
    # plain memory probe and plain with S lines off
    (out / "plain5.txt").write_text(base(["0 load 30", "200000 cmd 4700"], 5_000_000),
                                    encoding="ascii")
    (out / "plain5_nos.txt").write_text(base(["0 load 30", "200000 cmd 4700"], 5_000_000, log_us=0),
                                        encoding="ascii")


if __name__ == "__main__":
    main(sys.argv[1])