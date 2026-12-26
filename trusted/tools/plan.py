#!/usr/bin/env python3
"""The plans of one TM24 evaluation: run A (the gauge) and run B (the rejected part).

Why a copy: the scenario image does not carry the factory hub, so trusted/tools/tm24.py is a
verbatim copy of factory/plans/tidemark/tm24.py.  tests/test_plan.py compares the copy with the
hub's file byte for byte and compares draw() and the chip model for seeds 1..10.

An evaluation is two runs of the same seed's part (SPEC section 4):
  run A, draw_a(seed, level): the good part from tm24.draw(seed); level 1 has no 0xFF window
      and no brown-out, level 2 has the drawn 20..200 ms window and 8..22 s brown-out;
  run B, draw_b(seed, level): the same part with one PROM CRC bit flipped from tm24.draw_b,
      2 virtual s at both levels, ff_ms=0 and no brown-out.
draw(seed, level, ...) builds a single plan from tm24.draw(seed) with the forced-fault switches
the step-1 fault runs use: prom_bad forces the stored CRC wrong, ff_ms forces the boot window,
brownout_us forces the brown-out time (0 or negative disables it).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tm24  # noqa: E402

PLAN_MAGIC = "TM24PLAN"
PLAN_VERSION = 1
KEYS = (
    "SEED", "LEVEL", "CAL", "P_MEAN", "TIDE_AMP", "TIDE_PERIOD", "TIDE_PHASE",
    "W1_AMP", "W1_PERIOD", "W1_PHASE", "W2_AMP", "W2_PERIOD", "W2_PHASE",
    "T0", "T_DRIFT", "PROM_BAD", "PROM_BIT", "FF_MS", "BROWNOUT_US",
)


def draw(seed: int, level: int = 2, *, prom_bad: bool | None = None,
         ff_ms: int | None = None, brownout_us: int | None = None) -> dict:
    """One run's plan dict, same keys as tm24.draw plus the level outcome."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    d = tm24.draw(int(seed))
    d["level"] = level
    if level == 1:
        # SPEC section 4: the 0xFF window and the brown-out happen at level 2 only.
        d["ff_ms"] = 0
        d["brownout_us"] = None
    if prom_bad is not None:
        d["prom_bad"] = bool(prom_bad)
        if d["prom_bad"]:
            if d.get("prom_bit", -1) < 0:
                d["prom_bit"] = 0
        else:
            d["prom_bit"] = -1
    if ff_ms is not None:
        if int(ff_ms) < 0:
            raise ValueError("ff_ms cannot be negative")
        d["ff_ms"] = int(ff_ms)
    if brownout_us is not None:
        d["brownout_us"] = int(brownout_us) if int(brownout_us) > 0 else None
    return d


def draw_a(seed: int, level: int = 2) -> dict:
    """Run A ("the gauge"): the good part, all checks; 10 s L1 / 30 s L2."""
    return draw(seed, level, prom_bad=False)


def draw_b(seed: int, level: int = 2) -> dict:
    """Run B ("the rejected part"): one PROM bit flipped, 2 s, no 0xFF window, no brown-out."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    d = tm24.draw_b(int(seed))
    d["level"] = level
    d["ff_ms"] = 0
    d["brownout_us"] = None
    return d


def draw_evaluation(seed: int, level: int = 2) -> tuple[dict, dict]:
    """The two plans of one evaluation: (run A, run B)."""
    return draw_a(seed, level), draw_b(seed, level)


def _fmt_float(value: float) -> str:
    return repr(float(value))


def dumps(d: dict, level: int | None = None) -> str:
    lvl = int(d["level"] if level is None else level)
    lines = [f"{PLAN_MAGIC} {PLAN_VERSION}", f"SEED {int(d['seed'])}", f"LEVEL {lvl}"]
    lines.append("CAL " + " ".join(str(int(c)) for c in d["cal"]))
    for key in ("p_mean", "tide_amp", "tide_period", "tide_phase",
                "w1_amp", "w1_period", "w1_phase", "w2_amp", "w2_period", "w2_phase",
                "t0", "t_drift"):
        value = d[key]
        if key in ("p_mean", "tide_amp", "w1_amp", "w2_amp", "t0", "t_drift"):
            lines.append(f"{key.upper()} {int(value)}")
        else:
            lines.append(f"{key.upper()} {_fmt_float(value)}")
    lines.append(f"PROM_BAD {1 if d['prom_bad'] else 0}")
    lines.append(f"PROM_BIT {int(d['prom_bit'])}")
    lines.append(f"FF_MS {int(d['ff_ms'])}")
    bo = d.get("brownout_us")
    lines.append(f"BROWNOUT_US {int(bo) if bo is not None else -1}")
    return "\n".join(lines) + "\n"


def write(d: dict, path: str | Path, level: int | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(d, level), encoding="utf-8")
    return path


def loads(text: str) -> dict:
    ints = {"SEED", "LEVEL", "P_MEAN", "TIDE_AMP", "W1_AMP", "W2_AMP", "T0", "T_DRIFT",
            "PROM_BIT", "FF_MS"}
    floats = {"TIDE_PERIOD", "TIDE_PHASE", "W1_PERIOD", "W1_PHASE", "W2_PERIOD", "W2_PHASE"}
    d: dict = {}
    header = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        w = line.split()
        key = w[0]
        if key == PLAN_MAGIC:
            if len(w) != 2 or int(w[1]) != PLAN_VERSION:
                raise ValueError(f"unsupported plan header: {line!r}")
            header = True
            continue
        if key not in KEYS:
            raise ValueError(f"unknown plan key: {key!r}")
        if key == "CAL":
            if len(w) != 11:
                raise ValueError("CAL needs 10 integers")
            d["cal"] = tuple(int(x) for x in w[1:])
        elif key in ints:
            d[key.lower()] = int(w[1])
        elif key in floats:
            d[key.lower()] = float(w[1])
        elif key == "PROM_BAD":
            d["prom_bad"] = bool(int(w[1]))
        elif key == "BROWNOUT_US":
            v = int(w[1])
            d["brownout_us"] = None if v < 0 else v
    if not header:
        raise ValueError("plan header missing")
    missing = [k for k in KEYS if k != PLAN_MAGIC and k.lower() not in d
               and not (k == "CAL" and "cal" in d)]
    if missing:
        raise ValueError("plan is missing keys: " + ", ".join(missing))
    return d


def load(path: str | Path) -> dict:
    return loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Print or write one TM24 plan.")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=2)
    ap.add_argument("--run", choices=("a", "b"), default="a",
                    help="run A (default) or run B")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--force-prom-bad", action="store_true")
    ap.add_argument("--force-ff-ms", type=int)
    ap.add_argument("--brownout-us", type=int)
    args = ap.parse_args(argv)
    if args.run == "b":
        d = draw_b(args.seed, args.level)
    else:
        d = draw(args.seed, args.level,
                 prom_bad=True if args.force_prom_bad else None,
                 ff_ms=args.force_ff_ms, brownout_us=args.brownout_us)
    text = dumps(d)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())