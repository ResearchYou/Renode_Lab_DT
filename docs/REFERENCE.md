# SlideStage references and starters (build step 3)

| Tree | What it is |
|---|---|
| [reference/firmware-l1/src](../reference/firmware-l1/src) | level 1 reference: one axis |
| [reference/firmware-l2/src](../reference/firmware-l2/src) | level 2 reference: the level 1 pure files byte for byte; `slidestage.c` adds the second axis, the line, stop, the mark and homing |
| [firmware/src](../firmware/src) | level 1 starter: the stubs, with three comment lines that name what is missing |
| [levels/2/firmware/src](../levels/2/firmware/src) | level 2 starter: the level 1 reference with only `TODO(level 2)` lines added |

`levels/*/LEVEL` hold the level numbers.

## Design

- TIM2 runs freely at 1 us a count; its update interrupt makes the step, then writes the next
  interval to ARR. No table: `ss_interval_us` works each step out.
- An interval is `2 / (v_k + v_k+1)`, the speeds in thousandths of a step per second (64-bit
  integer root). On a ramp step it takes two roots and one 32-bit division (35 to 42 turns of the
  root's loop on a 1000-step move), at cruise one division.
- One ramp down serves stop, slip and the home switch: the shape is cut to the steps the present
  speed is up the ramp.
- A line is Bresenham over both axes; a single-axis move is the same loop.
- The mark's edge after a slip fault sets the x position.
- Homing: fast approach at 400 steps/s from the timer, then a loop in the request thread
  at 100 steps/s: back until the switch opens, 20 steps more, in until it closes, 6 ms unbroken.

## Numbers

Typed lines ([typed_lines.py](../trusted/tools/typed_lines.py)), limit 250: level 1 135
(`ss_pure.c` 59, `ss_pure.h` 1, `slidestage.c` 75); level 2 161 (all `slidestage.c`).

Runs: `ss05-a` (references and starters, seed 1), `ss05-b` and `ss05-c` (seeds 1..40 of level 1
and 2: 40 of 40 pass at each), `ss05-d` (graded: references 23/23 and 35/35; level 1 starter 2/23,
level 2 starter 26/35; 9/35 since ss06, when a check that judged nothing stopped passing).

| A level (40 runs) | wall s | processor s | peak MB |
|---|---|---|---|
| 1: least, middle, most | 24.1, 25.4, 27.3 | 24.1, 25.4, 27.3 | 771, 779, 829 |
| 2: least, middle, most | 36.1, 38.3, 40.7 | 36.0, 38.3, 40.7 | 835, 856, 909 |

Margins over the 80 runs ([flown_margins.py](../trusted/tools/flown_margins.py); SPEC "Margins"
gives the host model's):

| Quantity, worst run | Limit | L1 | L2 |
|---|---:|---:|---:|
| move time | 1.5 x ideal + pause | 28.1 % | 28.1 % |
| pause before a reversal | 19.5 ms | 34.4 % | 34.4 % |
| stop after STOP, after a slip | derived | - | 34.9 %, 37.1 % |
| distance from the line, 0.94 steps | 2.0 | - | 53.1 % |
| home: fast, back-off, slow approach | 250, 15, 140 | - | 60.1 %, 40 %, 32 % |
| switch closed before the answer, 16.0 ms | 4.5 ms | - | 256 % |

`tests/test_reference.py` holds the clean sources, the level 2 starter against the level 1
reference, the line caps and both pure files (sample suite and 20 draws of the grader's suite).
