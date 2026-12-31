# UndaVerde persona rounds

Table and progress curves of a round: `factory/personas/round_table.py factory/results/personas/undaverde --tag <image>`; the
session folders `<image>--<persona>--<time>` are beside this file. Rounds before `uv17` have their numbers in the LEDGER.

## `uv17-l1`, 31 Dec 2026, 01:05 to 01:51

Six of six passed in their budget, none on the first judged run. The replay of the refused firmwares has no suspect.

| Persona | Minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---:|---:|---:|---:|---:|
| Ana | 43 | 3 | 0 | 173 | 77.5 |
| Andrei | 46 | 2 | 0 | 160 | 72.5 |
| Cristian | 70 | 3 | 0 | 176 | 75 |
| Darius | 76 | 4 | 6 | 76 | 35 |
| Ioana | 85 | 5 | 0 | 105 | 70 |
| Sofia | 70 | 2 | 0 | 105 | 65 |

### What the round says

1. **One rule is the level.** All six met R6 the same way: two presses before the same CROSS green need two walks in that green, and
   their first loop served one a cycle. Three of them then put the two walks end to end, and the bench counted one. The statement has the
   rule ("exactly one for each press", "within one cycle of the press"); nobody drew the consequence from reading, all six drew it
   from a failed run. That is the kind of difficulty the level is for, so the statement keeps silent on the count.
2. **The log that solves it is hard to find.** Four of six found the button times in `results.json`; they ask for them in the failure's
   message or in a file of their own.
3. **The host suite in front costs a run.** Darius lost a run to one wrong case (`PH_FAIL_FLASH`) and saw no lamp check for it.

### For the text of `uv18` (with what levels 2 and 3 say)

- R1 lights both yellows together, R2 forbids that and R7 asks for one lamp a group: say that the start-up flash is outside R2 and R7 (Ana).
- R6: PED red shows between two walks (Ioana, Sofia, Cristian).
- `preempt_group`, `ped_clear_ms`, `PH_PREEMPT_G` and `PH_WAIT_ALIGN`: say that level 1 does not use them (Ana, Cristian, Sofia).
- `clearance_ms`: one worked example, since the factor 10 between street and bench time was inverted once (Andrei).
- The failure of `pedestrian`: which presses had a walk, and when.

The typed-line allowance of the harness was complained about by four of six (it refuses `check` after the fact); that is the persona
harness and not the scenario.

## `uv17-l2`, 31 Dec 2026, 01:51 to 02:59

Six of six passed in their budget, two on the first judged run. The replay of the refused firmwares has no suspect, no run was void.

| Persona | Minute of the pass | Judged runs | Hints | Typed lines | SUS |
|---|---:|---:|---:|---:|---:|
| Ana | 45 | 5 | 0 | 179 | 72.5 |
| Andrei | 26 | 1 | 0 | 92 | 45 |
| Cristian | 62 | 8 | 0 | 121 | 70 |
| Darius | 107 | 3 | 4 | 87 | 35 |
| Ioana | 70 | 2 | 0 | 88 | 77.5 |
| Sofia | 71 | 1 | 0 | 106 | 70 |

### What the round says

1. **The level is the wait for the grid.** All four who failed a run failed it there: the wait for the corridor's zero looked for one moment, missed it by a
   few milliseconds and stood in all-red for a whole cycle more (18934 ms for 9469). They came out of it by measuring phases in corridor time
   and by aiming the correction into CROSS green, which is what the level teaches. Nobody needed a hint for it.
2. **One fault shows as four.** A missed zero fails `cycle-split`, `green-wave`, `pedestrian` and the holdover together (Ana, Darius). The message of
   `cycle-split` gives the two lengths; that one is nearly twice the other is the clue, and three read it at once.
3. **The size of an error without its direction is half a measurement.** Cristian spent 24 minutes and six runs on errors of a few milliseconds whose sign the
   report does not say.

### For the text of `uv18`

- Say that the centre sends no PLAN, PREEMPT or RELEASE at level 2 (Ana, Andrei, Sofia).
- The grid error and the green wave with their sign: early or late (Cristian).
- What "period" of a flash is (Sofia); whether the wait for the grid counts in R3 and R5 (Sofia).
- `slew_ppm`: one example with a late and one with an early phase (Ioana, Sofia, Cristian).

## `uv17-l3`, 31 Dec 2026, 01:39 to 02:43

Six of six passed in their budget of 120 minutes, three on the first judged run. Level 3 starts from a working level 2 solution, so the task is the
preemption, the plan change and the holdover.

| Persona | Minute of the pass | Judged runs | Void | Hints | Typed lines | SUS |
|---|---:|---:|---:|---:|---:|---:|
| Ana | 28 | 1 | 0 | 0 | 111 | 80 |
| Andrei | 40 | 1 | 0 | 0 | 139 | 60 |
| Cristian | 35 | 5 | 1 | 1 | 87 | 75 |
| Darius | 51 | 3 | 0 | 3 | 44 | 42.5 |
| Ioana | 70 | 4 | 0 | 0 | 88 | 75 |
| Sofia | 58 | 1 | 0 | 0 | 72 | 65 |

### What the round says

1. **The two halves differ by care, not by knowledge.** Three read the given `seq_aspects` before they wrote and passed at once; the three others lost
   runs to preemption (a walk dropped when the green was cut, `preempt_group` still 0 at the call, a full green waited for).
2. **The limits of `uv17` were as tight as feared.** Right firmware took 204 to 236 s of processor time where 250 s was the budget and the evaluation had 290 s;
   one run of 16 was void. `uv18` has 320 s and a wall limit of 480 s.
3. **`pedestrian` fails without a time.** Cristian lost three runs to "3 walks for 4 presses", the same complaint as at level 1.

### For the text of `uv18`

- The statement names R1 to R10, R13 and R14 by number and gives them "in short": a level's statement has to be complete on its own (Sofia).
- The three hints speak of `centre.log`, which was not in the workspace (Cristian). A participant of the lab has it, as `output/run1/centre.log`;
  the persona harness copied only the top directory of `output/`. Repaired in the harness on 31 December, nothing to change in the scenario.
- The report says `MG` and `CG`: MAIN green, CROSS green (Ioana).
- `control.c` hands `seq_aspects` a constant 0 as `preempt_group`: name it in the statement's list of what is left to do (Ioana, Ana).
- When the time of a preemption begins and ends for the cycles that are not judged (Ana, Ioana); an example of PREEMPT and RELEASE with times (Darius).
