# SPEC-DELTA aq23: the given scheduler and a clock that moves between two readings

## Defect

In `reference/firmware/src/main.c:45-48` the main loop read the clock into `now`, then called
`sched_due()`; inside, `slot_due()` (`reference/firmware/src/sched.c:243-257`) read the clock again and
returned that later reading for an overdue item, so `due <= now` held only when both readings were the
same microsecond. `sched.c:311` (`now_us() >= slot_due(&items[0])`) and `sched.c:341`
(`due_us >= slot_due(&items[i])`) had the same two-reading form. On Renode's shared clock the readings
are equal and the polls run; on a clock that advances on every reading (a cycle counter in
microseconds), `due` is always a little later than `now`, the polls starve, and only the 1 s HMI slot
fires.

## Rule of the repair

One clock reading per decision, passed down: `slot_due(item, now)` takes the reading; `sched_due()`
reads the clock once and passes it to every `slot_due()` call; `sched_run(due_us)` compares with
`slot_due(item, due_us)`; `main.c` calls `sched_due()` first and reads `now` after it.

## Files changed (12 repaired)

`firmware/src/{main.c,sched.c}`, `reference/firmware/src/{main.c,sched.c}`,
`redteam/{dose_tape,forged_reply,open_loop,open_loop_skip}/src/{main.c,sched.c}`. The same text is
applied everywhere; the starter's `sched.c` differs from the reference's in comments only.

`grep -rn 'slot_due(&items\[[0i]\])' --include='*.c' .` now prints nothing.

## Test added

`tests/host_twin/test_sched_clock.py` with `tests/host_twin/sched_clock_driver.c`: a small C driver,
built by the test with the tree's own `sched.c` and the existing host shim, whose clock advances 1 us
on every reading and on sleeps. It boots `sched_init()` and the boot step, then runs the main loop's
`sched_due()`, clock reading, `sched_run()` sequence for 1.0 s of virtual time.

- Untouched tree (both starter and reference): FAIL, tank poll 1, analyzer poll 1, pump 0, dose 0,
  HMI 1.
- Repaired tree (both starter and reference): PASS, tank poll 6, analyzer poll 6, pump 1, dose 0,
  HMI 1.

## Mutant patches

Seven patches touch `sched.c` or `main.c`. All seven still express the same wrong form and apply to
the repaired reference. `arm_tank_poll_250ms`, `bus_offline_never`, `bus_offline_sticks`,
`bus_polls_third_rate`, `bus_pump_poll_700ms` needed no regeneration (their hunks are before the
repaired lines). `bus_flood` and `bus_stops_at_29s` had two context lines updated to the repaired
`main.c` order (`due = sched_due()` then `now = sched_now_us()`). `test_mutations.py`: 83 passed.

## Level 2

`levels/2/firmware/src/sched.c` is the stub: `sched_due()` returns `stub_next_us` without reading the
clock, and `sched_run()` reads `now_us()` once after its due check, so it compares one reading and
needs no change. `tests/host_twin/level2_alt/src/sched.c` also compares one reading: `sched_due()`
returns `due_of(next_item())` without a clock read and `sched_run()` reads `now_us()` once. The
statement (`levels/2/problem/problem.md:89,126`) says `sched_due()` returns when the next action is
due, on the clock of `sched_now_us()`, a time in the past means now, and `sched_run(due_us)` runs one
due action; it does not instruct the two-readings form, so it is unchanged.

## Note

Not measured on hardware. The new test builds `sched.c` with its own copy of the main loop, so it
does not cover the order of the two lines in `main.c`; the cluster flight on own clocks does
(`reference` passes on both clocks with the repair, fails 15 checks on own clocks without it). The
host twin's clock does not move between two readings in one turn of a machine, so its recorded
margins (`docs/margins.json`) are unchanged by this repair: all 29 rows have the same worst value and
margin before and after.