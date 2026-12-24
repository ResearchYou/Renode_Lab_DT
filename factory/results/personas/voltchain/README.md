# VoltChain persona rounds

## Round 1, 24 Dec 2026, image `renode-lab/bms:bms09k` (branch `bms/recovered` 88d5483)

Six sessions of 240 persona minutes in 30-minute blocks, hints from `docs/hints.md`, check
command `cd /workspace/firmware/tests && make && ./test_bms`. Run one or two at a time between
06:45 and 10:00 while five workers used the cluster. Session folders
`bms09k--<persona>--<time>` beside this file.

| Persona | End | Runs (checks of 15) | Lines changed per block | Minutes charged | Hints | SUS |
|---|---|---|---|---|---|---|
| Andrei Ionescu | passed (run 6) | 13, 10, 10, 10, 10, 15 | 148, 215, 259, 53 | 208 | 1 | 77.5 |
| Ana Georgescu | passed (run 7) | 14, 14, 14, 14, 10, 10, 15 | 574, 21, 40 | 204 | 1 | 67.5 |
| Cristian Neagu | out of time | 10, 14, 14 | 614 | 246 | 1 | 30.0 |
| Ioana Popescu | out of time | 5, 8 | 99, 34, 410 | 432 | 0 | 32.5 |
| Darius Stan | out of time | none | 188, 91 | 279 | 0 | 30.0 |
| Sofia Martins | out of time | none | 588 | 392 | 0 | 45.0 |

2 of 6 passed; mean SUS 47.1. It is the first scenario besides UnderDeck in which Andrei
does not pass early: he needed six runs and a hint.

### Findings about the lab

1. **The replay gate fails correct firmware and does not say why.** Every persona who ran
   the twin met `replay differs from the logged TRUTH` (five checks fail with the same text,
   for example `n4 TRUTH tick 220 ... [256,251] != [255,250]`): an extra `GET_BUS` in the
   control step, or a repeated `SET_BALANCE` with an unchanged mask, moves a command across a
   physics tick and the validator's replay of the pack differs from the logged truth by
   0.1 degC. Andrei lost three runs to it (10, 10, 10), Ana two, Cristian one. Extra bus
   traffic is not forbidden by the statement, so the validator rejects firmware that meets
   every requirement. Task bms10: the replay must follow the logged commands at their
   logged times whatever the firmware sends, or the gate is a defect; and its message must
   name the first differing tick, the time and the command before it.
2. **`balance 0x0 during discharge`** names the cancel frame, not the mask that was active,
   and gives no interval. The statement does not say whether a mask-0 cancel is allowed
   while current flows, nor whether a repeated mask restarts the bleed timer. Three personas
   needed hint 11 here.
3. **Units of the balance duration**: "0.1 pack minutes", "virtual second" and "pack second"
   are used for the same thing (all six list it under confusing terms).
4. **Precharge timeout at 1.0 s**: the pack voltage is first known at the measurement slot
   at which the 400 ms F6 timeout expires; Ana and Ioana lost time to the race, and the
   report does not say that precharge is waiting for the first measurement.
5. **`bms.c` is one large piece of glue.** The host tests cover `proto.c` only, so the three
   novices saw 95 host checks pass and then had the start-up, the precharge state machine,
   the 100 ms slot and the fault handling to write without a checkpoint. Darius and Sofia
   never reached a twin run. Asked for: smaller TODO steps with a twin run between them, the
   first screen of the statement showing how to run and what a report looks like, the
   F1..F9 labels and abbreviations defined where they are used, a worked CRC example.
6. Report: per-node logs are shown only as truncated tails (Andrei); a failing check should
   carry the lines around its event.

### Findings about the harness and the cluster

7. **A single block of typing ended four sessions.** The brief states the pace and each block
   start repeats how many lines fit, but the personas wrote the whole file in one block
   (574 to 614 lines); the block was then charged 246 to 392 minutes and `run-twin` refused to
   start. Cristian stood at 14 of 15 and could not test his last fix; Sofia and Darius never
   saw a report. The same happened to three sessions of UnderDeck round 1. So "out of time"
   in both rounds mixes two things: a lab too large for the persona, and a harness that
   ends the session on the first long block. The pass counts of the slow personas in these
   two rounds are a lower bound. Harness task ph01: let a session run past its budget
   (up to twice), record the minute at which it passed and whether that was inside the
   budget, and always allow a run of what exists; then the result is a time to pass per
   persona and not a cut-off.
8. **Twin runs waited for the cluster.** Ioana's second run took 896 s of wall for 232 s of
   work, Cristian's first 2,149 s for 232 s: the namespace quota was full with the workers'
   matrices. The persona saw a run that "hung for more than 10 minutes". Fixed for the
   future by the quota rule of 24 Dec (workers ask for 2 CPUs and their real memory); persona
   runs should also go first when the quota is short (backlog).
