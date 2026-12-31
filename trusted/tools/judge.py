#!/usr/bin/env python3
"""Judge a flown panel.log with panel.evaluate, beside panel.py's own flight of the same
variant on the same plan.

    judge.py panel.log --plan plan.json [--variant NAME] [--show]

NAME is a mutant, alternative or switch of panel.py ("reference" for the plain smoke
firmware). Prints the failed checks of both sides and, where the logs part, the first line
at which their content differs. Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE_MODEL = ROOT / "trusted" / "model"
HUB = Path(os.environ.get("MP_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/medpanel")))
MODEL_DIR = TREE_MODEL if (TREE_MODEL / "panel.py").exists() else HUB
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))
import panel  # noqa: E402


def read_log(path):
    """The complete lines of a log: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def load_plan(path):
    with open(path, encoding="ascii") as f:
        return json.load(f)


def failed(result):
    return tuple(c for c, why in result.items() if why)


ROW0_CHECKS = ("encoder", "step", "status")
ROW1_CHECKS = ("alarm", "priority", "onset", "hysteresis", "spike", "latch", "ack", "silence")


def _rows_at(lines, when):
    """The two display rows as panel.evaluate holds them just after virtual time when."""
    row = [" " * panel.COLUMNS, " " * panel.COLUMNS]
    for line in lines:
        parts = line.split(" ", 5)
        if len(parts) < 6 or parts[1] != "D":
            continue
        try:
            t, r, col = int(parts[0]), int(parts[2]), int(parts[3])
        except ValueError:
            continue
        if t > when or not (0 <= r < 2 and 0 <= col <= panel.COLUMNS):
            continue
        text = parts[5].rstrip("\n")
        n = min(len(text), max(0, panel.COLUMNS - col))
        row[r] = row[r][:col] + text[:n] + row[r][col + n:]
    return row


def _name_unprintable(lines, result):
    """PanelPlant logs a byte outside printable ASCII as '?'; say which column it reached."""
    for check, why in list(result.items()):
        if not why or "a character that is not printable" in why:
            continue
        found = re.search(r"\bt=(\d+)", str(why))
        if not found:
            continue
        rows = _rows_at(lines, int(found.group(1)))
        which = (0,) if check in ROW0_CHECKS else (1,) if check in ROW1_CHECKS else (0, 1)
        for r in which:
            col = rows[r].find("?")
            if col >= 0:
                result[check] = (f"{why}; a character that is not printable was written at column {col} "
                                 "(shown as ?); a C string's end byte is one")
                break
    return result


def judge(lines, plan):
    """panel.evaluate; a log without a trusted line (panel.Void) is void, not a failure."""
    try:
        result, meas, verdict = panel.evaluate(lines, plan)
    except panel.Void as e:
        return {}, {"void": str(e)}, "void"
    _name_unprintable(lines, result)
    return result, meas, verdict


def judge_run(directory):
    """One flown row: void without the model's finishing marker in renode.log or without its
    first log line (Renode exits 0 after a C# compile error)."""
    d = Path(directory)
    plan = load_plan(d / "plan.json")
    lines = read_log(d / "panel.log") if (d / "panel.log").exists() else []
    result, meas, verdict = judge(lines, plan)
    renode = d / "renode.log"
    first_ok = False
    if lines:
        w = lines[0].split()
        first_ok = len(w) >= 2 and w[0] == "0" and w[1] == "S"
    if not first_ok:
        return plan, {}, {"void": "no model first S line"}, "void"
    if not renode.exists() or "PANEL_PLANT_FINISHED" not in renode.read_text(errors="replace"):
        return plan, result, meas, "void"
    return plan, result, meas, verdict


def model_row(plan, variant="reference"):
    log = panel.fly(plan, variant)
    result, meas, verdict = judge(log, plan)
    return log, result, meas, verdict


def content(line):
    w = line.split(" ", 1)
    return w[1] if len(w) == 2 else line


def parting(twin, model):
    """First index where the two logs' line content (after the time) differs, or None."""
    for i, (a, b) in enumerate(zip(twin, model)):
        if content(a) != content(b):
            return i, a, b
    if len(twin) != len(model):
        i = min(len(twin), len(model))
        return i, twin[i] if i < len(twin) else "ends", model[i] if i < len(model) else "ends"
    return None


def time_parting(twin, model):
    """First index where content is equal but the virtual time differs, or None."""
    for i, (a, b) in enumerate(zip(twin, model)):
        if content(a) == content(b) and a != b:
            return i, a, b
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--variant")
    ap.add_argument("--show", action="store_true", help="each failed check's first reason")
    ap.add_argument("--run", help="a flown row's directory instead of a log file")
    a = ap.parse_args(argv)
    if a.run:
        plan, result, meas, verdict = judge_run(a.run)
        lines = read_log(Path(a.run) / "panel.log") if (Path(a.run) / "panel.log").exists() else []
    else:
        plan = load_plan(a.plan)
        lines = read_log(a.log)
        result, meas, verdict = judge(lines, plan)
    if verdict == "void":
        print(f"twin  void: {meas.get('void', '')}")
    else:
        print(f"twin  {verdict}: {' '.join(failed(result)) or '-'}")
    if a.show:
        for c in failed(result):
            print(f"  {c}: {result[c]}")
    if a.variant and verdict != "void":
        model, mres, mmeas, mverdict = model_row(plan, a.variant)
        if mverdict == "void":
            print(f"model void: {mmeas.get('void', '')}")
        else:
            print(f"model {mverdict}: {' '.join(failed(mres)) or '-'}")
        if a.show:
            for c in failed(mres):
                print(f"  {c}: {mres[c]}")
        if mverdict != "void":
            p = parting(lines, model)
            if p:
                i, x, y = p
                print(f"logs part at line {i}: twin {x} | model {y}")
            else:
                print("same log content")
                t = time_parting(lines, model)
                if t:
                    i, x, y = t
                    print(f"first time-only difference at line {i}: twin {x} | model {y}")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
