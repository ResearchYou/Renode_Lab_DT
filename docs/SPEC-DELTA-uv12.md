# What the SPEC should say after the split into three levels (uv12)

The SPEC (`factory/plans/undaverde/SPEC.md`) was not edited. "Old" is its text, "new" the proposal.
Numbers: `corridor.py --runs 1000` (both bases) and the runs of [MEASUREMENTS.md](MEASUREMENTS.md).

| § | old | new | behind it |
|---|---|---|---|
| 1 | "A run is 60 virtual seconds at level 1 and 90 at level 2." | 60, 65 and 90 at levels 1, 2 and 3. | every level 2 limit judged on 2000 host seeds and 20 twin seeds |
| 1, size table | two levels, "+185" for level 2 | level 2 adds 179 typed lines (`frame.c`, `control.c`), level 3 adds 89; both under 250 with comments | `typed_lines.py` (pace.py's rule) |
| 1, 2 | `src/main.c` control loop is the student's | `src/control.c`; `src/frame.c` from level 2 | the trees |
| 3, Messages | "STATUS frames report the node state ... and the active plan id" | No level asks the student for STATUS frames; they stay a free frame type nothing reads. | no check reads them; the references send none and pass 20 of 20 |
| 3, L column of R11, R12 | 2 | 3 | the split |
| 4, L2 rows | silence 60..62 s, fault 81..82 s, bad/foreign frames 14..68 s, preemption and plan change | level 2: silence 35..37 s, fault 56..57 s, frames 14..43 s, neither preemption nor plan change; level 3: the old rows | plan files of level 3 byte-equal to the old level 2's |
| 5, check table | `plan-change`, `preemption` L = 2 | L = 3 | |
| 5, `preemption` | commanded green onset, hold | a commanded green that ends in the command's own microsecond was lit at the command | `uv11-faults-3` `preempt_cuts_ped` seed 1: twin passed it, host failed it |
| 5, `fail-safe-flash` | period | and no stretch on or off longer than 200 ms from the first flash to RESET | yellows lit until just before RESET passed every check |
| 6 | level 2: 16 mutants | level 2: 12 of them and `fault_yellow_steady`; level 3: `plan_change_mid_green`, `preempt_cuts_ped`, `preempt_never_released`, `preempt_wrong_direction` | 33 of 33 caught by the named check on 1000 seeds |
| 6, `clock_jump` | killed by `phase-order` | killed by `slew-limit` | at 65 s `phase-order` misses seeds 408, 422, 652; `slew-limit` 1000 of 1000 |
| 7 | one parser and plan-decode case set | level 2: CRC and parser; level 3: also `plan_decode` and the PREEMPT frame | 80 and 85 cases |
