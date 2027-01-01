#!/usr/bin/env python3
"""Write the yard's plan text from yard.draw (the model draws nothing), and read it back into
yard.Plan (judge and tests).

    gen_plan.py --level L --seed N --out DIR/name      -> DIR/name.txt

Besides the plan the text holds the raw 32-bit words of the host model's plant generator
(random.Random(seed * 7919 + level)): the model takes the point travel and train start delays from
them in the order the host model does, which depends on what the firmware does and when.
"""
import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "trusted" / "model"
if not (MODEL_DIR / "yard.py").is_file():
    MODEL_DIR = ROOT / "harness" / "model"
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))
import yard  # noqa: E402

WORDS = 256


def words(seed, level, n=WORDS):
    rng = random.Random(seed * 7919 + level)
    return [rng.getrandbits(32) for _ in range(n)]


def _s(x):
    return x.replace(" ", "_") if x else "-"


def _u(x):
    return "" if x == "-" else x.replace("_", " ")


def text(plan):
    out = ["RLPLAN 1", f"level {plan.level}", f"seed {plan.seed}", f"variant {_s(plan.variant)}",
           f"fault_step {plan.fault_step}", f"plant_fallback_step {plan.plant_fallback_step}"]
    out += [f"init {p} {plan.init_points[p]}" for p in yard.POINTS]
    for t in plan.trains:
        out.append(f"train {t['id']} {t['side']} {t['dir']} {_s(t['enter'])} "
                   f"{round(t['len'] * 1000)} {t['st']} {int(t['stops'])}")
    for s in plan.steps:
        trigger = s.trigger[0] if s.trigger[0] == "delay" else f"event:{s.trigger[1]}"
        out.append(f"step {s.kind} {_s(s.op)} {s.route} {_s(s.expect)} {s.train} {_s(s.side)} "
                   f"{trigger} {s.delay_us} {s.fallback_us} {_s(s.point_fault)} {_s(s.case)}")
    for e in plan.plant_events:
        target = e.params["sec" if e.kind == "flicker" else "p"]
        out.append(f"plant {e.trigger_key} {e.delay_us} {e.kind} {target} {e.params['us']} "
                   f"{e.fallback_us}")
    w = words(plan.seed, plan.level)
    for i in range(0, len(w), 8):
        out.append("words " + " ".join(f"{x:08x}" for x in w[i:i + 8]))
    out.append("END")
    return "\n".join(out) + "\n"


def parse(source):
    lines = source.splitlines()
    if len(lines) < 3 or lines[0] != "RLPLAN 1" or lines[-1] != "END":
        raise ValueError("not a complete RLPLAN 1 plan")
    head, init, trains, steps, events = {}, {}, [], [], []
    for line in lines[1:-1]:
        w = line.split()
        if w[0] in ("level", "seed", "fault_step", "plant_fallback_step"):
            head[w[0]] = int(w[1])
        elif w[0] == "variant":
            head["variant"] = _u(w[1])
        elif w[0] == "init":
            init[w[1]] = w[2]
        elif w[0] == "train":
            trains.append({"id": int(w[1]), "side": w[2], "dir": w[3], "enter": _u(w[4]),
                           "len": int(w[5]) / 1000.0, "st": int(w[6]), "stops": bool(int(w[7]))})
        elif w[0] == "step":
            trigger = ("delay",) if w[7] == "delay" else ("event", w[7][len("event:"):])
            steps.append(yard.Step(kind=w[1], op=_u(w[2]), route=int(w[3]), expect=_u(w[4]),
                                   train=int(w[5]), side=_u(w[6]), trigger=trigger,
                                   delay_us=int(w[8]), fallback_us=int(w[9]),
                                   point_fault=_u(w[10]), case=_u(w[11])))
        elif w[0] == "plant":
            key = "sec" if w[3] == "flicker" else "p"
            events.append(yard.PlantEvent(w[1], int(w[2]), w[3], {key: w[4], "us": int(w[5])},
                                          fallback_us=int(w[6])))
        elif w[0] != "words":
            raise ValueError(f"unknown plan line: {line}")
    return yard.Plan(head["seed"], head["level"], steps, trains, init, events,
                     fault_step=head["fault_step"], variant=head["variant"],
                     plant_fallback_step=head["plant_fallback_step"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".txt").write_text(text(yard.draw(a.level, a.seed)), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
