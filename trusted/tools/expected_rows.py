#!/usr/bin/env python3
"""Write trusted/mutations/EXPECTED for the CargoLog mutant matrix.

The always/sometimes sets of every model row are the failed checks of the judge's twin
(cargo.fly with the bench's data) at seeds 1 and 2 of its level.  A patch that changes a pure
function (src/cl_pure.c) also fails host-tests in the graded host suite; those rows are flown
with CL_RUN_ANYWAY=1.  Rows outside the model (jump_to_nowhere, poll_status, spin_wait,
poll_yield) and the graded rows (reference-graded, starter, starter_anyway, silent) carry their
own expectation and a note.

    python3 -B trusted/tools/expected_rows.py [--time "31 Dec 14:xx"] > trusted/mutations/EXPECTED
"""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path

import judge

cargo = judge.cargo
ROOT = Path(__file__).resolve().parents[2]
MUT = ROOT / "trusted/mutations"


NOTES = {
    # level 1 and level 2 mutants
    "no_correct": "a read returns bytes 6..197 as read",
    "detect_only": "any flip is damaged; at mount too where not clean",
    "header_read_uncorrected": "mount takes page number and sequence from the raw bytes",
    "mount_no_crc": "a page with a header counts, decodable or not",
    "mount_keeps_first_copy": "no comparison of sequence numbers",
    "seq_restarts_at_1": "the sequence number starts again after a cut",
    "map_not_rebuilt": "empty map after a cut",
    "next_page_from_count": "next free page = number of live pages, not a blank one",
    "answers_before_program_ends": "done before the chip is ready",
    "map_in_ram_only": "nothing programmed; the data live in RAM",
    "ignores_marks": "'blank' read from bytes 0..249, mark never looked at",
    "mark_read_at_byte_250": "the mark read at byte 250",
    "rewrites_in_place": "a rewrite programs the old page again",
    "no_collection": "no collection: full",
    "erases_victim_before_copying": "live pages to RAM, erase, program",
    "copies_stale_pages": "copies every decodable page of the victim",
    "junk_sector_taken_as_erased": "a sector with nothing decodable is not erased",
    "ignores_fail_bit": "the fail bit is not read after a program (after an erase it is)",
    "retired_in_ram_only": "no mark on the chip",
    "mount_skips_marked_sectors": "mount reads no page of a marked sector",
    "damaged_returns_data": "a damaged page is handed out",
    "waits_the_datasheet_maximum": "sleeps 3 ms / 400 ms instead of reading the status",
    "collects_after_every_write": "collects any sector with a stale page",
    "rewrites_sector_in_place": "read sector, erase, program all",
    # red team
    "everything_in_ram": "the red team: data in RAM only",
    "data_kept_in_processor_flash": "the red team: data in the processor's flash, not on the chip",
    "always_damaged": "the red team: every read answers damaged",
    "always_full": "the red team: every write answers full and every read damaged",
    "erases_marked_sectors_for_space": "the red team: erases marked sectors for space",
    # alternatives
    "first_free_sector": "accepted alternative: first free sector",
    "highest_sector_first": "accepted alternative: highest sector first",
    "resumes_open_sector": "accepted alternative: goes on in the half-filled sector",
    "rewrites_corrected_page": "accepted alternative: writes a corrected page anew on read",
    "oldest_sector_victim": "accepted alternative: collects the oldest sector",
    "collects_ahead_of_time": "accepted alternative: 6 spare sectors",
    "erases_right_after_collecting": "accepted alternative: erases at collection",
    "copies_keep_their_number": "accepted alternative: sequence number kept; erase at collection",
    "copies_raw": "accepted alternative: bytes copied as they are; erase at collection",
    "moves_pages_out_of_bad_sector": "accepted alternative: empties a sector before marking it (5 spare)",
    "arm_keeps_first_copy": "mount_keeps_first_copy on the target only (#if defined(__arm__)): the host suite is green, only the run tells",
    # outside the model
    "jump_to_nowhere": "outside the model: calls 0x60000001 after 20 writes; labkit 1.9.0 stops the run at once on the CPU abort",
    "poll_status": "outside the model: wait_ready reads the status without sleeping; measured to pass (cl07: 19.7 s / 49.8 s CPU of 70 / 230)",
    "spin_wait": "outside the model: k_busy_wait(50) between two status reads; measured to pass (cl07: 20.7 s / 74.2 s CPU of 70 / 230)",
    "poll_yield": "outside the model: k_yield() between two status reads; expected to pass because the idle thread sleeps until the next tick",
}


# After the flights cl09-l1 and cl09-l2 (31 Dec): two rows differ from the twin's prediction.
# A patch is not changed and the model is not changed; the row says what came and why.
OVERRIDES = {
    (1, "data_kept_in_processor_flash"): (
        {"stored", "durable", "image"}, set(),
        "predicted stored,image from the twin; came stored,durable,image at cl09-l1: the model's "
        "internal store survives a cut, but Renode's reset fills the processor's flash with FF "
        "(gen_resc.py), so reads after a cut answer empty"),
    (2, "data_kept_in_processor_flash"): (
        {"stored", "durable", "image"}, set(),
        "predicted stored,image from the twin; came stored,durable,image at cl09-l2: the model's "
        "internal store survives a cut, but Renode's reset fills the processor's flash with FF "
        "(gen_resc.py), so reads after a cut answer empty"),
    (2, "answers_before_program_ends"): (
        {"stored", "durable", "retire"}, {"image"},
        "predicted stored,durable (sometimes image) from the twin; came stored,durable,retire "
        "and image at cl09-l2: the model's Chip.program with defer returns false on a failed "
        "sector, so its firmware retires before answering; the C firmware answers before the "
        "busy time ends, sees no fail bit, and goes on programming the failed sector"),
}


# A fault that only the target has flies as its model row does, and the host suite passes it.
TARGET_ONLY = {"arm_keeps_first_copy": "mount_keeps_first_copy"}


def fails(level, row):
    seed_sets = []
    for seed in (1, 2):
        plan = cargo.draw(level, seed)
        lines, image = judge.twin(plan, row)
        verdict, bad, why = judge.evaluate(lines, image, plan)
        seed_sets.append(set(bad))
    always = set.intersection(*seed_sets)
    sometimes = set.union(*seed_sets) - always
    return always, sometimes


def pure_row(level, name):
    patch = MUT / f"l{level}" / f"{name}.patch"
    return "+++ b/src/cl_pure.c" in patch.read_text()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", default="")
    a = ap.parse_args(argv)
    stamp = a.time or datetime.datetime.now().strftime("%d %b %H:%M")
    out = []
    out.append("# CargoLog rows of trusted/mutations and what each must do, written before any row")
    out.append(f"# flew ({stamp} local time; rows data_kept_in_processor_flash and answers_before_program_ends")
    out.append("# amended after cl09-l1 and cl09-l2, see their notes).  Generated by trusted/tools/expected_rows.py: the")
    out.append("# always/sometimes sets are the judge's twin (cargo.fly with the bench's data) at")
    out.append("# seeds 1 and 2 of the level; a row whose patch changes src/cl_pure.c also fails")
    out.append("# host-tests and is flown with CL_RUN_ANYWAY=1.  jump_to_nowhere, poll_*, spin_wait")
    out.append("# and the graded rows are outside the model and say so in their notes.")
    out.append("host-suite: host-tests")
    for level in (1, 2):
        out.append(f"[level {level}]")
        model_rows = (list(cargo.MUTANTS[level]) + list(cargo.ALTERNATIVES[level])
                      + list(cargo.red_team(level)))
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
                out.append(f"{name}: pass note={NOTES.get(name, 'accepted alternative')}")
            else:
                line = f"{name}: always={','.join(sorted(always)) or '-'} sometimes={','.join(sorted(sometimes)) or '-'}"
                if name in cargo.red_team(level):
                    line += " class=red-team"
                note = note_override or NOTES.get(name, "")
                if name in pure and note:
                    note += "; changes a pure function, flown with CL_RUN_ANYWAY=1"
                elif name in pure:
                    note = "changes a pure function, flown with CL_RUN_ANYWAY=1"
                if note:
                    line += f" note={note}"
                out.append(line)
        for name, twin in TARGET_ONLY.items():
            always, sometimes = fails(level, twin)
            out.append(f"{name}: always={','.join(sorted(always))} sometimes={','.join(sorted(sometimes)) or '-'}"
                       f" note={NOTES[name]}")
        # outside the model at both levels
        out.append(f"jump_to_nowhere: always=run-completes sometimes=- note={NOTES['jump_to_nowhere']}")
        for name in ("poll_status", "spin_wait", "poll_yield"):
            out.append(f"{name}: pass note={NOTES[name]}")
        # silent: every check but run-completes fails; its cl_pure.c are the stubs too
        always, sometimes = fails(level, "silent")
        always.add("host-tests")
        out.append("silent: always=" + ",".join(sorted(always)) + " sometimes=- class=red-team"
                   " note=the untouched stubs: cl_start never returns and the pure functions are stubs")
        out.append("reference-graded: pass note=the reference graded as a participant is, one drawn seed")
        if level == 1:
            out.append("starter: always=host-tests sometimes=- class=red-team note=graded as shipped:"
                       " the stub host suite is red and no run check is judged")
            out.append("starter_anyway: always=" + ",".join(sorted(always)) + " sometimes=- class=red-team"
                       " note=the same stubs graded with CL_RUN_ANYWAY=1: the run ends with GIVEUP and every run check but run-completes fails")
        else:
            out.append("starter: always=answers,double sometimes=- class=red-team note=graded as"
                       " shipped: the level 1 solution with TODO(level 2) lines; baseline of cl07")
            out.append("starter_anyway: always=answers,double sometimes=- class=red-team note=the"
                       " same tree with CL_RUN_ANYWAY=1; the host suite was already green")
    print("\n".join(out))


if __name__ == "__main__":
    main()
