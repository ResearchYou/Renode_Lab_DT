# uv14: what is expected, written before the uv14 images are built (2026-12-27 16:25)

Changes: run limits (a budget per level that is never cut; a wall limit, a build stopped at
120 s, a crash and a missing END void the evaluation), one seed at level 2, a `plan_decode` case
in level 3's quick check, mutant patches for every mutant of levels 2 and 3.

## Level 1's budget

2 x B x w + o <= 285 s, with w = 0.9649 (worst wall seconds per processor second of a `spin`
row of uv13, `uv13-rows-l2` spin@s1: 154.486 s for 160 s) and o = 18.075 s (worst seconds
outside the runs, `uv13-pair-l3`: total less the runs). B <= (285 - 18.075) / 1.9298 = 138.3,
largest multiple of 5: **135 s**. Factor over the reference's worst 108.567 s: 1.243 (>= 1.15).
Two seeds stay. Expected worst evaluation: 2 x 135 x 0.9649 + 18.075 = 278.6 s.

## Evaluation wall seconds (grader total)

| level | reference graded | `spin` graded | starter graded |
|---|---:|---:|---:|
| 1 (two seeds, 135 s) | 200 to 220 | about 147 (first run stopped) | about 18 |
| 2 (one seed, 160 s) | 118 to 130 | about 170 | about 18 |
| 3 (one seed, 210 s) | 155 to 170 | about 220 | about 18 |

No evaluation above 280 s. No reference row near its budget.

## Smallest margin per level (20 seeds)

- L1: 37.5 %, longest start-up all red (500.4 of 800 ms); all values as uv10, evidence
  `cmp`-equal for every seed (22 files a seed).
- L2: about 33 %, green band over MAIN green (0.999 against >= 0.75; host model 1.000).
- L3: about 30 %, shortest vehicle green (1300 ms, the cut green of a command, against 1000).

## Matrix

The failing checks per mutant are `trusted/mutations/EXPECTED` (next commit), from the host
model at seeds 1 and 2; `host-tests` from where each patch is (only `frame.c`/`plan.c` patches
reach the host suite). Not from the host model: `tick_changed` (not a host mutant): expected to
fail run-completes, startup-sequence, phase-order, cycle-split, pedestrian, corridor-offset and
holdover-silence, perhaps green-wave, slew-limit, fail-safe-flash, plan-change, preemption;
`spin`: run-completes alone.

Least sure: `clock_jump`. The host model's mutant steps the schedule by the grid error with the
sign that moves it away, so the error grows at every SYNC; the patch does the same. A firmware
that merely sets its clock to each SYNC would step by under 1 ms and no check would see it.
`slew_too_fast` (ten times the correction) may stay inside 6 ms on the twin at one seed.
