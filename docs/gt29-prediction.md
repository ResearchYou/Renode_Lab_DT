# gt29: prediction, written before any pod of this change (2 January)

Not edited later. What came out is in `docs/INSTRUCTOR.md` and in the run reports.

## What changes

Quantum 100 us (was 10 us); the watch on tag 1's journal set through one address a KiB; labkit 1.16.0;
the run in 9 slices (4 of 0.75 s before the power cut at 3 s, 5 of 1 s after it) with a pace mark
between them; busy limit 0.6; a reset macro on the participant's machines; budget 110 processor
seconds (was 960); the gateway's firmware built with the image for sector 0 and 6 tags.

## Shares and slices

The participant's machines are every tag, the clone (`rogue-0`) and, from second 3, the replay
attacker. The reference and `arch_ram_epoch` sleep between epochs: every share under 6 %, ten times
below the limit. Tag 1's instruction count starts at zero again at the cut; the mark right after the
reset sees it fall and labkit adds what it had at the mark at 2.25 s. The 0.75 s between are not in
tag 1's share. The replay attacker exists from second 3 only, so it is not in `slice_busy`; its
share at the last mark counts the whole run as its time.

## Trusted logs

Not byte for byte those of `gt28`: the quantum moves the radio (gtq2, gtq3: a few packets fewer).
Byte for byte those of `gtq2` (`w100`: 100 us, no marks) at the same seed, level 3, sector 0:
the three gateway logs, the tag's log and the journal counts (0, 40, 40, 4176). Marks and the reset
macro take no virtual time.

## The power cut and the reset macro

`machine Reset` runs the macro as every reset does, inside that command, so before `LoadBinary
ghosttag-ram-fill.bin`. The macro only sets the vector table to address 0, which is where Renode
has it anyway: tag 1 boots exactly once after the cut, so `tag-sample.log` has two
`GHOST_TAG_READY` lines, as today.

## Budget and the new rows

Reference: 30 to 36 processor seconds (gtq3). Three times 34 is 102, so 110.

- `loop_late`: six machines (tags 2 to 6, the clone) reach their third payload at about 4 s; tag 1
  at about 7 s. About 16 s of the budget are used by then. A machine that polls costs 3 to 25 s a
  virtual second (kit), six of them 18 to 150. The 94 s left end at 4.6 to 9.2 s. To be stopped
  before 85 % of the plan (6.8 s) it needs 34 s a virtual second: predicted stopped at about 5.5 s,
  `run-completes`, naming the moment from which it no longer slept. If it reaches the end, it has to
  begin at the second payload.
- `reset_loop_late`: from about 4 s every boot writes one lease (two flash writes) and resets at the
  first payload, before the radio starts. The kit measures 17 to 100 s a virtual second for resets:
  predicted stopped between 5 and 7 s, `run-completes`, "did something over and over".
- `never_sleeps`: no `GHOST_TAG_READY`, no advertising (the first payload is asked for before
  `bt_enable`). Seven machines poll from the start: stopped by the busy limit at the mark at 1.5 s,
  or by the budget just before; `run-completes` either way.
- `does_nothing`: the host suite is green; every run check fails except "all observer gateways
  boot" and `run-completes`, which have their situation. Level 1: five checks fail.
- `never_sleeps_yield` cannot be written: the object inspection refuses `k_yield`.
- `arch_polls_timer` (polls from the second payload) still fails `run-completes`, after about 3 to
  4 s instead of much later in processor time, and its sentence may name the awake processor.
  `jump_to_nowhere` is unchanged.

All other rows keep their verdicts.
