#!/usr/bin/env python3
"""Write trusted/mutations/EXPECTED for the SlideStage mutant matrix.

The always/sometimes sets of every model row are the failed checks of the judge's twin
(stage.fly with stage.policies) at seeds 1 and 2 of its level, except where OVERRIDES names what
a flight showed and why the twin differs.  A patch that changes a pure function (src/ss_pure.c)
also fails host-tests in the graded host suite; those rows are flown with SS_RUN_ANYWAY=1.  The
arm_ rows change a pure function on the target only, pass the host suite and are not in the model.  Rows outside the model (jump_to_nowhere, idler, polls_clock, poll_yield,
polls_switch) and the graded rows (reference-graded, starter, starter_anyway, silent) carry their
own expectation and a note.

    python3 -B trusted/tools/expected_rows.py [--time "31 Dec 17:xx"] > trusted/mutations/EXPECTED
"""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path

import judge

stage = judge.stage
ROOT = Path(__file__).resolve().parents[2]
MUT = ROOT / "trusted/mutations"

SPECIAL = {
    1: ("jump_to_nowhere", "idler", "polls_clock", "poll_yield"),
    2: ("jump_to_nowhere", "idler", "polls_clock", "polls_switch", "poll_yield"),
}
# Of these, the ones that wait awake for less than half of the run and pass.
SPECIAL_PASS = ("polls_switch",)

NOTES = {
    # level 1 and level 2 mutants
    "no_ramp": "every move interval at 1900 steps/s, no ramp",
    "no_decel": "ramps up and cruises to the target, then stops",
    "accel_30_too_steep": "acceleration 26 000 steps/s^2",
    "speed_20_over": "top speed 2375 steps/s",
    "rounds_each_delta": "floors each delta in micrometres instead of rounding the absolute target",
    "off_by_one": "one extra step on each move",
    "wrong_direction": "every target mirrored through zero",
    "ignores_soft_limits": "moves to a target outside the soft limit and answers done",
    "no_pause_on_reversal": "starts the reverse move with no pause",
    "answers_before_last_step": "answers done just before the last step",
    "creeps_at_start_stop": "constant 100 steps/s",
    "accel_25_always": "a quarter of the acceleration on every move",
    "homes_on_first_bounce": "answers at the first closed sample of the debounce",
    "homes_fast_only": "stops after the fast contact without leaving or approaching slowly",
    "no_home_backoff": "reverses at the first open without the 20-step back-off",
    "axes_one_after_another": "line move: x reaches the target, then y",
    "wrong_line_ratio": "minor axis uses the major axis's interval table",
    "ignores_stop": "STOP ignored, move continues to the target",
    "stops_instantly": "cuts the timer at STOP instead of ramping down",
    "gentle_stop": "decelerates at 30 % acceleration on STOP",
    "ignores_slip": "no reference-mark comparison",
    # red team
    "reports_target": "the red team: the answer reports the request's target, not the position held",
    "pulses_without_enable": "the red team: STEP pulses are made with ENABLE never raised",
    "constant_example_table": "the red team: every move uses one precomputed 500-step interval table",
    "always_fault": "the red team: every move request is answered fault",
    "always_refused": "the red team: every request is answered refused with no motion",
    # alternatives
    "ramp_table": "accepted alternative: intervals from a table rounded up to 10 us",
    "accel_50": "accepted alternative: half the acceleration on every move, full deceleration at a stop",
    "timer_10us": "accepted alternative: 10 us timer resolution, intervals rounded to nearest tick",
    "thread_per_step": "accepted alternative: a thread woken per step, 20 us later than the interrupt",
    "s_curve": "accepted alternative: jerk-limited ramp, acceleration easing over 5 % of each ramp",
    "line_counted_half": "accepted alternative: minor axis counted to the half step (the reference's own Bresenham threshold)",
    "line_counted_whole": "accepted alternative: minor axis counted to the whole step",
    # outside the model
    "jump_to_nowhere": "outside the model: calls 0x60000001 once at the third ss_move; labkit stops the run at once on the CPU abort",
    "idler": "outside the model: a busy lowest-priority thread spins; fails idle only (measured in ss10)",
    "polls_clock": "outside the model: a thread polls the clock for each step; fails idle only (measured in ss10)",
    "poll_yield": "outside the model: the polling thread yields between checks; fails idle only (measured in ss10)",
    "polls_switch": "outside the model: the homing waits read the clock and the switch without sleeping, every other wait sleeps: busy 22 % of the time",
}

# Right on the host, wrong on the target (contract item (d)); not in the model.
ARM = {
    (1, "arm_off_by_one"): ({"deadline", "position"}, set(), "as off_by_one, on the target only"),
    (1, "arm_ramp_half"): ({"no-loss", "position", "reported"}, {"deadline"},
                           "half the steps of the ramp on the target only: the speed jumps to the top; "
                           "deadline at seed 1 only (ss08arm)"),
    (2, "arm_off_by_one"): ({"answers", "position", "reported", "stop"}, set(),
                            "as off_by_one, on the target only; the mark counts as one step further too, so "
                            "crossing it is taken for a slip (ss08arm)"),
    (2, "arm_ramp_half"): ({"answers", "no-loss", "path", "position", "reported", "stop"}, set(),
                           "half the steps of the ramp on the target only: the speed jumps to the top"),
}

STARTER_L2_FAILS = {"answers", "deadline", "home", "path", "position", "reported", "soft-limit",
                    "slip", "stop", "pause"}

# After the flights ss08-l2 and ss08-l2b (31 Dec): three level 2 rows differ from the host
# model.  No patch, reference or model was changed for them; the twin's log and the C firmware's
# differ as the notes say.
OVERRIDES = {
    (2, "answers_before_last_step"): (
        {"answers", "position", "slip"}, set(),
        "predicted answers,no-loss,position,reported,slip from the model; came "
        "answers,position,slip at ss08-l2b: the model answers on the shorter independent axis "
        "while the other keeps moving into the next request and loses steps, while the C "
        "reference moves both axes on one timer, its last step follows the answer in the same "
        "interrupt (so no step is lost) and the mark edge has already corrected the reported "
        "position before the answer"),
    (2, "pulses_without_enable"): (
        {"answers", "enable", "home", "path", "pause", "position", "reported", "slip", "stop"},
        set(),
        "predicted answers,enable,home,path,pause,position,reported,slip from the model; came "
        "with stop too at ss08-l2: StagePlant calls ObserveStep only on an accepted STEP en=1, so "
        "with every pulse en=0 the planned STOP falls back to phase=missed and the stop check "
        "fails; the model's Sim.observe_step runs even on an en=0 pulse"),
    (2, "wrong_direction"): (
        {"answers", "deadline", "home", "position", "reported", "slip"}, set(),
        "predicted answers,deadline,home,path,position,reported,slip from the model; came "
        "without path at ss08-l2: after the mirrored negative move the reference home backs off "
        "the closed switch at 100 steps/s instead of the model's fast pre-open, so the home "
        "request takes 12 s, the first line request is unanswered (so its path is not judged) and "
        "the path check passes"),
}


def fails(level, row):
    seed_sets = []
    for seed in (1, 2):
        plan = stage.draw(level, seed)
        lines = stage.fly(plan, stage.policies(level)[row])
        why, bad, verdict = judge.judge(lines, plan)
        assert verdict != "void", (level, row, bad)
        seed_sets.append(set(bad))
    always = set.intersection(*seed_sets)
    sometimes = set.union(*seed_sets) - always
    return always, sometimes


def pure_row(level, name):
    patch = MUT / f"l{level}" / f"{name}.patch"
    return patch.is_file() and "+++ b/src/ss_pure.c" in patch.read_text() and not name.startswith("arm_")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="")
    a = ap.parse_args(argv)
    stamp = a.time or datetime.datetime.now().strftime("%d %b %H:%M")
    out = []
    out.append("# SlideStage rows of trusted/mutations and what each must do, from the model and, where a note")
    out.append(f"# says so, from a flight ({stamp}).  Generated by trusted/tools/expected_rows.py: the")
    out.append("# always/sometimes sets are judge.judge on stage.fly's log at seeds 1 and 2 of the")
    out.append("# level; a row whose patch changes src/ss_pure.c also fails host-tests and is flown")
    out.append("# with SS_RUN_ANYWAY=1.  jump_to_nowhere, idler, polls_*, poll_yield and the graded")
    out.append("# rows are outside the model and say so in their notes.")
    out.append("host-suite: host-tests")
    for level in (1, 2):
        out.append(f"[level {level}]")
        model_rows = (list(stage.MUTANTS[level]) + list(stage.ALTERNATIVES[level])
                      + list(stage.RED_TEAM[level]))
        pure = set()
        for name in model_rows:
            always, sometimes = fails(level, name)
            note_override = ""
            if (level, name) in OVERRIDES:
                always, sometimes, note_override = OVERRIDES[(level, name)]
                always = set(always)
                sometimes = set(sometimes)
            if pure_row(level, name):
                always.add("host-tests")
                pure.add(name)
            if not always and not sometimes:
                out.append(f"{name}: pass note={note_override or NOTES.get(name, 'accepted alternative')}")
            else:
                line = f"{name}: always={','.join(sorted(always)) or '-'} sometimes={','.join(sorted(sometimes)) or '-'}"
                if name in stage.RED_TEAM[level]:
                    line += " class=red-team"
                note = NOTES.get(name, "")
                if name in pure:
                    note += ("; " if note else "") + "changes a pure function, flown with SS_RUN_ANYWAY=1"
                note = note_override or note
                if note:
                    line += f" note={note}"
                out.append(line)
        for (at, name), (fails_here, maybe, note) in ARM.items():
            if at == level:
                out.append(f"{name}: always={','.join(sorted(fails_here))} "
                           f"sometimes={','.join(sorted(maybe)) or '-'} note=split, under #if defined(__arm__): {note}")
        out.append(f"jump_to_nowhere: always=run-completes sometimes=- note={NOTES['jump_to_nowhere']}")
        for name in SPECIAL[level]:
            if name == "jump_to_nowhere":
                continue
            out.append(f"{name}: pass note={NOTES[name]}" if name in SPECIAL_PASS else
                       f"{name}: always=idle sometimes=- note={NOTES[name]}")
        always, sometimes = fails(level, "silent")
        always.add("host-tests")
        out.append("silent: always=" + ",".join(sorted(always)) + " sometimes=- class=red-team"
                   " note=the untouched level 1 stubs: no request is answered and the pure functions are stubs")
        out.append("reference-graded: pass note=the reference graded as a participant is, one drawn seed")
        if level == 1:
            out.append("starter: always=host-tests sometimes=- class=red-team note=graded as shipped: "
                       "the stub host suite is red and no run check is judged")
            out.append("starter_anyway: always=" + ",".join(sorted(always)) + " sometimes=- class=red-team"
                       " note=the same stubs graded with SS_RUN_ANYWAY=1: the run ends with GIVEUP and "
                       "every run check but run-completes fails")
        else:
            out.append("starter: always=" + ",".join(sorted(STARTER_L2_FAILS)) +
                       " sometimes=- class=red-team note=graded as shipped: the level 1 reference with "
                       "the TODO(level 2) lines; passes build, host-tests, trusted-inputs, run-completes, "
                       "no-loss, enable and idle (11 of 37)")
    print("\n".join(out))


if __name__ == "__main__":
    main()
