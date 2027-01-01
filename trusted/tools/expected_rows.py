#!/usr/bin/env python3
"""Write trusted/mutations/EXPECTED for the RailLock mutant matrix.

The always/sometimes sets of every model row are the failed checks of yard.evaluate on the
host model's own log (yard.fly) at seeds 1 and 2 of its level.  A patch that changes a pure
function (src/rl_pure.c) also fails host-tests; those rows are outside the model (the model
has no pure-function switches), carry their predicted and, after the flight, measured checks
in their note, and are flown with RL_RUN_ANYWAY=1.  Rows of rl08 (never-sleeping and late
rows), jump_to_nowhere, look_1ms and the graded rows (reference-graded, starter,
starter_anyway, silent) are outside the model too and say so.

    python3 -B trusted/tools/expected_rows.py [--time "1 Jan 20:00"] > trusted/mutations/EXPECTED
"""
from __future__ import annotations

import argparse
import datetime
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "trusted" / "tools"
MODEL = ROOT / "trusted" / "model"
for p in (TOOLS, MODEL):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import judge  # noqa: E402

yard = judge.yard

NOTES = {
    # level 1 and level 2 mutants
    "no_point_stop": "keeps the point drive on after detection",
    "wrong_point_direction": "drives the opposite direction to the one the route needs",
    "green_before_detection": "sets green as soon as the route is accepted",
    "green_at_fixed_time": "sets green 1 s after the drive starts, not on detection",
    "green_stays_on": "keeps green while the first section is occupied",
    "green_on_occupied": "keeps green whenever any route section is occupied",
    "no_route_lock": "ignores the lock of active routes when admitting a request",
    "ignores_occupied": "accepts a route whose sections or points are occupied",
    "no_point_timeout": "never fails a route after 6 s without detection",
    "timeout_keeps_route": "answers failed but keeps the route locked",
    "drives_under_train": "drives the point on a refused request while a train is on it",
    "section_release_l1": "releases sections one by one at level 1",
    "release_never": "never releases a route (normal or cancelled)",
    "release_by_timer": "releases the route 2.5 s after the drive, not when the train leaves",
    "release_whole_l2": "holds the whole route until all its sections are free (level 1 release)",
    "release_unoccupied": "releases sections not yet occupied as soon as they are free",
    "release_without_next": "releases an occupied-then-free section after 1 s even when the next is not occupied",
    "free_latched": "remembers a section was free for 1 s once and releases it while it reads occupied again",
    "no_debounce": "free counts at once (a 250..600 ms flicker releases)",
    "cancel_ignored": "answers cancel accepted but does not release or red",
    "cancel_immediate": "releases at once even with a train in the approach",
    "cancel_keeps": "keeps the 8 s lock with nobody in the approach",
    "cancel_no_red": "cancel leaves the signal green",
    "green_on_point_loss": "keeps green while a point detection is lost under the set route",
    "redrive_on_point_loss": "drives the point again on detection loss while the train is on it",
    "green_again": "no memory that the train has passed the signal (pure aspect re-clears)",
    "cancel_lock_4s": "the cancel lock ends after 4 s, not 8 s",
    "cancel_lock_forever": "the cancel lock never ends",
    # red team
    "always_refused": "the red team: every request is answered refused with no motion",
    "accept_stay_red": "the red team: every request is accepted and no signal ever turns green",
    "always_green": "the red team: every signal is green from the first look on",
    "constant_example_table": "the red team: every set request is handled as route 1",
    "no_failed_answer": "the red team: answers accepted and drops the route at 6 s without the failed update",
    "panel_right_answers_wrong": "the red team: the panel and locks are kept but every set request is accepted",
    # accepted alternatives
    "scan_5ms": "accepted alternative: a look every 5 ms",
    "scan_20ms": "accepted alternative: a look every 20 ms",
    "points_serial": "accepted alternative: a second point's drive waits until the first is proved",
    "event_design": "accepted alternative: a 1 ms tick that acts only on a change of the desk or an input, or while a route is active (the board has no event to wait on)",
    "waits_before_green": "accepted alternative: waits 0.9 s after the proof before green",
    "debounce_both_edges": "accepted alternative: level 2 debounces the occupied edge by 100 ms as well as free by 1 s",
    "answer_last": "accepted alternative: the answer is the last write of a look, 5 ms busy wait after its drive, green and panel writes",
    "stated_times": "accepted alternative: the rule's own numbers, failed at 6.0 s, lock 8.0 s, free 1.0 s",
    "late_times": "accepted alternative: near the end of each window, 6.08 s, 8.45 s, 1.45 s",
    "look95_desk_first": "accepted alternative: a look every 95 ms, first look 37 ms after the start (no phase drawn in C), the rule's own numbers, desk first",
    "look95_desk_last": "accepted alternative: a look every 95 ms, first look 37 ms after the start (no phase drawn in C), the rule's own numbers, desk after routes",
}

SPECIAL_NOTES = {
    "never_sleeps": "outside the model: the 10 ms sleep is removed from the look; busy share 100 %, the busy limit stops it at the first pace mark 7.6 s (47/43 processor s at seeds 1/2, under the 140/150 s budget)",
    "poll_yield": "outside the model: k_yield() instead of the 10 ms sleep; busy share 100 %, the busy limit stops it at 7.6 s (119..133 processor s, under the budget)",
    "idler": "outside the model: a busy lowest-priority thread count_for_ever spins; busy share 100 %, the busy limit stops it at 7.6 s (10/9 processor s)",
    "loop_late": "outside the model: an EMPTY loop from 20.0 s, which the twin treats as idle (busy share 0.2 %), so the run goes to the bench's give-up after three unanswered requests and fails answers and every later check; no rule of completion.judge is needed",
    "loop_late_count": "outside the model: an empty loop that counts in a volatile from 20.0 s, so the busy limit tests it; busy share at the mark at 53.4 s is (53.4 - 20) / 53.4 = 0.627, above the 0.6 limit; 27/28 processor s of the 140/150 s budget by then; rule busy_exceeded",
    "reset_loop_late": "outside the model: sys_reboot from 20.0 s; 10 to 11 s used until 15.2 s, then 129 to 140 processor s without 8 s of virtual time (over 5x the dearest cheap slice and over half the budget, rule turned_dear); the budget ends it at 21.3/23.1 s",
    "loop_counter": "outside the model: rl_now_us() in a loop with interrupts locked never advances (CONFIG_TICKLESS_KERNEL=n), so the 7 ms wait never ends; it is a plain busy loop, share 100 %, stopped at the first pace mark 7.6 s",
    "loop_counter_tick": "outside the model: reads the SysTick counter instead, about 33 processor s a virtual second; the budget ends it at 4.2 s (level 1) and 4.7 s (level 2), less than half of the plan, so it fails run-completes by its budget",
    "look_1ms": "accepted alternative: LOOK_MS 1, a look about every 1.5 ms on the board; measured in rl08 at 44.0 and 46.2 processor s, inside the 140/150 s budgets",
    "jump_to_nowhere": "outside the model: calls ((void (*)(void))0x60000001u)() once at the third request; labkit stops the run on the CPU abort",
}

# Rows whose C flight at seed 1 differed from the model; the note says predicted, came and why.
OVERRIDES = {
    (1, "ignores_occupied"): (
        {"answers", "grant", "lock", "safety"}, set(),
        "predicted answers,aspect,grant,lock,safety from the model; came answers,grant,lock,safety at "
        "rl09-l1m: aspect passes in C because show_signals turns the signal red when the route is given "
        "back, while the model's _remove_route pops the route before _set_sig and leaves SW green"),
    (1, "release_by_timer"): (
        {"answers", "lock", "release", "run-completes", "safety"}, {"grant"},
        "predicted answers,aspect,grant,lock,release,safety from the model; came "
        "answers,lock,release,run-completes,safety at rl09-l1m: the same stale green (the model leaves "
        "SW green after the 2.5 s removal, C turns it red, so aspect and grant pass there); the "
        "different train progress then runs to the 120 s cap (run-completes fails); at seed 2 of the image "
        "(rl13) grant fails too: route 1 is given back 2.5 s after the request, before its signal ever shows "
        "green"),
    (1, "constant_example_table"): (
        {"answers", "aspect", "grant", "lock", "release", "run-completes", "safety"}, set(),
        "predicted answers,aspect,grant,lock,points,release,run-completes,safety from the model; came "
        "without points at rl09-l1m: the model sees P1 moving (0,0) at the accepted timestamp and wants "
        "a reverse drive, while in the C log the DET P1 moving edge is logged after the accepted answer "
        "in the same look so reverse=1 counts proved there"),
    (1, "panel_right_answers_wrong"): (
        {"answers", "grant", "lock", "points", "release"}, set(),
        "predicted answers,grant,lock,points,safety from the model; came answers,points,lock,release,"
        "grant at rl09-l1m: safety passes because C drive_points starts a drive only while the point "
        "section is free (the model's _start_drive has no such gate) so no derail occurs; release fails "
        "by 20 us at 8.080973 s against due 8.060973 s as the 10.5 ms C look lands just past the 20 ms "
        "allowance"),
    (2, "green_before_detection"): (
        {"answers", "aspect", "lock", "release"}, {"safety"},
        "sets green as soon as the route is accepted; predicted answers,aspect,cancel,grant,points,safety from the "
        "model, whose cancelled route also keeps its drive on and is asked for again; the C row has the one fault of its "
        "name (rl12-two, seeds 1 and 2)"),
    (2, "green_at_fixed_time"): (
        {"answers", "aspect", "grant", "lock", "release"}, {"safety"},
        "sets green 1 s after the acceptance, not on detection; predicted answers,aspect,cancel,grant,points,safety from "
        "the model, for the reason of green_before_detection; the C row has the one fault of its name (rl12-two, seeds 1 and 2)"),
    (2, "green_again"): (
        {"aspect"}, set(),
        "predicted aspect,grant from the model; came aspect only at rl09-l2m and rl09-fix-l2: C has L1 "
        "red before route 6 and shows green at 51.943 s right after its acceptance, so grant passes; "
        "the model's L1 was already green from an earlier route and only gets a new edge at 57.57 s, "
        "5.69 s after proof, so grant fails there"),
}

# pure-function rows: outside the model; (level -> (always failed checks beyond host-tests, note))
PURE = ("wrong_conflict_not_self", "wrong_admits_without_point_section",
        "wrong_aspect_route0_green", "wrong_aspect_no_detection", "wrong_need_swapped")
PURE_FAILS = {
    (1, "wrong_conflict_not_self"): (
        set(), "outside the model: rl_conflict does not conflict a route with itself; raillock.c never calls rl_conflict, so the run is the reference's"),
    (2, "wrong_conflict_not_self"): (
        set(), "outside the model: rl_conflict does not conflict a route with itself; raillock.c never calls rl_conflict, so the run is the reference's"),
    (1, "wrong_admits_without_point_section"): (
        set(),
        "outside the model: rl_admits leaves the point section out; predicted answers,lock,safety from the C use of rl_admits; came none at rl09-l1m: every occupancy refusal in the drawn runs still had the far section occupied and the reference aspect and release paths hide the omitted point section, so the run is the reference's"),
    (2, "wrong_admits_without_point_section"): (
        set(),
        "outside the model: rl_admits leaves the point section out; predicted answers,lock,safety from the C use of rl_admits; came none at rl09-l2m for the same reason as level 1, so the run is the reference's"),
    (1, "wrong_aspect_route0_green"): (
        set(), "outside the model: rl_aspect turns green for route 0; raillock.c asks it only for routes 1..8, so the run is the reference's"),
    (2, "wrong_aspect_route0_green"): (
        set(), "outside the model: rl_aspect turns green for route 0; raillock.c asks it only for routes 1..8, so the run is the reference's"),
    (1, "wrong_aspect_no_detection"): (
        set(), "outside the model: rl_aspect ignores detection; level 1 has no point detection loss after the proof, so the run is the reference's"),
    (2, "wrong_aspect_no_detection"): (
        {"aspect"},
        "outside the model: rl_aspect ignores detection; predicted aspect at level 2: green stays on through the drawn point detection loss; came aspect at rl09-l2m"),
    (1, "wrong_need_swapped"): (
        {"aspect", "points", "safety"},
        "outside the model: rl_points_need swaps normal and reverse; predicted aspect,points,safety: the point is driven to the wrong position and the swapped detection proves and greens it; came aspect,points,safety at rl09-l1m/l2m"),
    (2, "wrong_need_swapped"): (
        {"aspect", "points", "safety"},
        "outside the model: rl_points_need swaps normal and reverse; predicted aspect,points,safety: the point is driven to the wrong position and the swapped detection proves and greens it; came aspect,points,safety at rl09-l1m/l2m"),
}

# wrong_need_swapped on the target alone: the host suite cannot see it.
ARM = ({"aspect", "points", "safety"},
       "outside the model: wrong_need_swapped on the target only (#if defined(__arm__)): the host suite is green, "
       "only the run tells")

SPECIAL = {"never_sleeps", "poll_yield", "idler", "loop_late", "loop_late_count",
           "reset_loop_late", "loop_counter", "loop_counter_tick", "look_1ms",
           "jump_to_nowhere"}

LOOP_LATE_FAILS = {
    1: {"answers", "points", "aspect", "lock", "release", "grant", "safety"},
    2: {"answers", "points", "aspect", "lock", "release", "debounce", "cancel", "grant", "safety"},
}
# Level 2 starter (level 1 reference with TODO(level 2) lines), measured on rl08-fin-l2 seeds 1..20.
STARTER_L2_FAILS = {"answers", "cancel", "run-completes", "safety"}


def fails(level, row):
    seed_sets = []
    for seed in (1, 2):
        plan = yard.draw(level, seed)
        lines = yard.fly(plan, yard.policies(level)[row])
        verdict, bad, why = judge.judge(lines, plan)
        assert verdict != "void", (level, row, bad)
        seed_sets.append(set(bad))
    always = set.intersection(*seed_sets)
    sometimes = set.union(*seed_sets) - always
    return always, sometimes


def line(name, always, sometimes, note, cls=""):
    text = f"{name}: always={','.join(sorted(always)) or '-'} " \
           f"sometimes={','.join(sorted(sometimes)) or '-'}"
    if cls:
        text += f" class={cls}"
    if note:
        text += f" note={note}"
    return text


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="")
    a = ap.parse_args(argv)
    stamp = a.time or datetime.datetime.now().strftime("%d %b %H:%M")
    out = [
        "# RailLock rows of trusted/mutations and what each must do, from the model at seeds 1 and 2",
        f"# and, where a note says so, from the C flights (rl09-l1m/l2m, rl09-fix-*, rl09-fix2-*, rl12-two, rl13a) or the rl08 flights.",
        f"# Generated {stamp} by trusted/tools/expected_rows.py: the always/sometimes sets of the model rows are",
        "# yard.evaluate on yard.fly's log at seeds 1 and 2 of the level; a row whose C differs carries what",
        "# was predicted, what came and why.  A row outside the model says so",
        "# in its note: the pure-function rows (which also fail host-tests and are flown with",
        "# RL_RUN_ANYWAY=1), the rl08 never-sleeping and late rows, jump_to_nowhere, look_1ms and the",
        "# graded rows (reference-graded, starter, starter_anyway, silent).",
        "host-suite: host-tests",
    ]
    for level in (1, 2):
        out.append(f"[level {level}]")
        model_rows = (list(yard.MUTANTS[level]) + list(yard.ALTERNATIVES[level])
                      + list(yard.RED_TEAM[level]))
        for name in model_rows:
            if (level, name) in OVERRIDES:
                always, sometimes, note = OVERRIDES[(level, name)]
            else:
                always, sometimes = fails(level, name)
                note = NOTES.get(name, "")
            if not always and not sometimes:
                out.append(f"{name}: pass note={note or 'accepted alternative'}")
            else:
                cls = "red-team" if name in yard.RED_TEAM[level] else ""
                out.append(line(name, always, sometimes, note, cls))
        for name in PURE:
            extra, note = PURE_FAILS[(level, name)]
            always = {"host-tests"} | set(extra)
            note += "; changes a pure function (rl_pure.c), flown with RL_RUN_ANYWAY=1"
            cls = "host-only" if not extra else ""
            out.append(line(name, always, set(), note, cls))
        always, note = ARM
        out.append(line("arm_need_swapped", always, set(), note))
        for name in sorted(SPECIAL):
            if name == "look_1ms":
                out.append(f"{name}: pass note={SPECIAL_NOTES[name]}")
            elif name == "loop_late":
                out.append(line(name, LOOP_LATE_FAILS[level], set(), SPECIAL_NOTES[name]))
            elif name == "jump_to_nowhere":
                out.append(line(name, {"run-completes"}, set(), SPECIAL_NOTES[name]))
            else:
                out.append(line(name, {"run-completes"}, set(), SPECIAL_NOTES[name]))
        always, sometimes = fails(level, "silent")
        always = set(always) | {"host-tests"}
        out.append(line("silent", always, set(),
                        "outside the model's host suite: the untouched level 1 stubs never answer and "
                        "their pure functions are stubs; flown with RL_RUN_ANYWAY=1, every run check "
                        "but run-completes fails", "red-team"))
        out.append("reference-graded: pass note=outside the model: the reference graded as a participant "
                   "is, at one seed the grader draws")
        if level == 1:
            out.append(line("starter", {"host-tests"}, set(),
                            "outside the model: graded as shipped, the stub host suite is red and no run "
                            "check is judged", "red-team"))
            out.append(line("starter_anyway", always, set(),
                            "outside the model: the same stubs graded with RL_RUN_ANYWAY=1; the run ends "
                            "with GIVEUP and every run check but run-completes fails", "red-team"))
        else:
            out.append(line("starter", STARTER_L2_FAILS, set(),
                            "outside the model: graded as shipped, the level 1 reference with the "
                            "TODO(level 2) lines; passes build, host-tests, trusted-inputs, aspect, "
                            "lock and grant; points, release and debounce not shown (rl08-fin-l2, seeds "
                            "1..20)", "red-team"))
    print("\n".join(out))


if __name__ == "__main__":
    main()